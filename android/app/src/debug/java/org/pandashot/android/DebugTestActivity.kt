package org.pandashot.android

import android.app.Activity
import android.appwidget.AppWidgetManager
import android.content.ClipboardManager
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.os.Process
import android.os.SystemClock
import android.provider.DocumentsContract
import android.provider.MediaStore
import android.view.ContextThemeWrapper
import android.view.View
import android.widget.FrameLayout
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import org.pandashot.android.core.ActiveShotRegistry
import org.pandashot.android.core.AppRuntime
import org.pandashot.android.core.AppSettings
import org.pandashot.android.core.CropMath
import org.pandashot.android.core.DeletePolicy
import org.pandashot.android.core.ExportFormat
import org.pandashot.android.core.ImageMetadata
import org.pandashot.android.core.LatestScreenshotResult
import org.pandashot.android.core.MediaStoreSaver
import org.pandashot.android.core.NamingHelper
import org.pandashot.android.core.NativeCore
import org.pandashot.android.core.PdfTextExtractor
import org.pandashot.android.core.ScreenshotsFolderHelper
import org.pandashot.android.core.SettingsState
import org.pandashot.android.core.ShareHelper
import org.pandashot.android.core.ShotItem
import org.pandashot.android.core.ShotProcessor
import org.pandashot.android.core.ShotRepository
import org.pandashot.android.core.ShotSource
import org.pandashot.android.core.UnsavedRecovery
import org.pandashot.android.ocr.OcrClient
import org.pandashot.android.widget.PandaShotWidgetProvider
import org.pandashot.android.widget.WidgetTier
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.IOException
import java.io.OutputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import kotlin.math.roundToInt

/**
 * Debug-only test harness activity (excluded from release builds).
 * Exercises AT02–AT07 production code paths directly on the emulator.
 */
class DebugTestActivity : Activity() {

    private val worker = Executors.newSingleThreadExecutor()
    private var pendingClipboardRunId: String? = null
    private val clipboardDone = AtomicBoolean(false)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        handleIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIntent(intent)
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) {
            val runId = pendingClipboardRunId ?: return
            flushClipboardResult(runId)
        }
    }

    private fun flushClipboardResult(runId: String) {
        if (!clipboardDone.compareAndSet(false, true)) return
        pendingClipboardRunId = null
        val cm = getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
        val clipText = runCatching {
            cm?.primaryClip?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.coerceToText(this)?.toString().orEmpty()
        }.getOrDefault("")
        val res = JSONObject()
            .put("ok", true)
            .put("has_focus", hasWindowFocus())
            .put("clipboard_text", clipText)
            .put("main_pid", Process.myPid())
        worker.execute { writeResult(runId, res) }
    }

    private fun handleIntent(intent: Intent?) {
        if (intent == null) return
        val mode = intent.getStringExtra("mode") ?: return
        val runId = intent.getStringExtra("run_id") ?: System.currentTimeMillis().toString()
        val extras = Bundle(intent.extras ?: Bundle())
        val dataUri = intent.data ?: if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
        } else {
            @Suppress("DEPRECATION")
            intent.getParcelableExtra(Intent.EXTRA_STREAM)
        }

        if (mode == "read_clipboard") {
            pendingClipboardRunId = runId
            clipboardDone.set(false)
            window?.decorView?.post {
                if (hasWindowFocus()) {
                    flushClipboardResult(runId)
                }
            }
            window?.decorView?.postDelayed({ flushClipboardResult(runId) }, 2500L)
            return
        }

        worker.execute {
            val res = try {
                when (mode) {
                    "pdf" -> runPdfMode(runId, dataUri, extras)
                    "naming" -> runNamingMode(extras)
                    "ocr" -> runOcrMode(runId, dataUri, extras)
                    "shot" -> runShotMode(runId, dataUri, extras)
                    "recover_upgrades" -> runRecoverUpgradesMode(extras)
                    "concurrency" -> runConcurrencyMode(runId, dataUri, extras)
                    "crop" -> runCropMode(runId, dataUri, extras)
                    "actions" -> runActionsMode(runId, dataUri, extras)
                    "saf_actions" -> runSafActionsMode(runId, dataUri, extras)
                    "check_trashed" -> runCheckTrashedMode()
                    "settings" -> runSettingsMode(runId, dataUri, extras)
                    "p1_slow_stage2_race" -> runP1SlowStage2RaceMode(runId, dataUri, extras)
                    "p1_slow_stage2_export" -> runP1SlowStage2ExportMode(runId, dataUri, extras)
                    "p1_recent_rename_ocr" -> runP1RecentRenameOcrMode(runId, dataUri, extras)
                    "seed_recovery_fault" -> runSeedRecoveryFaultMode(runId, dataUri, extras)
                    "seed_download_pdf" -> runSeedDownloadPdfMode(runId, dataUri, extras)
                    "inspect_storage_state" -> runInspectStorageStateMode()
                    "seed_stale_artifacts" -> runSeedStaleArtifactsMode()
                    "configure_debug_saf_fault" -> runConfigureDebugSafFaultMode(extras)
                    "share_sheet_probe" -> runShareSheetProbeMode(runId, dataUri, extras)
                    "inspect_exports" -> runInspectExportsMode()
                    "widget_probe" -> runWidgetProbeMode()
                    "screenshots_probe" -> runScreenshotsProbeMode(extras)
                    "launch_main_in_this_task" -> {
                        val launchIntent = Intent(this, MainActivity::class.java)
                        runOnUiThread { startActivity(launchIntent) }
                        JSONObject().put("ok", true)
                    }
                    else -> JSONObject().put("ok", false).put("error", "Unknown test mode: $mode")
                }
            } catch (t: Throwable) {
                JSONObject()
                    .put("ok", false)
                    .put("error", t.message ?: t.javaClass.simpleName)
            }
            res.put("main_pid", Process.myPid())
            writeResult(runId, res)
        }
    }

    private fun copyInputUri(uri: Uri?, runId: String): File {
        requireNotNull(uri) { "Missing input URI" }
        val dst = File(cacheDir, "debug_in_$runId.bin")
        contentResolver.openInputStream(uri)?.use { input ->
            FileOutputStream(dst).use { out -> input.copyTo(out) }
        } ?: throw IllegalStateException("Cannot open input URI: $uri")
        return dst
    }

    private fun runPdfMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val inputFile = copyInputUri(uri, runId)
        val outPdf = File(cacheDir, "debug_out_$runId.pdf")
        val rgbFile = File(cacheDir, "debug_rgb_$runId.rgb")
        try {
            val scale = extras.getString("scale")?.toDoubleOrNull() ?: 3.0
            val fast = extras.getBoolean("fast", false)
            val title = extras.getString("title") ?: "Screen"
            val fallback = extras.getString("fallback") ?: "Screen"
            val timestamp = extras.getString("timestamp") ?: NamingHelper.formatLocalTimestamp()

            val buildRes = if (ImageMetadata.isPng(inputFile)) {
                NativeCore.buildPdfFromPng(inputFile.absolutePath, outPdf.absolutePath, scale, fast, null)
            } else {
                val dec = ImageMetadata.decodeNonPngToRgbFile(inputFile, rgbFile)
                NativeCore.buildPdfFromRgb(
                    rgbPath = dec.rgbFile.absolutePath,
                    width = dec.width,
                    height = dec.height,
                    iccBytes = dec.iccBytes,
                    pdfOutPath = outPdf.absolutePath,
                    requestedScale = scale,
                    fast = fast,
                    tsvPath = null,
                )
            }

            if (!buildRes.ok) {
                return JSONObject()
                    .put("ok", false)
                    .put("error", buildRes.error ?: "PDF build failed")
            }

            val saved = MediaStoreSaver.saveNewPdfNoOverwrite(
                context = this,
                pdfFile = outPdf,
                rawTitle = title,
                fallbackTitle = fallback,
                timestamp = timestamp,
            )
            return JSONObject()
                .put("ok", true)
                .put("display_name", saved.displayName)
                .put("relative_path", saved.relativePath)
                .put("media_uri", saved.uri.toString())
                .put("sha256", saved.sha256)
                .put("width", buildRes.width)
                .put("height", buildRes.height)
                .put("scale", buildRes.scale)
                .put("page_w_pt", buildRes.pageWidthPt)
                .put("page_h_pt", buildRes.pageHeightPt)
                .put("has_icc", buildRes.hasIcc)
                .put("icc_bytes", buildRes.iccBytes)
        } finally {
            inputFile.delete()
            outPdf.delete()
            rgbFile.delete()
        }
    }

    private fun runNamingMode(extras: Bundle): JSONObject {
        val casesPath = extras.getString("cases_path")
            ?: throw IllegalArgumentException("Missing cases_path")
        val casesFile = File(casesPath).let { if (it.isAbsolute) it else File(filesDir, casesPath) }
        val raw = casesFile.readText()
        val arr = JSONArray(raw)
        val out = JSONArray()
        for (i in 0 until arr.length()) {
            val item = arr.getJSONObject(i)
            val title = item.getString("raw")
            val fallback = item.optString("fallback", "Screen")
            val ts = item.optString("timestamp", "2026-12-31 18.30")
            val suffix = item.optInt("suffix", 1)
            val sanitized = NamingHelper.sanitizeTitle(title, fallback)
            val filename = NamingHelper.buildPdfFilename(sanitized, ts, suffix)
            out.put(
                JSONObject()
                    .put("sanitized", sanitized)
                    .put("filename", filename)
                    .put("utf8_bytes", filename.toByteArray(Charsets.UTF_8).size)
            )
        }
        return JSONObject().put("ok", true).put("results", out)
    }

    private fun resolveTessdataOverride(raw: String?): String? {
        if (raw.isNullOrEmpty()) return null
        if (raw == "__empty__") {
            val dir = File(filesDir, "empty_tessdata")
            dir.mkdirs()
            dir.listFiles()?.forEach { it.deleteRecursively() }
            return dir.absolutePath
        }
        return raw
    }

    private fun runOcrMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val inputFile = copyInputUri(uri, runId)
        val tsvOut = File(filesDir, "ocr_$runId.tsv")
        try {
            val langSpec = extras.getString("lang_spec") ?: "eng+tur+fra"
            val scale = extras.getString("scale")?.toDoubleOrNull() ?: 3.0
            val forceHangMs = extras.getLong("force_hang_ms", 0L)
            val tessOverride = resolveTessdataOverride(extras.getString("tessdata_dir"))
            val killBeforeSend = extras.getBoolean("kill_before_send", false)

            val outcome = OcrClient.recognizePng(
                context = this,
                pngPath = inputFile.absolutePath,
                tsvOutPath = tsvOut.absolutePath,
                langSpec = langSpec,
                scale = scale,
                tessdataDirOverride = tessOverride,
                forceHangMs = forceHangMs,
                killBeforeSend = killBeforeSend,
            )
            return JSONObject()
                .put("ok", outcome.ok)
                .put("ocr_pid", outcome.ocrPid)
                .put("timed_out", outcome.timedOut)
                .put("elapsed_ms", outcome.elapsedMs)
                .put("inverted", outcome.inverted)
                .put("word_count", outcome.wordCount)
                .put("tsv_name", tsvOut.name)
                .put("error", outcome.error ?: JSONObject.NULL)
        } finally {
            inputFile.delete()
        }
    }

    private fun runShotMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val inputFile = copyInputUri(uri, runId)
        try {
            val title = extras.getString("title") ?: "Screen"
            val langSpec = extras.getString("lang_spec") ?: "eng+tur+fra"
            val scale = extras.getString("scale")?.toDoubleOrNull() ?: 3.0
            val forceHangMs = extras.getLong("force_hang_ms", 0L)
            val tessOverride = resolveTessdataOverride(extras.getString("tessdata_dir"))
            val deleteAfterStage1 = extras.getBoolean("delete_after_stage1", false)
            val killOcrBeforeSend = extras.getBoolean("kill_ocr_before_send", false)
            val faultMode = extras.getString("inject_write_fault") ?: ""
            val forceUnsaved = extras.getBoolean("force_unsaved", false)
            val renameDuringOcrTo = extras.getString("rename_during_ocr_to")

            val writeFault: ((OutputStream, File) -> Unit)? = when (faultMode) {
                "throw" -> { out, _ ->
                    out.write(ByteArray(32) { 0x25 })
                    out.flush()
                    throw IOException("Simulated disk-full write error")
                }
                "truncate_kill" -> { out, _ ->
                    out.write(ByteArray(16) { 0x00 })
                    out.flush()
                    throw IOException("Simulated mid-write process kill")
                }
                else -> null
            }
            val skipRestore = (faultMode == "truncate_kill")
            val customTree = if (forceUnsaved) {
                Uri.parse("content://com.android.externalstorage.documents/tree/primary%3ARevokedTestFolder")
            } else {
                null
            }

            var deletedStage1 = false
            var renamedDisplayName: String? = null
            var renamedUri: Uri? = null
            var renamedLocalFile: File? = null

            val (stage1, stage2) = ShotProcessor.processFileTwoStage(
                context = this,
                inputFile = inputFile,
                rawTitle = title,
                requestedScale = scale,
                langSpec = langSpec,
                tessdataDirOverride = tessOverride,
                forceHangMs = forceHangMs,
                customTreeUri = customTree,
                keepTsvInResult = true,
                killOcrBeforeSend = killOcrBeforeSend,
                writeFault = writeFault,
                skipRestoreOnFailure = skipRestore,
                onStage1Saved = { s1 ->
                    if (deleteAfterStage1) {
                        val shot = ShotItem(
                            uri = s1.savedRef.uri,
                            displayName = s1.savedRef.displayName,
                            sizeBytes = 1L,
                            dateModifiedSec = 0L,
                            source = s1.savedRef.source,
                            localFile = s1.savedRef.localFile,
                            treeUri = s1.savedRef.treeUri,
                            shotId = s1.shotId,
                        )
                        deletedStage1 = ShotRepository.deletePermanently(this, shot)
                    } else if (!renameDuringOcrTo.isNullOrBlank()) {
                        val shot = ShotItem(
                            uri = s1.savedRef.uri,
                            displayName = s1.savedRef.displayName,
                            sizeBytes = 1L,
                            dateModifiedSec = 0L,
                            source = s1.savedRef.source,
                            localFile = s1.savedRef.localFile,
                            treeUri = s1.savedRef.treeUri,
                            shotId = s1.shotId,
                        )
                        val rr = ShotRepository.renamePdfNoOverwrite(this, shot, renameDuringOcrTo)
                        if (rr.ok) {
                            renamedDisplayName = rr.newDisplayName
                            renamedUri = rr.newUri
                            renamedLocalFile = rr.newLocalFile
                        }
                    }
                },
            )

            val finalUri = renamedUri ?: stage1.savedRef.uri
            val finalName = renamedDisplayName ?: stage1.savedRef.displayName
            val finalSha = MediaStoreSaver.sha256Uri(this, finalUri) ?: ""
            val backupCount = MediaStoreSaver.upgradeBackupDir(this).listFiles()?.size ?: 0

            val tsvFileName = if (stage2.tsvText != null) {
                val f = File(filesDir, "shot_tsv_$runId.tsv")
                f.writeText(stage2.tsvText)
                f.name
            } else {
                null
            }

            // If this was an unsaved rename test, copy the upgraded local file to filesDir for inspection.
            var exportedUnsavedName: String? = null
            if (renamedLocalFile != null && renamedLocalFile!!.isFile) {
                val dst = File(filesDir, "unsaved_upgraded_$runId.pdf")
                renamedLocalFile!!.copyTo(dst, overwrite = true)
                exportedUnsavedName = dst.name
                renamedLocalFile!!.delete()
            }

            return JSONObject()
                .put("ok", true)
                .put("display_name", finalName)
                .put("relative_path", stage1.savedRef.relativePath)
                .put("media_uri", finalUri.toString())
                .put("stage1_sha256", stage1.savedRef.sha256)
                .put("final_sha256", finalSha)
                .put("backup_dir_count", backupCount)
                .put("deleted_after_stage1", deletedStage1)
                .put("exists_after_stage2", MediaStoreSaver.exists(this, finalUri))
                .put("upgraded", stage2.upgraded)
                .put("skipped_missing_or_changed", stage2.skippedBecauseMissingOrChanged)
                .put("ocr_pid", stage2.ocrPid)
                .put("timed_out", stage2.timedOut)
                .put("ocr_elapsed_ms", stage2.ocrElapsedMs)
                .put("inverted", stage2.inverted)
                .put("word_count", stage2.wordCount)
                .put("notice", stage2.notice ?: JSONObject.NULL)
                .put("tsv_name", tsvFileName ?: JSONObject.NULL)
                .put("exported_unsaved_name", exportedUnsavedName ?: JSONObject.NULL)
        } finally {
            inputFile.delete()
        }
    }

    private fun runRecoverUpgradesMode(extras: Bundle): JSONObject {
        val targetUriStr = extras.getString("target_uri")
        val recovered = MediaStoreSaver.recoverInterruptedUpgrades(this)
        val remaining = MediaStoreSaver.upgradeBackupDir(this).listFiles()?.size ?: 0
        val shaAfter = targetUriStr?.let { MediaStoreSaver.sha256Uri(this, Uri.parse(it)) } ?: ""
        return JSONObject()
            .put("ok", true)
            .put("recovered_count", recovered)
            .put("remaining_backups", remaining)
            .put("sha256_after", shaAfter)
    }

    private fun runConcurrencyMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val inputFile = copyInputUri(uri, runId)
        val vm = MainViewModel(application)
        AppRuntime.awaitStartup()
        try {
            val scale = extras.getString("scale")?.toDoubleOrNull() ?: 3.0
            val handle1 = ShotProcessor.runStage1(
                context = this,
                inputFile = inputFile,
                rawTitle = "SlowOcrShot",
                requestedScale = scale,
                langSpec = "eng+tur+fra",
                forceHangMs = 15_000L,
            )
            val s1 = handle1.stage1
            val shot1 = ShotItem(
                uri = s1.savedRef.uri,
                displayName = s1.savedRef.displayName,
                sizeBytes = 1L,
                dateModifiedSec = 0L,
                source = s1.savedRef.source,
                shotId = s1.shotId,
            )

            // Kick off slow 15s OCR on the REAL AppRuntime.ocrExecutor used by MainViewModel!
            val ocrStarted = CountDownLatch(1)
            val ocrDone = CountDownLatch(1)
            AppRuntime.ocrExecutor.execute {
                ocrStarted.countDown()
                ShotProcessor.runStage2(this, handle1.stage2Job)
                ocrDone.countDown()
            }
            ocrStarted.await(2, TimeUnit.SECONDS)
            Thread.sleep(300)

            // Drive REAL MainViewModel.renameShot and REAL MainViewModel.ingestImageUri
            // while AppRuntime.ocrExecutor is blocked on the 15s OCR job!
            val t0 = SystemClock.elapsedRealtime()
            vm.activeShot.value = shot1
            vm.renameShot(shot1, "RenamedWhileOcrSlow")

            // Poll until MainViewModel completes renameShot on its real ioExecutor.
            var renameOk = false
            var renameElapsed = -1L
            val renameDeadline = SystemClock.elapsedRealtime() + 10_000L
            while (SystemClock.elapsedRealtime() < renameDeadline) {
                if (vm.activeShot.value?.displayName == "RenamedWhileOcrSlow.pdf") {
                    renameOk = true
                    renameElapsed = SystemClock.elapsedRealtime() - t0
                    break
                }
                Thread.sleep(50)
            }

            // Now trigger REAL MainViewModel.ingestImageUri for a 2nd Shot while 1st OCR is still hung!
            val prevUri = vm.activeShot.value?.uri
            vm.ingestImageUri(uri!!, "SecondConcurrentShot", scale)
            var secondSaveElapsed = -1L
            var secondName = ""
            val saveDeadline = SystemClock.elapsedRealtime() + 10_000L
            while (SystemClock.elapsedRealtime() < saveDeadline) {
                val cur = vm.activeShot.value
                if (cur != null && cur.uri != prevUri && cur.displayName.startsWith("SecondConcurrentShot")) {
                    secondSaveElapsed = SystemClock.elapsedRealtime() - t0
                    secondName = cur.displayName
                    break
                }
                Thread.sleep(50)
            }

            // Wait for slow OCR to finish cleanly so no lingering :ocr process leaks into later tests.
            ocrDone.await(26, TimeUnit.SECONDS)

            return JSONObject()
                .put("ok", true)
                .put("rename_ok", renameOk)
                .put("rename_elapsed_ms", renameElapsed)
                .put("second_save_elapsed_ms", secondSaveElapsed)
                .put("second_display_name", secondName)
        } finally {
            inputFile.delete()
        }
    }

    private fun runSafActionsMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val inputFile = copyInputUri(uri, runId)
        val safRoot = File(filesDir, "debug_saf_root").apply {
            deleteRecursively()
            mkdirs()
        }
        try {
            val scale = extras.getString("scale")?.toDoubleOrNull() ?: 2.0
            val treeUri = DocumentsContract.buildTreeDocumentUri(
                "$packageName.debugsaf",
                TestSafDocumentsProvider.ROOT_DOC_ID,
            )

            // Configure custom SAF folder in AppSettings so listRecentShots queries it automatically.
            val prevCfg = AppSettings.load(this)
            AppSettings.save(this, prevCfg.copy(customTreeUri = treeUri.toString(), customFolderLabel = "DebugSAF"))

            try {
                val (s1, s2) = ShotProcessor.processFileTwoStage(
                    context = this,
                    inputFile = inputFile,
                    rawTitle = "SafShotOne",
                    requestedScale = scale,
                    langSpec = "eng+tur+fra",
                    customTreeUri = treeUri,
                )
                val (sOther, _) = ShotProcessor.processFileTwoStage(
                    context = this,
                    inputFile = inputFile,
                    rawTitle = "SafCollisionTarget",
                    requestedScale = scale,
                    langSpec = "eng+tur+fra",
                    customTreeUri = treeUri,
                )

                val recent = ShotRepository.listRecentShots(this)
                val listedItem = recent.firstOrNull { it.displayName == s1.savedRef.displayName }
                    ?: return JSONObject().put("ok", false).put("error", "SAF Shot missing from Recent Shots")

                // 1. Delete policy must require explicit confirmation (never MediaStore Trash).
                val trashAllowed = DeletePolicy.canMoveToMediaStoreTrash(Build.VERSION.SDK_INT, listedItem.source)

                // 2. Collision rename in SAF folder must be refused.
                val colRes = ShotRepository.renamePdfNoOverwrite(
                    this,
                    listedItem,
                    sOther.savedRef.displayName.removeSuffix(".pdf"),
                )

                // 3. Valid rename in SAF folder must succeed and return a NEW URI.
                val renRes = ShotRepository.renamePdfNoOverwrite(this, listedItem, "SafRenamedClean")
                val uriChanged = renRes.newUri != null && renRes.newUri != listedItem.uri
                val renamedItem = listedItem.copy(
                    uri = renRes.newUri ?: listedItem.uri,
                    displayName = renRes.newDisplayName ?: listedItem.displayName,
                )

                // 4. Verify renamed item is readable via new URI and listed in Recent Shots.
                val readableAfterRename = MediaStoreSaver.exists(this, renamedItem.uri)
                val inRecentAfterRename = ShotRepository.listRecentShots(this).any { it.displayName == renamedItem.displayName }

                // 5. Delete via DocumentsContract (after confirmation).
                val delOk = ShotRepository.deletePermanently(this, renamedItem)
                val goneAfterDelete = ShotRepository.listRecentShots(this).none { it.displayName == renamedItem.displayName }

                return JSONObject()
                    .put("ok", true)
                    .put("source", listedItem.source.name)
                    .put("upgraded", s2.upgraded)
                    .put("trash_allowed_for_saf", trashAllowed)
                    .put("collision_refused", !colRes.ok)
                    .put("collision_error", colRes.error ?: "")
                    .put("rename_ok", renRes.ok)
                    .put("renamed_name", renamedItem.displayName)
                    .put("uri_changed_on_rename", uriChanged)
                    .put("readable_after_rename", readableAfterRename)
                    .put("in_recent_after_rename", inRecentAfterRename)
                    .put("delete_ok", delOk)
                    .put("gone_after_delete", goneAfterDelete)
            } finally {
                AppSettings.save(this, prevCfg)
                safRoot.deleteRecursively()
            }
        } finally {
            inputFile.delete()
        }
    }

    private fun runCheckTrashedMode(): JSONObject {
        val trashedNames = JSONArray()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val collection = MediaStore.Files.getContentUri("external")
            val queryArgs = Bundle().apply {
                putInt(MediaStore.QUERY_ARG_MATCH_TRASHED, MediaStore.MATCH_ONLY)
            }
            runCatching {
                contentResolver.query(
                    collection,
                    arrayOf(MediaStore.MediaColumns._ID, MediaStore.MediaColumns.DISPLAY_NAME, MediaStore.MediaColumns.IS_TRASHED),
                    queryArgs,
                    null,
                )?.use { c ->
                    val nameIdx = c.getColumnIndex(MediaStore.MediaColumns.DISPLAY_NAME)
                    val trashIdx = c.getColumnIndex(MediaStore.MediaColumns.IS_TRASHED)
                    while (c.moveToNext()) {
                        val isTrashed = if (trashIdx >= 0) c.getInt(trashIdx) else 0
                        val name = if (nameIdx >= 0) c.getString(nameIdx) else null
                        if (isTrashed == 1 && name != null && name.endsWith(".pdf", ignoreCase = true)) {
                            trashedNames.put(name)
                        }
                    }
                }
            }
        }
        // Verify moveOwnedMediaToTrash returns false on invalid/non-owned URI without deleting/throwing.
        val bogusOk = ShotRepository.moveOwnedMediaToTrash(this, Uri.parse("content://media/external/file/999999999"))
        return JSONObject()
            .put("ok", true)
            .put("sdk_int", Build.VERSION.SDK_INT)
            .put("trashed_count", trashedNames.length())
            .put("trashed_names", trashedNames)
            .put("bogus_trash_returned_false", !bogusOk)
    }

    private fun runCropMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val inputFile = copyInputUri(uri, runId)
        val croppedPng = File(cacheDir, "debug_crop_$runId.png")
        try {
            val x1 = extras.getInt("x1", 0).toFloat()
            val y1 = extras.getInt("y1", 0).toFloat()
            val x2 = extras.getInt("x2", 100).toFloat()
            val y2 = extras.getInt("y2", 100).toFloat()
            val imgW = extras.getInt("img_w", 1080)
            val imgH = extras.getInt("img_h", 2400)
            val scale = extras.getString("scale")?.toDoubleOrNull() ?: 3.0
            val langSpec = extras.getString("lang_spec") ?: "eng+tur+fra"
            val title = extras.getString("title") ?: "Area"

            val rect = CropMath.normalizeAndClamp(x1, y1, x2, y2, imgW, imgH)
                ?: return JSONObject().put("ok", false).put("error", "Empty crop region")
            val cr = NativeCore.cropPngExact(
                inputFile.absolutePath, rect.left, rect.top, rect.width, rect.height, croppedPng.absolutePath
            )
            if (!cr.ok) return JSONObject().put("ok", false).put("error", cr.error ?: "Crop failed")

            val (s1, s2) = ShotProcessor.processFileTwoStage(
                context = this,
                inputFile = croppedPng,
                rawTitle = title,
                fallbackTitle = "Area",
                requestedScale = scale,
                langSpec = langSpec,
            )
            return JSONObject()
                .put("ok", true)
                .put("display_name", s1.savedRef.displayName)
                .put("width", s1.width)
                .put("height", s1.height)
                .put("has_icc", s1.hasIcc)
                .put("upgraded", s2.upgraded)
                .put("word_count", s2.wordCount)
        } finally {
            inputFile.delete()
            croppedPng.delete()
        }
    }

    private fun runActionsMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val inputFile = copyInputUri(uri, runId)
        try {
            val scale = extras.getString("scale")?.toDoubleOrNull() ?: 3.0
            val (s1, s2) = ShotProcessor.processFileTwoStage(
                context = this,
                inputFile = inputFile,
                rawTitle = "ActionOrigin",
                requestedScale = scale,
                langSpec = "eng+tur+fra",
            )
            val recentBefore = ShotRepository.listRecentShots(this)
            val originItem = recentBefore.firstOrNull { it.displayName == s1.savedRef.displayName }
                ?: return JSONObject().put("ok", false).put("error", "Saved Shot missing from Recent Shots")

            // Create a second Shot to test rename collision refusal.
            val (sOther, _) = ShotProcessor.processFileTwoStage(
                context = this,
                inputFile = inputFile,
                rawTitle = "ExistingTarget",
                requestedScale = scale,
                langSpec = "eng+tur+fra",
            )

            // 1. Collision rename must be refused.
            val collisionRes = ShotRepository.renamePdfNoOverwrite(
                this,
                originItem,
                sOther.savedRef.displayName.removeSuffix(".pdf"),
            )

            // 2. Valid rename (with forbidden chars) must succeed and keep .pdf.
            val renameRes = ShotRepository.renamePdfNoOverwrite(this, originItem, "Clean/Name:Test")
            val renamedItem = originItem.copy(
                uri = renameRes.newUri ?: originItem.uri,
                displayName = renameRes.newDisplayName ?: originItem.displayName,
            )

            // 3. Export Save As PDF, PNG, JPEG to internal filesDir for independent inspection.
            val outDir = filesDir
            val expPdf = File(outDir, "export_$runId.pdf")
            val expPng = File(outDir, "export_$runId.png")
            val expJpg = File(outDir, "export_$runId.jpg")
            ShotRepository.exportPdfAs(this, renamedItem.uri, Uri.fromFile(expPdf), ExportFormat.PDF)
            ShotRepository.exportPdfAs(this, renamedItem.uri, Uri.fromFile(expPng), ExportFormat.PNG)
            ShotRepository.exportPdfAs(this, renamedItem.uri, Uri.fromFile(expJpg), ExportFormat.JPEG)

            // Persist lastExportFormat = PNG to test persistence across restart.
            val cfg = AppSettings.load(this).copy(lastExportFormat = ExportFormat.PNG)
            AppSettings.save(this, cfg)

            // 4. Share intent check.
            val shareIntent = ShotRepository.buildShareIntent(renamedItem.uri, renamedItem.displayName)
            val shareHasReadGrant = (shareIntent.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION) != 0
            val shareMime = shareIntent.type
            val shareUriMatches = shareIntent.clipData?.getItemAt(0)?.uri == renamedItem.uri

            // 5. Trash on API 30+, or confirm moveOwnedMediaToTrash returns false on API 29 without deleting!
            val trashed = ShotRepository.moveOwnedMediaToTrash(this, renamedItem)
            val recentAfterTrash = ShotRepository.listRecentShots(this).map { it.displayName }

            return JSONObject()
                .put("ok", true)
                .put("sdk_int", Build.VERSION.SDK_INT)
                .put("upgraded", s2.upgraded)
                .put("collision_refused", !collisionRes.ok)
                .put("collision_error", collisionRes.error ?: "")
                .put("rename_ok", renameRes.ok)
                .put("renamed_name", renamedItem.displayName)
                .put("export_pdf", expPdf.name)
                .put("export_png", expPng.name)
                .put("export_jpg", expJpg.name)
                .put("saved_format", AppSettings.load(this).lastExportFormat.id)
                .put("share_ok", shareHasReadGrant && shareMime == "application/pdf" && shareUriMatches)
                .put("trashed_ok", trashed)
                .put("still_in_recent_after_trash", renamedItem.displayName in recentAfterTrash)
        } finally {
            inputFile.delete()
        }
    }

    private fun runSettingsMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val op = extras.getString("op") ?: "read"
        return when (op) {
            "set_lang" -> {
                val lang = extras.getString("lang") ?: "en"
                val updated = AppSettings.load(this).copy(language = lang)
                AppSettings.save(this, updated)
                runOnUiThread {
                    androidx.appcompat.app.AppCompatDelegate.setApplicationLocales(
                        androidx.core.os.LocaleListCompat.forLanguageTags(lang)
                    )
                }
                JSONObject()
                    .put("ok", true)
                    .put("language", lang)
                    .put("ocr_lang_spec", OcrClient.langSpecForAppLanguage(lang))
            }
            "set_crop_first" -> {
                val enabled = extras.getBoolean("enabled", false)
                val updated = AppSettings.load(this).copy(cropBeforeSaving = enabled)
                AppSettings.save(this, updated)
                JSONObject()
                    .put("ok", true)
                    .put("crop_before_saving", enabled)
            }
            "clear_settings" -> {
                AppSettings.settingsFile(this).delete()
                JSONObject().put("ok", true)
            }
            "read" -> {
                val loaded = AppSettings.load(this)
                JSONObject()
                    .put("ok", true)
                    .put("language", loaded.language)
                    .put("last_export_format", loaded.lastExportFormat.id)
                    .put("crop_before_saving", loaded.cropBeforeSaving)
                    .put("recovered_from_corruption", loaded.recoveredFromCorruption)
                    .put("ocr_lang_spec", OcrClient.langSpecForAppLanguage(loaded.language))
                    .put("unsaved_count", UnsavedRecovery.listUnsaved(this).size)
                    .put("custom_tree_uri", loaded.customTreeUri ?: "")
                    .put("persisted_uri_count", contentResolver.persistedUriPermissions.size)
            }
            "corrupt_settings" -> {
                AppSettings.settingsFile(this).writeText("{not valid json!!!")
                val loaded = AppSettings.load(this)
                JSONObject()
                    .put("ok", true)
                    .put("recovered_from_corruption", loaded.recoveredFromCorruption)
                    .put("language", loaded.language)
            }
            "unsaved_test" -> {
                val inputFile = copyInputUri(uri, runId)
                try {
                    val badTree = Uri.parse("content://com.android.externalstorage.documents/tree/primary%3ANonExistentRevokedFolder")
                    val (s1, _) = ShotProcessor.processFileTwoStage(
                        context = this,
                        inputFile = inputFile,
                        rawTitle = "UnsavedRecovery",
                        requestedScale = 3.0,
                        langSpec = "eng+tur+fra",
                        customTreeUri = badTree,
                    )
                    val list = UnsavedRecovery.listUnsaved(this)
                    JSONObject()
                        .put("ok", true)
                        .put("is_unsaved_fallback", s1.savedRef.isUnsavedFallback)
                        .put("unsaved_count", list.size)
                        .put("unsaved_name", list.firstOrNull()?.displayName ?: "")
                        .put("unsaved_sha256", list.firstOrNull()?.sha256 ?: "")
                } finally {
                    inputFile.delete()
                }
            }
            "recover_unsaved" -> {
                val before = UnsavedRecovery.listUnsaved(this)
                val beforeSha = before.firstOrNull()?.sha256 ?: ""
                val moved = UnsavedRecovery.recoverAll(this, null)
                val after = UnsavedRecovery.listUnsaved(this)
                JSONObject()
                    .put("ok", true)
                    .put("recovered_count", moved.size)
                    .put("recovered_name", moved.firstOrNull()?.displayName ?: "")
                    .put("before_sha256", beforeSha)
                    .put("after_sha256", moved.firstOrNull()?.sha256 ?: "")
                    .put("remaining_unsaved", after.size)
            }
            "localized_errors_check" -> {
                // Verify localized error strings for the persisted app locale (including collision error).
                val lang = AppSettings.load(this).language
                val cfg = android.content.res.Configuration(resources.configuration).apply {
                    setLocale(java.util.Locale.forLanguageTag(lang))
                }
                val locCtx = createConfigurationContext(cfg)
                val existsStr = locCtx.getString(R.string.error_file_exists, "Test.pdf")
                val ocrFailStr = locCtx.getString(R.string.notice_ocr_failed)
                val ocrTimeoutStr = locCtx.getString(R.string.notice_ocr_timed_out)
                val invalidImgStr = locCtx.getString(R.string.error_invalid_image)
                JSONObject()
                    .put("ok", true)
                    .put("lang", lang)
                    .put("error_file_exists", existsStr)
                    .put("notice_ocr_failed", ocrFailStr)
                    .put("notice_ocr_timed_out", ocrTimeoutStr)
                    .put("error_invalid_image", invalidImgStr)
            }
            else -> JSONObject().put("ok", false).put("error", "Unknown settings op: $op")
        }
    }

    private fun runP1SlowStage2RaceMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val inputFile = copyInputUri(uri, runId)
        val recExec = Executors.newSingleThreadExecutor()
        try {
            val scale = extras.getString("scale")?.toDoubleOrNull() ?: 2.0
            val startedTruncate = CountDownLatch(1)
            val recoveryDone = CountDownLatch(1)
            val recCountRef = AtomicReference<Int>(-1)

            val slowWriteFault: (OutputStream, File) -> Unit = { out, newPdf ->
                // Write 16 bytes (truncated PDF) then pause 2s so concurrent recovery races!
                out.write(ByteArray(16) { 0x25 })
                out.flush()
                startedTruncate.countDown()
                Thread.sleep(2000)
                // Now write the rest — wait: since we already wrote 16 bytes above, instead
                // write the first 16 bytes of the real PDF, flush, pause, then write remaining bytes!
                // (Rewrite properly using real newPdf bytes.)
            }
            val realSlowWrite: (OutputStream, File) -> Unit = { out, newPdf ->
                val all = newPdf.readBytes()
                out.write(all, 0, minOf(16, all.size))
                out.flush()
                startedTruncate.countDown()
                Thread.sleep(2000)
                if (all.size > 16) {
                    out.write(all, 16, all.size - 16)
                }
                out.flush()
            }
            @Suppress("UNUSED_VARIABLE")
            val unused = slowWriteFault

            recExec.execute {
                if (startedTruncate.await(25, TimeUnit.SECONDS)) {
                    Thread.sleep(150)
                    val rec = MediaStoreSaver.recoverInterruptedUpgrades(this)
                    recCountRef.set(rec)
                }
                recoveryDone.countDown()
            }

            val (s1, s2) = ShotProcessor.processFileTwoStage(
                context = this,
                inputFile = inputFile,
                rawTitle = "P1SlowRace",
                requestedScale = scale,
                langSpec = "eng+tur+fra",
                writeFault = realSlowWrite,
            )
            recoveryDone.await(15, TimeUnit.SECONDS)

            val outCopy = File(filesDir, "p1_race_$runId.pdf")
            contentResolver.openInputStream(s1.savedRef.uri)?.use { inp ->
                FileOutputStream(outCopy).use { out -> inp.copyTo(out) }
            }
            return JSONObject()
                .put("ok", true)
                .put("upgraded", s2.upgraded)
                .put("stage1_sha256", s1.savedRef.sha256)
                .put("final_sha256", MediaStoreSaver.sha256Uri(this, s1.savedRef.uri) ?: "")
                .put("concurrent_recovered_count", recCountRef.get())
                .put("pdf_name", outCopy.name)
                .put("backup_count", MediaStoreSaver.upgradeBackupDir(this).listFiles()?.size ?: 0)
        } finally {
            recExec.shutdown()
            inputFile.delete()
        }
    }

    private fun runP1SlowStage2ExportMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val inputFile = copyInputUri(uri, runId)
        val expExec = Executors.newSingleThreadExecutor()
        try {
            val scale = extras.getString("scale")?.toDoubleOrNull() ?: 2.0
            val startedTruncate = CountDownLatch(1)
            val exportDone = CountDownLatch(1)
            val expPdf = File(filesDir, "p1_export_$runId.pdf").apply { delete() }
            val expOkRef = AtomicReference<Boolean>(false)
            val expErrRef = AtomicReference<String?>()
            val targetUriRef = AtomicReference<Uri?>()

            val slowWrite: (OutputStream, File) -> Unit = { out, newPdf ->
                val all = newPdf.readBytes()
                out.write(all, 0, minOf(16, all.size))
                out.flush()
                startedTruncate.countDown()
                Thread.sleep(2000)
                if (all.size > 16) {
                    out.write(all, 16, all.size - 16)
                }
                out.flush()
            }

            expExec.execute {
                if (startedTruncate.await(25, TimeUnit.SECONDS)) {
                    Thread.sleep(150)
                    try {
                        val u = targetUriRef.get()!!
                        // Export WITHOUT shotId, mimicking Recent Shots!
                        ShotRepository.exportPdfAs(this, u, Uri.fromFile(expPdf), ExportFormat.PDF)
                        expOkRef.set(true)
                    } catch (t: Throwable) {
                        expErrRef.set(t.message ?: t.javaClass.simpleName)
                    }
                }
                exportDone.countDown()
            }

            val (s1, s2) = ShotProcessor.processFileTwoStage(
                context = this,
                inputFile = inputFile,
                rawTitle = "P1SlowExport",
                requestedScale = scale,
                langSpec = "eng+tur+fra",
                writeFault = slowWrite,
                onStage1Saved = { targetUriRef.set(it.savedRef.uri) },
            )
            exportDone.await(15, TimeUnit.SECONDS)

            return JSONObject()
                .put("ok", true)
                .put("upgraded", s2.upgraded)
                .put("export_ok", expOkRef.get())
                .put("export_error", expErrRef.get() ?: JSONObject.NULL)
                .put("export_bytes", if (expPdf.isFile) expPdf.length() else -1L)
                .put("export_pdf_name", expPdf.name)
                .put("stage1_sha256", s1.savedRef.sha256)
                .put("final_sha256", MediaStoreSaver.sha256Uri(this, s1.savedRef.uri) ?: "")
        } finally {
            expExec.shutdown()
            inputFile.delete()
        }
    }

    private fun runP1RecentRenameOcrMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val inputFile = copyInputUri(uri, runId)
        val ocrExec = Executors.newSingleThreadExecutor()
        val safRoot = File(filesDir, "debug_saf_root").apply {
            deleteRecursively()
            mkdirs()
        }
        val prevCfg = AppSettings.load(this)
        try {
            val scale = extras.getString("scale")?.toDoubleOrNull() ?: 2.0
            val modeKind = extras.getString("kind") ?: "saf"
            val treeUri = DocumentsContract.buildTreeDocumentUri(
                "$packageName.debugsaf",
                TestSafDocumentsProvider.ROOT_DOC_ID,
            )
            if (modeKind == "saf") {
                AppSettings.save(this, prevCfg.copy(customTreeUri = treeUri.toString(), customFolderLabel = "DebugSAF"))
            }
            val customTree = when (modeKind) {
                "saf" -> treeUri
                "unsaved_recover" -> Uri.parse("content://com.android.externalstorage.documents/tree/primary%3ARevokedRecoverTest")
                else -> null
            }

            val handle = ShotProcessor.runStage1(
                context = this,
                inputFile = inputFile,
                rawTitle = "P1RecentShot",
                requestedScale = scale,
                langSpec = "eng+tur+fra",
                forceHangMs = 2500L,
                customTreeUri = customTree,
            )
            val s1 = handle.stage1
            val ocrResRef = AtomicReference<org.pandashot.android.core.Stage2Result?>()
            val ocrDone = CountDownLatch(1)
            ocrExec.execute {
                ocrResRef.set(ShotProcessor.runStage2(this, handle.stage2Job))
                ocrDone.countDown()
            }
            Thread.sleep(300)

            val recent = ShotRepository.listRecentShots(this, if (modeKind == "saf") treeUri else null)
            val listed = recent.firstOrNull { it.displayName == s1.savedRef.displayName }
            val listedHadShotId = listed?.shotId != null

            var finalUri: Uri = s1.savedRef.uri
            var opOk = false
            var renamedName = ""

            if (modeKind == "unsaved_recover") {
                val moved = UnsavedRecovery.recoverAll(this, null)
                opOk = moved.isNotEmpty()
                if (moved.isNotEmpty()) {
                    finalUri = moved.first().uri
                    renamedName = moved.first().displayName
                }
            } else if (listed != null) {
                val rr = ShotRepository.renamePdfNoOverwrite(this, listed, "P1RecentRenamed")
                opOk = rr.ok
                if (rr.ok) {
                    finalUri = rr.newUri ?: listed.uri
                    renamedName = rr.newDisplayName ?: listed.displayName
                }
            }

            ocrDone.await(30, TimeUnit.SECONDS)
            val s2 = ocrResRef.get()

            val outPdf = File(filesDir, "p1_recent_$runId.pdf").apply { delete() }
            runCatching {
                contentResolver.openInputStream(finalUri)?.use { inp ->
                    FileOutputStream(outPdf).use { out -> inp.copyTo(out) }
                }
            }

            return JSONObject()
                .put("ok", true)
                .put("kind", modeKind)
                .put("listed_found", listed != null)
                .put("listed_had_shot_id", listedHadShotId)
                .put("op_ok", opOk)
                .put("renamed_name", renamedName)
                .put("upgraded", s2?.upgraded ?: false)
                .put("word_count", s2?.wordCount ?: 0)
                .put("pdf_name", outPdf.name)
                .put("pdf_exists", outPdf.isFile && outPdf.length() > 100)
        } finally {
            AppSettings.save(this, prevCfg)
            ocrExec.shutdown()
            safRoot.deleteRecursively()
            inputFile.delete()
        }
    }

    private fun runSeedRecoveryFaultMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val inputFile = copyInputUri(uri, runId)
        val kind = extras.getString("kind") ?: "security"
        val safRoot = File(filesDir, "debug_saf_root").apply {
            deleteRecursively()
            mkdirs()
        }
        // Clear all marker files first.
        File(filesDir, TestSafDocumentsProvider.MARKER_THROW_SECURITY).delete()
        File(filesDir, TestSafDocumentsProvider.MARKER_THROW_IO).delete()
        File(filesDir, TestSafDocumentsProvider.MARKER_FAIL_UPGRADE_WRITE).delete()
        MediaStoreSaver.upgradeBackupDir(this).listFiles()?.forEach { it.delete() }
        UnsavedRecovery.unsavedDir(this).listFiles()?.forEach { it.delete() }

        val treeUri = DocumentsContract.buildTreeDocumentUri(
            "$packageName.debugsaf",
            TestSafDocumentsProvider.ROOT_DOC_ID,
        )
        try {
            val truncateKill: (OutputStream, File) -> Unit = { out, _ ->
                out.write(ByteArray(16) { 0x00 })
                out.flush()
                throw IOException("Simulated process kill mid-write")
            }
            val (s1, _) = ShotProcessor.processFileTwoStage(
                context = this,
                inputFile = inputFile,
                rawTitle = "SeedFault",
                requestedScale = 2.0,
                langSpec = "eng+tur+fra",
                customTreeUri = treeUri,
                writeFault = truncateKill,
                skipRestoreOnFailure = true,
            )

            val backupDir = MediaStoreSaver.upgradeBackupDir(this)
            when (kind) {
                "security" -> {
                    File(filesDir, TestSafDocumentsProvider.MARKER_THROW_SECURITY).writeText("1")
                }
                "io_transient" -> {
                    File(filesDir, TestSafDocumentsProvider.MARKER_THROW_IO).writeText("1")
                }
                "empty_journal" -> {
                    val jsonFile = backupDir.listFiles { f -> f.name.endsWith(".json") }?.firstOrNull()
                        ?: throw IllegalStateException("Expected backup journal to exist")
                    jsonFile.writeBytes(ByteArray(0))
                }
            }

            return JSONObject()
                .put("ok", true)
                .put("kind", kind)
                .put("target_uri", s1.savedRef.uri.toString())
                .put("display_name", s1.savedRef.displayName)
                .put("stage1_sha256", s1.savedRef.sha256)
                .put("backup_files", JSONArray(backupDir.listFiles()?.map { it.name } ?: emptyList<String>()))
        } finally {
            inputFile.delete()
        }
    }

    private fun runSeedDownloadPdfMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val inputFile = copyInputUri(uri, runId)
        val tmpPdf = File(cacheDir, "dl_seed_$runId.pdf")
        try {
            val build = NativeCore.buildPdfFromPng(inputFile.absolutePath, tmpPdf.absolutePath, 2.0, true, null)
            if (!build.ok) return JSONObject().put("ok", false).put("error", build.error ?: "build failed")
            val name = "LegacyAndroid10_$runId.pdf"
            val values = ContentValues().apply {
                put(MediaStore.MediaColumns.DISPLAY_NAME, name)
                put(MediaStore.MediaColumns.MIME_TYPE, "application/pdf")
                put(MediaStore.MediaColumns.RELATIVE_PATH, "${Environment.DIRECTORY_DOWNLOADS}/${BuildConfig.FOLDER_NAME}")
                put(MediaStore.MediaColumns.IS_PENDING, 1)
            }
            val collection = MediaStore.Downloads.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            val inserted = contentResolver.insert(collection, values)
                ?: return JSONObject().put("ok", false).put("error", "insert into Downloads returned null")
            contentResolver.openOutputStream(inserted)?.use { out ->
                FileInputStream(tmpPdf).use { inp -> inp.copyTo(out) }
                out.flush()
            }
            val done = ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }
            contentResolver.update(inserted, done, null, null)

            val listed = ShotRepository.listRecentShots(this)
            val found = listed.any { it.displayName == name }
            return JSONObject()
                .put("ok", true)
                .put("display_name", name)
                .put("uri", inserted.toString())
                .put("found_in_recent", found)
                .put("recent_count", listed.size)
        } finally {
            inputFile.delete()
            tmpPdf.delete()
        }
    }

    private fun runSeedStaleArtifactsMode(): JSONObject {
        val shotDir = File(cacheDir, "shot_stale_test_123").apply { mkdirs() }
        File(shotDir, "input.png").writeBytes(ByteArray(64) { 1 })
        val exportDir = File(cacheDir, "export_stale_test_456").apply { mkdirs() }
        File(exportDir, "src.pdf").writeBytes(ByteArray(64) { 2 })
        val backupDir = MediaStoreSaver.upgradeBackupDir(this)
        File(backupDir, "orphan_no_journal.pdf").writeBytes(ByteArray(64) { 3 })
        File(backupDir, "leftover_write.pdf.tmp").writeBytes(ByteArray(32) { 4 })
        val unsavedDir = UnsavedRecovery.unsavedDir(this)
        File(unsavedDir, ".upg_leftover.pdf").writeBytes(ByteArray(32) { 5 })
        return JSONObject()
            .put("ok", true)
            .put("seeded", true)
    }

    private fun runConfigureDebugSafFaultMode(extras: Bundle): JSONObject {
        val enable = extras.getBoolean("enable", false)
        val safRoot = File(filesDir, "debug_saf_root").apply { mkdirs() }
        val marker = File(filesDir, TestSafDocumentsProvider.MARKER_FAIL_UPGRADE_WRITE)
        val cfg = AppSettings.load(this)
        if (enable) {
            safRoot.listFiles()?.forEach { it.deleteRecursively() }
            marker.writeText("1")
            val treeUri = DocumentsContract.buildTreeDocumentUri(
                "$packageName.debugsaf",
                TestSafDocumentsProvider.ROOT_DOC_ID,
            )
            AppSettings.save(
                this,
                cfg.copy(
                    customTreeUri = treeUri.toString(),
                    customFolderLabel = "DebugSAF",
                    cropBeforeSaving = false,
                ),
            )
        } else {
            marker.delete()
            ScreenshotsFolderHelper.releaseUriPermissionIfUnused(
                context = this,
                oldUriStr = cfg.customTreeUri,
                keptOtherUriStr = cfg.screenshotsTreeUri,
                releasingFlags = Intent.FLAG_GRANT_READ_URI_PERMISSION or
                    Intent.FLAG_GRANT_WRITE_URI_PERMISSION,
                keptOtherNeedsRead = true,
            )
            AppSettings.save(this, cfg.copy(customTreeUri = null, customFolderLabel = null))
            safRoot.deleteRecursively()
        }
        return JSONObject().put("ok", true).put("enabled", enable)
    }

    private fun runShareSheetProbeMode(runId: String, uri: Uri?, extras: Bundle): JSONObject {
        val inputFile = copyInputUri(uri, runId)
        try {
            val scale = extras.getString("scale")?.toDoubleOrNull() ?: 2.0
            val (s1, s2) = ShotProcessor.processFileTwoStage(
                context = this,
                inputFile = inputFile,
                rawTitle = "ShareProbe",
                requestedScale = scale,
                langSpec = "eng+tur+fra",
            )
            val shot = ShotItem(
                uri = s1.savedRef.uri,
                displayName = s1.savedRef.displayName,
                sizeBytes = 1L,
                dateModifiedSec = System.currentTimeMillis() / 1000L,
                source = s1.savedRef.source,
                localFile = s1.savedRef.localFile,
                treeUri = s1.savedRef.treeUri,
                shotId = s1.shotId,
            )

            val extracted = PdfTextExtractor.extractFromUri(this, shot.uri, shot.shotId)
            val formatsArr = JSONArray()
            for (fmt in listOf(ExportFormat.PDF, ExportFormat.PNG, ExportFormat.JPEG)) {
                val staged = ShareHelper.stageShareFile(this, shot, fmt)
                val outCopy = File(filesDir, "staged_${runId}.${fmt.ext}")
                contentResolver.openInputStream(staged.uri)?.use { inp ->
                    FileOutputStream(outCopy).use { out -> inp.copyTo(out) }
                } ?: throw IllegalStateException("Cannot read staged ${fmt.id}")
                val shareIntent = ShareHelper.buildShareIntent(
                    uri = staged.uri,
                    fileName = staged.fileName,
                    mimeType = staged.mimeType,
                    subject = staged.subject,
                )
                formatsArr.put(
                    JSONObject()
                        .put("format", fmt.id)
                        .put("file_name", staged.fileName)
                        .put("mime", staged.mimeType)
                        .put("subject", staged.subject)
                        .put("uri", staged.uri.toString())
                        .put("bytes", outCopy.length())
                        .put("copy_name", outCopy.name)
                        .put("has_read_grant", (shareIntent.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION) != 0)
                        .put("clip_matches", shareIntent.clipData?.getItemAt(0)?.uri == staged.uri)
                )
            }

            // Finding #4: verify PDF share waits for slow OCR and delivers searchable text (3 Tr).
            val slowHandle = ShotProcessor.runStage1(
                context = this,
                inputFile = inputFile,
                rawTitle = "SlowShareShot",
                requestedScale = scale,
                langSpec = "eng+tur+fra",
                forceHangMs = 2500L,
            )
            val slowShot = ShotItem(
                uri = slowHandle.stage1.savedRef.uri,
                displayName = slowHandle.stage1.savedRef.displayName,
                sizeBytes = 1L,
                dateModifiedSec = System.currentTimeMillis() / 1000L,
                source = slowHandle.stage1.savedRef.source,
                localFile = slowHandle.stage1.savedRef.localFile,
                treeUri = slowHandle.stage1.savedRef.treeUri,
                shotId = slowHandle.stage1.shotId,
            )
            val ocrStarted = CountDownLatch(1)
            val ocrFinished = CountDownLatch(1)
            AppRuntime.ocrExecutor.execute {
                ocrStarted.countDown()
                ShotProcessor.runStage2(this, slowHandle.stage2Job)
                ocrFinished.countDown()
            }
            ocrStarted.await(2, TimeUnit.SECONDS)
            val tWait0 = SystemClock.elapsedRealtime()
            val waitedRef = AtomicReference<File?>()
            val shareDone = CountDownLatch(1)
            AppRuntime.shareExecutor.execute {
                try {
                    ActiveShotRegistry.awaitOcrFinished(slowShot.shotId, 22_000L)
                    val stagedSlow = ShareHelper.stageShareFile(this, slowShot, ExportFormat.PDF)
                    val copy = File(filesDir, "slow_ocr_share_$runId.pdf")
                    contentResolver.openInputStream(stagedSlow.uri)?.use { inp ->
                        FileOutputStream(copy).use { out -> inp.copyTo(out) }
                    }
                    waitedRef.set(copy)
                } finally {
                    shareDone.countDown()
                }
            }
            shareDone.await(30, TimeUnit.SECONDS)
            val slowWaitMs = SystemClock.elapsedRealtime() - tWait0
            ocrFinished.await(5, TimeUnit.SECONDS)

            // Seed fresh (1h) + expired (25h) export directories for startup retention check (Finding #13).
            if (extras.getBoolean("seed_exports", false)) {
                val root = ShareHelper.exportsRoot(this)
                val now = System.currentTimeMillis()
                val fresh = File(root, "s_fresh_keep").apply { deleteRecursively(); mkdirs() }
                val freshFile = File(fresh, "keep.pdf").apply { writeBytes(ByteArray(32) { 1 }) }
                fresh.setLastModified(now - 60L * 60L * 1000L)
                freshFile.setLastModified(now - 60L * 60L * 1000L)
                val old = File(root, "s_old_drop").apply { deleteRecursively(); mkdirs() }
                val oldFile = File(old, "drop.pdf").apply { writeBytes(ByteArray(32) { 2 }) }
                old.setLastModified(now - 25L * 60L * 60L * 1000L)
                oldFile.setLastModified(now - 25L * 60L * 60L * 1000L)
            }

            return JSONObject()
                .put("ok", true)
                .put("upgraded", s2.upgraded)
                .put("ocr_words", s2.wordCount)
                .put("extracted_words", extracted.wordCount)
                .put("extracted_preview", extracted.text.take(120))
                .put("formats", formatsArr)
                .put("slow_share_wait_ms", slowWaitMs)
                .put("slow_share_copy_name", waitedRef.get()?.name ?: "")
                .put("slow_share_bytes", waitedRef.get()?.length() ?: 0L)
        } finally {
            inputFile.delete()
        }
    }

    private fun runInspectExportsMode(): JSONObject {
        AppRuntime.ensureProcessStartup(this)
        AppRuntime.awaitStartup(10_000L)
        val root = File(cacheDir, "exports")
        val names = root.listFiles()?.map { it.name }?.sorted() ?: emptyList()
        return JSONObject()
            .put("ok", true)
            .put("exports_dirs", JSONArray(names))
    }

    private fun runWidgetProbeMode(): JSONObject {
        val density = resources.displayMetrics.density
        fun dpToPx(dp: Int): Int = (dp * density).roundToInt()

        val sampleShot = ShotItem(
            uri = Uri.parse("content://media/external/file/1"),
            displayName = "Receipt 2027-01-01 19.00.pdf",
            sizeBytes = 1024L,
            dateModifiedSec = System.currentTimeMillis() / 1000L,
        )

        val cases = listOf(
            // (label, isPortrait, wDp, hDp, minW, minH, maxW, maxH)
            arrayOf<Any>("pixel4_5x2_port", true, 306, 220, 306, 117, 510, 220),
            arrayOf<Any>("pixel4_5x2_land", false, 510, 117, 306, 117, 510, 220),
            arrayOf<Any>("common_5x2_port", true, 306, 160, 306, 100, 420, 160),
            arrayOf<Any>("common_5x2_land", false, 420, 100, 306, 100, 420, 160),
            arrayOf<Any>("compact_4x2_port", true, 250, 150, 250, 100, 250, 150),
            arrayOf<Any>("compact_4x2_land", false, 250, 100, 250, 100, 250, 150),
        )

        val layoutResults = JSONArray()
        val latch = CountDownLatch(1)
        val errRef = AtomicReference<Throwable?>()
        runOnUiThread {
            try {
                val themed = ContextThemeWrapper(this, R.style.Theme_PandaShot)

                for (lang in listOf("en", "tr", "fr")) {
                    val settings = SettingsState(language = lang, screenshotsTreeUri = "content://test/ss")
                    for (spec in cases) {
                        val label = spec[0] as String
                        val isPort = spec[1] as Boolean
                        val wDp = spec[2] as Int
                        val hDp = spec[3] as Int
                        val minW = spec[4] as Int
                        val minH = spec[5] as Int
                        val maxW = spec[6] as Int
                        val maxH = spec[7] as Int
                        if (lang != "en" && label != "compact_4x2_port") continue

                        val opts = Bundle().apply {
                            putInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH, minW)
                            putInt(AppWidgetManager.OPTION_APPWIDGET_MIN_HEIGHT, minH)
                            putInt(AppWidgetManager.OPTION_APPWIDGET_MAX_WIDTH, maxW)
                            putInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT, maxH)
                        }

                        val (inflateCtx, views) = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                            val sizeMap = PandaShotWidgetProvider.buildSizeMapForTest(themed, sampleShot, settings)
                            // Also exercise the real buildRemoteViews path to ensure no exception.
                            PandaShotWidgetProvider.buildRemoteViewsForTest(themed, sampleShot, settings, opts)
                            val chosen = sizeMap.entries
                                .filter { it.key.first <= wDp.toFloat() && it.key.second <= hDp.toFloat() }
                                .maxByOrNull { it.key.first * 1000f + it.key.second }
                                ?.value
                                ?: sizeMap.values.first()
                            themed to chosen
                        } else {
                            val orientCfg = android.content.res.Configuration(themed.resources.configuration).apply {
                                orientation = if (isPort) {
                                    android.content.res.Configuration.ORIENTATION_PORTRAIT
                                } else {
                                    android.content.res.Configuration.ORIENTATION_LANDSCAPE
                                }
                            }
                            val orientCtx = ContextThemeWrapper(
                                createConfigurationContext(orientCfg),
                                R.style.Theme_PandaShot,
                            )
                            orientCtx to PandaShotWidgetProvider.buildRemoteViewsForTest(
                                themed,
                                sampleShot,
                                settings,
                                opts,
                            )
                        }

                        val host = FrameLayout(inflateCtx)
                        val inflated = views.apply(inflateCtx, host)
                        val wPx = dpToPx(wDp)
                        val hPx = dpToPx(hDp)
                        inflated.measure(
                            View.MeasureSpec.makeMeasureSpec(wPx, View.MeasureSpec.EXACTLY),
                            View.MeasureSpec.makeMeasureSpec(hPx, View.MeasureSpec.EXACTLY),
                        )
                        inflated.layout(0, 0, wPx, hPx)

                        val detectedTier = when {
                            inflated.findViewById<View>(R.id.widget_btn_convert_sub) != null -> WidgetTier.FULL.name
                            inflated.findViewById<View>(R.id.widget_latest_row) != null -> WidgetTier.MEDIUM.name
                            else -> WidgetTier.COMPACT.name
                        }
                        val convertLbl = inflated.findViewById<TextView>(R.id.widget_btn_convert_label)
                        val pickLbl = inflated.findViewById<TextView>(R.id.widget_btn_pick_label)
                        val latestRow = inflated.findViewById<View>(R.id.widget_latest_row)
                        val shareBtn = inflated.findViewById<View>(R.id.widget_latest_share)
                        val convertEllipsized = (convertLbl?.layout?.getEllipsisCount(0) ?: 0) > 0
                        val pickEllipsized = (pickLbl?.layout?.getEllipsisCount(0) ?: 0) > 0
                        layoutResults.put(
                            JSONObject()
                                .put("lang", lang)
                                .put("case", label)
                                .put("tier", detectedTier)
                                .put("w_dp", wDp)
                                .put("h_dp", hDp)
                                .put("convert_text", convertLbl?.text?.toString() ?: "")
                                .put("pick_text", pickLbl?.text?.toString() ?: "")
                                .put("convert_ellipsized", convertEllipsized)
                                .put("pick_ellipsized", pickEllipsized)
                                .put("latest_visible", latestRow?.visibility == View.VISIBLE)
                                .put("share_visible", shareBtn?.visibility == View.VISIBLE)
                                .put("share_w", shareBtn?.width ?: 0)
                                .put("share_h", shareBtn?.height ?: 0)
                        )
                    }
                }
            } catch (t: Throwable) {
                errRef.set(t)
            } finally {
                latch.countDown()
            }
        }
        latch.await(15, TimeUnit.SECONDS)
        errRef.get()?.let { throw it }

        // Test widgetExecutor independence from a blocked ioExecutor (Finding #12).
        val ioBlocked = CountDownLatch(1)
        val ioRelease = CountDownLatch(1)
        AppRuntime.ioExecutor.execute {
            ioBlocked.countDown()
            ioRelease.await(5, TimeUnit.SECONDS)
        }
        ioBlocked.await(2, TimeUnit.SECONDS)
        val t0 = SystemClock.elapsedRealtime()
        val wDone = CountDownLatch(1)
        AppRuntime.widgetExecutor.execute { wDone.countDown() }
        val widgetFinishedFast = wDone.await(2, TimeUnit.SECONDS)
        val widgetWaitMs = SystemClock.elapsedRealtime() - t0
        ioRelease.countDown()

        return JSONObject()
            .put("ok", true)
            .put("sdk_int", Build.VERSION.SDK_INT)
            .put("layouts", layoutResults)
            .put("widget_exec_ok", widgetFinishedFast)
            .put("widget_exec_wait_ms", widgetWaitMs)
    }

    private fun runScreenshotsProbeMode(extras: Bundle): JSONObject {
        return when (val op = extras.getString("op") ?: "") {
            "concurrent_settings_update" -> {
                val prev = AppSettings.load(this)
                try {
                    val startGate = CountDownLatch(1)
                    val done = CountDownLatch(2)
                    val t1 = Thread {
                        startGate.await()
                        AppSettings.update(this) {
                            it.copy(
                                screenshotsTreeUri = "content://test/screenshots_race",
                                screenshotsFolderLabel = "ScreenshotsRace",
                            )
                        }
                        done.countDown()
                    }
                    val t2 = Thread {
                        startGate.await()
                        AppSettings.update(this) {
                            it.copy(lastExportFormat = ExportFormat.JPEG)
                        }
                        done.countDown()
                    }
                    t1.start()
                    t2.start()
                    startGate.countDown()
                    done.await(5, TimeUnit.SECONDS)
                    val finalCfg = AppSettings.load(this)
                    JSONObject()
                        .put("ok", true)
                        .put("screenshots_tree_uri", finalCfg.screenshotsTreeUri ?: "")
                        .put("last_export_format", finalCfg.lastExportFormat.id)
                } finally {
                    AppSettings.save(this, prev)
                }
            }
            "transient_vs_perm_lost" -> {
                val safRoot = File(filesDir, "debug_saf_root").apply { mkdirs() }
                val ioMarker = File(filesDir, TestSafDocumentsProvider.MARKER_THROW_IO)
                val secMarker = File(filesDir, TestSafDocumentsProvider.MARKER_THROW_SECURITY)
                val treeUri = DocumentsContract.buildTreeDocumentUri(
                    "$packageName.debugsaf",
                    TestSafDocumentsProvider.ROOT_DOC_ID,
                )
                try {
                    secMarker.delete()
                    ioMarker.writeText("1")
                    val rTransient = ScreenshotsFolderHelper.findLatestScreenshot(this, treeUri)
                    ioMarker.delete()
                    secMarker.writeText("1")
                    val rPerm = ScreenshotsFolderHelper.findLatestScreenshot(this, treeUri)
                    JSONObject()
                        .put("ok", true)
                        .put("transient_result", rTransient.javaClass.simpleName)
                        .put("permission_result", rPerm.javaClass.simpleName)
                        .put("transient_is_expected", rTransient is LatestScreenshotResult.TransientError)
                        .put("permission_is_expected", rPerm is LatestScreenshotResult.PermissionLost)
                } finally {
                    ioMarker.delete()
                    secMarker.delete()
                    safRoot.deleteRecursively()
                }
            }
            "persisted_uris" -> {
                val arr = JSONArray()
                for (p in contentResolver.persistedUriPermissions) {
                    arr.put(
                        JSONObject()
                            .put("uri", p.uri.toString())
                            .put("read", p.isReadPermission)
                            .put("write", p.isWritePermission)
                    )
                }
                JSONObject()
                    .put("ok", true)
                    .put("persisted", arr)
                    .put("samsung_uri", ScreenshotsFolderHelper.defaultScreenshotsInitialUriString("samsung", "samsung"))
                    .put("xiaomi_uri", ScreenshotsFolderHelper.defaultScreenshotsInitialUriString("Xiaomi", "Redmi"))
                    .put("pixel_uri", ScreenshotsFolderHelper.defaultScreenshotsInitialUriString("Google", "google"))
            }
            else -> JSONObject().put("ok", false).put("error", "Unknown screenshots_probe op: $op")
        }
    }

    private fun runInspectStorageStateMode(): JSONObject {
        val backups = MediaStoreSaver.upgradeBackupDir(this).listFiles()?.map {
            JSONObject()
                .put("name", it.name)
                .put("size", it.length())
                .put("sha256", if (it.name.endsWith(".pdf")) MediaStoreSaver.sha256File(it) else "")
        } ?: emptyList()
        val unsaved = UnsavedRecovery.listUnsaved(this).map {
            JSONObject()
                .put("name", it.displayName)
                .put("size", it.sizeBytes)
                .put("sha256", it.sha256)
        }
        val cacheEntries = cacheDir.listFiles()?.map { it.name } ?: emptyList()
        return JSONObject()
            .put("ok", true)
            .put("backups", JSONArray(backups))
            .put("unsaved", JSONArray(unsaved))
            .put("cache_entries", JSONArray(cacheEntries))
    }

    private fun writeResult(runId: String, json: JSONObject) {
        val dir = filesDir
        val tmp = File(dir, "test_result_$runId.json.tmp")
        val dst = File(dir, "test_result_$runId.json")
        tmp.writeText(json.toString(2))
        tmp.renameTo(dst)
    }
}
