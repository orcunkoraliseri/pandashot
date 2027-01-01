package org.pandashot.android.ui

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.systemGestureExclusion
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import org.pandashot.android.R
import org.pandashot.android.core.CropMath
import org.pandashot.android.core.CropRect
import java.io.File
import kotlin.math.min

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CropOverlayScreen(
    sourceFile: File,
    selection: CropRect?,
    onSelectionChanged: (CropRect) -> Unit,
    onCancel: () -> Unit,
    onConfirmCrop: (CropRect) -> Unit,
) {
    val imgInfo = remember(sourceFile.absolutePath) {
        val boundsOpts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(sourceFile.absolutePath, boundsOpts)
        val fullW = boundsOpts.outWidth.coerceAtLeast(1)
        val fullH = boundsOpts.outHeight.coerceAtLeast(1)
        var sample = 1
        while (fullW / sample > 1440 || fullH / sample > 2880) {
            sample *= 2
        }
        val decOpts = BitmapFactory.Options().apply { inSampleSize = sample }
        val bmp = BitmapFactory.decodeFile(sourceFile.absolutePath, decOpts)
        Triple(bmp, fullW, fullH)
    }

    val previewBitmap: Bitmap? = imgInfo.first
    val fullW = imgInfo.second
    val fullH = imgInfo.third

    DisposableEffect(previewBitmap) {
        onDispose { previewBitmap?.recycle() }
    }

    val defaultSelection = remember(sourceFile.absolutePath, fullW, fullH) {
        CropRect(
            left = (fullW * 0.1f).toInt(),
            top = (fullH * 0.15f).toInt(),
            width = (fullW * 0.8f).toInt().coerceAtLeast(4),
            height = (fullH * 0.7f).toInt().coerceAtLeast(4),
        )
    }
    val activeSelection = selection ?: defaultSelection
    LaunchedEffect(sourceFile.absolutePath, selection) {
        if (selection == null) {
            onSelectionChanged(defaultSelection)
        }
    }
    val latestSelection by rememberUpdatedState(activeSelection)
    val latestOnSelectionChanged by rememberUpdatedState(onSelectionChanged)

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.crop_title)) },
            )
        },
        bottomBar = {
            Surface(tonalElevation = 4.dp) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .navigationBarsPadding()
                        .padding(horizontal = 16.dp, vertical = 12.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text(
                            text = stringResource(R.string.crop_hint),
                            style = MaterialTheme.typography.bodySmall,
                            maxLines = 2,
                        )
                        Text(
                            text = "${activeSelection.width} × ${activeSelection.height} px (${fullW} × ${fullH})",
                            style = MaterialTheme.typography.bodySmall,
                            maxLines = 1,
                        )
                    }
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        OutlinedButton(
                            onClick = onCancel,
                            modifier = Modifier.weight(1f),
                        ) {
                            Text(stringResource(R.string.action_cancel), maxLines = 1)
                        }
                        Button(
                            onClick = { onConfirmCrop(activeSelection) },
                            modifier = Modifier.weight(1f),
                        ) {
                            Text(stringResource(R.string.crop_save), maxLines = 1)
                        }
                    }
                }
            }
        },
    ) { innerPadding ->
        BoxWithConstraints(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
                .background(Color(0xFF111316)),
            contentAlignment = Alignment.Center,
        ) {
            val density = LocalDensity.current
            val boxW = with(density) { maxWidth.toPx() }
            val boxH = with(density) { maxHeight.toPx() }
            val fitScale = min(boxW / fullW.toFloat(), boxH / fullH.toFloat())
            val dispW = fullW * fitScale
            val dispH = fullH * fitScale
            val offsetX = (boxW - dispW) / 2f
            val offsetY = (boxH - dispH) / 2f
            val handleHitRadiusPx = with(density) { 28.dp.toPx() }
            val maxExclusionHeightPx = with(density) { 192.dp.toPx() }
            val cornerHalfPx = with(density) { 48.dp.toPx() }
            val mergeMarginPx = with(density) { 16.dp.toPx() }
            val edgeStripWidthPx = with(density) { 64.dp.toPx() }
            val latestFitScale by rememberUpdatedState(fitScale)
            val latestOffsetX by rememberUpdatedState(offsetX)
            val latestOffsetY by rememberUpdatedState(offsetY)
            val latestHandleHitRadiusPx by rememberUpdatedState(handleHitRadiusPx)

            if (previewBitmap != null) {
                Image(
                    bitmap = previewBitmap.asImageBitmap(),
                    contentDescription = null,
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.fillMaxSize(),
                )
            }

            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .systemGestureExclusion { coords ->
                        val h = coords.size.height.toFloat()
                        val w = coords.size.width.toFloat()
                        val bands = CropMath.computeEdgeExclusionBands(
                            selTopPx = offsetY + activeSelection.top * fitScale,
                            selBottomPx = offsetY + activeSelection.bottom * fitScale,
                            boxHeightPx = h,
                            maxTotalPerEdgePx = maxExclusionHeightPx,
                            cornerHalfPx = cornerHalfPx,
                            mergeMarginPx = mergeMarginPx,
                        )
                        val b = bands.getOrNull(0) ?: return@systemGestureExclusion Rect.Zero
                        Rect(0f, b.top, min(w * 0.5f, edgeStripWidthPx), b.bottom)
                    }
                    .systemGestureExclusion { coords ->
                        val h = coords.size.height.toFloat()
                        val w = coords.size.width.toFloat()
                        val bands = CropMath.computeEdgeExclusionBands(
                            selTopPx = offsetY + activeSelection.top * fitScale,
                            selBottomPx = offsetY + activeSelection.bottom * fitScale,
                            boxHeightPx = h,
                            maxTotalPerEdgePx = maxExclusionHeightPx,
                            cornerHalfPx = cornerHalfPx,
                            mergeMarginPx = mergeMarginPx,
                        )
                        val b = bands.getOrNull(1) ?: return@systemGestureExclusion Rect.Zero
                        Rect(0f, b.top, min(w * 0.5f, edgeStripWidthPx), b.bottom)
                    }
                    .systemGestureExclusion { coords ->
                        val h = coords.size.height.toFloat()
                        val w = coords.size.width.toFloat()
                        val bands = CropMath.computeEdgeExclusionBands(
                            selTopPx = offsetY + activeSelection.top * fitScale,
                            selBottomPx = offsetY + activeSelection.bottom * fitScale,
                            boxHeightPx = h,
                            maxTotalPerEdgePx = maxExclusionHeightPx,
                            cornerHalfPx = cornerHalfPx,
                            mergeMarginPx = mergeMarginPx,
                        )
                        val b = bands.getOrNull(0) ?: return@systemGestureExclusion Rect.Zero
                        Rect((w - min(w * 0.5f, edgeStripWidthPx)).coerceAtLeast(0f), b.top, w, b.bottom)
                    }
                    .systemGestureExclusion { coords ->
                        val h = coords.size.height.toFloat()
                        val w = coords.size.width.toFloat()
                        val bands = CropMath.computeEdgeExclusionBands(
                            selTopPx = offsetY + activeSelection.top * fitScale,
                            selBottomPx = offsetY + activeSelection.bottom * fitScale,
                            boxHeightPx = h,
                            maxTotalPerEdgePx = maxExclusionHeightPx,
                            cornerHalfPx = cornerHalfPx,
                            mergeMarginPx = mergeMarginPx,
                        )
                        val b = bands.getOrNull(1) ?: return@systemGestureExclusion Rect.Zero
                        Rect((w - min(w * 0.5f, edgeStripWidthPx)).coerceAtLeast(0f), b.top, w, b.bottom)
                    }
                    .pointerInput(fullW, fullH) {
                        awaitEachGesture {
                            // Capture exact touch-down coordinate immediately (zero touch-slop offset).
                            val down = awaitFirstDown(requireUnconsumed = false)
                            val curScale = latestFitScale
                            val curOffX = latestOffsetX
                            val curOffY = latestOffsetY
                            val curSel = latestSelection
                            val selLeft = curOffX + curSel.left * curScale
                            val selTop = curOffY + curSel.top * curScale
                            val selRight = curOffX + curSel.right * curScale
                            val selBottom = curOffY + curSel.bottom * curScale

                            val hitCorner = CropMath.hitTestCorner(
                                touchX = down.position.x,
                                touchY = down.position.y,
                                left = selLeft,
                                top = selTop,
                                right = selRight,
                                bottom = selBottom,
                                radiusPx = latestHandleHitRadiusPx,
                            )
                            val downImgX = (down.position.x - curOffX) / curScale
                            val downImgY = (down.position.y - curOffY) / curScale
                            val anchorX: Float
                            val anchorY: Float
                            val grabOffsetX: Float
                            val grabOffsetY: Float
                            if (hitCorner != null) {
                                val (ax, ay) = CropMath.oppositeCornerImagePoint(curSel, hitCorner)
                                val (cx, cy) = CropMath.cornerImagePoint(curSel, hitCorner)
                                anchorX = ax
                                anchorY = ay
                                grabOffsetX = cx - downImgX
                                grabOffsetY = cy - downImgY
                            } else {
                                anchorX = downImgX
                                anchorY = downImgY
                                grabOffsetX = 0f
                                grabOffsetY = 0f
                            }

                            while (true) {
                                val event = awaitPointerEvent()
                                val change = event.changes.firstOrNull { it.id == down.id }
                                    ?: event.changes.firstOrNull()
                                    ?: break
                                if (!change.pressed) {
                                    break
                                }
                                change.consume()
                                val moveScale = latestFitScale
                                val moveOffX = latestOffsetX
                                val moveOffY = latestOffsetY
                                val curImgX = (change.position.x - moveOffX) / moveScale + grabOffsetX
                                val curImgY = (change.position.y - moveOffY) / moveScale + grabOffsetY
                                CropMath.normalizeAndClamp(
                                    anchorX,
                                    anchorY,
                                    curImgX,
                                    curImgY,
                                    fullW,
                                    fullH,
                                )?.let { latestOnSelectionChanged(it) }
                            }
                        }
                    },
            ) {
                Canvas(modifier = Modifier.fillMaxSize()) {
                    val left = offsetX + activeSelection.left * fitScale
                    val top = offsetY + activeSelection.top * fitScale
                    val w = activeSelection.width * fitScale
                    val h = activeSelection.height * fitScale
                    val right = left + w
                    val bottom = top + h
                    val mask = Color(0x88000000)

                    // Dim exterior in 4 strips around the crisp selection.
                    drawRect(mask, Offset(0f, 0f), Size(size.width, top.coerceAtLeast(0f)))
                    drawRect(mask, Offset(0f, bottom), Size(size.width, (size.height - bottom).coerceAtLeast(0f)))
                    drawRect(mask, Offset(0f, top), Size(left.coerceAtLeast(0f), h))
                    drawRect(mask, Offset(right, top), Size((size.width - right).coerceAtLeast(0f), h))

                    drawRect(
                        color = Color(0xFFFFD43B),
                        topLeft = Offset(left, top),
                        size = Size(w, h),
                        style = Stroke(width = 3.dp.toPx()),
                    )

                    // Draw crisp draggable corner handles at all 4 corners.
                    val handleRadius = 8.dp.toPx()
                    val outlineWidth = 2.dp.toPx()
                    val corners = listOf(
                        Offset(left, top),
                        Offset(right, top),
                        Offset(left, bottom),
                        Offset(right, bottom),
                    )
                    for (c in corners) {
                        drawCircle(
                            color = Color(0xFF111316),
                            radius = handleRadius + outlineWidth,
                            center = c,
                        )
                        drawCircle(
                            color = Color(0xFFFFD43B),
                            radius = handleRadius,
                            center = c,
                        )
                    }
                }
            }
        }
    }
}
