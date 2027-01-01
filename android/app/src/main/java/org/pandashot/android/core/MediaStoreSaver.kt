package org.pandashot.android.core

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.DocumentsContract
import android.provider.MediaStore
import org.json.JSONObject
import org.pandashot.android.BuildConfig
import java.io.File
import java.io.FileInputStream
import java.io.FileNotFoundException
import java.io.FileOutputStream
import java.io.OutputStream
import java.security.MessageDigest
import java.util.UUID
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

enum class UpgradeOutcome {
    UPGRADED,
    SKIPPED_MISSING_OR_CHANGED,
    WRITE_FAILED,
}

enum class UriExistence {
    EXISTS,
    CONFIRMED_MISSING,
    SECURITY_ERROR,
    UNKNOWN_ERROR,
}

data class SavedPdfRef(
    val uri: Uri,
    val displayName: String,
    val relativePath: String,
    val sha256: String,
    val source: ShotSource = ShotSource.MEDIA_STORE,
    val treeUri: Uri? = null,
    val isUnsavedFallback: Boolean = false,
    val localFile: File? = null,
)

object MediaStoreSaver {

    /**
     * Serializes [upgradePdfIfUnchanged] and [recoverInterruptedUpgrades] so recovery can never
     * inspect or overwrite a target PDF while an upgrade transaction is actively writing.
     *
     * Lock ordering invariant: `ActiveShotRegistry.shotLock` -> `upgradeLock`.
     * [recoverInterruptedUpgrades] never acquires any shot lock.
     */
    private val upgradeLock = ReentrantLock()
    private const val MAX_COLLISION_SUFFIX = 10_000
    private const val MAX_INSERT_COLLISION_RETRIES = 64

    internal fun <T : Any> allocateNameAndInsert(
        existingNamesLower: Set<String>,
        candidateForSuffix: (Int) -> String,
        tryInsert: (String) -> T?,
        maxInsertRetries: Int = MAX_INSERT_COLLISION_RETRIES,
    ): Pair<String, T> {
        var suffix = 1
        var insertNulls = 0
        while (suffix <= MAX_COLLISION_SUFFIX && insertNulls < maxInsertRetries) {
            val candidate = candidateForSuffix(suffix)
            if (candidate.lowercase() in existingNamesLower) {
                suffix++
                continue
            }
            val inserted = tryInsert(candidate)
            if (inserted != null) {
                return candidate to inserted
            }
            insertNulls++
            suffix++
        }
        if (insertNulls >= maxInsertRetries) {
            throw IllegalStateException("MediaStore.insert returned null after $insertNulls collision retries")
        }
        throw IllegalStateException("Too many colliding filenames")
    }

    fun legacyAndroid10RelativePath(): String =
        "${Environment.DIRECTORY_DOWNLOADS}/${BuildConfig.FOLDER_NAME}"

    /**
     * Default MediaStore folder: `Documents/PandaShot` on Android 11+ (API 30+), and
     * `Download/PandaShot` on Android 10 (API 29).
     *
     * In AOSP Android 10 (`android-10.0.0_r47` `MediaProvider.java`), `MediaStore.Files` rows in
     * `Documents/` (`MEDIA_TYPE_NONE`, `IS_DOWNLOAD=0`) reject `DISPLAY_NAME` updates
     * (`updateInternal`, lines 4646–4654) and skip physical file deletion in `deleteInternal()`.
     * `MediaStore.Downloads` (`Download/PandaShot`) supports insert, overwrite upgrade, native
     * atomic rename, and physical file deletion on Android 10 with zero storage permissions.
     */
    fun defaultRelativePath(sdkInt: Int = Build.VERSION.SDK_INT): String {
        val parent = if (sdkInt >= Build.VERSION_CODES.R) {
            Environment.DIRECTORY_DOCUMENTS
        } else {
            Environment.DIRECTORY_DOWNLOADS
        }
        return "$parent/${BuildConfig.FOLDER_NAME}"
    }

    fun defaultCollectionUri(sdkInt: Int = Build.VERSION.SDK_INT): Uri {
        return if (sdkInt >= Build.VERSION_CODES.R) {
            MediaStore.Files.getContentUri("external")
        } else {
            MediaStore.Downloads.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
        }
    }

    fun upgradeBackupDir(context: Context): File =
        File(context.filesDir, "upgrade_backups").apply { mkdirs() }

    fun saveNewPdfNoOverwrite(
        context: Context,
        pdfFile: File,
        rawTitle: String,
        fallbackTitle: String = "Screen",
        timestamp: String = NamingHelper.formatLocalTimestamp(),
    ): SavedPdfRef {
        val relPath = defaultRelativePath()
        val safeTitle = NamingHelper.sanitizeTitle(rawTitle, fallbackTitle)
        val existingNames = queryExistingDisplayNames(context, relPath)
        val (chosenName, uri) = allocateNameAndInsert(
            existingNamesLower = existingNames,
            candidateForSuffix = { suffix -> NamingHelper.buildPdfFilename(safeTitle, timestamp, suffix) },
            tryInsert = { candidate -> insertPendingRow(context, relPath, candidate) },
        )
        return writeAndPublishPendingRow(context, uri, pdfFile, relPath, chosenName)
    }

    fun saveNewPdfExactNameNoOverwrite(
        context: Context,
        pdfFile: File,
        desiredFilename: String,
        fallbackStem: String = "Shot",
    ): SavedPdfRef {
        val relPath = defaultRelativePath()
        val existingNames = queryExistingDisplayNames(context, relPath)
        val stem = NamingHelper.sanitizeTitle(desiredFilename.removeSuffix(".pdf"), fallbackStem)
        val (chosenName, uri) = allocateNameAndInsert(
            existingNamesLower = existingNames,
            candidateForSuffix = { suffix -> if (suffix == 1) "$stem.pdf" else "$stem $suffix.pdf" },
            tryInsert = { candidate -> insertPendingRow(context, relPath, candidate) },
        )
        return writeAndPublishPendingRow(context, uri, pdfFile, relPath, chosenName)
    }

    fun queryExistingTreeDisplayNames(context: Context, treeUri: Uri): Set<String> {
        val treeDocId = DocumentsContract.getTreeDocumentId(treeUri)
        val childrenUri = DocumentsContract.buildChildDocumentsUriUsingTree(treeUri, treeDocId)
        val existing = mutableSetOf<String>()
        context.contentResolver.query(
            childrenUri,
            arrayOf(DocumentsContract.Document.COLUMN_DISPLAY_NAME),
            null,
            null,
            null,
        )?.use { c ->
            val idx = c.getColumnIndex(DocumentsContract.Document.COLUMN_DISPLAY_NAME)
            while (c.moveToNext()) {
                if (idx >= 0) c.getString(idx)?.let { existing.add(it.lowercase()) }
            }
        } ?: throw IllegalStateException("Custom folder is no longer accessible")
        return existing
    }

    fun saveNewPdfToTreeNoOverwrite(
        context: Context,
        treeUri: Uri,
        pdfFile: File,
        desiredFilename: String,
    ): SavedPdfRef {
        val treeDocId = DocumentsContract.getTreeDocumentId(treeUri)
        val parentDocUri = DocumentsContract.buildDocumentUriUsingTree(treeUri, treeDocId)
        val existing = queryExistingTreeDisplayNames(context, treeUri)

        val stem = NamingHelper.sanitizeTitle(desiredFilename.removeSuffix(".pdf"), "Shot")
        var chosenName = "$stem.pdf"
        var suffix = 2
        while (chosenName.lowercase() in existing) {
            chosenName = "$stem $suffix.pdf"
            suffix++
        }

        val docUri = DocumentsContract.createDocument(
            context.contentResolver,
            parentDocUri,
            "application/pdf",
            chosenName,
        ) ?: throw IllegalStateException("Failed to create PDF in custom folder")

        val sha = sha256File(pdfFile)
        try {
            context.contentResolver.openOutputStream(docUri, "wt")?.use { out ->
                FileInputStream(pdfFile).use { input -> input.copyTo(out) }
                out.flush()
            } ?: throw IllegalStateException("Cannot write to custom folder PDF")
            return SavedPdfRef(
                uri = docUri,
                displayName = queryDisplayName(context, docUri) ?: chosenName,
                relativePath = chosenName,
                sha256 = sha,
                source = ShotSource.SAF_TREE,
                treeUri = treeUri,
                isUnsavedFallback = false,
            )
        } catch (t: Throwable) {
            runCatching { DocumentsContract.deleteDocument(context.contentResolver, docUri) }
            throw t
        }
    }

    /**
     * Saves into [customTreeUri] if set (otherwise Documents/PandaShot), and if saving fails
     * (e.g., revoked folder permission), falls back atomically to internal `filesDir/unsaved/`.
     */
    fun saveWithUnsavedFallback(
        context: Context,
        pdfFile: File,
        rawTitle: String,
        fallbackTitle: String = "Screen",
        timestamp: String = NamingHelper.formatLocalTimestamp(),
        customTreeUri: Uri? = null,
    ): SavedPdfRef {
        return try {
            if (customTreeUri != null) {
                val safeTitle = NamingHelper.sanitizeTitle(rawTitle, fallbackTitle)
                val name = NamingHelper.buildPdfFilename(safeTitle, timestamp, 1)
                saveNewPdfToTreeNoOverwrite(context, customTreeUri, pdfFile, name)
            } else {
                saveNewPdfNoOverwrite(context, pdfFile, rawTitle, fallbackTitle, timestamp)
            }
        } catch (_: Throwable) {
            val unsaved = UnsavedRecovery.saveToUnsaved(context, pdfFile, rawTitle, fallbackTitle, timestamp)
            SavedPdfRef(
                uri = UnsavedRecovery.uriForUnsaved(context, unsaved.file),
                displayName = unsaved.displayName,
                relativePath = "unsaved/${unsaved.displayName}",
                sha256 = unsaved.sha256,
                source = ShotSource.UNSAVED,
                isUnsavedFallback = true,
                localFile = unsaved.file,
            )
        }
    }

    private fun insertPendingRow(
        context: Context,
        relPath: String,
        chosenName: String,
    ): Uri? {
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, chosenName)
            put(MediaStore.MediaColumns.MIME_TYPE, "application/pdf")
            put(MediaStore.MediaColumns.RELATIVE_PATH, relPath)
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }
        val collection = defaultCollectionUri()
        return try {
            context.contentResolver.insert(collection, values)
        } catch (_: android.database.sqlite.SQLiteConstraintException) {
            null
        }
    }

    private fun writeAndPublishPendingRow(
        context: Context,
        uri: Uri,
        pdfFile: File,
        relPath: String,
        chosenName: String,
    ): SavedPdfRef {
        val fileSha = sha256File(pdfFile)
        try {
            context.contentResolver.openOutputStream(uri)?.use { out ->
                FileInputStream(pdfFile).use { input -> input.copyTo(out) }
                out.flush()
            } ?: throw IllegalStateException("openOutputStream returned null for $uri")

            val done = ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }
            context.contentResolver.update(uri, done, null, null)

            val actualName = queryDisplayName(context, uri) ?: chosenName
            return SavedPdfRef(
                uri = uri,
                displayName = actualName,
                relativePath = "$relPath/$actualName",
                sha256 = fileSha,
                source = ShotSource.MEDIA_STORE,
            )
        } catch (t: Throwable) {
            runCatching { context.contentResolver.delete(uri, null, null) }
            throw t
        }
    }

    /**
     * Crash-safe Stage-2 PDF upgrade:
     * - For internal `localFile`, verifies SHA-256 and atomically swaps via temp file + rename.
     * - For MediaStore / SAF URIs, backs up the verified Stage-1 bytes and writes a journal file
     *   in private `filesDir/upgrade_backups/` BEFORE truncating (`"wt"`), verifies the written
     *   Stage-2 SHA-256, and restores the Stage-1 backup on any error or hash mismatch.
     */
    fun upgradePdfIfUnchanged(
        context: Context,
        uri: Uri,
        newPdfFile: File,
        expectedSha256: String,
        localFile: File? = null,
        displayName: String = "Shot.pdf",
        writeFault: ((OutputStream, File) -> Unit)? = null,
        skipRestoreOnFailure: Boolean = false,
    ): UpgradeOutcome = upgradeLock.withLock {
        val newSha256 = sha256File(newPdfFile)
        if (localFile != null) {
            if (!localFile.isFile) return@withLock UpgradeOutcome.SKIPPED_MISSING_OR_CHANGED
            if (sha256File(localFile) != expectedSha256) return@withLock UpgradeOutcome.SKIPPED_MISSING_OR_CHANGED
            val tmp = File(localFile.parentFile, ".upg_${System.nanoTime()}.pdf")
            return@withLock try {
                FileOutputStream(tmp).use { out ->
                    if (writeFault != null) {
                        writeFault(out, newPdfFile)
                    } else {
                        FileInputStream(newPdfFile).use { input -> input.copyTo(out) }
                    }
                    out.flush()
                    out.fd.sync()
                }
                if (sha256File(tmp) != newSha256) {
                    tmp.delete()
                    UpgradeOutcome.WRITE_FAILED
                } else if (tmp.renameTo(localFile)) {
                    UpgradeOutcome.UPGRADED
                } else {
                    tmp.delete()
                    UpgradeOutcome.WRITE_FAILED
                }
            } catch (_: Throwable) {
                tmp.delete()
                UpgradeOutcome.WRITE_FAILED
            }
        }

        val currentSha = sha256Uri(context, uri)
            ?: return@withLock UpgradeOutcome.SKIPPED_MISSING_OR_CHANGED
        if (currentSha != expectedSha256) {
            return@withLock UpgradeOutcome.SKIPPED_MISSING_OR_CHANGED
        }

        val backupDir = upgradeBackupDir(context)
        val txId = UUID.randomUUID().toString()
        val backupPdf = File(backupDir, "$txId.pdf")
        val backupTmp = File(backupDir, "$txId.pdf.tmp")
        val metaFile = File(backupDir, "$txId.json")
        val metaTmp = File(backupDir, "$txId.json.tmp")

        // 1. Copy verified Stage-1 PDF to private backup and fsync journal BEFORE truncating target.
        val backedUp = runCatching {
            context.contentResolver.openInputStream(uri)?.use { input ->
                FileOutputStream(backupTmp).use { out ->
                    input.copyTo(out)
                    out.flush()
                    out.fd.sync()
                }
            } ?: return@withLock UpgradeOutcome.WRITE_FAILED
            if (sha256File(backupTmp) != expectedSha256) {
                backupTmp.delete()
                return@withLock UpgradeOutcome.SKIPPED_MISSING_OR_CHANGED
            }
            if (!backupTmp.renameTo(backupPdf)) {
                backupTmp.delete()
                return@withLock UpgradeOutcome.WRITE_FAILED
            }
            val meta = JSONObject()
                .put("uri", uri.toString())
                .put("backup_sha256", expectedSha256)
                .put("new_sha256", newSha256)
                .put("display_name", displayName)
            val metaBytes = meta.toString().toByteArray(Charsets.UTF_8)
            FileOutputStream(metaTmp).use { out ->
                out.write(metaBytes)
                out.flush()
                out.fd.sync()
            }
            if (!metaTmp.renameTo(metaFile)) {
                metaTmp.delete()
                backupPdf.delete()
                return@withLock UpgradeOutcome.WRITE_FAILED
            }
            true
        }.getOrDefault(false)
        if (!backedUp) {
            backupTmp.delete()
            metaTmp.delete()
            backupPdf.delete()
            return@withLock UpgradeOutcome.WRITE_FAILED
        }

        // 2. Truncate & write Stage-2 PDF, then verify target SHA-256.
        val writeSucceeded = try {
            val outStream = context.contentResolver.openOutputStream(uri, "wt")
                ?: throw IllegalStateException("Cannot open output stream for upgrade")
            outStream.use { out ->
                if (writeFault != null) {
                    writeFault(out, newPdfFile)
                } else {
                    FileInputStream(newPdfFile).use { input -> input.copyTo(out) }
                }
                out.flush()
            }
            sha256Uri(context, uri) == newSha256
        } catch (_: Throwable) {
            false
        }

        if (writeSucceeded) {
            metaFile.delete()
            backupPdf.delete()
            return@withLock UpgradeOutcome.UPGRADED
        }

        // 3. Failure or mismatch: restore private Stage-1 backup immediately unless
        //    skipRestoreOnFailure was requested by a simulated-process-kill test.
        if (!skipRestoreOnFailure) {
            val restored = restoreBackupToUri(context, uri, backupPdf, expectedSha256)
            if (restored) {
                metaFile.delete()
                backupPdf.delete()
            }
        }
        UpgradeOutcome.WRITE_FAILED
    }

    /**
     * Scans `filesDir/upgrade_backups/` on process startup and restores any target PDF left
     * truncated/corrupted by an interrupted Stage-2 write.
     *
     * Safety rules:
     * - Discards a backup ONLY when the target is already intact OR confirmed missing
     *   ([UriExistence.CONFIRMED_MISSING]).
     * - On [UriExistence.SECURITY_ERROR] (revoked folder permission) or an unreadable/empty
     *   journal paired with a valid PDF backup, rescues the backup into `filesDir/unsaved/`
     *   and deletes the backup ONLY after verifying the rescued copy's SHA-256.
     * - On transient provider errors ([UriExistence.UNKNOWN_ERROR]), keeps both journal and
     *   backup untouched in `upgrade_backups/` for retry on next launch.
     * - Removes leftover `*.tmp` files and orphan `*.pdf` backups that have no matching journal.
     */
    fun recoverInterruptedUpgrades(context: Context): Int = upgradeLock.withLock {
        val dir = upgradeBackupDir(context)
        val journals = dir.listFiles { f -> f.isFile && f.name.endsWith(".json") } ?: emptyArray()
        var recovered = 0
        for (metaFile in journals) {
            val txId = metaFile.name.removeSuffix(".json")
            val backupPdf = File(dir, "$txId.pdf")
            if (!backupPdf.isFile) {
                metaFile.delete()
                continue
            }
            val parsed = runCatching {
                val text = metaFile.readText(Charsets.UTF_8)
                if (text.isBlank()) null else JSONObject(text)
            }.getOrNull()
            val uriStr = parsed?.optString("uri", "") ?: ""
            val backupSha = parsed?.optString("backup_sha256", "") ?: ""
            val newSha = parsed?.optString("new_sha256", "") ?: ""
            val displayName = parsed?.optString("display_name", "Shot.pdf")
                ?.takeIf { it.isNotBlank() } ?: "Shot.pdf"

            if (parsed == null || uriStr.isBlank() || backupSha.isBlank()) {
                // Unreadable/empty/corrupt journal: NEVER silently discard a valid PDF backup!
                if (isLikelyPdfFile(backupPdf)) {
                    val expected = sha256File(backupPdf)
                    val rescued = rescueBackupToUnsaved(context, backupPdf, displayName, expected)
                    if (rescued) {
                        metaFile.delete()
                        backupPdf.delete()
                        recovered++
                    }
                } else {
                    metaFile.delete()
                    backupPdf.delete()
                }
                continue
            }

            val uri = Uri.parse(uriStr)
            val currentSha = sha256Uri(context, uri)
            when {
                currentSha != null && (currentSha == newSha || currentSha == backupSha) -> {
                    // Target is already intact.
                    metaFile.delete()
                    backupPdf.delete()
                }
                currentSha == null -> {
                    when (probeUriExistence(context, uri)) {
                        UriExistence.CONFIRMED_MISSING -> {
                            // User deleted the file; never resurrect.
                            metaFile.delete()
                            backupPdf.delete()
                        }
                        UriExistence.SECURITY_ERROR -> {
                            // Folder permission revoked: rescue valid backup to unsaved/ (or keep if rescue fails).
                            val rescued = rescueBackupToUnsaved(context, backupPdf, displayName, backupSha)
                            if (rescued) {
                                metaFile.delete()
                                backupPdf.delete()
                                recovered++
                            }
                        }
                        UriExistence.UNKNOWN_ERROR -> {
                            // Transient provider error: keep journal + backup intact for next launch.
                        }
                        UriExistence.EXISTS -> {
                            val restored = restoreBackupToUri(context, uri, backupPdf, backupSha)
                            if (restored) {
                                metaFile.delete()
                                backupPdf.delete()
                                recovered++
                            } else if (rescueBackupToUnsaved(context, backupPdf, displayName, backupSha)) {
                                metaFile.delete()
                                backupPdf.delete()
                                recovered++
                            }
                        }
                    }
                }
                else -> {
                    val restored = restoreBackupToUri(context, uri, backupPdf, backupSha)
                    if (restored) {
                        metaFile.delete()
                        backupPdf.delete()
                        recovered++
                    } else if (rescueBackupToUnsaved(context, backupPdf, displayName, backupSha)) {
                        metaFile.delete()
                        backupPdf.delete()
                        recovered++
                    }
                }
            }
        }

        // Clean leftover .tmp files and orphan .pdf backups with no remaining .json journal.
        val remainingIds = dir.listFiles { f -> f.isFile && f.name.endsWith(".json") }
            ?.map { it.name.removeSuffix(".json") }
            ?.toSet()
            ?: emptySet()
        dir.listFiles()?.forEach { f ->
            if (!f.isFile) return@forEach
            when {
                f.name.endsWith(".tmp") -> f.delete()
                f.name.endsWith(".pdf") && f.name.removeSuffix(".pdf") !in remainingIds -> f.delete()
            }
        }
        recovered
    }

    private fun rescueBackupToUnsaved(
        context: Context,
        backupPdf: File,
        displayName: String,
        expectedSha256: String,
    ): Boolean {
        return runCatching {
            val stem = displayName.removeSuffix(".pdf").ifBlank { "Recovered" }
            val saved = UnsavedRecovery.saveToUnsaved(context, backupPdf, stem, "Recovered")
            saved.sha256 == expectedSha256
        }.getOrDefault(false)
    }

    fun isLikelyPdfFile(file: File): Boolean {
        if (!file.isFile || file.length() < 32L) return false
        return runCatching {
            val header = ByteArray(5)
            FileInputStream(file).use { inp -> inp.read(header) == 5 } &&
                String(header, Charsets.US_ASCII) == "%PDF-"
        }.getOrDefault(false)
    }

    fun probeUriExistence(context: Context, uri: Uri): UriExistence {
        return try {
            val afd = context.contentResolver.openAssetFileDescriptor(uri, "r")
            if (afd != null) {
                afd.use { UriExistence.EXISTS }
            } else {
                UriExistence.UNKNOWN_ERROR
            }
        } catch (_: SecurityException) {
            UriExistence.SECURITY_ERROR
        } catch (e: FileNotFoundException) {
            val msg = e.message.orEmpty()
            if (msg.contains("No content provider", ignoreCase = true) ||
                msg.contains("Permission", ignoreCase = true) ||
                msg.contains("EACCES", ignoreCase = true) ||
                msg.contains("unmounted", ignoreCase = true)
            ) {
                UriExistence.UNKNOWN_ERROR
            } else {
                UriExistence.CONFIRMED_MISSING
            }
        } catch (_: Throwable) {
            UriExistence.UNKNOWN_ERROR
        }
    }

    private fun restoreBackupToUri(
        context: Context,
        uri: Uri,
        backupPdf: File,
        expectedSha256: String,
    ): Boolean {
        return runCatching {
            val outStream = context.contentResolver.openOutputStream(uri, "wt") ?: return false
            outStream.use { out ->
                FileInputStream(backupPdf).use { input -> input.copyTo(out) }
                out.flush()
            }
            sha256Uri(context, uri) == expectedSha256
        }.getOrDefault(false)
    }

    fun exists(context: Context, uri: Uri): Boolean =
        probeUriExistence(context, uri) == UriExistence.EXISTS

    fun queryRelativePath(context: Context, uri: Uri): String? {
        return runCatching {
            context.contentResolver.query(
                uri,
                arrayOf(MediaStore.MediaColumns.RELATIVE_PATH),
                null,
                null,
                null,
            )?.use { cursor ->
                if (cursor.moveToFirst()) {
                    val idx = cursor.getColumnIndex(MediaStore.MediaColumns.RELATIVE_PATH)
                    if (idx >= 0) cursor.getString(idx)?.trimEnd('/')?.takeIf { it.isNotBlank() } else null
                } else null
            }
        }.getOrNull()
    }

    fun sha256File(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        FileInputStream(file).use { input ->
            val buf = ByteArray(16384)
            while (true) {
                val n = input.read(buf)
                if (n <= 0) break
                digest.update(buf, 0, n)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }

    fun sha256Uri(context: Context, uri: Uri): String? {
        return runCatching {
            val digest = MessageDigest.getInstance("SHA-256")
            context.contentResolver.openInputStream(uri)?.use { input ->
                val buf = ByteArray(16384)
                while (true) {
                    val n = input.read(buf)
                    if (n <= 0) break
                    digest.update(buf, 0, n)
                }
            } ?: return null
            digest.digest().joinToString("") { "%02x".format(it) }
        }.getOrNull()
    }

    fun queryDisplayName(context: Context, uri: Uri): String? {
        return runCatching {
            context.contentResolver.query(
                uri,
                arrayOf(MediaStore.MediaColumns.DISPLAY_NAME),
                null,
                null,
                null,
            )?.use { cursor ->
                if (cursor.moveToFirst()) {
                    val idx = cursor.getColumnIndex(MediaStore.MediaColumns.DISPLAY_NAME)
                    if (idx >= 0) cursor.getString(idx)?.takeIf { it.isNotBlank() } else null
                } else null
            }
        }.getOrNull()
    }

    fun queryExistingDisplayNames(context: Context, relPath: String = defaultRelativePath()): Set<String> {
        val result = mutableSetOf<String>()
        val relWithSlash = if (relPath.endsWith("/")) relPath else "$relPath/"
        val collection = defaultCollectionUri()
        val projection = arrayOf(MediaStore.MediaColumns.DISPLAY_NAME)
        val selection = StringBuilder(
            "(${MediaStore.MediaColumns.RELATIVE_PATH} = ? OR ${MediaStore.MediaColumns.RELATIVE_PATH} = ?)"
        )
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            selection.append(" AND ${MediaStore.MediaColumns.IS_TRASHED} = 0")
        }
        val args = arrayOf(relPath, relWithSlash)
        runCatching {
            context.contentResolver.query(collection, projection, selection.toString(), args, null)?.use { cursor ->
                val idx = cursor.getColumnIndex(MediaStore.MediaColumns.DISPLAY_NAME)
                while (cursor.moveToNext()) {
                    if (idx >= 0) {
                        cursor.getString(idx)?.let { result.add(it.lowercase()) }
                    }
                }
            }
        }
        return result
    }
}
