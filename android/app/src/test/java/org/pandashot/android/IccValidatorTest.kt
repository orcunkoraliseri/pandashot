package org.pandashot.android

import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.pandashot.android.core.IccValidator
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.pow

class IccValidatorTest {

    private fun srgbEotf(x: Double): Double =
        if (x <= 0.04045) x / 12.92 else ((x + 0.055) / 1.055).pow(2.4)

    private fun makeXyzTag(xyz: Triple<Float, Float, Float>): ByteArray {
        val out = ByteArrayOutputStream()
        out.write("XYZ ".toByteArray(Charsets.US_ASCII))
        fun w32(v: Int) = out.write(ByteBuffer.allocate(4).order(ByteOrder.BIG_ENDIAN).putInt(v).array())
        w32(0)
        w32((xyz.first * 65536f).toInt())
        w32((xyz.second * 65536f).toInt())
        w32((xyz.third * 65536f).toInt())
        return out.toByteArray()
    }

    private fun makeParaSrgbTag(): ByteArray {
        val out = ByteArrayOutputStream()
        out.write("para".toByteArray(Charsets.US_ASCII))
        fun w32(v: Int) = out.write(ByteBuffer.allocate(4).order(ByteOrder.BIG_ENDIAN).putInt(v).array())
        fun w16(v: Int) = out.write(ByteBuffer.allocate(2).order(ByteOrder.BIG_ENDIAN).putShort(v.toShort()).array())
        w32(0)
        w16(3)
        w16(0)
        // sRGB / Display P3 funcType=3: g=2.4, a=1/1.055, b=0.055/1.055, c=1/12.92, d=0.04045
        val params = doubleArrayOf(2.4, 1.0 / 1.055, 0.055 / 1.055, 1.0 / 12.92, 0.04045)
        for (p in params) {
            w32((p * 65536.0).toInt())
        }
        return out.toByteArray()
    }

    private fun makeCurvTableTag(entries: DoubleArray): ByteArray {
        val out = ByteArrayOutputStream()
        out.write("curv".toByteArray(Charsets.US_ASCII))
        fun w32(v: Int) = out.write(ByteBuffer.allocate(4).order(ByteOrder.BIG_ENDIAN).putInt(v).array())
        fun w16(v: Int) = out.write(ByteBuffer.allocate(2).order(ByteOrder.BIG_ENDIAN).putShort(v.toShort()).array())
        w32(0)
        w32(entries.size)
        for (v in entries) {
            w16((v.coerceIn(0.0, 1.0) * 65535.0).toInt())
        }
        return out.toByteArray()
    }

    private fun buildSyntheticIcc(
        colorSpace: String,
        rXyz: Triple<Float, Float, Float>? = Triple(0.5151f, 0.2412f, -0.0011f),
        gXyz: Triple<Float, Float, Float>? = Triple(0.2920f, 0.6922f, 0.0419f),
        bXyz: Triple<Float, Float, Float>? = Triple(0.1571f, 0.0666f, 0.7841f),
        rTrc: ByteArray? = makeParaSrgbTag(),
        gTrc: ByteArray? = makeParaSrgbTag(),
        bTrc: ByteArray? = makeParaSrgbTag(),
        extraTags: List<Pair<String, ByteArray>> = emptyList(),
    ): ByteArray {
        val header = ByteArray(128)
        System.arraycopy(colorSpace.toByteArray(Charsets.US_ASCII), 0, header, 16, 4)
        System.arraycopy("acsp".toByteArray(Charsets.US_ASCII), 0, header, 36, 4)

        val tags = mutableListOf<Pair<String, ByteArray>>()
        if (rXyz != null) tags.add("rXYZ" to makeXyzTag(rXyz))
        if (gXyz != null) tags.add("gXYZ" to makeXyzTag(gXyz))
        if (bXyz != null) tags.add("bXYZ" to makeXyzTag(bXyz))
        if (rTrc != null) tags.add("rTRC" to rTrc)
        if (gTrc != null) tags.add("gTRC" to gTrc)
        if (bTrc != null) tags.add("bTRC" to bTrc)
        tags.addAll(extraTags)

        val out = ByteArrayOutputStream()
        out.write(header)
        fun writeInt32BE(v: Int) {
            out.write(ByteBuffer.allocate(4).order(ByteOrder.BIG_ENDIAN).putInt(v).array())
        }
        writeInt32BE(tags.size)
        var curOffset = 128 + 4 + tags.size * 12
        for ((sig, payload) in tags) {
            out.write(sig.toByteArray(Charsets.US_ASCII))
            writeInt32BE(curOffset)
            writeInt32BE(payload.size)
            curOffset += payload.size
        }
        for ((_, payload) in tags) {
            out.write(payload)
        }
        return out.toByteArray()
    }

    @Test
    fun acceptsRgbAndRejectsCmykOrMalformedIcc() {
        val p3 = buildSyntheticIcc("RGB ")
        assertTrue(IccValidator.isValidRgbIcc(p3))
        val cmyk = buildSyntheticIcc("CMYK")
        assertFalse(IccValidator.isValidRgbIcc(cmyk))
        assertFalse(IccValidator.isValidRgbIcc(ByteArray(64)))
    }

    @Test
    fun extractsD50MatrixAndDetectsMismatch() {
        val p3 = buildSyntheticIcc("RGB ")
        val mat = IccValidator.extractRgbMatrixD50(p3)
        assertNotNull(mat)
        val expectedP3 = floatArrayOf(
            0.5151f, 0.2412f, -0.0011f,
            0.2920f, 0.6922f, 0.0419f,
            0.1571f, 0.0666f, 0.7841f,
        )
        val srgb = floatArrayOf(
            0.4361f, 0.2225f, 0.0139f,
            0.3851f, 0.7169f, 0.0971f,
            0.1431f, 0.0606f, 0.7141f,
        )
        assertTrue(IccValidator.matricesMatch(mat!!, expectedP3))
        assertFalse(IccValidator.matricesMatch(mat, srgb))

        val noTags = buildSyntheticIcc("RGB ", null, null, null)
        assertNull(IccValidator.extractRgbMatrixD50(noTags))
    }

    @Test
    fun validatesToneCurvesAndRejectsUnusualTableOrClut() {
        // 1. Standard parametric Display P3 / sRGB curve matches sRGB EOTF.
        val p3Para = buildSyntheticIcc("RGB ")
        val curvesPara = IccValidator.extractRgbToneCurves(p3Para)
        assertNotNull(curvesPara)
        assertTrue(IccValidator.toneCurvesMatch(curvesPara!!, ::srgbEotf))

        // 2. 256-entry sRGB curv LUT matches sRGB EOTF.
        val srgbLut = DoubleArray(256) { i -> srgbEotf(i / 255.0) }
        val lutTag = makeCurvTableTag(srgbLut)
        val iccSrgbLut = buildSyntheticIcc("RGB ", rTrc = lutTag, gTrc = lutTag, bTrc = lutTag)
        val curvesLut = IccValidator.extractRgbToneCurves(iccSrgbLut)
        assertNotNull(curvesLut)
        assertTrue(IccValidator.toneCurvesMatch(curvesLut!!, ::srgbEotf))

        // 3. Unusual table curve (steep S-curve / gamma 3.8) is REJECTED against sRGB EOTF!
        val weirdLut = DoubleArray(64) { i ->
            val x = i / 63.0
            if (x < 0.5) 0.1 * (x * 2.0).pow(3.5) else 1.0 - 0.1 * ((1.0 - x) * 2.0).pow(3.5)
        }
        val weirdTag = makeCurvTableTag(weirdLut)
        val iccWeird = buildSyntheticIcc("RGB ", rTrc = weirdTag, gTrc = weirdTag, bTrc = weirdTag)
        val curvesWeird = IccValidator.extractRgbToneCurves(iccWeird)
        assertNotNull(curvesWeird)
        assertFalse(IccValidator.toneCurvesMatch(curvesWeird!!, ::srgbEotf))

        // 4. Per-channel mismatch (rTRC weird, gTRC/bTRC sRGB) is REJECTED!
        val iccMixed = buildSyntheticIcc("RGB ", rTrc = weirdTag, gTrc = lutTag, bTrc = lutTag)
        val curvesMixed = IccValidator.extractRgbToneCurves(iccMixed)
        assertNotNull(curvesMixed)
        assertFalse(IccValidator.toneCurvesMatch(curvesMixed!!, ::srgbEotf))

        // 5. CLUT profile containing A2B0 is rejected.
        val iccClut = buildSyntheticIcc("RGB ", extraTags = listOf("A2B0" to ByteArray(24)))
        assertNull(IccValidator.extractRgbMatrixD50(iccClut))
        assertNull(IccValidator.extractRgbToneCurves(iccClut))
    }
}
