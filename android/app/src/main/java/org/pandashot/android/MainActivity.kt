package org.pandashot.android

import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AppCompatDelegate
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.os.LocaleListCompat
import androidx.lifecycle.ViewModelProvider
import org.pandashot.android.core.AppSettings
import org.pandashot.android.core.DeletePolicy
import org.pandashot.android.core.ExportFormat
import org.pandashot.android.core.ScreenshotsFolderHelper
import org.pandashot.android.core.ShareHelper
import org.pandashot.android.core.ShareTarget
import org.pandashot.android.core.ShotItem
import org.pandashot.android.core.ShotRepository
import org.pandashot.android.core.UiMessage
import org.pandashot.android.core.asString
import org.pandashot.android.ui.CropOverlayScreen
import org.pandashot.android.ui.LicensesScreen
import org.pandashot.android.ui.PandaShotTheme
import org.pandashot.android.ui.SettingsScreen
import org.pandashot.android.ui.ShotPreviewScreen
import org.pandashot.android.widget.PandaShotWidgetProvider

class MainActivity : AppCompatActivity() {

    companion object {
        const val EXTRA_OPEN_PICKER = "extra_open_picker"
        const val EXTRA_WIDGET_ACTION = "extra_widget_action"
        const val WIDGET_ACTION_CONVERT_LATEST = "convert_latest"
        const val EXTRA_OPEN_SHOT_URI = "extra_open_shot_uri"
        const val EXTRA_OPEN_SHOT_SHARE = "extra_open_shot_share"
        private const val EXTRA_INTENT_CONSUMED = "org.pandashot.android.extra_intent_consumed"
        private const val STATE_PENDING_CONVERT_AFTER_LINK = "state_pending_convert_after_link"
    }

    private var pendingConvertAfterFolderLink = false
    private val settingsWidgetNotice = mutableStateOf<UiMessage?>(null)

    private val viewModel: MainViewModel by lazy {
        ViewModelProvider(this)[MainViewModel::class.java]
    }

    private val photoPickerLauncher = registerForActivityResult(
        ActivityResultContracts.PickVisualMedia()
    ) { uri ->
        if (uri != null) {
            viewModel.ingestImageUri(
                uri = uri,
                rawTitle = "Screen",
                displayDensity = resources.displayMetrics.density.toDouble(),
            )
        }
    }

    private val createDocumentLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { res ->
        val destUri = res.data?.data ?: return@registerForActivityResult
        val shot = viewModel.activeShot.value ?: return@registerForActivityResult
        viewModel.exportShotAs(shot, destUri, viewModel.pendingExportFormat)
    }

    private val folderPickerLauncher = registerForActivityResult(
        ActivityResultContracts.OpenDocumentTree()
    ) { treeUri ->
        if (treeUri != null) {
            val oldCustomUri = viewModel.settingsState.value.customTreeUri
            val flags = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
            runCatching { contentResolver.takePersistableUriPermission(treeUri, flags) }
            val updated = viewModel.updateSettings {
                it.copy(
                    customTreeUri = treeUri.toString(),
                    customFolderLabel = treeUri.lastPathSegment ?: treeUri.toString(),
                )
            }
            if (!oldCustomUri.isNullOrBlank() && oldCustomUri != treeUri.toString()) {
                ScreenshotsFolderHelper.releaseUriPermissionIfUnused(
                    context = this,
                    oldUriStr = oldCustomUri,
                    keptOtherUriStr = updated.screenshotsTreeUri,
                    releasingFlags = flags,
                    keptOtherNeedsRead = true,
                )
            }
            if (viewModel.unsavedCount.value > 0) {
                viewModel.recoverUnsaved(treeUri)
            } else {
                viewModel.refreshLibrary()
            }
        }
    }

    private val screenshotsFolderPickerLauncher = registerForActivityResult(
        ActivityResultContracts.OpenDocumentTree()
    ) { treeUri ->
        val shouldConvertNow = pendingConvertAfterFolderLink
        pendingConvertAfterFolderLink = false
        if (treeUri != null) {
            val oldScreenshotsUri = viewModel.settingsState.value.screenshotsTreeUri
            val flags = Intent.FLAG_GRANT_READ_URI_PERMISSION
            runCatching { contentResolver.takePersistableUriPermission(treeUri, flags) }
            val label = ScreenshotsFolderHelper.formatFolderLabel(treeUri.lastPathSegment)
                .ifBlank { treeUri.toString() }
            val updated = viewModel.updateSettings {
                it.copy(
                    screenshotsTreeUri = treeUri.toString(),
                    screenshotsFolderLabel = label,
                )
            }
            if (!oldScreenshotsUri.isNullOrBlank() && oldScreenshotsUri != treeUri.toString()) {
                ScreenshotsFolderHelper.releaseUriPermissionIfUnused(
                    context = this,
                    oldUriStr = oldScreenshotsUri,
                    keptOtherUriStr = updated.customTreeUri,
                    releasingFlags = flags,
                    keptOtherNeedsRead = true,
                )
            }
            settingsWidgetNotice.value = UiMessage.Res(R.string.notice_screenshots_linked, listOf(label))
            if (shouldConvertNow) {
                viewModel.triggerConvertLatest(
                    displayDensity = resources.displayMetrics.density.toDouble(),
                    openPickerFallback = { launchPhotoPicker() },
                )
            } else {
                viewModel.checkLinkedScreenshotsFolderNotEmpty(treeUri, label) { notice ->
                    settingsWidgetNotice.value = notice
                }
            }
        } else if (shouldConvertNow) {
            viewModel.setHomeBanner(UiMessage.Res(R.string.notice_screenshots_link_cancelled))
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        pendingConvertAfterFolderLink =
            savedInstanceState?.getBoolean(STATE_PENDING_CONVERT_AFTER_LINK, false) ?: false

        val loaded = viewModel.reloadSettingsFromDisk()
        applyAppLocaleIfNeeded(loaded.language)

        setContent {
            PandaShotTheme {
                when (viewModel.currentScreen.value) {
                    AppScreen.HOME -> HomeScreen(
                        shots = viewModel.recentShots,
                        unsavedCount = viewModel.unsavedCount.value,
                        banner = viewModel.homeBanner.value?.asString(),
                        busy = viewModel.busySaving.value,
                        onNewShot = { launchPhotoPicker() },
                        onOpenSettings = { viewModel.navigateTo(AppScreen.SETTINGS) },
                        onOpenShot = { item -> viewModel.openShot(item) },
                        onRecoverDefault = { viewModel.recoverUnsaved(null) },
                        onRecoverChooseFolder = { folderPickerLauncher.launch(null) },
                    )
                    AppScreen.PREVIEW -> {
                        val shot = viewModel.activeShot.value
                        if (shot == null) {
                            viewModel.navigateTo(AppScreen.HOME)
                        } else {
                            BackHandler { viewModel.closePreview() }
                            val canTrash = DeletePolicy.canMoveToMediaStoreTrash(
                                Build.VERSION.SDK_INT,
                                shot.source,
                            )
                            ShotPreviewScreen(
                                shot = shot,
                                ocrState = viewModel.activeOcrState.value,
                                extractedText = viewModel.activeExtractedText.value,
                                lastExportFormat = viewModel.settingsState.value.lastExportFormat,
                                canUseTrash = canTrash,
                                pendingPermanentDelete = viewModel.pendingPermanentDeleteShot.value?.uri == shot.uri,
                                bannerMessage = viewModel.previewBanner.value?.asString(),
                                autoOpenShareSheet = viewModel.pendingAutoOpenShareSheet.value,
                                onAutoOpenShareSheetConsumed = { viewModel.consumeAutoOpenShareSheet() },
                                onBack = { viewModel.closePreview() },
                                onOpen = { openShotExternally(shot) },
                                onShareTarget = { target, format -> shareShot(shot, target, format) },
                                onCopyText = { text -> copyShotText(text) },
                                onAreaShot = { viewModel.startCropFromShot(shot) },
                                onRequestSaveAs = { fmt -> launchSaveAs(shot, fmt) },
                                onRename = { newName -> viewModel.renameShot(shot, newName) },
                                onDelete = { viewModel.deleteShot(shot) },
                                onConfirmPermanentDelete = { viewModel.confirmPermanentDelete(shot) },
                                onDismissPermanentDelete = { viewModel.dismissPermanentDelete() },
                            )
                        }
                    }
                    AppScreen.CROP -> {
                        val cropFile = viewModel.pendingCropFile.value
                        if (cropFile == null || !cropFile.isFile) {
                            viewModel.navigateTo(AppScreen.HOME)
                        } else {
                            BackHandler { viewModel.cancelCrop() }
                            CropOverlayScreen(
                                sourceFile = cropFile,
                                selection = viewModel.pendingCropSelection.value,
                                onSelectionChanged = { viewModel.pendingCropSelection.value = it },
                                onCancel = { viewModel.cancelCrop() },
                                onConfirmCrop = { rect ->
                                    viewModel.executeCropAndSave(
                                        sourceFile = cropFile,
                                        rect = rect,
                                        displayDensity = resources.displayMetrics.density.toDouble(),
                                    )
                                },
                            )
                        }
                    }
                    AppScreen.SETTINGS -> {
                        BackHandler {
                            settingsWidgetNotice.value = null
                            viewModel.navigateTo(AppScreen.HOME)
                        }
                        SettingsScreen(
                            settings = viewModel.settingsState.value,
                            widgetNotice = settingsWidgetNotice.value?.asString(),
                            onBack = {
                                settingsWidgetNotice.value = null
                                viewModel.navigateTo(AppScreen.HOME)
                            },
                            onLanguageSelected = { code -> switchLanguage(code) },
                            onCropFirstChanged = { enabled ->
                                viewModel.updateSettings { it.copy(cropBeforeSaving = enabled) }
                            },
                            onChooseFolder = { folderPickerLauncher.launch(null) },
                            onResetFolder = {
                                val prevCustomUri = viewModel.settingsState.value.customTreeUri
                                val updated = viewModel.updateSettings {
                                    it.copy(customTreeUri = null, customFolderLabel = null)
                                }
                                ScreenshotsFolderHelper.releaseUriPermissionIfUnused(
                                    context = this,
                                    oldUriStr = prevCustomUri,
                                    keptOtherUriStr = updated.screenshotsTreeUri,
                                    releasingFlags = Intent.FLAG_GRANT_READ_URI_PERMISSION or
                                        Intent.FLAG_GRANT_WRITE_URI_PERMISSION,
                                    keptOtherNeedsRead = true,
                                )
                                viewModel.refreshLibrary()
                            },
                            onLinkScreenshotsFolder = { launchScreenshotsFolderPicker(convertAfter = false) },
                            onUnlinkScreenshotsFolder = {
                                val prevScreenshotsUri = viewModel.settingsState.value.screenshotsTreeUri
                                val updated = viewModel.updateSettings {
                                    it.copy(screenshotsTreeUri = null, screenshotsFolderLabel = null)
                                }
                                ScreenshotsFolderHelper.releaseUriPermissionIfUnused(
                                    context = this,
                                    oldUriStr = prevScreenshotsUri,
                                    keptOtherUriStr = updated.customTreeUri,
                                    releasingFlags = Intent.FLAG_GRANT_READ_URI_PERMISSION,
                                    keptOtherNeedsRead = true,
                                )
                                settingsWidgetNotice.value = UiMessage.Res(R.string.notice_screenshots_unlinked)
                            },
                            onAddHomeWidget = { requestPinHomeWidget() },
                            onOpenLicenses = { viewModel.openLicensesScreen() },
                            onOpenDonate = {
                                val intent = Intent(Intent.ACTION_VIEW, Uri.parse("https://pandashot.app"))
                                runCatching { startActivity(intent) }
                            },
                        )
                    }
                    AppScreen.LICENSES -> {
                        BackHandler { viewModel.navigateTo(AppScreen.SETTINGS) }
                        LicensesScreen(
                            licenseText = viewModel.licenseText.value,
                            onBack = { viewModel.navigateTo(AppScreen.SETTINGS) },
                        )
                    }
                }

                if (viewModel.showLinkScreenshotsPrompt.value) {
                    AlertDialog(
                        onDismissRequest = { viewModel.dismissLinkScreenshotsPrompt() },
                        title = { Text(stringResource(R.string.widget_link_dialog_title)) },
                        text = { Text(stringResource(R.string.widget_link_dialog_body)) },
                        confirmButton = {
                            Button(
                                onClick = {
                                    viewModel.dismissLinkScreenshotsPrompt()
                                    launchScreenshotsFolderPicker(convertAfter = true)
                                }
                            ) {
                                Text(stringResource(R.string.widget_link_dialog_confirm))
                            }
                        },
                        dismissButton = {
                            TextButton(
                                onClick = {
                                    viewModel.dismissLinkScreenshotsPrompt()
                                    launchPhotoPicker()
                                }
                            ) {
                                Text(stringResource(R.string.widget_link_dialog_pick_instead))
                            }
                        },
                    )
                }
            }
        }

        val fromHistory = (intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0
        val alreadyConsumed = intent.getBooleanExtra(EXTRA_INTENT_CONSUMED, false)
        if (savedInstanceState == null && !fromHistory && !alreadyConsumed && viewModel.consumeInitialIntentSlot()) {
            intent.putExtra(EXTRA_INTENT_CONSUMED, true)
            handleIncomingIntent(intent)
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putBoolean(STATE_PENDING_CONVERT_AFTER_LINK, pendingConvertAfterFolderLink)
    }

    override fun onResume() {
        super.onResume()
        viewModel.reloadSettingsFromDisk()
        viewModel.refreshLibrary()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.removeExtra(EXTRA_INTENT_CONSUMED)
        setIntent(intent)
        intent.putExtra(EXTRA_INTENT_CONSUMED, true)
        handleIncomingIntent(intent)
    }

    private fun handleIncomingIntent(intent: Intent?) {
        if (intent == null) return
        val widgetAction = intent.getStringExtra(EXTRA_WIDGET_ACTION)
        if (widgetAction == WIDGET_ACTION_CONVERT_LATEST) {
            intent.removeExtra(EXTRA_WIDGET_ACTION)
            viewModel.triggerConvertLatest(
                displayDensity = resources.displayMetrics.density.toDouble(),
                openPickerFallback = { launchPhotoPicker() },
            )
            return
        }
        val openShotUri = intent.getStringExtra(EXTRA_OPEN_SHOT_URI)
        if (!openShotUri.isNullOrBlank()) {
            val openShare = intent.getBooleanExtra(EXTRA_OPEN_SHOT_SHARE, false)
            intent.removeExtra(EXTRA_OPEN_SHOT_URI)
            intent.removeExtra(EXTRA_OPEN_SHOT_SHARE)
            viewModel.openShotByUri(openShotUri, autoOpenShare = openShare)
            return
        }
        if (intent.getBooleanExtra(EXTRA_OPEN_PICKER, false)) {
            intent.removeExtra(EXTRA_OPEN_PICKER)
            launchPhotoPicker()
            return
        }
        if (intent.action == Intent.ACTION_SEND) {
            val streamUri: Uri? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
            } else {
                @Suppress("DEPRECATION")
                intent.getParcelableExtra(Intent.EXTRA_STREAM)
            } ?: intent.data
            if (streamUri == null) {
                viewModel.setHomeBanner(UiMessage.Res(R.string.error_invalid_image))
                return
            }
            val rawSubject = intent.getStringExtra(Intent.EXTRA_SUBJECT)
                ?.takeIf { it.isNotBlank() }
            val title = if (rawSubject != null) {
                ScreenshotsFolderHelper.cleanScreenshotTitle(rawSubject)
            } else {
                "Screen"
            }
            viewModel.ingestImageUri(
                uri = streamUri,
                rawTitle = title,
                displayDensity = resources.displayMetrics.density.toDouble(),
            )
        }
    }

    private fun launchPhotoPicker() {
        photoPickerLauncher.launch(
            PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)
        )
    }

    private fun launchScreenshotsFolderPicker(convertAfter: Boolean) {
        pendingConvertAfterFolderLink = convertAfter
        val initialUri = ScreenshotsFolderHelper.defaultScreenshotsInitialUri()
        try {
            screenshotsFolderPickerLauncher.launch(initialUri)
        } catch (_: ActivityNotFoundException) {
            pendingConvertAfterFolderLink = false
            viewModel.setHomeBanner(UiMessage.Res(R.string.widget_screenshots_folder_unavailable))
            settingsWidgetNotice.value = UiMessage.Res(R.string.widget_screenshots_folder_unavailable)
            if (convertAfter) {
                launchPhotoPicker()
            }
        }
    }

    private fun requestPinHomeWidget() {
        if (PandaShotWidgetProvider.canRequestPin(this) &&
            PandaShotWidgetProvider.requestPinWidget(this)
        ) {
            settingsWidgetNotice.value = UiMessage.Res(R.string.notice_widget_pin_requested)
        } else {
            settingsWidgetNotice.value = UiMessage.Res(R.string.notice_widget_manual_hint)
        }
    }

    private fun openShotExternally(shot: ShotItem) {
        try {
            startActivity(ShotRepository.buildOpenIntent(shot.uri))
        } catch (_: ActivityNotFoundException) {
            viewModel.setPreviewBanner(UiMessage.Res(R.string.error_no_pdf_viewer))
        }
    }

    private fun shareShot(shot: ShotItem, target: ShareTarget, format: ExportFormat) {
        viewModel.prepareShareFile(shot, format) { staged ->
            val launchIntent = ShareHelper.buildLaunchIntent(
                context = this,
                staged = staged,
                target = target,
                chooserTitle = getString(R.string.action_share),
                emailChooserTitle = getString(R.string.share_action_email),
            )
            if (launchIntent == null) {
                val msgRes = when (target) {
                    ShareTarget.GMAIL_OR_EMAIL -> R.string.error_no_email_app
                    ShareTarget.GOOGLE_DRIVE -> R.string.error_no_google_drive
                    ShareTarget.SYSTEM_CHOOSER -> R.string.error_share_failed
                }
                viewModel.setPreviewBanner(UiMessage.Res(msgRes))
                return@prepareShareFile
            }
            try {
                startActivity(launchIntent)
            } catch (_: ActivityNotFoundException) {
                val msgRes = when (target) {
                    ShareTarget.GMAIL_OR_EMAIL -> R.string.error_no_email_app
                    ShareTarget.GOOGLE_DRIVE -> R.string.error_no_google_drive
                    ShareTarget.SYSTEM_CHOOSER -> R.string.error_share_failed
                }
                viewModel.setPreviewBanner(UiMessage.Res(msgRes))
            }
        }
    }

    private fun copyShotText(text: String) {
        if (text.isBlank()) {
            viewModel.setPreviewBanner(UiMessage.Res(R.string.share_action_copy_text_empty))
            return
        }
        val cm = getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
        if (cm != null) {
            cm.setPrimaryClip(ClipData.newPlainText(getString(R.string.app_name), text))
            viewModel.setPreviewBanner(UiMessage.Res(R.string.notice_text_copied))
        }
    }

    private fun launchSaveAs(shot: ShotItem, format: ExportFormat) {
        viewModel.pendingExportFormat = format
        viewModel.updateSettings { it.copy(lastExportFormat = format) }

        val baseStem = shot.displayName.removeSuffix(".pdf")
        val suggested = "$baseStem.${format.ext}"
        val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = format.mimeType
            putExtra(Intent.EXTRA_TITLE, suggested)
        }
        createDocumentLauncher.launch(intent)
    }

    private fun switchLanguage(code: String) {
        viewModel.updateSettings { it.copy(language = code) }
        AppCompatDelegate.setApplicationLocales(LocaleListCompat.forLanguageTags(code))
        PandaShotWidgetProvider.requestUpdate(this)
    }

    private fun applyAppLocaleIfNeeded(code: String) {
        val hasSavedSettings = AppSettings.settingsFile(this).isFile
        val sysDefault = AppSettings.defaultLanguage()
        if (!hasSavedSettings && code == sysDefault) {
            return
        }
        val current = AppCompatDelegate.getApplicationLocales().toLanguageTags()
        if (current.isBlank() || !current.startsWith(code)) {
            AppCompatDelegate.setApplicationLocales(LocaleListCompat.forLanguageTags(code))
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
private fun HomeScreen(
    shots: List<ShotItem>,
    unsavedCount: Int,
    banner: String?,
    busy: Boolean,
    onNewShot: () -> Unit,
    onOpenSettings: () -> Unit,
    onOpenShot: (ShotItem) -> Unit,
    onRecoverDefault: () -> Unit,
    onRecoverChooseFolder: () -> Unit,
) {
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.app_name)) },
                actions = {
                    IconButton(onClick = onOpenSettings) {
                        Icon(
                            imageVector = Icons.Filled.Settings,
                            contentDescription = stringResource(R.string.action_settings),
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
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (busy) {
                Surface(
                    color = MaterialTheme.colorScheme.primaryContainer,
                    shape = MaterialTheme.shapes.medium,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(
                        text = stringResource(R.string.status_saving),
                        color = MaterialTheme.colorScheme.onPrimaryContainer,
                        modifier = Modifier.padding(12.dp),
                    )
                }
            }

            if (!banner.isNullOrBlank()) {
                Surface(
                    color = MaterialTheme.colorScheme.secondaryContainer,
                    shape = MaterialTheme.shapes.medium,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(
                        text = banner,
                        color = MaterialTheme.colorScheme.onSecondaryContainer,
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.padding(12.dp),
                    )
                }
            }

            if (unsavedCount > 0) {
                Card(modifier = Modifier.fillMaxWidth()) {
                    Column(
                        modifier = Modifier.padding(12.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text(
                            text = stringResource(R.string.recovery_banner_title, unsavedCount),
                            style = MaterialTheme.typography.titleSmall,
                        )
                        Text(
                            text = stringResource(R.string.recovery_banner_body),
                            style = MaterialTheme.typography.bodySmall,
                        )
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Button(onClick = onRecoverDefault) {
                                Text(stringResource(R.string.recovery_save_default), maxLines = 1)
                            }
                            OutlinedButton(onClick = onRecoverChooseFolder) {
                                Text(stringResource(R.string.recovery_choose_folder), maxLines = 1)
                            }
                        }
                    }
                }
            }

            Text(
                text = stringResource(R.string.home_empty_subtitle),
                style = MaterialTheme.typography.bodyMedium,
            )

            Button(
                onClick = onNewShot,
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(stringResource(R.string.action_new_shot), maxLines = 1)
            }

            Text(
                text = stringResource(R.string.section_recent_shots),
                style = MaterialTheme.typography.titleMedium,
            )

            if (shots.isEmpty()) {
                Text(
                    text = stringResource(R.string.empty_recent_shots),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else {
                LazyColumn(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    items(shots, key = { it.uri.toString() }) { item ->
                        Card(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clickable { onOpenShot(item) },
                        ) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.SpaceBetween,
                            ) {
                                Text(
                                    text = item.displayName,
                                    style = MaterialTheme.typography.bodyLarge,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.weight(1f),
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}
