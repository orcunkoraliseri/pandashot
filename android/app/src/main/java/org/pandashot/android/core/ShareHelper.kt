package org.pandashot.android.core

import android.content.ClipData
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import androidx.core.content.FileProvider
import java.io.File
import java.io.FileOutputStream

enum class ShareTarget {
    GMAIL_OR_EMAIL,
    GOOGLE_DRIVE,
    SYSTEM_CHOOSER,
}

data class StagedShareFile(
    val uri: Uri,
    val fileName: String,
    val mimeType: String,
    val subject: String,
)

/**
 * Prepares clean `FileProvider` share URIs (with exact `.pdf`/`.png`/`.jpg` filenames so
 * Android's Share Sheet, Gmail, and Google Drive never show numeric MediaStore IDs) and
 * constructs zero-permission Android share intents for Gmail/Email, Google Drive, and any app.
 */
object ShareHelper {

    const val GMAIL_PACKAGE = "com.google.android.gm"
    const val GOOGLE_DRIVE_PACKAGE = "com.google.android.apps.docs"
    private const val EXPORTS_DIR_NAME = "exports"
    private const val MAX_KEEP_SESSION_DIRS = 6

    fun shareSubject(displayName: String): String {
        val trimmed = displayName.trim()
        val stem = if (trimmed.lowercase().endsWith(".pdf")) {
            trimmed.dropLast(4)
        } else {
            trimmed
        }
        return stem.ifBlank { "PandaShot" }
    }

    fun exportFileName(displayName: String, format: ExportFormat): String {
        val rawStem = shareSubject(displayName)
        val safeStem = rawStem
            .replace('/', '_')
            .replace('\\', '_')
            .replace("..", "_")
            .trim()
            .let { if (it.isBlank() || it == ".") "PandaShot" else it }
        return "$safeStem.${format.ext}"
    }

    fun exportsRoot(context: Context): File =
        File(context.cacheDir, EXPORTS_DIR_NAME).apply { mkdirs() }

    /**
     * Copies or converts [shot] into `cacheDir/exports/s_<time>/<exactFileName>` and returns a
     * `FileProvider` URI whose display name and path segment both equal `<exactFileName>`.
     */
    fun stageShareFile(
        context: Context,
        shot: ShotItem,
        format: ExportFormat,
    ): StagedShareFile {
        val root = exportsRoot(context)
        pruneOldShareDirs(root)

        val fileName = exportFileName(shot.displayName, format)
        val sessionDir = File(root, "s_${System.currentTimeMillis()}_${System.nanoTime() and 0xFFFF}")
            .apply { mkdirs() }
        val outFile = File(sessionDir, fileName)

        if (format == ExportFormat.PDF) {
            val effectiveId = ActiveShotRegistry.resolveShotId(shot.shotId, shot.uri, shot.localFile)
            ActiveShotRegistry.withShotLock(effectiveId) {
                val readUri = effectiveId?.let { ActiveShotRegistry.current(it)?.uri } ?: shot.uri
                context.contentResolver.openInputStream(readUri)?.use { input ->
                    FileOutputStream(outFile).use { out -> input.copyTo(out) }
                } ?: throw IllegalStateException("Cannot read source PDF for sharing")
            }
        } else {
            val tmpUri = Uri.fromFile(outFile)
            ShotRepository.exportPdfAs(
                context = context,
                sourcePdfUri = shot.uri,
                destUri = tmpUri,
                format = format,
                shotId = shot.shotId,
            )
        }

        val authority = "${context.packageName}.fileprovider"
        val contentUri = FileProvider.getUriForFile(context, authority, outFile)
        return StagedShareFile(
            uri = contentUri,
            fileName = fileName,
            mimeType = format.mimeType,
            subject = shareSubject(shot.displayName),
        )
    }

    fun buildShareIntent(
        uri: Uri,
        fileName: String,
        mimeType: String,
        subject: String,
        targetPackage: String? = null,
    ): Intent {
        return Intent(Intent.ACTION_SEND).apply {
            type = mimeType
            putExtra(Intent.EXTRA_STREAM, uri)
            putExtra(Intent.EXTRA_SUBJECT, subject)
            putExtra(Intent.EXTRA_TITLE, fileName)
            clipData = ClipData(fileName, arrayOf(mimeType), ClipData.Item(uri))
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            if (!targetPackage.isNullOrBlank()) {
                setPackage(targetPackage)
            }
        }
    }

    fun buildChooserIntent(staged: StagedShareFile, chooserTitle: String): Intent {
        val base = buildShareIntent(
            uri = staged.uri,
            fileName = staged.fileName,
            mimeType = staged.mimeType,
            subject = staged.subject,
        )
        return Intent.createChooser(base, chooserTitle).apply {
            putExtra(Intent.EXTRA_TITLE, staged.fileName)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
    }

    fun isGmailAvailable(context: Context): Boolean =
        canHandleSendPackage(context, GMAIL_PACKAGE, "application/pdf")

    fun isGoogleDriveAvailable(context: Context): Boolean =
        canHandleSendPackage(context, GOOGLE_DRIVE_PACKAGE, "application/pdf")

    fun canHandleSendPackage(context: Context, packageName: String, mimeType: String): Boolean {
        val probe = Intent(Intent.ACTION_SEND).apply {
            type = mimeType
            setPackage(packageName)
        }
        return queryActivitiesCompat(context, probe).isNotEmpty()
    }

    /**
     * Resolves installed email apps (for fallback when Gmail is not installed).
     */
    fun resolveEmailPackages(context: Context): List<String> {
        val mailto = Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:"))
        return queryActivitiesCompat(context, mailto)
            .mapNotNull { it.activityInfo?.packageName }
            .distinct()
            .filter { pkg -> canHandleSendPackage(context, pkg, "application/pdf") }
    }

    /**
     * Builds the best launch intent for [target], or returns `null` if the requested app
     * (Gmail/Email or Google Drive) is not installed on the device.
     */
    fun buildLaunchIntent(
        context: Context,
        staged: StagedShareFile,
        target: ShareTarget,
        chooserTitle: String,
        emailChooserTitle: String,
    ): Intent? {
        return when (target) {
            ShareTarget.SYSTEM_CHOOSER -> buildChooserIntent(staged, chooserTitle)
            ShareTarget.GOOGLE_DRIVE -> {
                if (!canHandleSendPackage(context, GOOGLE_DRIVE_PACKAGE, staged.mimeType)) {
                    null
                } else {
                    buildShareIntent(
                        uri = staged.uri,
                        fileName = staged.fileName,
                        mimeType = staged.mimeType,
                        subject = staged.subject,
                        targetPackage = GOOGLE_DRIVE_PACKAGE,
                    )
                }
            }
            ShareTarget.GMAIL_OR_EMAIL -> {
                if (canHandleSendPackage(context, GMAIL_PACKAGE, staged.mimeType)) {
                    buildShareIntent(
                        uri = staged.uri,
                        fileName = staged.fileName,
                        mimeType = staged.mimeType,
                        subject = staged.subject,
                        targetPackage = GMAIL_PACKAGE,
                    )
                } else {
                    val emailPkgs = resolveEmailPackages(context)
                    when (emailPkgs.size) {
                        0 -> null
                        1 -> buildShareIntent(
                            uri = staged.uri,
                            fileName = staged.fileName,
                            mimeType = staged.mimeType,
                            subject = staged.subject,
                            targetPackage = emailPkgs.first(),
                        )
                        else -> {
                            val primary = buildShareIntent(
                                uri = staged.uri,
                                fileName = staged.fileName,
                                mimeType = staged.mimeType,
                                subject = staged.subject,
                                targetPackage = emailPkgs.first(),
                            )
                            val extras = emailPkgs.drop(1).map { pkg ->
                                buildShareIntent(
                                    uri = staged.uri,
                                    fileName = staged.fileName,
                                    mimeType = staged.mimeType,
                                    subject = staged.subject,
                                    targetPackage = pkg,
                                )
                            }.toTypedArray()
                            Intent.createChooser(primary, emailChooserTitle).apply {
                                putExtra(Intent.EXTRA_INITIAL_INTENTS, extras)
                                putExtra(Intent.EXTRA_TITLE, staged.fileName)
                                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                            }
                        }
                    }
                }
            }
        }
    }

    private fun queryActivitiesCompat(context: Context, intent: Intent) =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            context.packageManager.queryIntentActivities(
                intent,
                android.content.pm.PackageManager.ResolveInfoFlags.of(0L),
            )
        } else {
            @Suppress("DEPRECATION")
            context.packageManager.queryIntentActivities(intent, 0)
        }

    private fun pruneOldShareDirs(root: File) {
        val dirs = root.listFiles { f -> f.isDirectory && f.name.startsWith("s_") }
            ?.sortedByDescending { it.lastModified() }
            ?: return
        dirs.drop(MAX_KEEP_SESSION_DIRS).forEach { it.deleteRecursively() }
    }
}
