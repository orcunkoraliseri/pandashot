package org.pandashot.android.core

import android.content.Context
import android.net.Uri
import androidx.core.content.FileProvider
import java.io.File

data class UnsavedShot(
    val file: File,
    val displayName: String,
    val sizeBytes: Long,
    val lastModifiedMs: Long,
    val sha256: String,
)

object UnsavedRecovery {

    fun unsavedDir(context: Context): File = File(context.filesDir, "unsaved").apply { mkdirs() }

    fun saveToUnsaved(
        context: Context,
        pdfFile: File,
        rawTitle: String,
        fallbackTitle: String = "Screen",
        timestamp: String = NamingHelper.formatLocalTimestamp(),
    ): UnsavedShot {
        val dir = unsavedDir(context)
        val safeTitle = NamingHelper.sanitizeTitle(rawTitle, fallbackTitle)
        var suffix = 1
        var dest: File
        while (true) {
            val candidate = NamingHelper.buildPdfFilename(safeTitle, timestamp, suffix)
            dest = File(dir, candidate)
            if (!dest.exists()) break
            suffix++
        }
        val tmp = File(dir, ".tmp_${System.nanoTime()}.pdf")
        pdfFile.copyTo(tmp, overwrite = true)
        if (!tmp.renameTo(dest)) {
            tmp.delete()
            throw IllegalStateException("Failed to save PDF to unsaved/")
        }
        return UnsavedShot(
            file = dest,
            displayName = dest.name,
            sizeBytes = dest.length(),
            lastModifiedMs = dest.lastModified(),
            sha256 = MediaStoreSaver.sha256File(dest),
        )
    }

    fun listUnsaved(context: Context): List<UnsavedShot> {
        val dir = unsavedDir(context)
        val files = dir.listFiles { f -> f.isFile && f.name.endsWith(".pdf", ignoreCase = true) && !f.name.startsWith(".") }
            ?: return emptyList()
        return files
            .sortedByDescending { it.lastModified() }
            .map { f ->
                UnsavedShot(
                    file = f,
                    displayName = f.name,
                    sizeBytes = f.length(),
                    lastModifiedMs = f.lastModified(),
                    sha256 = MediaStoreSaver.sha256File(f),
                )
            }
    }

    fun uriForUnsaved(context: Context, file: File): Uri {
        return FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
    }

    /**
     * Moves all unsaved PDFs into the default folder (or [customTreeUri] if provided) without
     * overwriting, taking the per-Shot lock and updating [ActiveShotRegistry] so any in-flight
     * Stage-2 OCR upgrades the moved destination cleanly.
     */
    fun recoverAll(context: Context, customTreeUri: Uri? = null): List<SavedPdfRef> {
        val recovered = mutableListOf<SavedPdfRef>()
        for (item in listUnsaved(context)) {
            val uri = uriForUnsaved(context, item.file)
            val effectiveShotId = ActiveShotRegistry.resolveShotId(null, uri, item.file)
            val moved = ActiveShotRegistry.withShotLock(effectiveShotId) {
                if (!item.file.isFile) return@withShotLock null
                val stem = item.displayName.removeSuffix(".pdf")
                val saved = if (customTreeUri != null) {
                    MediaStoreSaver.saveNewPdfToTreeNoOverwrite(
                        context = context,
                        treeUri = customTreeUri,
                        pdfFile = item.file,
                        desiredFilename = item.displayName,
                    )
                } else {
                    MediaStoreSaver.saveNewPdfExactNameNoOverwrite(
                        context = context,
                        pdfFile = item.file,
                        desiredFilename = item.displayName,
                        fallbackStem = stem,
                    )
                }
                item.file.delete()
                if (effectiveShotId != null) {
                    ActiveShotRegistry.updateRecovered(
                        shotId = effectiveShotId,
                        newUri = saved.uri,
                        newSource = saved.source,
                        newTreeUri = saved.treeUri,
                        newDisplayName = saved.displayName,
                    )
                }
                saved
            }
            if (moved != null) {
                recovered.add(moved)
            }
        }
        return recovered
    }

    fun cleanTempFiles(context: Context) {
        unsavedDir(context).listFiles()?.forEach { f ->
            if (f.isFile && (f.name.startsWith(".tmp_") || f.name.startsWith(".upg_"))) {
                f.delete()
            }
        }
    }

    fun deleteUnsaved(file: File): Boolean = file.delete()
}
