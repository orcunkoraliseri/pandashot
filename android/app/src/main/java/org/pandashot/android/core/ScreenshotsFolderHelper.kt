package org.pandashot.android.core

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.DocumentsContract
import java.io.FileNotFoundException
import java.util.Locale

data class ScreenshotCandidate(
    val documentId: String,
    val displayName: String,
    val mimeType: String?,
    val sizeBytes: Long,
    val lastModifiedMs: Long,
)

sealed class LatestScreenshotResult {
    data class Found(
        val uri: Uri,
        val displayName: String,
        val title: String,
        val fingerprint: String,
    ) : LatestScreenshotResult()

    data object Empty : LatestScreenshotResult()
    data object PermissionLost : LatestScreenshotResult()
    data object TransientError : LatestScreenshotResult()
}

object ScreenshotsFolderHelper {

    private const val EXTERNAL_STORAGE_AUTHORITY = "com.android.externalstorage.documents"
    private val DCIM_SCREENSHOT_OEMS = setOf("samsung", "xiaomi", "redmi", "poco")

    private val SUPPORTED_MIMES = setOf(
        "image/png",
        "image/jpeg",
        "image/jpg",
        "image/webp",
    )

    private val SUPPORTED_EXTENSIONS = setOf(
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
    )

    private val STRIP_EXTENSIONS = setOf(
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".heic",
        ".heif",
    )

    private const val DIR_MIME = "vnd.android.document/directory"
    private const val SCREENSHOT_PREFIX_PATTERN =
        """(?:screenshot|screen\s*shot|screen|img|ekran[\s_\-]+g[oöOÖ]r[uüUÜ]nt[uüUÜ]s[uüUÜ]|capture[\s_\-]+d['_\-\s]?[eéEÉ]cran)"""
    private const val APP_PREFIX_PATTERN =
        """(?:screenshot|screen\s*shot|screen|ekran[\s_\-]+g[oöOÖ]r[uüUÜ]nt[uüUÜ]s[uüUÜ]|capture[\s_\-]+d['_\-\s]?[eéEÉ]cran)"""

    private val BARE_OR_PAREN_DATE_RE = Regex(
        "^$SCREENSHOT_PREFIX_PATTERN(?:\\s*\\([^)]*\\))?(?:\\s*\\(\\d+\\))?$",
        RegexOption.IGNORE_CASE,
    )
    private val NUMERIC_TS_ONLY_RE = Regex(
        "^$SCREENSHOT_PREFIX_PATTERN[_\\-\\s]+\\d[\\d_\\-\\s.:]*(?:\\s+(?:at|à|saat)\\s+[\\d_\\-\\s.:]+)?(?:\\s*(?:am|pm))?(?:\\s*\\(\\d+\\))?$",
        RegexOption.IGNORE_CASE,
    )
    private val GENERIC_SCREENSHOT_WITH_APP = Regex(
        "^$APP_PREFIX_PATTERN[_\\-\\s]+\\d[\\d_\\-\\s.:]*(?:\\s+(?:at|à|saat)\\s+[\\d_\\-\\s.:]+)?[_\\-\\s]+(.+)$",
        RegexOption.IGNORE_CASE,
    )
    private val COPY_OR_MERIDIEM_SUFFIX = Regex(
        "^(?:am|pm)(?:\\s*\\(\\d+\\))?$|^\\(\\d+\\)$",
        RegexOption.IGNORE_CASE,
    )

    fun preferredScreenshotsRelativePath(
        manufacturer: String = Build.MANUFACTURER.orEmpty(),
        brand: String = Build.BRAND.orEmpty(),
    ): String {
        val mfg = manufacturer.trim().lowercase(Locale.US)
        val br = brand.trim().lowercase(Locale.US)
        return if (mfg in DCIM_SCREENSHOT_OEMS || br in DCIM_SCREENSHOT_OEMS) {
            "DCIM/Screenshots"
        } else {
            "Pictures/Screenshots"
        }
    }

    fun defaultScreenshotsInitialUriString(
        manufacturer: String = Build.MANUFACTURER.orEmpty(),
        brand: String = Build.BRAND.orEmpty(),
    ): String {
        val rel = preferredScreenshotsRelativePath(manufacturer, brand)
        return if (rel == "DCIM/Screenshots") {
            "content://$EXTERNAL_STORAGE_AUTHORITY/document/primary%3ADCIM%2FScreenshots"
        } else {
            "content://$EXTERNAL_STORAGE_AUTHORITY/document/primary%3APictures%2FScreenshots"
        }
    }

    fun defaultScreenshotsInitialUri(
        manufacturer: String = Build.MANUFACTURER.orEmpty(),
        brand: String = Build.BRAND.orEmpty(),
    ): Uri = Uri.parse(defaultScreenshotsInitialUriString(manufacturer, brand))

    fun hasPersistedReadPermission(context: Context, treeUri: Uri): Boolean {
        val target = treeUri.toString()
        return runCatching {
            context.contentResolver.persistedUriPermissions.any {
                it.uri.toString() == target && it.isReadPermission
            }
        }.getOrDefault(false)
    }

    fun computeReleaseFlags(
        oldUri: String?,
        keptOtherUri: String?,
        releasingFlags: Int,
        keptOtherNeedsRead: Boolean,
        readFlag: Int = Intent.FLAG_GRANT_READ_URI_PERMISSION,
    ): Int {
        if (oldUri.isNullOrBlank()) return 0
        if (oldUri != keptOtherUri) return releasingFlags
        return if (keptOtherNeedsRead) {
            releasingFlags and readFlag.inv()
        } else {
            releasingFlags
        }
    }

    fun releaseUriPermissionIfUnused(
        context: Context,
        oldUriStr: String?,
        keptOtherUriStr: String?,
        releasingFlags: Int,
        keptOtherNeedsRead: Boolean,
    ) {
        val flags = computeReleaseFlags(
            oldUri = oldUriStr,
            keptOtherUri = keptOtherUriStr,
            releasingFlags = releasingFlags,
            keptOtherNeedsRead = keptOtherNeedsRead,
        )
        if (flags == 0 || oldUriStr.isNullOrBlank()) return
        runCatching {
            context.contentResolver.releasePersistableUriPermission(Uri.parse(oldUriStr), flags)
        }
    }

    fun formatFolderLabel(rawSegment: String?): String {
        val cleaned = rawSegment?.trim().orEmpty()
        if (cleaned.isEmpty()) return ""
        val withoutVolume = if (cleaned.startsWith("primary:", ignoreCase = true)) {
            cleaned.substringAfter(':')
        } else {
            cleaned
        }
        return withoutVolume.trim('/').ifEmpty { cleaned }
    }

    fun isSupportedScreenshotCandidate(candidate: ScreenshotCandidate): Boolean {
        val name = candidate.displayName.trim()
        if (name.isEmpty()) return false
        if (name.startsWith(".")) return false
        if (candidate.sizeBytes == 0L) return false

        val mime = candidate.mimeType?.trim()?.lowercase(Locale.US)
        if (mime == DIR_MIME) return false
        if (mime != null && mime in SUPPORTED_MIMES) return true

        val lowerName = name.lowercase(Locale.US)
        return SUPPORTED_EXTENSIONS.any { lowerName.endsWith(it) }
    }

    fun pickNewestCandidate(candidates: List<ScreenshotCandidate>): ScreenshotCandidate? {
        return candidates
            .asSequence()
            .filter { isSupportedScreenshotCandidate(it) }
            .sortedWith(
                compareByDescending<ScreenshotCandidate> { it.lastModifiedMs }
                    .thenByDescending { it.displayName.lowercase(Locale.US) }
            )
            .firstOrNull()
    }

    fun cleanScreenshotTitle(displayName: String): String {
        val trimmed = displayName.trim().replace('’', '\'')
        val lower = trimmed.lowercase(Locale.US)
        val matchedExt = STRIP_EXTENSIONS.firstOrNull { lower.endsWith(it) }
        val stem = if (matchedExt != null) {
            trimmed.dropLast(matchedExt.length).trim()
        } else {
            trimmed
        }
        if (stem.isBlank()) return "Screen"
        if (BARE_OR_PAREN_DATE_RE.matches(stem)) return "Screen"
        if (NUMERIC_TS_ONLY_RE.matches(stem)) return "Screen"
        val appMatch = GENERIC_SCREENSHOT_WITH_APP.matchEntire(stem)
        if (appMatch != null) {
            val rawSuffix = appMatch.groupValues[1].trim()
            if (COPY_OR_MERIDIEM_SUFFIX.matches(rawSuffix)) return "Screen"
            val tail = if (rawSuffix.contains('.')) {
                rawSuffix.substringAfterLast('.').trim()
            } else {
                rawSuffix
            }
            val cleaned = tail.replace('_', ' ').replace('-', ' ')
                .replace(Regex("\\s*\\(\\d+\\)$"), "")
                .replace(Regex("\\s+"), " ")
                .trim()
            if (cleaned.isNotEmpty() &&
                !COPY_OR_MERIDIEM_SUFFIX.matches(cleaned) &&
                cleaned.any { it.isLetter() }
            ) {
                return cleaned.replaceFirstChar { ch ->
                    if (ch.isLowerCase()) ch.titlecase(Locale.US) else ch.toString()
                }
            }
            return "Screen"
        }
        return stem
    }

    fun findLatestScreenshot(context: Context, treeUri: Uri): LatestScreenshotResult {
        val checkPermLost: () -> LatestScreenshotResult = {
            if (treeUri.authority == EXTERNAL_STORAGE_AUTHORITY &&
                !hasPersistedReadPermission(context, treeUri)
            ) {
                LatestScreenshotResult.PermissionLost
            } else {
                LatestScreenshotResult.TransientError
            }
        }
        return try {
            val treeDocId = DocumentsContract.getTreeDocumentId(treeUri)
            val childrenUri = DocumentsContract.buildChildDocumentsUriUsingTree(treeUri, treeDocId)
            val projection = arrayOf(
                DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_MIME_TYPE,
                DocumentsContract.Document.COLUMN_SIZE,
                DocumentsContract.Document.COLUMN_LAST_MODIFIED,
            )
            val candidates = mutableListOf<ScreenshotCandidate>()
            val cursor = context.contentResolver.query(childrenUri, projection, null, null, null)
                ?: return checkPermLost()
            cursor.use { c ->
                val idIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_DOCUMENT_ID)
                val nameIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_DISPLAY_NAME)
                val mimeIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_MIME_TYPE)
                val sizeIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_SIZE)
                val modIdx = c.getColumnIndex(DocumentsContract.Document.COLUMN_LAST_MODIFIED)
                while (c.moveToNext()) {
                    if (idIdx < 0 || nameIdx < 0) continue
                    val docId = c.getString(idIdx) ?: continue
                    val name = c.getString(nameIdx) ?: continue
                    val mime = if (mimeIdx >= 0 && !c.isNull(mimeIdx)) c.getString(mimeIdx) else null
                    val size = if (sizeIdx >= 0 && !c.isNull(sizeIdx)) c.getLong(sizeIdx) else -1L
                    val mod = if (modIdx >= 0 && !c.isNull(modIdx)) c.getLong(modIdx) else 0L
                    candidates.add(
                        ScreenshotCandidate(
                            documentId = docId,
                            displayName = name,
                            mimeType = mime,
                            sizeBytes = size,
                            lastModifiedMs = mod,
                        )
                    )
                }
            }
            val newest = pickNewestCandidate(candidates) ?: return LatestScreenshotResult.Empty
            val docUri = DocumentsContract.buildDocumentUriUsingTree(treeUri, newest.documentId)
            val fingerprint = "$treeUri|${newest.documentId}|${newest.sizeBytes}|${newest.lastModifiedMs}"
            LatestScreenshotResult.Found(
                uri = docUri,
                displayName = newest.displayName,
                title = cleanScreenshotTitle(newest.displayName),
                fingerprint = fingerprint,
            )
        } catch (_: SecurityException) {
            LatestScreenshotResult.PermissionLost
        } catch (_: FileNotFoundException) {
            checkPermLost()
        } catch (_: Throwable) {
            checkPermLost()
        }
    }
}
