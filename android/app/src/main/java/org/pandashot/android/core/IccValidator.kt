package org.pandashot.android.core

import kotlin.math.abs
import kotlin.math.floor
import kotlin.math.pow

data class RgbToneCurves(
    val r: (Double) -> Double,
    val g: (Double) -> Double,
    val b: (Double) -> Double,
)

/**
 * Pure-JVM ICC profile header, D50 primary-matrix, and RGB tone-curve validation helpers.
 */
object IccValidator {

    private const val MIN_ICC_HEADER_BYTES = 128
    private val CLUT_TAGS = setOf("A2B0", "A2B1", "A2B2", "B2A0")

    /**
     * Returns true iff [icc] is a structurally plausible ICC profile with signature `"acsp"`
     * and 3-channel `"RGB "` data colour space (rejecting CMYK, Gray, Lab, etc.).
     */
    fun isValidRgbIcc(icc: ByteArray): Boolean {
        if (icc.size < MIN_ICC_HEADER_BYTES) return false
        val sig = ascii4(icc, 36)
        if (sig != "acsp") return false
        val dataSpace = ascii4(icc, 16)
        return dataSpace == "RGB "
    }

    /**
     * Extracts the D50-adapted column-major 3x3 RGB-to-XYZ matrix `[rX,rY,rZ, gX,gY,gZ, bX,bY,bZ]`
     * from the ICC profile's `rXYZ`, `gXYZ`, and `bXYZ` tags. Returns null if any tag is absent
     * or malformed (e.g. LUT-only or non-RGB profile).
     */
    fun extractRgbMatrixD50(icc: ByteArray): FloatArray? {
        if (!isValidRgbIcc(icc) || icc.size < 132) return null
        val tagCount = readInt32BE(icc, 128)
        if (tagCount <= 0 || tagCount > 512) return null
        val tableEnd = 132L + tagCount.toLong() * 12L
        if (tableEnd > icc.size.toLong()) return null

        var rXyz: FloatArray? = null
        var gXyz: FloatArray? = null
        var bXyz: FloatArray? = null

        for (i in 0 until tagCount) {
            val entry = 132 + i * 12
            val tagSig = ascii4(icc, entry)
            if (tagSig in CLUT_TAGS) return null
            val offset = readInt32BE(icc, entry + 4)
            val size = readInt32BE(icc, entry + 8)
            if (offset < MIN_ICC_HEADER_BYTES || size < 20 || offset.toLong() + size.toLong() > icc.size.toLong()) {
                continue
            }
            when (tagSig) {
                "rXYZ" -> rXyz = readXyzTag(icc, offset)
                "gXYZ" -> gXyz = readXyzTag(icc, offset)
                "bXYZ" -> bXyz = readXyzTag(icc, offset)
            }
        }
        val r = rXyz ?: return null
        val g = gXyz ?: return null
        val b = bXyz ?: return null
        return floatArrayOf(
            r[0], r[1], r[2],
            g[0], g[1], g[2],
            b[0], b[1], b[2],
        )
    }

    /**
     * Extracts the `rTRC`, `gTRC`, and `bTRC` tone reproduction curves (`curv` or `para`) from an
     * RGB matrix-TRC ICC profile. Returns null if any curve is absent/malformed or if the profile
     * contains multi-dimensional CLUT tags (`A2B0`/`A2B1`/`A2B2`/`B2A0`).
     */
    fun extractRgbToneCurves(icc: ByteArray): RgbToneCurves? {
        if (!isValidRgbIcc(icc) || icc.size < 132) return null
        val tagCount = readInt32BE(icc, 128)
        if (tagCount <= 0 || tagCount > 512) return null
        val tableEnd = 132L + tagCount.toLong() * 12L
        if (tableEnd > icc.size.toLong()) return null

        var rTrc: ((Double) -> Double)? = null
        var gTrc: ((Double) -> Double)? = null
        var bTrc: ((Double) -> Double)? = null

        for (i in 0 until tagCount) {
            val entry = 132 + i * 12
            val tagSig = ascii4(icc, entry)
            if (tagSig in CLUT_TAGS) return null
            val offset = readInt32BE(icc, entry + 4)
            val size = readInt32BE(icc, entry + 8)
            if (offset < MIN_ICC_HEADER_BYTES || size < 12 || offset.toLong() + size.toLong() > icc.size.toLong()) {
                continue
            }
            when (tagSig) {
                "rTRC" -> rTrc = parseTrcTag(icc, offset, size)
                "gTRC" -> gTrc = parseTrcTag(icc, offset, size)
                "bTRC" -> bTrc = parseTrcTag(icc, offset, size)
            }
        }
        val r = rTrc ?: return null
        val g = gTrc ?: return null
        val b = bTrc ?: return null
        return RgbToneCurves(r, g, b)
    }

    /**
     * Compares all three ICC tone reproduction curves against a decoded bitmap's EOTF across
     * `[0.0, 1.0]`. Rejects mismatched or non-representable curves so pixels and ICC stay paired.
     */
    fun toneCurvesMatch(
        curves: RgbToneCurves,
        eotf: (Double) -> Double,
        tolerance: Double = 0.015,
    ): Boolean {
        val samplePoints = DoubleArray(35) { idx ->
            when (idx) {
                33 -> 0.02
                34 -> 0.04
                else -> idx / 32.0
            }
        }
        for (x in samplePoints) {
            val ref = eotf(x)
            val rv = curves.r(x)
            val gv = curves.g(x)
            val bv = curves.b(x)
            if (!ref.isFinite() || !rv.isFinite() || !gv.isFinite() || !bv.isFinite()) {
                return false
            }
            if (abs(rv - ref) > tolerance || abs(gv - ref) > tolerance || abs(bv - ref) > tolerance) {
                return false
            }
        }
        return true
    }

    /**
     * Compares two 9-element column-major 3x3 D50 RGB-to-XYZ matrices elementwise.
     */
    fun matricesMatch(a: FloatArray, b: FloatArray, tolerance: Float = 0.025f): Boolean {
        if (a.size != 9 || b.size != 9) return false
        for (i in 0 until 9) {
            if (!a[i].isFinite() || !b[i].isFinite()) return false
            if (abs(a[i] - b[i]) > tolerance) return false
        }
        return true
    }

    private fun parseTrcTag(icc: ByteArray, offset: Int, size: Int): ((Double) -> Double)? {
        val tagType = ascii4(icc, offset)
        return when (tagType) {
            "curv" -> parseCurvTag(icc, offset, size)
            "para" -> parseParaTag(icc, offset, size)
            else -> null
        }
    }

    private fun parseCurvTag(icc: ByteArray, offset: Int, size: Int): ((Double) -> Double)? {
        if (size < 12) return null
        val count = readInt32BE(icc, offset + 8)
        if (count < 0) return null
        return when (count) {
            0 -> { x: Double -> x.coerceIn(0.0, 1.0) }
            1 -> {
                if (size < 14 || offset + 14 > icc.size) return null
                val u8f8 = readUInt16BE(icc, offset + 12)
                val gamma = u8f8 / 256.0
                if (!gamma.isFinite() || gamma <= 0.0) return null
                val fn: (Double) -> Double = { x -> x.coerceIn(0.0, 1.0).pow(gamma) }
                fn
            }
            else -> {
                val needed = 12L + count.toLong() * 2L
                if (count > 65536 || needed > size.toLong() || offset.toLong() + needed > icc.size.toLong()) {
                    return null
                }
                val table = DoubleArray(count) { idx ->
                    readUInt16BE(icc, offset + 12 + idx * 2) / 65535.0
                }
                val fn: (Double) -> Double = { x ->
                    val clamped = x.coerceIn(0.0, 1.0)
                    val pos = clamped * (table.size - 1)
                    val lo = floor(pos).toInt().coerceIn(0, table.size - 1)
                    val hi = (lo + 1).coerceIn(0, table.size - 1)
                    val frac = pos - lo
                    table[lo] * (1.0 - frac) + table[hi] * frac
                }
                fn
            }
        }
    }

    private fun parseParaTag(icc: ByteArray, offset: Int, size: Int): ((Double) -> Double)? {
        if (size < 16) return null
        val funcType = readUInt16BE(icc, offset + 8)
        val paramCount = when (funcType) {
            0 -> 1
            1 -> 3
            2 -> 4
            3 -> 5
            4 -> 7
            else -> return null
        }
        val needed = 12 + paramCount * 4
        if (size < needed || offset + needed > icc.size) return null
        val p = DoubleArray(paramCount) { idx ->
            readS15Fixed16(icc, offset + 12 + idx * 4).toDouble()
        }
        val g = p[0]
        if (!g.isFinite() || g <= 0.0) return null
        return when (funcType) {
            0 -> { x -> x.coerceIn(0.0, 1.0).pow(g) }
            1 -> {
                val a = p[1]
                val b = p[2]
                { x ->
                    val xc = x.coerceIn(0.0, 1.0)
                    val base = a * xc + b
                    if (base >= 0.0) base.pow(g) else 0.0
                }
            }
            2 -> {
                val a = p[1]
                val b = p[2]
                val c = p[3]
                { x ->
                    val xc = x.coerceIn(0.0, 1.0)
                    val base = a * xc + b
                    if (base >= 0.0) base.pow(g) + c else c
                }
            }
            3 -> {
                val a = p[1]
                val b = p[2]
                val c = p[3]
                val d = p[4]
                { x ->
                    val xc = x.coerceIn(0.0, 1.0)
                    if (xc >= d) {
                        val base = a * xc + b
                        if (base >= 0.0) base.pow(g) else 0.0
                    } else {
                        c * xc
                    }
                }
            }
            4 -> {
                val a = p[1]
                val b = p[2]
                val c = p[3]
                val d = p[4]
                val e = p[5]
                val f = p[6]
                { x ->
                    val xc = x.coerceIn(0.0, 1.0)
                    if (xc >= d) {
                        val base = a * xc + b
                        (if (base >= 0.0) base.pow(g) else 0.0) + e
                    } else {
                        c * xc + f
                    }
                }
            }
            else -> null
        }
    }

    private fun readXyzTag(icc: ByteArray, offset: Int): FloatArray? {
        if (ascii4(icc, offset) != "XYZ ") return null
        val x = readS15Fixed16(icc, offset + 8)
        val y = readS15Fixed16(icc, offset + 12)
        val z = readS15Fixed16(icc, offset + 16)
        return floatArrayOf(x, y, z)
    }

    private fun ascii4(buf: ByteArray, offset: Int): String =
        String(buf, offset, 4, Charsets.US_ASCII)

    private fun readUInt16BE(buf: ByteArray, offset: Int): Int {
        return ((buf[offset].toInt() and 0xFF) shl 8) or
            (buf[offset + 1].toInt() and 0xFF)
    }

    private fun readInt32BE(buf: ByteArray, offset: Int): Int {
        return ((buf[offset].toInt() and 0xFF) shl 24) or
            ((buf[offset + 1].toInt() and 0xFF) shl 16) or
            ((buf[offset + 2].toInt() and 0xFF) shl 8) or
            (buf[offset + 3].toInt() and 0xFF)
    }

    private fun readS15Fixed16(buf: ByteArray, offset: Int): Float =
        readInt32BE(buf, offset).toFloat() / 65536.0f
}
