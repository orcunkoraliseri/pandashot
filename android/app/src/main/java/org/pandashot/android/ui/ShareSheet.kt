package org.pandashot.android.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AddToDrive
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material.icons.outlined.Email
import androidx.compose.material.icons.outlined.Share
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.ListItem
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.pandashot.android.R
import org.pandashot.android.core.ExportFormat
import org.pandashot.android.core.ShareHelper
import org.pandashot.android.core.ShareTarget

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun ShareShotSheet(
    displayName: String,
    ocrRunning: Boolean,
    extractedWordCount: Int,
    gmailInstalled: Boolean,
    driveInstalled: Boolean,
    onDismiss: () -> Unit,
    onShareTarget: (ShareTarget, ExportFormat) -> Unit,
    onCopyText: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var selectedFormat by remember(displayName) { mutableStateOf(ExportFormat.PDF) }
    val previewFileName = ShareHelper.exportFileName(displayName, selectedFormat)

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(bottom = 16.dp),
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 20.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Text(
                    text = stringResource(R.string.share_sheet_title),
                    style = MaterialTheme.typography.titleLarge,
                )
                Text(
                    text = previewFileName,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(modifier = Modifier.height(6.dp))
                FlowRow(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    val formatLabels = listOf(
                        ExportFormat.PDF to R.string.share_format_pdf,
                        ExportFormat.PNG to R.string.share_format_png,
                        ExportFormat.JPEG to R.string.share_format_jpeg,
                    )
                    for ((fmt, labelRes) in formatLabels) {
                        FilterChip(
                            selected = selectedFormat == fmt,
                            onClick = { selectedFormat = fmt },
                            label = { Text(stringResource(labelRes), maxLines = 1) },
                        )
                    }
                }
                if (ocrRunning && selectedFormat == ExportFormat.PDF) {
                    Text(
                        text = stringResource(R.string.share_pdf_ocr_waiting_hint),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.primary,
                    )
                }
            }

            Spacer(modifier = Modifier.height(8.dp))
            HorizontalDivider()

            ShareActionRow(
                icon = Icons.Outlined.Email,
                title = stringResource(
                    if (gmailInstalled) R.string.share_action_gmail else R.string.share_action_email
                ),
                subtitle = stringResource(R.string.share_action_email_desc),
                onClick = {
                    onDismiss()
                    onShareTarget(ShareTarget.GMAIL_OR_EMAIL, selectedFormat)
                },
            )

            ShareActionRow(
                icon = Icons.Outlined.AddToDrive,
                title = stringResource(R.string.share_action_drive),
                subtitle = stringResource(
                    if (driveInstalled) R.string.share_action_drive_desc else R.string.share_action_drive_not_installed_hint
                ),
                onClick = {
                    onDismiss()
                    onShareTarget(ShareTarget.GOOGLE_DRIVE, selectedFormat)
                },
            )

            ShareActionRow(
                icon = Icons.Outlined.Share,
                title = stringResource(R.string.share_action_more_apps),
                subtitle = stringResource(R.string.share_action_more_apps_desc),
                onClick = {
                    onDismiss()
                    onShareTarget(ShareTarget.SYSTEM_CHOOSER, selectedFormat)
                },
            )

            HorizontalDivider()

            val canCopyText = !ocrRunning && extractedWordCount > 0
            val copySubtitle = when {
                ocrRunning -> stringResource(R.string.status_reading_text)
                extractedWordCount > 0 -> stringResource(R.string.share_action_copy_text_words, extractedWordCount)
                else -> stringResource(R.string.share_action_copy_text_empty)
            }
            ShareActionRow(
                icon = Icons.Outlined.ContentCopy,
                title = stringResource(R.string.share_action_copy_text),
                subtitle = copySubtitle,
                enabled = canCopyText,
                onClick = {
                    onDismiss()
                    onCopyText()
                },
            )
        }
    }
}

@Composable
private fun ShareActionRow(
    icon: ImageVector,
    title: String,
    subtitle: String,
    enabled: Boolean = true,
    onClick: () -> Unit,
) {
    val contentAlpha = if (enabled) 1f else 0.45f
    ListItem(
        headlineContent = {
            Text(
                text = title,
                color = MaterialTheme.colorScheme.onSurface.copy(alpha = contentAlpha),
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        },
        supportingContent = {
            Text(
                text = subtitle,
                color = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = contentAlpha),
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        },
        leadingContent = {
            Icon(
                imageVector = icon,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary.copy(alpha = contentAlpha),
            )
        },
        colors = ListItemDefaults.colors(containerColor = Color.Transparent),
        modifier = Modifier
            .fillMaxWidth()
            .then(if (enabled) Modifier.clickable(onClick = onClick) else Modifier),
    )
}
