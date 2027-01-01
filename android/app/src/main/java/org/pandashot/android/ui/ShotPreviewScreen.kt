package org.pandashot.android.ui

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Color as AndroidColor
import android.graphics.pdf.PdfRenderer
import android.net.Uri
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.pandashot.android.R
import org.pandashot.android.core.ExportFormat
import org.pandashot.android.core.ShotItem
import org.pandashot.android.core.UiMessage
import org.pandashot.android.core.asString
import kotlin.math.min

data class PreviewOcrState(
    val running: Boolean = false,
    val searchable: Boolean = false,
    val wordCount: Int = 0,
    val noticeMessage: UiMessage? = null,
)

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun ShotPreviewScreen(
    shot: ShotItem,
    ocrState: PreviewOcrState,
    lastExportFormat: ExportFormat,
    canUseTrash: Boolean,
    pendingPermanentDelete: Boolean,
    bannerMessage: String?,
    onBack: () -> Unit,
    onOpen: () -> Unit,
    onShare: () -> Unit,
    onAreaShot: () -> Unit,
    onRequestSaveAs: (ExportFormat) -> Unit,
    onRename: (String) -> Unit,
    onDelete: () -> Unit,
    onConfirmPermanentDelete: () -> Unit,
    onDismissPermanentDelete: () -> Unit,
) {
    val context = LocalContext.current
    val previewBitmap = remember(shot.uri.toString(), shot.sizeBytes) {
        renderFirstPdfPage(context, shot.uri)
    }
    DisposableEffect(previewBitmap) {
        onDispose { previewBitmap?.recycle() }
    }

    var showRenameDialog by remember { mutableStateOf(false) }
    var renameText by remember(shot.displayName) {
        mutableStateOf(shot.displayName.removeSuffix(".pdf"))
    }
    var showSaveAsDialog by remember { mutableStateOf(false) }
    var selectedFormat by remember(lastExportFormat) { mutableStateOf(lastExportFormat) }
    var showDeleteConfirm by remember { mutableStateOf(false) }

    val ocrNoticeText = ocrState.noticeMessage?.asString()

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        text = shot.displayName,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Filled.ArrowBack,
                            contentDescription = stringResource(R.string.action_back),
                        )
                    }
                },
            )
        },
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            val statusLabel = when {
                ocrState.running -> stringResource(R.string.status_reading_text)
                ocrState.searchable -> stringResource(R.string.status_searchable, ocrState.wordCount)
                else -> stringResource(R.string.status_image_only)
            }
            AssistChip(
                onClick = {},
                label = { Text(statusLabel, maxLines = 1, overflow = TextOverflow.Ellipsis) },
            )

            if (!ocrNoticeText.isNullOrBlank()) {
                Surface(
                    color = MaterialTheme.colorScheme.secondaryContainer,
                    shape = MaterialTheme.shapes.medium,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(
                        text = ocrNoticeText,
                        color = MaterialTheme.colorScheme.onSecondaryContainer,
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.padding(12.dp),
                    )
                }
            }

            if (!bannerMessage.isNullOrBlank()) {
                Surface(
                    color = MaterialTheme.colorScheme.tertiaryContainer,
                    shape = MaterialTheme.shapes.medium,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(
                        text = bannerMessage,
                        color = MaterialTheme.colorScheme.onTertiaryContainer,
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.padding(12.dp),
                    )
                }
            }

            Surface(
                tonalElevation = 2.dp,
                shape = MaterialTheme.shapes.medium,
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 220.dp, max = 440.dp),
            ) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(MaterialTheme.colorScheme.surfaceVariant)
                        .padding(8.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    if (previewBitmap != null) {
                        Image(
                            bitmap = previewBitmap.asImageBitmap(),
                            contentDescription = shot.displayName,
                            contentScale = ContentScale.Fit,
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(max = 420.dp),
                        )
                    } else {
                        Text(shot.displayName, style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }

            FlowRow(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Button(onClick = onOpen) {
                    Text(stringResource(R.string.action_open), maxLines = 1)
                }
                FilledTonalButton(onClick = onShare) {
                    Text(stringResource(R.string.action_share), maxLines = 1)
                }
                FilledTonalButton(onClick = onAreaShot) {
                    Text(stringResource(R.string.action_area_shot), maxLines = 1)
                }
                OutlinedButton(onClick = { showSaveAsDialog = true }) {
                    Text(stringResource(R.string.action_save_as), maxLines = 1)
                }
                OutlinedButton(onClick = {
                    renameText = shot.displayName.removeSuffix(".pdf")
                    showRenameDialog = true
                }) {
                    Text(stringResource(R.string.action_rename), maxLines = 1)
                }
                OutlinedButton(onClick = {
                    if (canUseTrash) {
                        onDelete()
                    } else {
                        showDeleteConfirm = true
                    }
                }) {
                    Text(stringResource(R.string.action_delete), maxLines = 1)
                }
            }
        }
    }

    if (showRenameDialog) {
        AlertDialog(
            onDismissRequest = { showRenameDialog = false },
            title = { Text(stringResource(R.string.rename_dialog_title)) },
            text = {
                OutlinedTextField(
                    value = renameText,
                    onValueChange = { renameText = it },
                    singleLine = true,
                    label = { Text(stringResource(R.string.rename_field_label)) },
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    showRenameDialog = false
                    onRename(renameText)
                }) {
                    Text(stringResource(R.string.action_save))
                }
            },
            dismissButton = {
                TextButton(onClick = { showRenameDialog = false }) {
                    Text(stringResource(R.string.action_cancel))
                }
            },
        )
    }

    if (showSaveAsDialog) {
        AlertDialog(
            onDismissRequest = { showSaveAsDialog = false },
            title = { Text(stringResource(R.string.save_as_dialog_title)) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    val options = listOf(
                        ExportFormat.PDF to R.string.format_pdf,
                        ExportFormat.PNG to R.string.format_png,
                        ExportFormat.JPEG to R.string.format_jpeg,
                    )
                    for ((fmt, labelRes) in options) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            RadioButton(
                                selected = selectedFormat == fmt,
                                onClick = { selectedFormat = fmt },
                            )
                            Text(
                                text = stringResource(labelRes),
                                style = MaterialTheme.typography.bodyMedium,
                            )
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    showSaveAsDialog = false
                    onRequestSaveAs(selectedFormat)
                }) {
                    Text(stringResource(R.string.action_save))
                }
            },
            dismissButton = {
                TextButton(onClick = { showSaveAsDialog = false }) {
                    Text(stringResource(R.string.action_cancel))
                }
            },
        )
    }

    if (showDeleteConfirm || pendingPermanentDelete) {
        AlertDialog(
            onDismissRequest = {
                showDeleteConfirm = false
                onDismissPermanentDelete()
            },
            title = { Text(stringResource(R.string.delete_confirm_title)) },
            text = { Text(stringResource(R.string.delete_confirm_body_no_trash)) },
            confirmButton = {
                TextButton(onClick = {
                    showDeleteConfirm = false
                    onConfirmPermanentDelete()
                }) {
                    Text(stringResource(R.string.delete_confirm_action))
                }
            },
            dismissButton = {
                TextButton(onClick = {
                    showDeleteConfirm = false
                    onDismissPermanentDelete()
                }) {
                    Text(stringResource(R.string.action_cancel))
                }
            },
        )
    }
}

private fun renderFirstPdfPage(context: Context, uri: Uri): Bitmap? {
    return runCatching {
        context.contentResolver.openFileDescriptor(uri, "r")?.use { pfd ->
            PdfRenderer(pfd).use { renderer ->
                if (renderer.pageCount <= 0) return null
                renderer.openPage(0).use { page ->
                    val maxEdge = 1080f
                    val scale = min(maxEdge / page.width.coerceAtLeast(1), maxEdge / page.height.coerceAtLeast(1))
                    val w = (page.width * scale).toInt().coerceAtLeast(1)
                    val h = (page.height * scale).toInt().coerceAtLeast(1)
                    val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
                    bmp.eraseColor(AndroidColor.WHITE)
                    page.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                    bmp
                }
            }
        }
    }.getOrNull()
}
