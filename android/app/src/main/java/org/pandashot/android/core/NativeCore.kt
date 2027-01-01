package org.pandashot.android.core

import org.json.JSONObject

data class PdfBuildResult(
    val ok: Boolean,
    val width: Int = 0,
    val height: Int = 0,
    val scale: Double = 3.0,
    val pageWidthPt: Double = 0.0,
    val pageHeightPt: Double = 0.0,
    val words: Int = 0,
    val hasIcc: Boolean = false,
    val iccBytes: Int = 0,
    val error: String? = null,
)

data class CropResult(
    val ok: Boolean,
    val width: Int = 0,
    val height: Int = 0,
    val hasIcc: Boolean = false,
    val error: String? = null,
)

object NativeCore {
    init {
        System.loadLibrary("pandashot_core")
    }

    private external fun nativeBuildPdfFromPng(
        pngPath: String,
        pdfOutPath: String,
        requestedScale: Double,
        fast: Boolean,
        tsvPath: String?,
    ): String

    private external fun nativeBuildPdfFromRgb(
        rgbPath: String,
        width: Int,
        height: Int,
        iccBytes: ByteArray?,
        pdfOutPath: String,
        requestedScale: Double,
        fast: Boolean,
        tsvPath: String?,
    ): String

    private external fun nativeEncodeRgbToPng(
        rgbPath: String,
        width: Int,
        height: Int,
        iccBytes: ByteArray?,
        outPngPath: String,
    ): String

    private external fun nativeCropPngExact(
        pngPath: String,
        x: Int,
        y: Int,
        width: Int,
        height: Int,
        outPngPath: String,
    ): String

    private external fun nativeExtractIm0ToPng(
        pdfPath: String,
        outPngPath: String,
    ): String

    external fun nativeSanitizeTitle(rawTitle: String, fallback: String): String

    external fun nativeBuildPdfFilename(sanitizedTitle: String, timestamp: String, suffix: Int): String

    fun buildPdfFromPng(
        pngPath: String,
        pdfOutPath: String,
        requestedScale: Double,
        fast: Boolean,
        tsvPath: String? = null,
    ): PdfBuildResult = parsePdfResult(
        nativeBuildPdfFromPng(pngPath, pdfOutPath, requestedScale, fast, tsvPath)
    )

    fun buildPdfFromRgb(
        rgbPath: String,
        width: Int,
        height: Int,
        iccBytes: ByteArray?,
        pdfOutPath: String,
        requestedScale: Double,
        fast: Boolean,
        tsvPath: String? = null,
    ): PdfBuildResult = parsePdfResult(
        nativeBuildPdfFromRgb(rgbPath, width, height, iccBytes, pdfOutPath, requestedScale, fast, tsvPath)
    )

    fun encodeRgbToPng(
        rgbPath: String,
        width: Int,
        height: Int,
        iccBytes: ByteArray?,
        outPngPath: String,
    ): CropResult {
        val j = JSONObject(nativeEncodeRgbToPng(rgbPath, width, height, iccBytes, outPngPath))
        return CropResult(
            ok = j.optBoolean("ok", false),
            width = j.optInt("width", 0),
            height = j.optInt("height", 0),
            hasIcc = j.optBoolean("has_icc", false),
            error = j.optString("error").takeIf { it.isNotEmpty() && it != "null" },
        )
    }

    fun cropPngExact(
        pngPath: String,
        x: Int,
        y: Int,
        width: Int,
        height: Int,
        outPngPath: String,
    ): CropResult {
        val j = JSONObject(nativeCropPngExact(pngPath, x, y, width, height, outPngPath))
        return CropResult(
            ok = j.optBoolean("ok", false),
            width = j.optInt("width", 0),
            height = j.optInt("height", 0),
            hasIcc = j.optBoolean("has_icc", false),
            error = j.optString("error").takeIf { it.isNotEmpty() && it != "null" },
        )
    }

    fun extractIm0ToPng(
        pdfPath: String,
        outPngPath: String,
    ): CropResult {
        val j = JSONObject(nativeExtractIm0ToPng(pdfPath, outPngPath))
        return CropResult(
            ok = j.optBoolean("ok", false),
            width = j.optInt("width", 0),
            height = j.optInt("height", 0),
            hasIcc = j.optBoolean("has_icc", false),
            error = j.optString("error").takeIf { it.isNotEmpty() && it != "null" },
        )
    }

    private fun parsePdfResult(raw: String): PdfBuildResult {
        val j = JSONObject(raw)
        return PdfBuildResult(
            ok = j.optBoolean("ok", false),
            width = j.optInt("width", 0),
            height = j.optInt("height", 0),
            scale = j.optDouble("scale", 3.0),
            pageWidthPt = j.optDouble("page_w_pt", 0.0),
            pageHeightPt = j.optDouble("page_h_pt", 0.0),
            words = j.optInt("words", 0),
            hasIcc = j.optBoolean("has_icc", false),
            iccBytes = j.optInt("icc_bytes", 0),
            error = j.optString("error").takeIf { it.isNotEmpty() && it != "null" },
        )
    }
}
