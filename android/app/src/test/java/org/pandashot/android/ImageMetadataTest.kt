package org.pandashot.android

import androidx.exifinterface.media.ExifInterface
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.fail
import org.junit.Test
import org.pandashot.android.core.ImageMetadata
import org.pandashot.android.core.TransparentImageException

class ImageMetadataTest {

    @Test
    fun extractsPackedRgbRespectingPaddedRowBytes() {
        // 2x2 image with padded rowBytes = 12 (4 padding bytes per row!)
        val width = 2
        val height = 2
        val rowBytes = 12
        val buf = ByteArray(rowBytes * height)
        // Row 0: (10,20,30,255), (40,50,60,255), [4 pad bytes]
        val r0 = byteArrayOf(10, 20, 30, -1, 40, 50, 60, -1, 99, 99, 99, 99)
        // Row 1: (70,80,90,255), (100,110,120,255), [4 pad bytes]
        val r1 = byteArrayOf(70, 80, 90, -1, 100, 110, 120, -1, 88, 88, 88, 88)
        System.arraycopy(r0, 0, buf, 0, 12)
        System.arraycopy(r1, 0, buf, 12, 12)

        val rgb = ImageMetadata.extractPackedRgbFromRgba(buf, width, height, rowBytes, rejectTransparency = true)
        assertArrayEquals(
            byteArrayOf(10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120),
            rgb,
        )
    }

    @Test
    fun rejectsTransparentPixelWhenCheckingAlpha() {
        val rgba = byteArrayOf(10, 20, 30, -1, 40, 50, 60, 120)
        try {
            ImageMetadata.extractPackedRgbFromRgba(rgba, 2, 1, 8, rejectTransparency = true)
            fail("Expected TransparentImageException")
        } catch (_: TransparentImageException) {
            // expected
        }
    }

    @Test
    fun appliesExifRotate90And270ExactlyOnRgbBytes() {
        // 2x1 image: left=(1,2,3), right=(4,5,6)
        val rgb = byteArrayOf(1, 2, 3, 4, 5, 6)
        // Rotate 90 CW -> 1x2: top=(1,2,3), bottom=(4,5,6)
        val (rot90, w90, h90) = ImageMetadata.applyExifOrientationToRgb(rgb, 2, 1, ExifInterface.ORIENTATION_ROTATE_90)
        assertEquals(1, w90)
        assertEquals(2, h90)
        assertArrayEquals(byteArrayOf(1, 2, 3, 4, 5, 6), rot90)

        // Rotate 270 CW -> 1x2: top=(4,5,6), bottom=(1,2,3)
        val (rot270, w270, h270) = ImageMetadata.applyExifOrientationToRgb(rgb, 2, 1, ExifInterface.ORIENTATION_ROTATE_270)
        assertEquals(1, w270)
        assertEquals(2, h270)
        assertArrayEquals(byteArrayOf(4, 5, 6, 1, 2, 3), rot270)

        // Rotate 180 -> 2x1: left=(4,5,6), right=(1,2,3)
        val (rot180, w180, h180) = ImageMetadata.applyExifOrientationToRgb(rgb, 2, 1, ExifInterface.ORIENTATION_ROTATE_180)
        assertEquals(2, w180)
        assertEquals(1, h180)
        assertArrayEquals(byteArrayOf(4, 5, 6, 1, 2, 3), rot180)
    }

    @Test
    fun stripSlicingMatchesFullOrientationForAllEightExifOrientations() {
        val rawW = 7
        val rawH = 5
        val fullRgb = ByteArray(rawW * rawH * 3) { i -> ((i * 37 + 11) and 0xFF).toByte() }
        val orientations = intArrayOf(
            ExifInterface.ORIENTATION_NORMAL,
            ExifInterface.ORIENTATION_FLIP_HORIZONTAL,
            ExifInterface.ORIENTATION_ROTATE_180,
            ExifInterface.ORIENTATION_FLIP_VERTICAL,
            ExifInterface.ORIENTATION_TRANSPOSE,
            ExifInterface.ORIENTATION_ROTATE_90,
            ExifInterface.ORIENTATION_TRANSVERSE,
            ExifInterface.ORIENTATION_ROTATE_270,
        )
        for (orient in orientations) {
            val (expected, outW, outH) = ImageMetadata.applyExifOrientationToRgb(fullRgb, rawW, rawH, orient)
            val assembled = ByteArray(outW * outH * 3)
            var outPos = 0
            var y0 = 0
            while (y0 < outH) {
                val y1 = minOf(y0 + 2, outH)
                val sr = ImageMetadata.computeSourceRectForOutputRows(rawW, rawH, orient, y0, y1)
                val sx0 = sr[0]
                val sy0 = sr[1]
                val sw = sr[2] - sr[0]
                val sh = sr[3] - sr[1]
                val stripRgb = ByteArray(sw * sh * 3)
                var sPos = 0
                for (sy in sy0 until sy0 + sh) {
                    val srcOff = (sy * rawW + sx0) * 3
                    System.arraycopy(fullRgb, srcOff, stripRgb, sPos, sw * 3)
                    sPos += sw * 3
                }
                val (orientedStrip, ow, oh) = ImageMetadata.applyExifOrientationToRgb(stripRgb, sw, sh, orient)
                assertEquals(outW, ow)
                assertEquals(y1 - y0, oh)
                System.arraycopy(orientedStrip, 0, assembled, outPos, orientedStrip.size)
                outPos += orientedStrip.size
                y0 = y1
            }
            assertArrayEquals("Mismatch for EXIF orientation $orient", expected, assembled)
        }
    }
}
