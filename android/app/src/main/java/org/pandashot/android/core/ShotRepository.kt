package org.pandashot.android.core

import android.content.ClipData
import android.content.ContentUris
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Build
import android.provider.DocumentsContract
import android.provider.MediaStore
import org.pandashot.android.R
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream

data class ShotItem(
    val uri: Uri,
    val displayName: String,
    val sizeBytes: Long,
    val dateModifiedSec: Long,
    val source: ShotSource = ShotSource.MEDIA_STORE,
    val localFile: File? = null,
    val treeUri: Uri? = null,
    val shotId: String? = null,
) {
    val isUnsaved: Boolean get() = source == ShotSource.UNSAVED
}

data class RenameResult(
    val ok: Boolean,
    val newUri: Uri? = null,
    val newDisplayName: String? = null,
    val newLocalFile: File? = null,
    val errorMessage: UiMessage? = null,
    val error: String? = null,
)

object ShotRepository {

    fun listRecentShots(context: Context, customTreeUri: Uri? = null): List<ShotItem> {
        val unsavedItems = mutableListOf<ShotItem>()
        val savedItems = mutableListOf<ShotItem>()
        val seenUris = HashSet<String>()

        // 1. Pending unsaved/ recovery PDFs first.
        for (u in UnsavedRecovery.listUnsaved(context)) {
            val uri = UnsavedRecovery.uriForUnsaved(context, u.file)
            if (seenUris.add(uri.toString())) {
                unsavedItems.add(
                    ShotItem(
                        uri = uri,
                        displayName = u.displayName,
                        sizeBytes = u.sizeBytes,
                        dateModifiedSec = u.lastModifiedMs / 1000L,
                        source = ShotSource.UNSAVED,
                        localFile = u.file,
                        shotId = ActiveShotRegistry.resolveShotId(null, uri, u.file),
                    )
                )
            }
        }

        // 2. Custom SAF folder PDFs (if configured and accessible).
        val activeTree = customTreeUri ?: AppSettings.load(context).customTreeUri
            ?.let { runCatching { Uri.parse(it) }.getOrNull() }
        if (activeTree != null) {
            runCatching {
                val treeDocId = DocumentsContract.getTreeDocumentId(activeTree)
                val childrenUri = DocumentsContract.buildChildDocumentsUriUsingTree(activeTree, treeDocId)
                val projection = arrayOf(
                    DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                    DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                    DocumentsContract.Document.COLUMN_MIME_TYPE,
                    DocumentsContract.Document.COLUMN_SIZE,
                    DocumentsContract.Document.COLUMN_LAST_MODIFIED,
                )
                context.contentResolver.query(childrenUri, projection, null, null, null)?.use { c ->
                    val idIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_DOCUMENT_ID)
                    val nameIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_DISPLAY_NAME)
                    val mimeIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_MIME_TYPE)
                    val sizeIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_SIZE)
                    val modIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_LAST_MODIFIED)
                    while (c.moveToNext()) {
                        if (idIdx < 0 || nameIdx < 0) continue
                        val docId = c.getString(idIdx) ?: continue
                        val name = c.getString(nameIdx) ?: continue
                        val mime = if (mimeIdx >= 0) c.getString(mimeIdx) else null
                        val isPdf = mime == "application/pdf" || name.endsWith(".pdf", ignoreCase = true)
                        if (!isPdf) continue
                        val size = if (sizeIdx >= 0 && !c.isNull(sizeIdx)) c.getLong(sizeIdx) else 0L
                        val modSec = if (modIdx >= 0 && !c.isNull(modIdx)) c.getLong(modIdx) / 1000L else 0L
                        val docUri = DocumentsContract.buildDocumentUriUsingTree(activeTree, docId)
                        if (seenUris.add(docUri.toString())) {
                            savedItems.add(
                                ShotItem(
                                    uri = docUri,
                                    displayName = name,
                                    sizeBytes = size,
                                    dateModifiedSec = modSec,
                                    source = ShotSource.SAF_TREE,
                                    treeUri = activeTree,
                                    shotId = ActiveShotRegistry.resolveShotId(null, docUri),
                                )
                            )
                        }
                    }
                }
            }
        }

        // 3. MediaStore default folder PDFs owned by PandaShot (Documents/ on API 30+, Download/ on API 29).
        queryMediaStoreFolder(
            context = context,
            collection = MediaStoreSaver.defaultCollectionUri(),
            relPath = MediaStoreSaver.defaultRelativePath(),
            seenUris = seenUris,
            outList = savedItems,
        )
        // On API 30+, also list app-owned PDFs saved in Download/PandaShot before an OS upgrade from Android 10.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            queryMediaStoreFolder(
                context = context,
                collection = MediaStore.Files.getContentUri("external"),
                relPath = MediaStoreSaver.legacyAndroid10RelativePath(),
                seenUris = seenUris,
                outList = savedItems,
            )
        }

        savedItems.sortByDescending { it.dateModifiedSec }
        return unsavedItems + savedItems
    }

    private fun queryMediaStoreFolder(
        context: Context,
        collection: Uri,
        relPath: String,
        seenUris: MutableSet<String>,
        outList: MutableList<ShotItem>,
    ) {
        val relWithSlash = "$relPath/"
        val projection = arrayOf(
            MediaStore.MediaColumns._ID,
            MediaStore.MediaColumns.DISPLAY_NAME,
            MediaStore.MediaColumns.SIZE,
            MediaStore.MediaColumns.DATE_MODIFIED,
        )
        val selection = StringBuilder(
            "(${MediaStore.MediaColumns.RELATIVE_PATH} = ? OR ${MediaStore.MediaColumns.RELATIVE_PATH} = ?) " +
                "AND ${MediaStore.MediaColumns.MIME_TYPE} = ?"
        )
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            selection.append(" AND ${MediaStore.MediaColumns.IS_TRASHED} = 0")
        }
        val args = arrayOf(relPath, relWithSlash, "application/pdf")
        runCatching {
            context.contentResolver.query(
                collection,
                projection,
                selection.toString(),
                args,
                "${MediaStore.MediaColumns.DATE_MODIFIED} DESC",
            )?.use { c ->
                val idIdx = c.getColumnIndexOrThrow(MediaStore.MediaColumns._ID)
                val nameIdx = c.getColumnIndexOrThrow(MediaStore.MediaColumns.DISPLAY_NAME)
                val sizeIdx = c.getColumnIndexOrThrow(MediaStore.MediaColumns.SIZE)
                val dateIdx = c.getColumnIndexOrThrow(MediaStore.MediaColumns.DATE_MODIFIED)
                while (c.moveToNext()) {
                    val id = c.getLong(idIdx)
                    val name = c.getString(nameIdx) ?: continue
                    val size = c.getLong(sizeIdx)
                    val date = c.getLong(dateIdx)
                    val uri = ContentUris.withAppendedId(collection, id)
                    if (seenUris.add(uri.toString())) {
                        outList.add(
                            ShotItem(
                                uri = uri,
                                displayName = name,
                                sizeBytes = size,
                                dateModifiedSec = date,
                                source = ShotSource.MEDIA_STORE,
                                shotId = ActiveShotRegistry.resolveShotId(null, uri),
                            )
                        )
                    }
                }
            }
        }
    }

    fun buildOpenIntent(uri: Uri): Intent {
        return Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/pdf")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
    }

    fun buildShareIntent(uri: Uri, displayName: String): Intent {
        return Intent(Intent.ACTION_SEND).apply {
            type = "application/pdf"
            putExtra(Intent.EXTRA_STREAM, uri)
            putExtra(Intent.EXTRA_TITLE, displayName)
            clipData = ClipData.newRawUri(displayName, uri)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
    }

    /**
     * Exports a saved Shot PDF into [destUri] in the chosen [format] (PDF, exact lossless PNG
     * extracted from `/Im0`, or JPEG), leaving the original PDF untouched.
     */
    fun exportPdfAs(
        context: Context,
        sourcePdfUri: Uri,
        destUri: Uri,
        format: ExportFormat,
        shotId: String? = null,
    ) {
        val workDir = File(context.cacheDir, "export_${System.nanoTime()}").apply { mkdirs() }
        val tmpPdf = File(workDir, "src.pdf")
        val tmpPng = File(workDir, "im0.png")
        try {
            val effectiveId = ActiveShotRegistry.resolveShotId(shotId, sourcePdfUri)
            ActiveShotRegistry.withShotLock(effectiveId) {
                val readUri = effectiveId?.let { ActiveShotRegistry.current(it)?.uri } ?: sourcePdfUri
                context.contentResolver.openInputStream(readUri)?.use { input ->
                    FileOutputStream(tmpPdf).use { out -> input.copyTo(out) }
                } ?: throw IllegalStateException("Cannot read source PDF")
            }

            when (format) {
                ExportFormat.PDF -> {
                    context.contentResolver.openOutputStream(destUri, "wt")?.use { out ->
                        FileInputStream(tmpPdf).use { input -> input.copyTo(out) }
                    } ?: throw IllegalStateException("Cannot write destination PDF")
                }
                ExportFormat.PNG -> {
                    val res = NativeCore.extractIm0ToPng(tmpPdf.absolutePath, tmpPng.absolutePath)
                    if (!res.ok) throw IllegalStateException(res.error ?: "Failed to extract PNG")
                    context.contentResolver.openOutputStream(destUri, "wt")?.use { out ->
                        FileInputStream(tmpPng).use { input -> input.copyTo(out) }
                    } ?: throw IllegalStateException("Cannot write destination PNG")
                }
                ExportFormat.JPEG -> {
                    val res = NativeCore.extractIm0ToPng(tmpPdf.absolutePath, tmpPng.absolutePath)
                    if (!res.ok) throw IllegalStateException(res.error ?: "Failed to extract image")
                    val opts = BitmapFactory.Options().apply { inScaled = false }
                    val bmp = BitmapFactory.decodeFile(tmpPng.absolutePath, opts)
                        ?: throw IllegalStateException("Failed to decode image for JPEG export")
                    try {
                        context.contentResolver.openOutputStream(destUri, "wt")?.use { out ->
                            if (!bmp.compress(Bitmap.CompressFormat.JPEG, 92, out)) {
                                throw IllegalStateException("JPEG encoding failed")
                            }
                        } ?: throw IllegalStateException("Cannot write destination JPEG")
                    } finally {
                        bmp.recycle()
                    }
                }
            }
        } finally {
            workDir.deleteRecursively()
        }
    }

    /**
     * Renames a saved PDF safely inside the per-Shot lock: strips optional `.pdf`, applies
     * PandaShot naming rules, keeps `.pdf`, refuses to overwrite any existing file in the same
     * folder, supports MediaStore / SAF custom folder / internal `unsaved/`, and updates
     * [ActiveShotRegistry] so any in-flight Stage-2 OCR upgrades the renamed file.
     */
    fun renamePdfNoOverwrite(
        context: Context,
        item: ShotItem,
        newRawInput: String,
    ): RenameResult {
        val effectiveShotId = ActiveShotRegistry.resolveShotId(item.shotId, item.uri, item.localFile)
        return ActiveShotRegistry.withShotLock(effectiveShotId) {
        val rawStem = newRawInput.trim().let {
            if (it.lowercase().endsWith(".pdf")) it.dropLast(4) else it
        }
        val safeStem = NamingHelper.sanitizeTitle(rawStem, "Shot")
        val targetName = "$safeStem.pdf"

        if (targetName == item.displayName) {
            return@withShotLock RenameResult(
                ok = true,
                newUri = item.uri,
                newDisplayName = targetName,
                newLocalFile = item.localFile,
            )
        }

        fun existsError(): RenameResult {
            val msg = UiMessage.Res(R.string.error_file_exists, listOf(targetName))
            return RenameResult(ok = false, errorMessage = msg, error = msg.resolve(context))
        }

        fun failedError(): RenameResult {
            val msg = UiMessage.Res(R.string.error_rename_failed)
            return RenameResult(ok = false, errorMessage = msg, error = msg.resolve(context))
        }

        when (item.source) {
            ShotSource.UNSAVED -> {
                val srcFile = item.localFile ?: return@withShotLock failedError()
                val dest = File(srcFile.parentFile, targetName)
                if (dest.exists() && !dest.absolutePath.equals(srcFile.absolutePath, ignoreCase = true)) {
                    return@withShotLock existsError()
                }
                if (!srcFile.renameTo(dest)) {
                    return@withShotLock failedError()
                }
                val newUri = UnsavedRecovery.uriForUnsaved(context, dest)
                effectiveShotId?.let { ActiveShotRegistry.update(it, newUri, dest, dest.name) }
                RenameResult(
                    ok = true,
                    newUri = newUri,
                    newDisplayName = dest.name,
                    newLocalFile = dest,
                )
            }
            ShotSource.SAF_TREE -> {
                val tree = item.treeUri
                if (tree != null) {
                    val existing = runCatching {
                        MediaStoreSaver.queryExistingTreeDisplayNames(context, tree)
                    }.getOrDefault(emptySet())
                    if (targetName.lowercase() in existing &&
                        !targetName.equals(item.displayName, ignoreCase = true)
                    ) {
                        return@withShotLock existsError()
                    }
                }
                val renamedUri = runCatching {
                    DocumentsContract.renameDocument(context.contentResolver, item.uri, targetName)
                }.getOrNull() ?: return@withShotLock failedError()
                val actual = MediaStoreSaver.queryDisplayName(context, renamedUri) ?: targetName
                effectiveShotId?.let { ActiveShotRegistry.update(it, renamedUri, null, actual) }
                RenameResult(
                    ok = true,
                    newUri = renamedUri,
                    newDisplayName = actual,
                )
            }
            ShotSource.MEDIA_STORE -> {
                val itemRelPath = MediaStoreSaver.queryRelativePath(context, item.uri)
                    ?: MediaStoreSaver.defaultRelativePath()
                val existing = MediaStoreSaver.queryExistingDisplayNames(context, itemRelPath)
                if (targetName.lowercase() in existing &&
                    !targetName.equals(item.displayName, ignoreCase = true)
                ) {
                    return@withShotLock existsError()
                }
                val values = ContentValues().apply {
                    put(MediaStore.MediaColumns.DISPLAY_NAME, targetName)
                }
                val rows = runCatching {
                    context.contentResolver.update(item.uri, values, null, null)
                }.getOrDefault(0)
                if (rows <= 0) {
                    return@withShotLock failedError()
                }
                val actual = MediaStoreSaver.queryDisplayName(context, item.uri) ?: targetName
                effectiveShotId?.let { ActiveShotRegistry.update(it, item.uri, null, actual) }
                RenameResult(
                    ok = true,
                    newUri = item.uri,
                    newDisplayName = actual,
                )
            }
        }
        }
    }

    /**
     * Moves an app-owned MediaStore PDF to Trash on Android 11+ (API 30+) by setting
     * `IS_TRASHED = 1` directly. NEVER falls back to permanent deletion.
     */
    fun moveOwnedMediaToTrash(context: Context, item: ShotItem): Boolean {
        val effectiveShotId = ActiveShotRegistry.resolveShotId(item.shotId, item.uri, item.localFile)
        return ActiveShotRegistry.withShotLock(effectiveShotId) {
            if (!DeletePolicy.canMoveToMediaStoreTrash(Build.VERSION.SDK_INT, item.source)) {
                return@withShotLock false
            }
            val ok = moveOwnedMediaToTrash(context, item.uri)
            if (ok) {
                ActiveShotRegistry.markDeleted(effectiveShotId)
            }
            ok
        }
    }

    /**
     * Moves an app-owned MediaStore URI to Trash on Android 11+ (API 30+) via `IS_TRASHED = 1`.
     * Never falls back to permanent deletion.
     */
    fun moveOwnedMediaToTrash(context: Context, uri: Uri): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return false
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.IS_TRASHED, 1)
        }
        return runCatching {
            context.contentResolver.update(uri, values, null, null) > 0
        }.getOrDefault(false)
    }

    /**
     * Permanently deletes a Shot after explicit confirmation (API 29, SAF folder, unsaved/,
     * or fallback when MediaStore Trash is unavailable).
     */
    fun deletePermanently(context: Context, item: ShotItem): Boolean {
        val effectiveShotId = ActiveShotRegistry.resolveShotId(item.shotId, item.uri, item.localFile)
        return ActiveShotRegistry.withShotLock(effectiveShotId) {
            val ok = when (item.source) {
                ShotSource.UNSAVED -> {
                    item.localFile?.let { UnsavedRecovery.deleteUnsaved(it) } ?: false
                }
                ShotSource.SAF_TREE -> {
                    runCatching {
                        DocumentsContract.deleteDocument(context.contentResolver, item.uri)
                    }.getOrDefault(false)
                }
                ShotSource.MEDIA_STORE -> {
                    runCatching {
                        context.contentResolver.delete(item.uri, null, null) > 0
                    }.getOrDefault(false)
                }
            }
            if (ok) {
                ActiveShotRegistry.markDeleted(effectiveShotId)
            }
            ok
        }
    }
}
