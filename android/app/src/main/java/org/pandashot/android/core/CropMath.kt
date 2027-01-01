package org.pandashot.android.core

import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

enum class CropCorner {
    TOP_LEFT,
    TOP_RIGHT,
    BOTTOM_LEFT,
    BOTTOM_RIGHT,
}

data class CropRect(
    val left: Int,
    val top: Int,
    val width: Int,
    val height: Int,
) {
    val right: Int get() = left + width
    val bottom: Int get() = top + height
}

object CropMath {

    /**
     * Normalizes drag coordinates in any of the four directions into whole pixels,
     * clamps strictly to [0, imgWidth] x [0, imgHeight], and rejects zero or tiny
     * selections smaller than [minSizePx].
     */
    fun normalizeAndClamp(
        x1: Float,
        y1: Float,
        x2: Float,
        y2: Float,
        imgWidth: Int,
        imgHeight: Int,
        minSizePx: Int = 4,
    ): CropRect? {
        if (imgWidth <= 0 || imgHeight <= 0) return null
        val rawLeft = min(x1, x2).roundToInt()
        val rawTop = min(y1, y2).roundToInt()
        val rawRight = max(x1, x2).roundToInt()
        val rawBottom = max(y1, y2).roundToInt()

        val left = rawLeft.coerceIn(0, imgWidth)
        val top = rawTop.coerceIn(0, imgHeight)
        val right = rawRight.coerceIn(0, imgWidth)
        val bottom = rawBottom.coerceIn(0, imgHeight)

        val w = right - left
        val h = bottom - top
        if (w < minSizePx || h < minSizePx) return null
        return CropRect(left = left, top = top, width = w, height = h)
    }

    /**
     * Returns the closest corner handle within [radiusPx] of ([touchX], [touchY]) in screen
     * coordinates, or null if the touch is not near any corner handle.
     */
    fun hitTestCorner(
        touchX: Float,
        touchY: Float,
        left: Float,
        top: Float,
        right: Float,
        bottom: Float,
        radiusPx: Float,
    ): CropCorner? {
        val candidates = listOf(
            CropCorner.TOP_LEFT to hypot(touchX - left, touchY - top),
            CropCorner.TOP_RIGHT to hypot(touchX - right, touchY - top),
            CropCorner.BOTTOM_LEFT to hypot(touchX - left, touchY - bottom),
            CropCorner.BOTTOM_RIGHT to hypot(touchX - right, touchY - bottom),
        )
        val best = candidates.minByOrNull { it.second } ?: return null
        return if (best.second <= radiusPx) best.first else null
    }

    /**
     * Returns the exact image coordinates `(x, y)` of [corner] on [rect], used to preserve the
     * initial finger grab offset so grabbing a handle slightly off-center never jumps.
     */
    fun cornerImagePoint(rect: CropRect, corner: CropCorner): Pair<Float, Float> =
        when (corner) {
            CropCorner.TOP_LEFT -> rect.left.toFloat() to rect.top.toFloat()
            CropCorner.TOP_RIGHT -> rect.right.toFloat() to rect.top.toFloat()
            CropCorner.BOTTOM_LEFT -> rect.left.toFloat() to rect.bottom.toFloat()
            CropCorner.BOTTOM_RIGHT -> rect.right.toFloat() to rect.bottom.toFloat()
        }

    /**
     * Returns the opposite corner image coordinates `(anchorX, anchorY)` that stay fixed
     * when dragging [corner] of [rect].
     */
    fun oppositeCornerImagePoint(rect: CropRect, corner: CropCorner): Pair<Float, Float> =
        when (corner) {
            CropCorner.TOP_LEFT -> rect.right.toFloat() to rect.bottom.toFloat()
            CropCorner.TOP_RIGHT -> rect.left.toFloat() to rect.bottom.toFloat()
            CropCorner.BOTTOM_LEFT -> rect.right.toFloat() to rect.top.toFloat()
            CropCorner.BOTTOM_RIGHT -> rect.left.toFloat() to rect.top.toFloat()
        }
}
