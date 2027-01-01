package org.pandashot.android.core

import android.content.Context
import android.net.Uri
import androidx.annotation.StringRes
import org.pandashot.android.R
import org.pandashot.android.ocr.OcrClient
import java.io.File
import java.io.OutputStream
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.locks.ReentrantLock

data class Stage1Result(
    val shotId: String,
    val savedRef: SavedPdfRef,
    val width: Int,
    val height: Int,
    val scale: Double,
    val hasIcc: Boolean,
)

data class Stage2Result(
    val upgraded: Boolean,
    val ocrPid: Int,
    val timedOut: Boolean,
    val ocrElapsedMs: Long,
    val inverted: Boolean,
    val wordCount: Int,
    val notice: String?,
    @StringRes val noticeRes: Int? = null,
    val skippedBecauseMissingOrChanged: Boolean = false,
    val tsvText: String? = null,
    val finalUri: Uri? = null,
)

data class PendingStage2Job(
    val shotId: String,
    val workDir: File,
    val isPng: Boolean,
    val inputCopyPath: String,
    val decodedRgbPath: String?,
    val width: Int,
    val height: Int,
    val iccBytes: ByteArray?,
    val scale: Double,
    val stage1Sha256: String,
    val langSpec: String,
    val tessdataDirOverride: String?,
    val forceHangMs: Long,
    val keepTsvInResult: Boolean,
)

data class Stage1Handle(
    val stage1: Stage1Result,
    val stage2Job: PendingStage2Job,
)

data class ActiveShotTarget(
    val uri: Uri,
    val source: ShotSource,
    val localFile: File? = null,
    val treeUri: Uri? = null,
    val displayName: String = "Shot.pdf",
    val deleted: Boolean = false,
    val ocrRunning: Boolean = true,
)

/**
 * Tracks active Shot targets (URI, localFile, deletion state, OCR running state) and provides
 * a per-Shot lock coordinating rename, delete/trash, export, crop, recovery, and Stage-2 OCR
 * upgrades without races or resurrection.
 */
object ActiveShotRegistry {
    private val targets = ConcurrentHashMap<String, ActiveShotTarget>()
    private val locks = ConcurrentHashMap<String, ReentrantLock>()
    private val ocrLatches = ConcurrentHashMap<String, CountDownLatch>()

    fun lockFor(shotId: String): ReentrantLock =
        locks.computeIfAbsent(shotId) { ReentrantLock() }

    fun shotIdForUri(uri: Uri?): String? {
        if (uri == null) return null
        val targetStr = uri.toString()
        for ((id, t) in targets.entries) {
            if (!t.deleted && t.uri.toString() == targetStr) {
                return id
            }
        }
        return null
    }

    fun shotIdForLocalFile(file: File?): String? {
        if (file == null) return null
        val canon = runCatching { file.canonicalPath }.getOrDefault(file.absolutePath)
        for ((id, t) in targets.entries) {
            val lf = t.localFile ?: continue
            val tCanon = runCatching { lf.canonicalPath }.getOrDefault(lf.absolutePath)
            if (!t.deleted && tCanon == canon) {
                return id
            }
        }
        return null
    }

    fun resolveShotId(shotId: String?, uri: Uri? = null, localFile: File? = null): String? =
        shotId ?: shotIdForUri(uri) ?: shotIdForLocalFile(localFile)

    fun <T> withShotLock(
        shotId: String?,
        uri: Uri? = null,
        localFile: File? = null,
        block: () -> T,
    ): T {
        val effectiveId = resolveShotId(shotId, uri, localFile) ?: return block()
        val lock = lockFor(effectiveId)
        lock.lock()
        return try {
            block()
        } finally {
            lock.unlock()
        }
    }

    fun register(shotId: String, target: ActiveShotTarget) {
        targets[shotId] = target
        if (target.ocrRunning) {
            ocrLatches[shotId] = CountDownLatch(1)
        } else {
            ocrLatches.remove(shotId)?.countDown()
        }
    }

    fun update(shotId: String, newUri: Uri, newLocalFile: File? = null, newDisplayName: String? = null) {
        targets.computeIfPresent(shotId) { _, cur ->
            cur.copy(
                uri = newUri,
                localFile = newLocalFile ?: cur.localFile,
                displayName = newDisplayName ?: cur.displayName,
            )
        }
    }

    /**
     * Updates an active Shot after [UnsavedRecovery.recoverAll] moves it from internal `unsaved/`
     * to MediaStore or SAF, explicitly clearing `localFile = null`.
     */
    fun updateRecovered(
        shotId: String,
        newUri: Uri,
        newSource: ShotSource,
        newTreeUri: Uri?,
        newDisplayName: String,
    ) {
        targets.computeIfPresent(shotId) { _, cur ->
            cur.copy(
                uri = newUri,
                source = newSource,
                localFile = null,
                treeUri = newTreeUri,
                displayName = newDisplayName,
            )
        }
    }

    fun isOcrRunning(shotId: String?): Boolean =
        shotId != null && targets[shotId]?.let { !it.deleted && it.ocrRunning } == true

    fun awaitOcrFinished(shotId: String?, timeoutMs: Long = 22_000L): Boolean {
        if (shotId == null) return true
        val latch = ocrLatches[shotId] ?: return true
        return latch.await(timeoutMs, TimeUnit.MILLISECONDS)
    }

    fun markDeleted(shotId: String?) {
        if (shotId == null) return
        targets.computeIfPresent(shotId) { _, cur -> cur.copy(deleted = true, ocrRunning = false) }
        ocrLatches.remove(shotId)?.countDown()
    }

    fun current(shotId: String): ActiveShotTarget? = targets[shotId]

    fun unregister(shotId: String) {
        targets.remove(shotId)
        ocrLatches.remove(shotId)?.countDown()
        val lock = locks[shotId]
        if (lock != null && !lock.isLocked && !lock.hasQueuedThreads()) {
            locks.remove(shotId, lock)
        }
    }
}

object ShotProcessor {

    /**
     * Stage 1: immediately decodes (if non-PNG), builds a fast lossless image-only PDF,
     * saves it to destination (MediaStore / SAF / unsaved fallback), copies the input into
     * a private Stage-2 workspace so the caller can clean up its staged file right away, and
     * returns a [Stage1Handle] whose [PendingStage2Job] can be dispatched onto a separate OCR queue.
     */
    fun runStage1(
        context: Context,
        inputFile: File,
        rawTitle: String,
        fallbackTitle: String = "Screen",
        timestamp: String = NamingHelper.formatLocalTimestamp(),
        requestedScale: Double,
        langSpec: String,
        tessdataDirOverride: String? = null,
        forceHangMs: Long = 0L,
        customTreeUri: Uri? = null,
        keepTsvInResult: Boolean = false,
    ): Stage1Handle {
        val shotId = UUID.randomUUID().toString()
        val workDir = File(context.cacheDir, "shot_$shotId").apply { mkdirs() }
        val stage1Pdf = File(workDir, "stage1.pdf")
        val rgbFile = File(workDir, "decoded.rgb")

        try {
            val isPng = ImageMetadata.isPng(inputFile)
            val inputCopy = File(workDir, if (isPng) "input.png" else "input.bin")
            val nonPng: DecodedNonPng? = if (isPng) {
                inputFile.copyTo(inputCopy, overwrite = true)
                null
            } else {
                ImageMetadata.decodeNonPngToRgbFile(inputFile, rgbFile)
            }

            val stage1Build = if (isPng) {
                NativeCore.buildPdfFromPng(
                    pngPath = inputCopy.absolutePath,
                    pdfOutPath = stage1Pdf.absolutePath,
                    requestedScale = requestedScale,
                    fast = true,
                    tsvPath = null,
                )
            } else {
                val dec = nonPng!!
                NativeCore.buildPdfFromRgb(
                    rgbPath = dec.rgbFile.absolutePath,
                    width = dec.width,
                    height = dec.height,
                    iccBytes = dec.iccBytes,
                    pdfOutPath = stage1Pdf.absolutePath,
                    requestedScale = requestedScale,
                    fast = true,
                    tsvPath = null,
                )
            }

            if (!stage1Build.ok) {
                val err = stage1Build.error ?: "Failed to build image PDF"
                if (err.contains("transparency", ignoreCase = true)) {
                    throw TransparentImageException()
                }
                throw IllegalStateException(err)
            }

            val savedRef = MediaStoreSaver.saveWithUnsavedFallback(
                context = context,
                pdfFile = stage1Pdf,
                rawTitle = rawTitle,
                fallbackTitle = fallbackTitle,
                timestamp = timestamp,
                customTreeUri = customTreeUri,
            )
            ActiveShotRegistry.register(
                shotId,
                ActiveShotTarget(
                    uri = savedRef.uri,
                    source = savedRef.source,
                    localFile = savedRef.localFile,
                    treeUri = savedRef.treeUri,
                    displayName = savedRef.displayName,
                    deleted = false,
                    ocrRunning = true,
                ),
            )

            val stage1 = Stage1Result(
                shotId = shotId,
                savedRef = savedRef,
                width = stage1Build.width,
                height = stage1Build.height,
                scale = stage1Build.scale,
                hasIcc = stage1Build.hasIcc,
            )
            val job = PendingStage2Job(
                shotId = shotId,
                workDir = workDir,
                isPng = isPng,
                inputCopyPath = inputCopy.absolutePath,
                decodedRgbPath = nonPng?.rgbFile?.absolutePath,
                width = stage1Build.width,
                height = stage1Build.height,
                iccBytes = nonPng?.iccBytes,
                scale = stage1Build.scale,
                stage1Sha256 = savedRef.sha256,
                langSpec = langSpec,
                tessdataDirOverride = tessdataDirOverride,
                forceHangMs = forceHangMs,
                keepTsvInResult = keepTsvInResult,
            )
            return Stage1Handle(stage1 = stage1, stage2Job = job)
        } catch (t: Throwable) {
            ActiveShotRegistry.unregister(shotId)
            workDir.deleteRecursively()
            throw t
        }
    }

    /**
     * Stage 2: runs isolated `:ocr` recognition and final searchable PDF build outside the
     * per-Shot lock, then acquires the per-Shot lock only for the crash-safe atomic upgrade
     * (following any rename to MediaStore/SAF/unsaved, and never resurrecting a deleted Shot).
     */
    fun runStage2(
        context: Context,
        job: PendingStage2Job,
        killOcrBeforeSend: Boolean = false,
        writeFault: ((OutputStream, File) -> Unit)? = null,
        skipRestoreOnFailure: Boolean = false,
    ): Stage2Result {
        val stage2Pdf = File(job.workDir, "stage2.pdf")
        val tsvFile = File(job.workDir, "ocr.tsv")
        try {
            val ocrOutcome = if (job.isPng) {
                OcrClient.recognizePng(
                    context = context,
                    pngPath = job.inputCopyPath,
                    tsvOutPath = tsvFile.absolutePath,
                    langSpec = job.langSpec,
                    scale = job.scale,
                    tessdataDirOverride = job.tessdataDirOverride,
                    forceHangMs = job.forceHangMs,
                    killBeforeSend = killOcrBeforeSend,
                )
            } else {
                OcrClient.recognizeRgb(
                    context = context,
                    rgbPath = job.decodedRgbPath!!,
                    width = job.width,
                    height = job.height,
                    tsvOutPath = tsvFile.absolutePath,
                    langSpec = job.langSpec,
                    scale = job.scale,
                    tessdataDirOverride = job.tessdataDirOverride,
                    forceHangMs = job.forceHangMs,
                    killBeforeSend = killOcrBeforeSend,
                )
            }

            if (!ocrOutcome.ok || ocrOutcome.timedOut || !tsvFile.isFile) {
                val resId = if (ocrOutcome.timedOut) {
                    R.string.notice_ocr_timed_out
                } else {
                    R.string.notice_ocr_failed
                }
                return Stage2Result(
                    upgraded = false,
                    ocrPid = ocrOutcome.ocrPid,
                    timedOut = ocrOutcome.timedOut,
                    ocrElapsedMs = ocrOutcome.elapsedMs,
                    inverted = ocrOutcome.inverted,
                    wordCount = 0,
                    notice = context.getString(resId),
                    noticeRes = resId,
                )
            }

            val tsvText = if (job.keepTsvInResult) tsvFile.readText() else null

            val stage2Build = if (job.isPng) {
                NativeCore.buildPdfFromPng(
                    pngPath = job.inputCopyPath,
                    pdfOutPath = stage2Pdf.absolutePath,
                    requestedScale = job.scale,
                    fast = false,
                    tsvPath = tsvFile.absolutePath,
                )
            } else {
                NativeCore.buildPdfFromRgb(
                    rgbPath = job.decodedRgbPath!!,
                    width = job.width,
                    height = job.height,
                    iccBytes = job.iccBytes,
                    pdfOutPath = stage2Pdf.absolutePath,
                    requestedScale = job.scale,
                    fast = false,
                    tsvPath = tsvFile.absolutePath,
                )
            }

            if (!stage2Build.ok) {
                val resId = R.string.notice_ocr_skipped_generic
                return Stage2Result(
                    upgraded = false,
                    ocrPid = ocrOutcome.ocrPid,
                    timedOut = false,
                    ocrElapsedMs = ocrOutcome.elapsedMs,
                    inverted = ocrOutcome.inverted,
                    wordCount = 0,
                    notice = context.getString(resId),
                    noticeRes = resId,
                    tsvText = tsvText,
                )
            }

            var resolvedFinalUri: Uri? = null
            val outcome = ActiveShotRegistry.withShotLock(job.shotId) {
                val target = ActiveShotRegistry.current(job.shotId)
                resolvedFinalUri = target?.uri
                if (target == null || target.deleted) {
                    UpgradeOutcome.SKIPPED_MISSING_OR_CHANGED
                } else {
                    MediaStoreSaver.upgradePdfIfUnchanged(
                        context = context,
                        uri = target.uri,
                        newPdfFile = stage2Pdf,
                        expectedSha256 = job.stage1Sha256,
                        localFile = target.localFile,
                        displayName = target.displayName,
                        writeFault = writeFault,
                        skipRestoreOnFailure = skipRestoreOnFailure,
                    )
                }
            }

            return when (outcome) {
                UpgradeOutcome.UPGRADED -> Stage2Result(
                    upgraded = true,
                    ocrPid = ocrOutcome.ocrPid,
                    timedOut = false,
                    ocrElapsedMs = ocrOutcome.elapsedMs,
                    inverted = ocrOutcome.inverted,
                    wordCount = stage2Build.words,
                    notice = null,
                    noticeRes = null,
                    skippedBecauseMissingOrChanged = false,
                    tsvText = tsvText,
                    finalUri = resolvedFinalUri,
                )
                UpgradeOutcome.SKIPPED_MISSING_OR_CHANGED -> Stage2Result(
                    upgraded = false,
                    ocrPid = ocrOutcome.ocrPid,
                    timedOut = false,
                    ocrElapsedMs = ocrOutcome.elapsedMs,
                    inverted = ocrOutcome.inverted,
                    wordCount = 0,
                    notice = null,
                    noticeRes = null,
                    skippedBecauseMissingOrChanged = true,
                    tsvText = tsvText,
                    finalUri = resolvedFinalUri,
                )
                UpgradeOutcome.WRITE_FAILED -> {
                    val resId = R.string.notice_ocr_save_failed
                    Stage2Result(
                        upgraded = false,
                        ocrPid = ocrOutcome.ocrPid,
                        timedOut = false,
                        ocrElapsedMs = ocrOutcome.elapsedMs,
                        inverted = ocrOutcome.inverted,
                        wordCount = 0,
                        notice = context.getString(resId),
                        noticeRes = resId,
                        skippedBecauseMissingOrChanged = false,
                        tsvText = tsvText,
                        finalUri = resolvedFinalUri,
                    )
                }
            }
        } catch (_: Throwable) {
            val resId = R.string.notice_ocr_failed
            return Stage2Result(
                upgraded = false,
                ocrPid = -1,
                timedOut = false,
                ocrElapsedMs = 0L,
                inverted = false,
                wordCount = 0,
                notice = context.getString(resId),
                noticeRes = resId,
            )
        } finally {
            ActiveShotRegistry.unregister(job.shotId)
            job.workDir.deleteRecursively()
        }
    }

    /**
     * Convenience synchronous wrapper running Stage 1 followed by [onStage1Saved] and Stage 2.
     */
    fun processFileTwoStage(
        context: Context,
        inputFile: File,
        rawTitle: String,
        fallbackTitle: String = "Screen",
        timestamp: String = NamingHelper.formatLocalTimestamp(),
        requestedScale: Double,
        langSpec: String,
        tessdataDirOverride: String? = null,
        forceHangMs: Long = 0L,
        customTreeUri: Uri? = null,
        keepTsvInResult: Boolean = false,
        killOcrBeforeSend: Boolean = false,
        writeFault: ((OutputStream, File) -> Unit)? = null,
        skipRestoreOnFailure: Boolean = false,
        onStage1Saved: (Stage1Result) -> Unit = {},
    ): Pair<Stage1Result, Stage2Result> {
        val handle = runStage1(
            context = context,
            inputFile = inputFile,
            rawTitle = rawTitle,
            fallbackTitle = fallbackTitle,
            timestamp = timestamp,
            requestedScale = requestedScale,
            langSpec = langSpec,
            tessdataDirOverride = tessdataDirOverride,
            forceHangMs = forceHangMs,
            customTreeUri = customTreeUri,
            keepTsvInResult = keepTsvInResult,
        )
        try {
            onStage1Saved(handle.stage1)
        } catch (t: Throwable) {
            ActiveShotRegistry.unregister(handle.stage1.shotId)
            handle.stage2Job.workDir.deleteRecursively()
            throw t
        }
        val stage2 = runStage2(
            context = context,
            job = handle.stage2Job,
            killOcrBeforeSend = killOcrBeforeSend,
            writeFault = writeFault,
            skipRestoreOnFailure = skipRestoreOnFailure,
        )
        return Pair(handle.stage1, stage2)
    }
}
