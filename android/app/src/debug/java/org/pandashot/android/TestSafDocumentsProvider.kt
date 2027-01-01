package org.pandashot.android

import android.content.ContentProvider
import android.content.ContentValues
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.provider.DocumentsContract
import java.io.File
import java.io.FileNotFoundException
import java.io.IOException

/**
 * Debug-only non-exported ContentProvider implementing the exact DocumentsContract SAF protocol
 * (query child documents, `android:createDocument`, `android:renameDocument` returning a NEW
 * document URI, `android:deleteDocument`, and `openFile`), excluded from release builds.
 */
class TestSafDocumentsProvider : ContentProvider() {

    companion object {
        const val ROOT_DOC_ID = "root"
        const val MARKER_THROW_SECURITY = "debug_saf_throw_security"
        const val MARKER_THROW_IO = "debug_saf_throw_io"
        const val MARKER_FAIL_UPGRADE_WRITE = "debug_saf_fail_upgrade_write"
        private const val METHOD_CREATE_DOCUMENT = "android:createDocument"
        private const val METHOD_RENAME_DOCUMENT = "android:renameDocument"
        private const val METHOD_DELETE_DOCUMENT = "android:deleteDocument"
        private const val EXTRA_URI = "uri"
    }

    private fun rootDir(): File {
        val ctx = requireNotNull(context)
        return File(ctx.filesDir, "debug_saf_root").apply { mkdirs() }
    }

    private fun fileForDocId(documentId: String): File {
        val root = rootDir()
        if (documentId == ROOT_DOC_ID) return root
        val rel = documentId.removePrefix("$ROOT_DOC_ID/")
        val target = File(root, rel).canonicalFile
        val rootCanon = root.canonicalFile
        if (!target.path.startsWith(rootCanon.path)) {
            throw FileNotFoundException("Invalid documentId: $documentId")
        }
        return target
    }

    private fun docIdForFile(file: File): String {
        val rootCanon = rootDir().canonicalFile
        val canon = file.canonicalFile
        if (canon == rootCanon) return ROOT_DOC_ID
        val rel = canon.relativeTo(rootCanon).path
        return "$ROOT_DOC_ID/$rel"
    }

    private fun treeUri(): Uri {
        val ctx = requireNotNull(context)
        return DocumentsContract.buildTreeDocumentUri("${ctx.packageName}.debugsaf", ROOT_DOC_ID)
    }

    override fun onCreate(): Boolean = true

    private fun checkInjectedProviderErrors() {
        val ctx = requireNotNull(context)
        if (File(ctx.filesDir, MARKER_THROW_SECURITY).exists()) {
            throw SecurityException("Simulated revoked SAF permission")
        }
        if (File(ctx.filesDir, MARKER_THROW_IO).exists()) {
            throw IllegalStateException("Simulated unavailable SAF provider")
        }
    }

    override fun query(
        uri: Uri,
        projection: Array<out String>?,
        selection: String?,
        selectionArgs: Array<out String>?,
        sortOrder: String?,
    ): Cursor {
        checkInjectedProviderErrors()
        val cols = projection ?: defaultDocProjection()
        val cursor = MatrixCursor(cols)
        val segments = uri.pathSegments
        val isChildren = segments.lastOrNull() == "children"
        val docId = DocumentsContract.getDocumentId(uri)
        val target = fileForDocId(docId)
        if (!target.exists()) throw FileNotFoundException("Missing $docId")
        if (isChildren) {
            target.listFiles()?.sortedByDescending { it.lastModified() }?.forEach { child ->
                if (!child.name.startsWith(".")) {
                    addFileRow(cursor, child, docIdForFile(child))
                }
            }
        } else {
            addFileRow(cursor, target, docIdForFile(target))
        }
        return cursor
    }

    override fun call(method: String, arg: String?, extras: Bundle?): Bundle? {
        val b = extras ?: return null
        @Suppress("DEPRECATION")
        val targetUri = b.getParcelable<Uri>(EXTRA_URI) ?: return null
        val docId = DocumentsContract.getDocumentId(targetUri)
        val out = Bundle()
        when (method) {
            METHOD_CREATE_DOCUMENT -> {
                val parent = fileForDocId(docId)
                if (!parent.isDirectory) throw FileNotFoundException("Not a dir: $docId")
                val name = b.getString(DocumentsContract.Document.COLUMN_DISPLAY_NAME)
                    ?: throw IllegalArgumentException("Missing display name")
                val file = File(parent, name)
                if (!file.exists() && !file.createNewFile()) {
                    throw IllegalStateException("Could not create $name")
                }
                val newUri = DocumentsContract.buildDocumentUriUsingTree(treeUri(), docIdForFile(file))
                out.putParcelable(EXTRA_URI, newUri)
            }
            METHOD_RENAME_DOCUMENT -> {
                val src = fileForDocId(docId)
                if (!src.exists()) throw FileNotFoundException("Missing $docId")
                val newName = b.getString(DocumentsContract.Document.COLUMN_DISPLAY_NAME)
                    ?: throw IllegalArgumentException("Missing new display name")
                val dst = File(src.parentFile, newName)
                if (dst.exists() && dst.canonicalPath != src.canonicalPath) {
                    throw IllegalStateException("Target exists: $newName")
                }
                if (!src.renameTo(dst)) {
                    throw IllegalStateException("Rename failed")
                }
                // Return a NEW document URI reflecting the renamed filename!
                val newUri = DocumentsContract.buildDocumentUriUsingTree(treeUri(), docIdForFile(dst))
                out.putParcelable(EXTRA_URI, newUri)
            }
            METHOD_DELETE_DOCUMENT -> {
                val file = fileForDocId(docId)
                if (!file.exists()) throw FileNotFoundException("Missing $docId")
                if (!file.delete()) throw IllegalStateException("Delete failed")
            }
            else -> return null
        }
        return out
    }

    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
        checkInjectedProviderErrors()
        val ctx = requireNotNull(context)
        val docId = DocumentsContract.getDocumentId(uri)
        val file = fileForDocId(docId)
        if (mode.contains("w") && file.isFile && file.length() > 0L &&
            File(ctx.filesDir, MARKER_FAIL_UPGRADE_WRITE).exists()
        ) {
            throw IOException("Simulated Stage-2 write error")
        }
        val pfdMode = ParcelFileDescriptor.parseMode(mode)
        return ParcelFileDescriptor.open(file, pfdMode)
    }

    override fun getType(uri: Uri): String = "application/pdf"

    override fun insert(uri: Uri, values: ContentValues?): Uri? = null

    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?): Int = 0

    override fun update(
        uri: Uri,
        values: ContentValues?,
        selection: String?,
        selectionArgs: Array<out String>?,
    ): Int = 0

    private fun defaultDocProjection(): Array<String> = arrayOf(
        DocumentsContract.Document.COLUMN_DOCUMENT_ID,
        DocumentsContract.Document.COLUMN_DISPLAY_NAME,
        DocumentsContract.Document.COLUMN_MIME_TYPE,
        DocumentsContract.Document.COLUMN_SIZE,
        DocumentsContract.Document.COLUMN_LAST_MODIFIED,
        DocumentsContract.Document.COLUMN_FLAGS,
    )

    private fun addFileRow(cursor: MatrixCursor, file: File, docId: String) {
        val mime = when {
            file.isDirectory -> DocumentsContract.Document.MIME_TYPE_DIR
            file.name.endsWith(".pdf", ignoreCase = true) -> "application/pdf"
            else -> "application/octet-stream"
        }
        val flags = if (file.isDirectory) {
            DocumentsContract.Document.FLAG_DIR_SUPPORTS_CREATE
        } else {
            DocumentsContract.Document.FLAG_SUPPORTS_WRITE or
                DocumentsContract.Document.FLAG_SUPPORTS_DELETE or
                DocumentsContract.Document.FLAG_SUPPORTS_RENAME
        }
        val row = cursor.newRow()
        for (col in cursor.columnNames) {
            when (col) {
                DocumentsContract.Document.COLUMN_DOCUMENT_ID -> row.add(docId)
                DocumentsContract.Document.COLUMN_DISPLAY_NAME -> row.add(file.name)
                DocumentsContract.Document.COLUMN_MIME_TYPE -> row.add(mime)
                DocumentsContract.Document.COLUMN_SIZE -> row.add(file.length())
                DocumentsContract.Document.COLUMN_LAST_MODIFIED -> row.add(file.lastModified())
                DocumentsContract.Document.COLUMN_FLAGS -> row.add(flags)
                else -> row.add(null)
            }
        }
    }
}
