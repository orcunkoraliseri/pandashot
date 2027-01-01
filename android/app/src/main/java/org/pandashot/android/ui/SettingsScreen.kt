package org.pandashot.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import org.pandashot.android.core.MediaStoreSaver
import org.pandashot.android.R
import org.pandashot.android.core.SettingsState

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun SettingsScreen(
    settings: SettingsState,
    widgetNotice: String? = null,
    onBack: () -> Unit,
    onLanguageSelected: (String) -> Unit,
    onCropFirstChanged: (Boolean) -> Unit,
    onChooseFolder: () -> Unit,
    onResetFolder: () -> Unit,
    onLinkScreenshotsFolder: () -> Unit,
    onUnlinkScreenshotsFolder: () -> Unit,
    onAddHomeWidget: () -> Unit,
    onOpenLicenses: () -> Unit,
    onOpenDonate: () -> Unit,
) {
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.settings_title)) },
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
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    text = stringResource(R.string.settings_language),
                    style = MaterialTheme.typography.titleMedium,
                )
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    val langs = listOf("en" to "English", "tr" to "Türkçe", "fr" to "Français")
                    for ((code, label) in langs) {
                        FilterChip(
                            selected = settings.language == code,
                            onClick = { onLanguageSelected(code) },
                            label = { Text(label, maxLines = 1) },
                        )
                    }
                }
            }

            HorizontalDivider()

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Column(modifier = Modifier.weight(1f).padding(end = 12.dp)) {
                    Text(
                        text = stringResource(R.string.settings_crop_first),
                        style = MaterialTheme.typography.titleMedium,
                    )
                    Text(
                        text = stringResource(R.string.settings_crop_first_desc),
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
                Switch(
                    checked = settings.cropBeforeSaving,
                    onCheckedChange = onCropFirstChanged,
                )
            }

            HorizontalDivider()

            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    text = stringResource(R.string.settings_save_folder),
                    style = MaterialTheme.typography.titleMedium,
                )
                Text(
                    text = settings.customFolderLabel ?: MediaStoreSaver.defaultRelativePath(),
                    style = MaterialTheme.typography.bodyMedium,
                )
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    OutlinedButton(onClick = onChooseFolder) {
                        Text(stringResource(R.string.settings_choose_folder), maxLines = 1)
                    }
                    if (settings.customTreeUri != null) {
                        OutlinedButton(onClick = onResetFolder) {
                            Text(stringResource(R.string.settings_reset_folder), maxLines = 1)
                        }
                    }
                }
            }

            HorizontalDivider()

            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    text = stringResource(R.string.settings_widget_section),
                    style = MaterialTheme.typography.titleMedium,
                )
                Text(
                    text = stringResource(R.string.settings_widget_desc),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Text(
                    text = settings.screenshotsFolderLabel
                        ?: stringResource(R.string.settings_screenshots_not_linked),
                    style = MaterialTheme.typography.bodyMedium,
                )
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    OutlinedButton(onClick = onLinkScreenshotsFolder) {
                        Text(
                            text = stringResource(
                                if (settings.screenshotsTreeUri == null) {
                                    R.string.settings_link_screenshots
                                } else {
                                    R.string.settings_change_screenshots
                                }
                            ),
                            maxLines = 1,
                        )
                    }
                    if (settings.screenshotsTreeUri != null) {
                        OutlinedButton(onClick = onUnlinkScreenshotsFolder) {
                            Text(stringResource(R.string.settings_unlink_screenshots), maxLines = 1)
                        }
                    }
                    OutlinedButton(onClick = onAddHomeWidget) {
                        Text(stringResource(R.string.settings_add_widget), maxLines = 1)
                    }
                }
                if (!widgetNotice.isNullOrBlank()) {
                    Text(
                        text = widgetNotice,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.primary,
                    )
                }
            }

            HorizontalDivider()

            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                OutlinedButton(onClick = onOpenLicenses) {
                    Text(stringResource(R.string.settings_licenses), maxLines = 1)
                }
                OutlinedButton(onClick = onOpenDonate) {
                    Text(stringResource(R.string.settings_donate), maxLines = 1)
                }
            }

            Text(
                text = stringResource(R.string.settings_offline_note),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LicensesScreen(
    licenseText: String,
    onBack: () -> Unit,
) {
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.licenses_title)) },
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
        ) {
            Text(
                text = licenseText,
                style = MaterialTheme.typography.bodySmall,
            )
        }
    }
}
