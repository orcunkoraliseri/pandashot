package org.pandashot.android

import android.app.Application
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.lifecycle.AndroidViewModel
import org.pandashot.android.core.ActiveShotRegistry
import org.pandashot.android.core.AppRuntime
import org.pandashot.android.core.AppSettings
import org.pandashot.android.core.CropRect
import org.pandashot.android.core.DeletePolicy
import org.pandashot.android.core.ExportFormat
import org.pandashot.android.core.ImageMetadata
import org.pandashot.android.core.LatestScreenshotResult
import org.pandashot.android.core.MediaStoreSaver
import org.pandashot.android.core.NativeCore
import org.pandashot.android.core.OcrCompletionListener
import org.pandashot.android.core.PdfTextExtractor
import org.pandashot.android.core.ScreenshotsFolderHelper
import org.pandashot.android.core.SettingsState
import org.pandashot.android.core.ShareHelper
import org.pandashot.android.core.ShotItem
import org.pandashot.android.core.ShotProcessor
import org.pandashot.android.core.ShotRepository
import org.pandashot.android.core.StagedShareFile
import org.pandashot.android.core.TransparentImageException
import org.pandashot.android.core.UiMessage
import org.pandashot.android.core.UnsavedRecovery
import org.pandashot.android.ocr.OcrClient
import org.pandashot.android.ui.PreviewOcrState
import org.pandashot.android.widget.PandaShotWidgetProvider
import java.io.File
import java.io.FileOutputStream
import java.io.IOException

enum class AppScreen {
    HOME,
    PREVIEW,
    CROP,
    SETTINGS,
    LICENSES,
}

class MainViewModel(application: Application) : AndroidViewModel(application) {

    companion object {
        fun classifyIngestError(t: Throwable, inSaveStage: Boolean): UiMessage {
            if (t is TransparentImageException) {
                return UiMessage.Res(R.string.error_transparency_unsupported)
            }
            var cur: Throwable? = t
            while (cur != null) {
                if (cur is OutOfMemoryError) {
                    return UiMessage.Res(R.string.error_out_of_memory)
                }
                cur = cur.cause
            }
            if (inSaveStage || t is IOException) {
                return UiMessage.Res(R.string.error_storage_failed)
            }
            return UiMessage.Res(R.string.error_invalid_image)
        }

        fun matchesShotIdentity(
            currentUri: String?,
            currentShotId: String?,
            targetUri: String?,
            targetShotId: String?,
        ): Boolean {
            if (currentUri != null && targetUri != null && currentUri == targetUri) return true
            if (currentShotId != null && targetShotId != null && currentShotId == targetShotId) return true
            return false
        }

        fun buildStage2PreviewState(
            upgraded: Boolean,
            wordCount: Int,
            noticeRes: Int?,
        ): PreviewOcrState {
            val hasWords = upgraded && wordCount > 0
            return PreviewOcrState(
                running = false,
                searchable = hasWords,
                wordCount = if (hasWords) wordCount else 0,
                textChecked = noticeRes == null,
                noticeMessage = noticeRes?.let { UiMessage.Res(it) },
            )
        }
    }

    private val app: Application = application
    private val mainHandler = Handler(Looper.getMainLooper())

    val currentScreen = mutableStateOf(AppScreen.HOME)
    val settingsState = mutableStateOf(SettingsState())
    val recentShots = mutableStateListOf<ShotItem>()
    val unsavedCount = mutableStateOf(0)
    val homeBanner = mutableStateOf<UiMessage?>(null)
    val busySaving = mutableStateOf(false)

    val activeShot = mutableStateOf<ShotItem?>(null)
    val activeOcrState = mutableStateOf(PreviewOcrState())
    val activeExtractedText = mutableStateOf("")
    val previewBanner = mutableStateOf<UiMessage?>(null)
    val pendingPermanentDeleteShot = mutableStateOf<ShotItem?>(null)
    val pendingAutoOpenShareSheet = mutableStateOf(false)
    val showLinkScreenshotsPrompt = mutableStateOf(false)

    val pendingCropFile = mutableStateOf<File?>(null)
    val pendingCropTitle = mutableStateOf("Area")
    val pendingCropSelection = mutableStateOf<CropRect?>(null)
    val licenseText = mutableStateOf("")

    var pendingExportFormat: ExportFormat = ExportFormat.PDF
    private var initialIntentHandled = false
    private var cropReturnScreen: AppScreen = AppScreen.HOME

    private val ocrListener: OcrCompletionListener = { shotId, finalUri, updatedState ->
        mainHandler.post {
            val cur = activeShot.value
            if (cur != null && matchesShotIdentity(
                    cur.uri.toString(),
                    cur.shotId,
                    finalUri?.toString(),
                    shotId,
                )
            ) {
                activeOcrState.value = updatedState
                if (updatedState.searchable && updatedState.wordCount > 0) {
                    loadExtractedTextAsync(cur.copy(uri = finalUri ?: cur.uri))
                }
            }
            refreshLibrary()
        }
    }

    init {
        val loaded = AppSettings.load(app)
        settingsState.value = loaded
        if (loaded.recoveredFromCorruption) {
            homeBanner.value = UiMessage.Res(R.string.notice_settings_reset)
        }
        AppRuntime.addOcrListener(ocrListener)
        // Queue once-per-process cleanup & upgrade recovery BEFORE any library or share work.
        AppRuntime.ensureProcessStartup(app)
        AppRuntime.ioExecutor.execute {
            refreshLibrarySync()
        }
    }

    fun consumeInitialIntentSlot(): Boolean {
        if (initialIntentHandled) return false
        initialIntentHandled = true
        return true
    }

    fun navigateTo(screen: AppScreen) {
        currentScreen.value = screen
    }

    fun openShot(item: ShotItem, autoOpenShare: Boolean = false) {
        val resolvedId = ActiveShotRegistry.resolveShotId(item.shotId, item.uri, item.localFile)
        val normalized = if (resolvedId != null && item.shotId == null) {
            item.copy(shotId = resolvedId)
        } else {
            item
        }
        val ocrRunning = ActiveShotRegistry.isOcrRunning(resolvedId)
        activeShot.value = normalized
        activeOcrState.value = PreviewOcrState(
            running = ocrRunning,
            searchable = false,
        )
        activeExtractedText.value = ""
        previewBanner.value = null
        pendingPermanentDeleteShot.value = null
        pendingAutoOpenShareSheet.value = autoOpenShare
        currentScreen.value = AppScreen.PREVIEW
        if (!ocrRunning) {
            loadExtractedTextAsync(normalized)
        }
    }

    fun consumeAutoOpenShareSheet() {
        pendingAutoOpenShareSheet.value = false
    }

    fun dismissLinkScreenshotsPrompt() {
        showLinkScreenshotsPrompt.value = false
    }

    fun openShotByUri(uriString: String, autoOpenShare: Boolean = false) {
        AppRuntime.ioExecutor.execute {
            val cfg = AppSettings.load(app)
            val treeUri = cfg.customTreeUri?.let { runCatching { Uri.parse(it) }.getOrNull() }
            val shots = ShotRepository.listRecentShots(app, treeUri)
            val unsaved = UnsavedRecovery.listUnsaved(app).size
            val match = shots.firstOrNull { it.uri.toString() == uriString }
            PandaShotWidgetProvider.updateWithShots(app, shots, cfg)
            mainHandler.post {
                settingsState.value = cfg
                recentShots.clear()
                recentShots.addAll(shots)
                unsavedCount.value = unsaved
                if (match != null) {
                    openShot(match, autoOpenShare = autoOpenShare)
                } else {
                    currentScreen.value = AppScreen.HOME
                    homeBanner.value = UiMessage.Res(R.string.widget_shot_unavailable)
                }
            }
        }
    }

    fun triggerConvertLatest(displayDensity: Double, openPickerFallback: () -> Unit) {
        if (busySaving.value) return
        if (currentScreen.value == AppScreen.CROP || pendingCropFile.value != null) {
            cancelCrop()
        }
        val cfg = reloadSettingsFromDisk()
        val rawTree = cfg.screenshotsTreeUri
        val treeUri = rawTree?.let { runCatching { Uri.parse(it) }.getOrNull() }
        if (treeUri == null) {
            currentScreen.value = AppScreen.HOME
            showLinkScreenshotsPrompt.value = true
            return
        }
        busySaving.value = true
        homeBanner.value = null
        currentScreen.value = AppScreen.HOME
        AppRuntime.ioExecutor.execute {
            when (val res = ScreenshotsFolderHelper.findLatestScreenshot(app, treeUri)) {
                is LatestScreenshotResult.Found -> {
                    val freshCfg = AppSettings.load(app)
                    val lastUri = freshCfg.lastConvertedShotUri
                    if (!freshCfg.cropBeforeSaving &&
                        freshCfg.lastConvertedScreenshotKey == res.fingerprint &&
                        !lastUri.isNullOrBlank()
                    ) {
                        val customTree = freshCfg.customTreeUri?.let { runCatching { Uri.parse(it) }.getOrNull() }
                        val existing = ShotRepository.listRecentShots(app, customTree)
                            .firstOrNull { it.uri.toString() == lastUri }
                        if (existing != null && MediaStoreSaver.exists(app, existing.uri)) {
                            mainHandler.post {
                                settingsState.value = freshCfg
                                busySaving.value = false
                                openShot(existing)
                                previewBanner.value = UiMessage.Res(R.string.notice_already_converted)
                            }
                            return@execute
                        }
                    }
                    mainHandler.post {
                        ingestImageUri(
                            uri = res.uri,
                            rawTitle = res.title,
                            displayDensity = displayDensity,
                            sourceScreenshotFingerprint = res.fingerprint,
                        )
                    }
                }
                LatestScreenshotResult.Empty -> {
                    mainHandler.post {
                        busySaving.value = false
                        homeBanner.value = UiMessage.Res(R.string.widget_no_screenshots_found)
                    }
                }
                LatestScreenshotResult.PermissionLost -> {
                    val updated = AppSettings.update(app) {
                        it.copy(screenshotsTreeUri = null, screenshotsFolderLabel = null)
                    }
                    ScreenshotsFolderHelper.releaseUriPermissionIfUnused(
                        context = app,
                        oldUriStr = rawTree,
                        keptOtherUriStr = updated.customTreeUri,
                        releasingFlags = android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION,
                        keptOtherNeedsRead = true,
                    )
                    PandaShotWidgetProvider.requestUpdate(app)
                    mainHandler.post {
                        settingsState.value = updated
                        busySaving.value = false
                        homeBanner.value = UiMessage.Res(R.string.widget_screenshots_folder_unavailable)
                        openPickerFallback()
                    }
                }
                LatestScreenshotResult.TransientError -> {
                    mainHandler.post {
                        busySaving.value = false
                        homeBanner.value = UiMessage.Res(R.string.widget_screenshots_folder_temp_error)
                    }
                }
            }
        }
    }

    fun checkLinkedScreenshotsFolderNotEmpty(
        treeUri: Uri,
        label: String,
        onResult: (UiMessage) -> Unit,
    ) {
        AppRuntime.ioExecutor.execute {
            val res = ScreenshotsFolderHelper.findLatestScreenshot(app, treeUri)
            val msg = when (res) {
                LatestScreenshotResult.Empty -> {
                    UiMessage.Res(R.string.notice_screenshots_linked_empty, listOf(label))
                }
                else -> {
                    UiMessage.Res(R.string.notice_screenshots_linked, listOf(label))
                }
            }
            mainHandler.post { onResult(msg) }
        }
    }

    private fun loadExtractedTextAsync(shot: ShotItem) {
        AppRuntime.ioExecutor.execute {
            val extracted = PdfTextExtractor.extractFromUri(app, shot.uri, shot.shotId)
            mainHandler.post {
                val cur = activeShot.value ?: return@post
                if (!matchesShotIdentity(
                        cur.uri.toString(),
                        cur.shotId,
                        shot.uri.toString(),
                        shot.shotId,
                    )
                ) {
                    return@post
                }
                activeExtractedText.value = extracted.text
                if (!activeOcrState.value.running) {
                    activeOcrState.value = activeOcrState.value.copy(
                        searchable = extracted.hasText,
                        wordCount = if (extracted.hasText) extracted.wordCount else 0,
                        textChecked = true,
                    )
                }
            }
        }
    }

    fun prepareShareFile(
        shot: ShotItem,
        format: ExportFormat,
        onReady: (StagedShareFile) -> Unit,
    ) {
        val effectiveId = ActiveShotRegistry.resolveShotId(shot.shotId, shot.uri, shot.localFile)
        val shouldWaitForOcr = format == ExportFormat.PDF && ActiveShotRegistry.isOcrRunning(effectiveId)
        val waitBanner = UiMessage.Res(R.string.notice_share_waiting_ocr)
        if (shouldWaitForOcr) {
            previewBanner.value = waitBanner
        }
        AppRuntime.shareExecutor.execute {
            try {
                if (format == ExportFormat.PDF && effectiveId != null) {
                    ActiveShotRegistry.awaitOcrFinished(effectiveId, 22_000L)
                }
                val regUri = effectiveId?.let { ActiveShotRegistry.current(it)?.uri }
                val latestShot = (activeShot.value?.takeIf {
                    matchesShotIdentity(
                        it.uri.toString(),
                        it.shotId,
                        shot.uri.toString(),
                        shot.shotId,
                    )
                } ?: shot).let { base ->
                    if (regUri != null && regUri != base.uri) base.copy(uri = regUri) else base
                }
                val staged = ShareHelper.stageShareFile(app, latestShot, format)
                mainHandler.post {
                    if (previewBanner.value == waitBanner) {
                        previewBanner.value = null
                    }
                    onReady(staged)
                }
            } catch (_: Throwable) {
                mainHandler.post {
                    previewBanner.value = UiMessage.Res(R.string.error_share_failed)
                }
            }
        }
    }

    fun closePreview() {
        activeShot.value = null
        activeOcrState.value = PreviewOcrState()
        activeExtractedText.value = ""
        pendingPermanentDeleteShot.value = null
        previewBanner.value = null
        currentScreen.value = AppScreen.HOME
        refreshLibrary()
    }

    fun cancelCrop() {
        pendingCropFile.value?.delete()
        pendingCropFile.value = null
        pendingCropSelection.value = null
        currentScreen.value = if (cropReturnScreen == AppScreen.PREVIEW && activeShot.value != null) {
            AppScreen.PREVIEW
        } else {
            AppScreen.HOME
        }
        cropReturnScreen = AppScreen.HOME
    }

    fun setHomeBanner(msg: UiMessage?) {
        homeBanner.value = msg
    }

    fun setPreviewBanner(msg: UiMessage?) {
        previewBanner.value = msg
    }

    fun updateSettings(transform: (SettingsState) -> SettingsState): SettingsState {
        val updated = AppSettings.update(app, transform)
        settingsState.value = updated
        PandaShotWidgetProvider.requestUpdate(app)
        return updated
    }

    fun reloadSettingsFromDisk(): SettingsState {
        val loaded = AppSettings.load(app)
        settingsState.value = loaded
        return loaded
    }

    fun refreshLibrary() {
        AppRuntime.ioExecutor.execute { refreshLibrarySync() }
    }

    private fun refreshLibrarySync() {
        val cfg = AppSettings.load(app)
        val treeUri = cfg.customTreeUri?.let { runCatching { Uri.parse(it) }.getOrNull() }
        val shots = ShotRepository.listRecentShots(app, treeUri)
        val unsaved = UnsavedRecovery.listUnsaved(app).size
        PandaShotWidgetProvider.updateWithShots(app, shots, cfg)
        mainHandler.post {
            settingsState.value = cfg
            recentShots.clear()
            recentShots.addAll(shots)
            unsavedCount.value = unsaved
        }
    }

    fun ingestImageUri(
        uri: Uri,
        rawTitle: String,
        displayDensity: Double,
        sourceScreenshotFingerprint: String? = null,
    ) {
        busySaving.value = true
        homeBanner.value = null
        AppRuntime.ioExecutor.execute {
            val staged = File(app.cacheDir, "ingest_${System.nanoTime()}.bin")
            var inSaveStage = false
            try {
                app.contentResolver.openInputStream(uri)?.use { input ->
                    FileOutputStream(staged).use { out -> input.copyTo(out) }
                } ?: throw IllegalArgumentException("Cannot open input image")

                if (!isSupportedImageFile(staged)) {
                    staged.delete()
                    mainHandler.post {
                        busySaving.value = false
                        homeBanner.value = UiMessage.Res(R.string.error_invalid_image)
                    }
                    return@execute
                }

                if (AppSettings.load(app).cropBeforeSaving) {
                    val uprightPng = File(app.cacheDir, "crop_ready_${System.nanoTime()}.png")
                    val tmpRgb = File(app.cacheDir, "crop_rgb_${System.nanoTime()}.rgb")
                    try {
                        ImageMetadata.normalizeImageToUprightPng(staged, uprightPng, tmpRgb)
                    } finally {
                        staged.delete()
                        tmpRgb.delete()
                    }
                    mainHandler.post {
                        busySaving.value = false
                        pendingCropFile.value?.delete()
                        pendingCropFile.value = uprightPng
                        pendingCropTitle.value = "Area"
                        pendingCropSelection.value = null
                        cropReturnScreen = AppScreen.HOME
                        currentScreen.value = AppScreen.CROP
                    }
                } else {
                    inSaveStage = true
                    try {
                        runTwoStageOnQueues(
                            stagedFile = staged,
                            rawTitle = rawTitle,
                            fallbackTitle = "Screen",
                            displayDensity = displayDensity,
                            sourceScreenshotFingerprint = sourceScreenshotFingerprint,
                        )
                    } finally {
                        staged.delete()
                    }
                }
            } catch (t: Throwable) {
                staged.delete()
                val msg = classifyIngestError(t, inSaveStage)
                mainHandler.post {
                    busySaving.value = false
                    homeBanner.value = msg
                }
            }
        }
    }

    private fun isSupportedImageFile(file: File): Boolean {
        if (!file.isFile || file.length() < 8) return false
        if (ImageMetadata.isPng(file)) return true
        val opts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(file.absolutePath, opts)
        return opts.outWidth > 0 && opts.outHeight > 0
    }

    private fun runTwoStageOnQueues(
        stagedFile: File,
        rawTitle: String,
        fallbackTitle: String,
        displayDensity: Double,
        sourceScreenshotFingerprint: String? = null,
    ) {
        val scale = displayDensity.coerceIn(1.0, 4.0)
        val cfg = AppSettings.load(app)
        val langSpec = OcrClient.langSpecForAppLanguage(cfg.language)
        val treeUri = cfg.customTreeUri?.let { runCatching { Uri.parse(it) }.getOrNull() }

        val handle = ShotProcessor.runStage1(
            context = app,
            inputFile = stagedFile,
            rawTitle = rawTitle,
            fallbackTitle = fallbackTitle,
            requestedScale = scale,
            langSpec = langSpec,
            customTreeUri = treeUri,
        )
        val stage1 = handle.stage1
        val shot = ShotItem(
            uri = stage1.savedRef.uri,
            displayName = stage1.savedRef.displayName,
            sizeBytes = 1L,
            dateModifiedSec = System.currentTimeMillis() / 1000L,
            source = stage1.savedRef.source,
            localFile = stage1.savedRef.localFile,
            treeUri = stage1.savedRef.treeUri,
            shotId = stage1.shotId,
        )
        val updatedCfg = if (sourceScreenshotFingerprint != null) {
            AppSettings.update(app) {
                it.copy(
                    lastConvertedScreenshotKey = sourceScreenshotFingerprint,
                    lastConvertedShotUri = shot.uri.toString(),
                )
            }
        } else {
            cfg
        }
        mainHandler.post {
            settingsState.value = updatedCfg
            busySaving.value = false
            activeShot.value = shot
            activeOcrState.value = PreviewOcrState(running = true)
            activeExtractedText.value = ""
            pendingPermanentDeleteShot.value = null
            previewBanner.value = if (stage1.savedRef.isUnsavedFallback) {
                UiMessage.Res(R.string.notice_unsaved_fallback)
            } else {
                null
            }
            currentScreen.value = AppScreen.PREVIEW
        }
        refreshLibrarySync()

        // Dispatch Stage-2 OCR onto the dedicated process-wide OCR queue so UI/file actions stay instant.
        AppRuntime.ocrExecutor.execute {
            var finalState = buildStage2PreviewState(
                upgraded = false,
                wordCount = 0,
                noticeRes = R.string.notice_ocr_failed,
            )
            var finalUri: Uri? = stage1.savedRef.uri
            try {
                val s2 = ShotProcessor.runStage2(app, handle.stage2Job)
                finalUri = s2.finalUri ?: stage1.savedRef.uri
                finalState = buildStage2PreviewState(
                    upgraded = s2.upgraded,
                    wordCount = s2.wordCount,
                    noticeRes = s2.noticeRes,
                )
            } catch (_: Throwable) {
                finalState = buildStage2PreviewState(
                    upgraded = false,
                    wordCount = 0,
                    noticeRes = R.string.notice_ocr_failed,
                )
            } finally {
                AppRuntime.notifyOcrFinished(stage1.shotId, finalUri, finalState)
            }
        }
    }

    fun startCropFromShot(shot: ShotItem) {
        AppRuntime.ioExecutor.execute {
            val workPdf = File(app.cacheDir, "crop_src_${System.nanoTime()}.pdf")
            val workPng = File(app.cacheDir, "crop_src_${System.nanoTime()}.png")
            try {
                val effectiveId = ActiveShotRegistry.resolveShotId(shot.shotId, shot.uri, shot.localFile)
                ActiveShotRegistry.withShotLock(effectiveId) {
                    val readUri = effectiveId?.let { ActiveShotRegistry.current(it)?.uri } ?: shot.uri
                    app.contentResolver.openInputStream(readUri)?.use { input ->
                        FileOutputStream(workPdf).use { out -> input.copyTo(out) }
                    } ?: throw IllegalStateException("Cannot read PDF")
                }
                val ex = NativeCore.extractIm0ToPng(workPdf.absolutePath, workPng.absolutePath)
                if (!ex.ok) throw IllegalStateException(ex.error ?: "Cannot extract image")
                mainHandler.post {
                    pendingCropFile.value?.delete()
                    pendingCropFile.value = workPng
                    pendingCropTitle.value = "Area"
                    pendingCropSelection.value = null
                    cropReturnScreen = AppScreen.PREVIEW
                    currentScreen.value = AppScreen.CROP
                }
            } catch (_: Throwable) {
                workPng.delete()
                mainHandler.post {
                    previewBanner.value = UiMessage.Res(R.string.error_crop_failed)
                }
            } finally {
                workPdf.delete()
            }
        }
    }

    fun executeCropAndSave(sourceFile: File, rect: CropRect, displayDensity: Double) {
        busySaving.value = true
        pendingCropFile.value = null
        pendingCropSelection.value = null
        cropReturnScreen = AppScreen.HOME
        currentScreen.value = AppScreen.HOME
        val cropTitle = pendingCropTitle.value
        AppRuntime.ioExecutor.execute {
            val croppedPng = File(app.cacheDir, "cropped_${System.nanoTime()}.png")
            try {
                val cr = NativeCore.cropPngExact(
                    sourceFile.absolutePath,
                    rect.left,
                    rect.top,
                    rect.width,
                    rect.height,
                    croppedPng.absolutePath,
                )
                if (!cr.ok) throw IllegalStateException(cr.error ?: "Crop failed")
                runTwoStageOnQueues(
                    stagedFile = croppedPng,
                    rawTitle = cropTitle,
                    fallbackTitle = "Area",
                    displayDensity = displayDensity,
                )
            } catch (t: Throwable) {
                val msg = if (t is OutOfMemoryError || t.cause is OutOfMemoryError) {
                    UiMessage.Res(R.string.error_out_of_memory)
                } else {
                    UiMessage.Res(R.string.error_crop_failed)
                }
                mainHandler.post {
                    busySaving.value = false
                    homeBanner.value = msg
                }
            } finally {
                croppedPng.delete()
                sourceFile.delete()
            }
        }
    }

    fun exportShotAs(shot: ShotItem, destUri: Uri, format: ExportFormat) {
        AppRuntime.ioExecutor.execute {
            try {
                ShotRepository.exportPdfAs(app, shot.uri, destUri, format, shot.shotId)
                mainHandler.post {
                    previewBanner.value = UiMessage.Res(R.string.notice_saved_export)
                }
            } catch (_: Throwable) {
                mainHandler.post {
                    previewBanner.value = UiMessage.Res(R.string.error_export_failed)
                }
            }
        }
    }

    fun renameShot(shot: ShotItem, newRawName: String) {
        AppRuntime.ioExecutor.execute {
            val res = ShotRepository.renamePdfNoOverwrite(app, shot, newRawName)
            val updatedCfg = if (res.ok && res.newUri != null && res.newUri != shot.uri &&
                AppSettings.load(app).lastConvertedShotUri == shot.uri.toString()
            ) {
                AppSettings.update(app) { it.copy(lastConvertedShotUri = res.newUri.toString()) }
            } else {
                null
            }
            mainHandler.post {
                if (updatedCfg != null) {
                    settingsState.value = updatedCfg
                }
                if (res.ok && res.newDisplayName != null) {
                    val updated = shot.copy(
                        uri = res.newUri ?: shot.uri,
                        displayName = res.newDisplayName,
                        localFile = res.newLocalFile ?: shot.localFile,
                    )
                    val cur = activeShot.value
                    if (cur != null && matchesShotIdentity(
                            cur.uri.toString(),
                            cur.shotId,
                            shot.uri.toString(),
                            shot.shotId,
                        )
                    ) {
                        activeShot.value = updated
                    }
                    previewBanner.value = null
                    refreshLibrary()
                } else {
                    previewBanner.value = res.errorMessage ?: UiMessage.Res(R.string.error_rename_failed)
                }
            }
        }
    }

    fun deleteShot(shot: ShotItem) {
        if (DeletePolicy.canMoveToMediaStoreTrash(Build.VERSION.SDK_INT, shot.source)) {
            AppRuntime.ioExecutor.execute {
                val trashed = ShotRepository.moveOwnedMediaToTrash(app, shot)
                mainHandler.post {
                    if (trashed) {
                        pendingPermanentDeleteShot.value = null
                        activeShot.value = null
                        activeOcrState.value = PreviewOcrState()
                        currentScreen.value = AppScreen.HOME
                        homeBanner.value = UiMessage.Res(R.string.notice_moved_to_trash)
                        refreshLibrary()
                    } else {
                        // Never silently permanently delete when Trash fails: ask first.
                        pendingPermanentDeleteShot.value = shot
                    }
                }
            }
        } else {
            pendingPermanentDeleteShot.value = shot
        }
    }

    fun dismissPermanentDelete() {
        pendingPermanentDeleteShot.value = null
    }

    fun confirmPermanentDelete(shot: ShotItem) {
        pendingPermanentDeleteShot.value = null
        AppRuntime.ioExecutor.execute {
            val ok = ShotRepository.deletePermanently(app, shot)
            mainHandler.post {
                if (ok) {
                    activeShot.value = null
                    activeOcrState.value = PreviewOcrState()
                    currentScreen.value = AppScreen.HOME
                    refreshLibrary()
                } else {
                    previewBanner.value = UiMessage.Res(R.string.error_delete_failed)
                }
            }
        }
    }

    fun recoverUnsaved(treeUri: Uri?) {
        AppRuntime.ioExecutor.execute {
            try {
                val moved = UnsavedRecovery.recoverAll(app, treeUri)
                mainHandler.post {
                    homeBanner.value = UiMessage.Res(R.string.notice_recovered, listOf(moved.size))
                }
                refreshLibrarySync()
            } catch (_: Throwable) {
                mainHandler.post {
                    homeBanner.value = UiMessage.Res(R.string.error_recovery_failed)
                }
            }
        }
    }

    fun openLicensesScreen() {
        AppRuntime.ioExecutor.execute {
            val lic = runCatching { app.assets.open("LICENSE").bufferedReader().use { it.readText() } }
                .getOrDefault("GNU General Public License v3.0")
            val tp = runCatching { app.assets.open("THIRD_PARTY.md").bufferedReader().use { it.readText() } }
                .getOrDefault("")
            mainHandler.post {
                licenseText.value = "$tp\n\n---\n\n$lic"
                currentScreen.value = AppScreen.LICENSES
            }
        }
    }

    override fun onCleared() {
        super.onCleared()
        AppRuntime.removeOcrListener(ocrListener)
        pendingCropFile.value?.delete()
    }
}
