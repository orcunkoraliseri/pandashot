package org.pandashot.android.core

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.BitmapRegionDecoder
import android.graphics.ColorSpace
import android.graphics.Rect
import android.os.Build
import androidx.exifinterface.media.ExifInterface
import java.io.BufferedInputStream
import java.io.BufferedOutputStream
import java.io.ByteArrayOutputStream
import java.io.EOFException
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.InputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.min

class TransparentImageException :
    IllegalArgumentException("Image contains transparency; only opaque images can be saved as exact PDFs.")

data class DecodedNonPng(
    val width: Int,
    val height: Int,
    val rgbFile: File,
    val iccBytes: ByteArray?,
)

object ImageMetadata {

    private val PNG_MAGIC = byteArrayOf(
        0x89.toByte(), 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A
    )

    fun isPng(file: File): Boolean {
        if (!file.isFile || file.length() < 8) return false
        val header = ByteArray(8)
        FileInputStream(file).use { input ->
            if (input.read(header) != 8) return false
        }
        return header.contentEquals(PNG_MAGIC)
    }

    /**
     * Extracts packed 8-bit RGB bytes from an Android ARGB_8888 native byte buffer
     * (`[R, G, B, A]` memory layout), respecting [rowBytes] stride padding.
     */
    fun extractPackedRgbFromRgba(
        rgbaBytes: ByteArray,
        width: Int,
        height: Int,
        rowBytes: Int,
        rejectTransparency: Boolean,
    ): ByteArray {
        require(width > 0 && height > 0) { "Invalid dimensions: ${width}x${height}" }
        require(rowBytes >= width * 4) { "Invalid rowBytes=$rowBytes for width=$width" }
        require(rgbaBytes.size >= rowBytes * height) { "RGBA buffer too small" }

        val out = ByteArray(width * height * 3)
        var dst = 0
        for (y in 0 until height) {
            val rowStart = y * rowBytes
            var src = rowStart
            for (x in 0 until width) {
                val r = rgbaBytes[src]
                val g = rgbaBytes[src + 1]
                val b = rgbaBytes[src + 2]
                val a = rgbaBytes[src + 3]
                src += 4
                if (rejectTransparency && a != 0xFF.toByte()) {
                    throw TransparentImageException()
                }
                out[dst++] = r
                out[dst++] = g
                out[dst++] = b
            }
        }
        return out
    }

    /**
     * Applies any of the 8 EXIF orientation transforms directly to packed 8-bit RGB pixels,
     * preserving exact channel values without any color-space conversion.
     */
    fun applyExifOrientationToRgb(
        rgb: ByteArray,
        width: Int,
        height: Int,
        orientation: Int,
    ): Triple<ByteArray, Int, Int> {
        require(rgb.size == width * height * 3) { "RGB buffer size mismatch" }
        if (orientation == ExifInterface.ORIENTATION_NORMAL ||
            orientation == ExifInterface.ORIENTATION_UNDEFINED
        ) {
            return Triple(rgb, width, height)
        }
        val swapsAxes = orientation == ExifInterface.ORIENTATION_TRANSPOSE ||
            orientation == ExifInterface.ORIENTATION_ROTATE_90 ||
            orientation == ExifInterface.ORIENTATION_TRANSVERSE ||
            orientation == ExifInterface.ORIENTATION_ROTATE_270
        val outW = if (swapsAxes) height else width
        val outH = if (swapsAxes) width else height
        val out = ByteArray(outW * outH * 3)

        for (y in 0 until outH) {
            for (x in 0 until outW) {
                val sx: Int
                val sy: Int
                when (orientation) {
                    ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> {
                        sx = width - 1 - x
                        sy = y
                    }
                    ExifInterface.ORIENTATION_ROTATE_180 -> {
                        sx = width - 1 - x
                        sy = height - 1 - y
                    }
                    ExifInterface.ORIENTATION_FLIP_VERTICAL -> {
                        sx = x
                        sy = height - 1 - y
                    }
                    ExifInterface.ORIENTATION_TRANSPOSE -> {
                        sx = y
                        sy = x
                    }
                    ExifInterface.ORIENTATION_ROTATE_90 -> {
                        sx = y
                        sy = height - 1 - x
                    }
                    ExifInterface.ORIENTATION_TRANSVERSE -> {
                        sx = width - 1 - y
                        sy = height - 1 - x
                    }
                    ExifInterface.ORIENTATION_ROTATE_270 -> {
                        sx = width - 1 - y
                        sy = x
                    }
                    else -> {
                        sx = x
                        sy = y
                    }
                }
                val srcIdx = (sy * width + sx) * 3
                val dstIdx = (y * outW + x) * 3
                out[dstIdx] = rgb[srcIdx]
                out[dstIdx + 1] = rgb[srcIdx + 1]
                out[dstIdx + 2] = rgb[srcIdx + 2]
            }
        }
        return Triple(out, outW, outH)
    }

    fun orientationSwapsAxes(orientation: Int): Boolean =
        orientation == ExifInterface.ORIENTATION_TRANSPOSE ||
            orientation == ExifInterface.ORIENTATION_ROTATE_90 ||
            orientation == ExifInterface.ORIENTATION_TRANSVERSE ||
            orientation == ExifInterface.ORIENTATION_ROTATE_270

    /**
     * Maps a contiguous block of upright output rows `[y0, y1)` back to the single source
     * rectangle `[left, top, right, bottom]` needed for any of the 8 EXIF orientations.
     */
    fun computeSourceRectForOutputRows(
        rawW: Int,
        rawH: Int,
        orientation: Int,
        y0: Int,
        y1: Int,
    ): IntArray = when (orientation) {
        ExifInterface.ORIENTATION_ROTATE_180,
        ExifInterface.ORIENTATION_FLIP_VERTICAL -> intArrayOf(0, rawH - y1, rawW, rawH - y0)
        ExifInterface.ORIENTATION_TRANSPOSE,
        ExifInterface.ORIENTATION_ROTATE_90 -> intArrayOf(y0, 0, y1, rawH)
        ExifInterface.ORIENTATION_TRANSVERSE,
        ExifInterface.ORIENTATION_ROTATE_270 -> intArrayOf(rawW - y1, 0, rawW - y0, rawH)
        else -> intArrayOf(0, y0, rawW, y1)
    }

    /**
     * Decodes a JPEG/WebP (or other Android-supported non-PNG image) without scaling,
     * preserves wide-gamut pixels via [Bitmap.copyPixelsToBuffer] (respecting `rowBytes`),
     * attaches the ICC profile ONLY when BOTH its D50 matrix AND RGB tone curves match the
     * decoded bitmap's [ColorSpace] (otherwise converts cleanly to sRGB and omits ICC), applies
     * EXIF orientation, and streams row blocks to [outRgbFile] to keep Java heap bounded even on
     * very tall screenshots (e.g. 1440 x 20000 JPEGs).
     */
    fun decodeNonPngToRgbFile(srcFile: File, outRgbFile: File): DecodedNonPng {
        val rawIcc = extractJpegIccFromFile(srcFile) ?: extractWebpIccFromFile(srcFile)
        val orientation = runCatching {
            ExifInterface(srcFile.absolutePath).getAttributeInt(
                ExifInterface.TAG_ORIENTATION,
                ExifInterface.ORIENTATION_NORMAL,
            )
        }.getOrDefault(ExifInterface.ORIENTATION_NORMAL)

        // Try bounded-memory row-block streaming via BitmapRegionDecoder first (JPEG/WebP).
        val streamed = tryDecodeViaRegionDecoder(srcFile, outRgbFile, rawIcc, orientation)
        if (streamed != null) {
            return streamed
        }

        // Fallback for formats not supported by BitmapRegionDecoder (e.g. CMYK JPEG, HEIF, BMP).
        return decodeViaBitmapFactoryFallback(srcFile, outRgbFile, rawIcc, orientation)
    }

    private fun openRegionDecoder(srcFile: File): BitmapRegionDecoder? {
        return runCatching {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                BitmapRegionDecoder.newInstance(srcFile.absolutePath)
            } else {
                @Suppress("DEPRECATION")
                BitmapRegionDecoder.newInstance(srcFile.absolutePath, false)
            }
        }.getOrNull()
    }

    private fun tryDecodeViaRegionDecoder(
        srcFile: File,
        outRgbFile: File,
        rawIcc: ByteArray?,
        orientation: Int,
    ): DecodedNonPng? {
        val decoder = openRegionDecoder(srcFile) ?: return null
        try {
            val rawW = decoder.width
            val rawH = decoder.height
            if (rawW <= 0 || rawH <= 0) return null

            val opts = BitmapFactory.Options().apply {
                inScaled = false
                inPreferredConfig = Bitmap.Config.ARGB_8888
                inPremultiplied = false
            }

            // Probe a small top strip to inspect the actual decoded ColorSpace & alpha support.
            val probeH = min(32, rawH)
            val probeBmp = decoder.decodeRegion(Rect(0, 0, rawW, probeH), opts) ?: return null
            val keepIcc: Boolean
            val needsSrgb: Boolean
            try {
                val cs = probeBmp.colorSpace
                keepIcc = rawIcc != null && iccMatchesBitmapColorSpace(rawIcc, cs)
                needsSrgb = !keepIcc && cs != null && !cs.isSrgb
            } finally {
                if (!probeBmp.isRecycled) probeBmp.recycle()
            }

            if (needsSrgb) {
                opts.inPreferredColorSpace = ColorSpace.get(ColorSpace.Named.SRGB)
            }

            val swapsAxes = orientationSwapsAxes(orientation)
            val outW = if (swapsAxes) rawH else rawW
            val outH = if (swapsAxes) rawW else rawH
            // Target <= 4 MiB RGBA per strip (~1,048,576 pixels).
            val stripOutRows = (1_048_576 / outW.coerceAtLeast(1)).coerceIn(1, 256)

            BufferedOutputStream(FileOutputStream(outRgbFile), 65536).use { out ->
                var y0 = 0
                while (y0 < outH) {
                    val y1 = min(y0 + stripOutRows, outH)
                    val sr = computeSourceRectForOutputRows(rawW, rawH, orientation, y0, y1)
                    var strip = decoder.decodeRegion(Rect(sr[0], sr[1], sr[2], sr[3]), opts)
                        ?: return null
                    try {
                        if (strip.config != Bitmap.Config.ARGB_8888) {
                            val converted = strip.copy(Bitmap.Config.ARGB_8888, false)
                                ?: return null
                            strip.recycle()
                            strip = converted
                        }
                        val sw = strip.width
                        val sh = strip.height
                        val rowBytes = strip.rowBytes
                        val buf = ByteBuffer.allocate(rowBytes * sh)
                        strip.copyPixelsToBuffer(buf)
                        val packedRgb = extractPackedRgbFromRgba(
                            rgbaBytes = buf.array(),
                            width = sw,
                            height = sh,
                            rowBytes = rowBytes,
                            rejectTransparency = strip.hasAlpha(),
                        )
                        val (orientedRgb, _, _) = applyExifOrientationToRgb(
                            rgb = packedRgb,
                            width = sw,
                            height = sh,
                            orientation = orientation,
                        )
                        out.write(orientedRgb)
                    } finally {
                        if (!strip.isRecycled) strip.recycle()
                    }
                    y0 = y1
                }
            }
            return DecodedNonPng(
                width = outW,
                height = outH,
                rgbFile = outRgbFile,
                iccBytes = if (keepIcc) rawIcc else null,
            )
        } catch (t: TransparentImageException) {
            outRgbFile.delete()
            throw t
        } catch (t: OutOfMemoryError) {
            outRgbFile.delete()
            throw t
        } catch (_: Throwable) {
            outRgbFile.delete()
            return null
        } finally {
            runCatching { decoder.recycle() }
        }
    }

    private fun decodeViaBitmapFactoryFallback(
        srcFile: File,
        outRgbFile: File,
        rawIcc: ByteArray?,
        orientation: Int,
    ): DecodedNonPng {
        val opts = BitmapFactory.Options().apply {
            inScaled = false
            inPreferredConfig = Bitmap.Config.ARGB_8888
            inPremultiplied = false
        }
        var bitmap = BitmapFactory.decodeFile(srcFile.absolutePath, opts)
            ?: throw IllegalArgumentException("Unsupported or corrupted image file")

        var keepIcc = false
        try {
            if (bitmap.config != Bitmap.Config.ARGB_8888) {
                val converted = bitmap.copy(Bitmap.Config.ARGB_8888, false)
                    ?: throw IllegalArgumentException("Unsupported bitmap pixel config")
                bitmap.recycle()
                bitmap = converted
            }

            val cs = bitmap.colorSpace
            keepIcc = rawIcc != null && iccMatchesBitmapColorSpace(rawIcc, cs)

            if (!keepIcc && cs != null && !cs.isSrgb) {
                bitmap.recycle()
                val srgbOpts = BitmapFactory.Options().apply {
                    inScaled = false
                    inPreferredConfig = Bitmap.Config.ARGB_8888
                    inPremultiplied = false
                    inPreferredColorSpace = ColorSpace.get(ColorSpace.Named.SRGB)
                }
                bitmap = BitmapFactory.decodeFile(srcFile.absolutePath, srgbOpts)
                    ?: throw IllegalArgumentException("Failed to convert image to sRGB")
                if (bitmap.config != Bitmap.Config.ARGB_8888) {
                    val converted = bitmap.copy(Bitmap.Config.ARGB_8888, false)
                        ?: throw IllegalArgumentException("Unsupported bitmap pixel config")
                    bitmap.recycle()
                    bitmap = converted
                }
            }

            val rawW = bitmap.width
            val rawH = bitmap.height
            val swapsAxes = orientationSwapsAxes(orientation)
            val outW = if (swapsAxes) rawH else rawW
            val outH = if (swapsAxes) rawW else rawH

            // For sRGB bitmaps, stream in row blocks via getPixels (no full-bitmap ByteBuffer!).
            if ((bitmap.colorSpace == null || bitmap.colorSpace!!.isSrgb) && !swapsAxes) {
                val rejectAlpha = bitmap.hasAlpha()
                val blockRows = (1_048_576 / rawW.coerceAtLeast(1)).coerceIn(1, 256)
                val intBuf = IntArray(rawW * blockRows)
                BufferedOutputStream(FileOutputStream(outRgbFile), 65536).use { out ->
                    var y0 = 0
                    while (y0 < outH) {
                        val y1 = min(y0 + blockRows, outH)
                        val sr = computeSourceRectForOutputRows(rawW, rawH, orientation, y0, y1)
                        val sh = sr[3] - sr[1]
                        bitmap.getPixels(intBuf, 0, rawW, 0, sr[1], rawW, sh)
                        val rgb = ByteArray(rawW * sh * 3)
                        var dst = 0
                        for (i in 0 until rawW * sh) {
                            val px = intBuf[i]
                            val a = (px ushr 24) and 0xFF
                            if (rejectAlpha && a != 0xFF) {
                                throw TransparentImageException()
                            }
                            rgb[dst++] = ((px ushr 16) and 0xFF).toByte()
                            rgb[dst++] = ((px ushr 8) and 0xFF).toByte()
                            rgb[dst++] = (px and 0xFF).toByte()
                        }
                        val (orientedRgb, _, _) = applyExifOrientationToRgb(rgb, rawW, sh, orientation)
                        out.write(orientedRgb)
                        y0 = y1
                    }
                }
                return DecodedNonPng(
                    width = outW,
                    height = outH,
                    rgbFile = outRgbFile,
                    iccBytes = if (keepIcc) rawIcc else null,
                )
            }

            // Wide-gamut non-sRGB fallback (or axis-swapping fallback): preserve exact pixels via copyPixelsToBuffer.
            val rowBytes = bitmap.rowBytes
            val buf = ByteBuffer.allocate(rowBytes * rawH)
            bitmap.copyPixelsToBuffer(buf)
            val packedRgb = extractPackedRgbFromRgba(
                rgbaBytes = buf.array(),
                width = rawW,
                height = rawH,
                rowBytes = rowBytes,
                rejectTransparency = bitmap.hasAlpha(),
            )
            val (orientedRgb, finalW, finalH) = applyExifOrientationToRgb(
                rgb = packedRgb,
                width = rawW,
                height = rawH,
                orientation = orientation,
            )
            BufferedOutputStream(FileOutputStream(outRgbFile), 65536).use { out ->
                out.write(orientedRgb)
            }
            return DecodedNonPng(
                width = finalW,
                height = finalH,
                rgbFile = outRgbFile,
                iccBytes = if (keepIcc) rawIcc else null,
            )
        } finally {
            if (!bitmap.isRecycled) {
                bitmap.recycle()
            }
        }
    }

    /**
     * Ensures [srcFile] is an upright lossless PNG suitable for exact pixel display and cropping.
     * If [srcFile] is already a PNG, copies it to [outPngFile]; otherwise decodes via
     * [decodeNonPngToRgbFile] (applying EXIF orientation + wide-gamut ICC handling) and encodes
     * directly to [outPngFile] via [NativeCore.encodeRgbToPng].
     */
    fun normalizeImageToUprightPng(srcFile: File, outPngFile: File, tmpRgbFile: File) {
        if (isPng(srcFile)) {
            srcFile.copyTo(outPngFile, overwrite = true)
            return
        }
        try {
            val dec = decodeNonPngToRgbFile(srcFile, tmpRgbFile)
            val res = NativeCore.encodeRgbToPng(
                rgbPath = dec.rgbFile.absolutePath,
                width = dec.width,
                height = dec.height,
                iccBytes = dec.iccBytes,
                outPngPath = outPngFile.absolutePath,
            )
            if (!res.ok) {
                throw IllegalStateException(res.error ?: "Failed to encode normalized PNG")
            }
        } finally {
            tmpRgbFile.delete()
        }
    }

    private fun iccMatchesBitmapColorSpace(icc: ByteArray, colorSpace: ColorSpace?): Boolean {
        if (!IccValidator.isValidRgbIcc(icc)) return false
        val rgbCs = colorSpace as? ColorSpace.Rgb ?: return false
        val iccMatrix = IccValidator.extractRgbMatrixD50(icc) ?: return false
        val adapted = ColorSpace.adapt(rgbCs, ColorSpace.ILLUMINANT_D50) as? ColorSpace.Rgb ?: rgbCs
        if (!IccValidator.matricesMatch(iccMatrix, adapted.getTransform())) return false
        val curves = IccValidator.extractRgbToneCurves(icc) ?: return false
        val eotf = rgbCs.eotf
        return IccValidator.toneCurvesMatch(curves, eotf = { x -> eotf.applyAsDouble(x) })
    }

    private fun readFullyOrThrow(input: InputStream, buf: ByteArray, len: Int = buf.size) {
        var off = 0
        while (off < len) {
            val n = input.read(buf, off, len - off)
            if (n < 0) throw EOFException()
            off += n
        }
    }

    private fun skipFully(input: InputStream, count: Long): Boolean {
        var remaining = count
        val scratch = ByteArray(4096)
        while (remaining > 0) {
            val skipped = input.skip(remaining)
            if (skipped > 0) {
                remaining -= skipped
            } else {
                val n = input.read(scratch, 0, min(remaining, scratch.size.toLong()).toInt())
                if (n < 0) return false
                remaining -= n
            }
        }
        return true
    }

    private fun extractJpegIccFromFile(file: File): ByteArray? {
        return runCatching {
            BufferedInputStream(FileInputStream(file), 16384).use { inp ->
                val soi = ByteArray(2)
                readFullyOrThrow(inp, soi)
                if (soi[0] != 0xFF.toByte() || soi[1] != 0xD8.toByte()) return null

                val iccSig = "ICC_PROFILE\u0000".toByteArray(Charsets.US_ASCII)
                val chunks = sortedMapOf<Int, ByteArray>()
                var expectedCount = -1
                val lenBuf = ByteArray(2)

                while (true) {
                    var b = inp.read()
                    if (b != 0xFF) break
                    while (b == 0xFF) {
                        b = inp.read()
                    }
                    if (b < 0 || b == 0xDA || b == 0xD9) break // SOS / EOI
                    readFullyOrThrow(inp, lenBuf)
                    val segLen = ((lenBuf[0].toInt() and 0xFF) shl 8) or (lenBuf[1].toInt() and 0xFF)
                    if (segLen < 2) break
                    val bodyLen = segLen - 2
                    if (b == 0xE2 && bodyLen > iccSig.size + 2) {
                        val body = ByteArray(bodyLen)
                        readFullyOrThrow(inp, body)
                        var match = true
                        for (i in iccSig.indices) {
                            if (body[i] != iccSig[i]) {
                                match = false
                                break
                            }
                        }
                        if (match) {
                            val seqNo = body[iccSig.size].toInt() and 0xFF
                            val count = body[iccSig.size + 1].toInt() and 0xFF
                            val payloadStart = iccSig.size + 2
                            if (seqNo in 1..count && bodyLen > payloadStart) {
                                expectedCount = count
                                chunks[seqNo] = body.copyOfRange(payloadStart, bodyLen)
                            }
                        }
                    } else {
                        if (!skipFully(inp, bodyLen.toLong())) break
                    }
                }
                if (expectedCount <= 0 || chunks.size != expectedCount) return null
                val out = ByteArrayOutputStream()
                for (i in 1..expectedCount) {
                    val part = chunks[i] ?: return null
                    out.write(part)
                }
                out.toByteArray().takeIf { it.isNotEmpty() }
            }
        }.getOrNull()
    }

    private fun extractWebpIccFromFile(file: File): ByteArray? {
        return runCatching {
            BufferedInputStream(FileInputStream(file), 16384).use { inp ->
                val header = ByteArray(12)
                readFullyOrThrow(inp, header)
                val riff = String(header, 0, 4, Charsets.US_ASCII)
                val webp = String(header, 8, 4, Charsets.US_ASCII)
                if (riff != "RIFF" || webp != "WEBP") return@use null

                val chunkHdr = ByteArray(8)
                while (true) {
                    var off = 0
                    while (off < 8) {
                        val n = inp.read(chunkHdr, off, 8 - off)
                        if (n < 0) return@use null
                        off += n
                    }
                    val fourCc = String(chunkHdr, 0, 4, Charsets.US_ASCII)
                    val chunkLen = ByteBuffer.wrap(chunkHdr, 4, 4).order(ByteOrder.LITTLE_ENDIAN).int
                    if (chunkLen < 0 || chunkLen > 16 * 1024 * 1024) return@use null
                    if (fourCc == "ICCP" && chunkLen > 0) {
                        val payload = ByteArray(chunkLen)
                        readFullyOrThrow(inp, payload)
                        return@use payload
                    }
                    val padded = chunkLen.toLong() + (chunkLen and 1).toLong()
                    if (!skipFully(inp, padded)) return@use null
                }
                @Suppress("UNREACHABLE_CODE")
                null
            }
        }.getOrNull()
    }
}
