package org.pandashot.android

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.pandashot.android.core.CropCorner
import org.pandashot.android.core.CropMath
import org.pandashot.android.core.CropRect

class CropMathTest {

    @Test
    fun allFourDragDirectionsProduceIdenticalRect() {
        val expected = CropRect(100, 200, 300, 400)
        assertEquals(expected, CropMath.normalizeAndClamp(100f, 200f, 400f, 600f, 1080, 2400))
        assertEquals(expected, CropMath.normalizeAndClamp(400f, 600f, 100f, 200f, 1080, 2400))
        assertEquals(expected, CropMath.normalizeAndClamp(400f, 200f, 100f, 600f, 1080, 2400))
        assertEquals(expected, CropMath.normalizeAndClamp(100f, 600f, 400f, 200f, 1080, 2400))
    }

    @Test
    fun clampsDragPastAllFourEdges() {
        assertEquals(
            CropRect(0, 0, 250, 350),
            CropMath.normalizeAndClamp(-50f, -80f, 250f, 350f, 1080, 2400),
        )
        assertEquals(
            CropRect(800, 2000, 280, 400),
            CropMath.normalizeAndClamp(800f, 2000f, 1500f, 2900f, 1080, 2400),
        )
    }

    @Test
    fun rejectsZeroAndTooSmallSelections() {
        assertNull(CropMath.normalizeAndClamp(100f, 100f, 100f, 100f, 1080, 2400))
        assertNull(CropMath.normalizeAndClamp(100f, 100f, 102f, 200f, 1080, 2400))
        assertNull(CropMath.normalizeAndClamp(100f, 100f, 200f, 103f, 1080, 2400))
        assertNull(CropMath.normalizeAndClamp(-50f, -50f, -10f, -10f, 1080, 2400))
    }

    @Test
    fun preservesOddPixelCoordinates() {
        assertEquals(
            CropRect(13, 17, 333, 555),
            CropMath.normalizeAndClamp(13.2f, 16.8f, 346.1f, 572.2f, 1080, 2400),
        )
    }

    @Test
    fun hitTestsAllFourCornerHandlesAndOppositeAnchors() {
        assertEquals(CropCorner.TOP_LEFT, CropMath.hitTestCorner(105f, 195f, 100f, 200f, 400f, 600f, 40f))
        assertEquals(CropCorner.TOP_RIGHT, CropMath.hitTestCorner(392f, 210f, 100f, 200f, 400f, 600f, 40f))
        assertEquals(CropCorner.BOTTOM_LEFT, CropMath.hitTestCorner(110f, 595f, 100f, 200f, 400f, 600f, 40f))
        assertEquals(CropCorner.BOTTOM_RIGHT, CropMath.hitTestCorner(410f, 610f, 100f, 200f, 400f, 600f, 40f))
        assertNull(CropMath.hitTestCorner(250f, 400f, 100f, 200f, 400f, 600f, 40f))

        val rect = CropRect(100, 200, 300, 400)
        assertEquals(400f to 600f, CropMath.oppositeCornerImagePoint(rect, CropCorner.TOP_LEFT))
        assertEquals(100f to 600f, CropMath.oppositeCornerImagePoint(rect, CropCorner.TOP_RIGHT))
        assertEquals(400f to 200f, CropMath.oppositeCornerImagePoint(rect, CropCorner.BOTTOM_LEFT))
        assertEquals(100f to 200f, CropMath.oppositeCornerImagePoint(rect, CropCorner.BOTTOM_RIGHT))

        assertEquals(100f to 200f, CropMath.cornerImagePoint(rect, CropCorner.TOP_LEFT))
        assertEquals(400f to 200f, CropMath.cornerImagePoint(rect, CropCorner.TOP_RIGHT))
        assertEquals(100f to 600f, CropMath.cornerImagePoint(rect, CropCorner.BOTTOM_LEFT))
        assertEquals(400f to 600f, CropMath.cornerImagePoint(rect, CropCorner.BOTTOM_RIGHT))
    }

    @Test
    fun offCenterCornerGrabPreservesOffsetWithoutJumping() {
        val rect = CropRect(100, 200, 300, 400) // bottom-right at (400, 600)
        val (ax, ay) = CropMath.oppositeCornerImagePoint(rect, CropCorner.BOTTOM_RIGHT)
        val (cx, cy) = CropMath.cornerImagePoint(rect, CropCorner.BOTTOM_RIGHT)
        // Finger grabs 18px inside the corner at (382, 582).
        val grabOffX = cx - 382f
        val grabOffY = cy - 582f
        // Zero movement must keep exact original rect (0px jump!).
        assertEquals(rect, CropMath.normalizeAndClamp(ax, ay, 382f + grabOffX, 582f + grabOffY, 1080, 2400))
        // Moving finger by (+50, +30) must expand bottom-right by exact (+50, +30)!
        assertEquals(
            CropRect(100, 200, 350, 430),
            CropMath.normalizeAndClamp(ax, ay, 432f + grabOffX, 612f + grabOffY, 1080, 2400),
        )
    }

    @Test
    fun edgeExclusionBandsProtectAllCornersWithinCap() {
        // Tall full-height selection: 2 separate bands covering top & bottom corners, total <= 192px (1dp=1px).
        val tallBands = CropMath.computeEdgeExclusionBands(
            selTopPx = 100f,
            selBottomPx = 1800f,
            boxHeightPx = 1900f,
            maxTotalPerEdgePx = 192f,
            cornerHalfPx = 48f,
            mergeMarginPx = 16f,
        )
        assertEquals(2, tallBands.size)
        assertTrue(tallBands[0].top <= 100f && tallBands[0].bottom >= 100f)
        assertTrue(tallBands[1].top <= 1800f && tallBands[1].bottom >= 1800f)
        assertTrue(tallBands.sumOf { it.height.toDouble() } <= 192.01)

        // Compact wide selection: merged single band covering both corners AND midpoint!
        val shortBands = CropMath.computeEdgeExclusionBands(
            selTopPx = 500f,
            selBottomPx = 620f,
            boxHeightPx = 1900f,
            maxTotalPerEdgePx = 192f,
            cornerHalfPx = 48f,
            mergeMarginPx = 16f,
        )
        assertEquals(1, shortBands.size)
        val b = shortBands[0]
        assertTrue(b.top <= 500f && b.bottom >= 620f)
        assertTrue(b.top <= 560f && b.bottom >= 560f)
        assertTrue(b.height <= 192.01f)
    }
}
