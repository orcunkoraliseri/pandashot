package org.pandashot.android.core

import android.content.Context
import android.net.Uri
import org.pandashot.android.ui.PreviewOcrState
import java.util.concurrent.CopyOnWriteArraySet
import java.util.concurrent.CountDownLatch
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

typealias OcrCompletionListener = (shotId: String, finalUri: Uri?, state: PreviewOcrState) -> Unit

/**
 * Process-scoped runtime for the main PandaShot process.
 *
 * Guarantees:
 * 1. UI/file I/O ([ioExecutor]) and slow 20-second OCR ([ocrExecutor]) run on separate
 *    single-thread FIFO queues shared across [MainViewModel] instances so leaving/reopening
 *    or opening a second task never cancels in-flight work or spawns concurrent Tesseract runs.
 * 2. Startup stale-artifact cleanup and [MediaStoreSaver.recoverInterruptedUpgrades] run
 *    EXACTLY ONCE per process at the head of [ioExecutor], strictly before any other work
 *    starts (and never in the isolated `:ocr` service process).
 * 3. Live Stage-2 OCR completion events fan out to any active [MainViewModel] showing that Shot.
 */
object AppRuntime {

    val ioExecutor: ExecutorService = Executors.newSingleThreadExecutor { runnable ->
        Thread(runnable, "pandashot-io").apply { isDaemon = true }
    }

    val ocrExecutor: ExecutorService = Executors.newSingleThreadExecutor { runnable ->
        Thread(runnable, "pandashot-ocr").apply { isDaemon = true }
    }

    private val startupQueued = AtomicBoolean(false)
    private val startupDone = CountDownLatch(1)
    private val ocrListeners = CopyOnWriteArraySet<OcrCompletionListener>()

    private val STALE_CACHE_FILE_PREFIXES = listOf(
        "crop_ready_",
        "crop_src_",
        "crop_rgb_",
        "cropped_",
        "ingest_",
    )

    private val STALE_CACHE_DIR_PREFIXES = listOf(
        "shot_",
        "export_",
    )

    fun ensureProcessStartup(context: Context) {
        val appCtx = context.applicationContext
        if (startupQueued.compareAndSet(false, true)) {
            ioExecutor.execute {
                try {
                    cleanStaleArtifacts(appCtx)
                    MediaStoreSaver.recoverInterruptedUpgrades(appCtx)
                } finally {
                    startupDone.countDown()
                }
            }
        }
    }

    fun awaitStartup(timeoutMs: Long = 10_000L): Boolean =
        startupDone.await(timeoutMs, TimeUnit.MILLISECONDS)

    fun addOcrListener(listener: OcrCompletionListener) {
        ocrListeners.add(listener)
    }

    fun removeOcrListener(listener: OcrCompletionListener) {
        ocrListeners.remove(listener)
    }

    fun notifyOcrFinished(shotId: String, finalUri: Uri?, state: PreviewOcrState) {
        for (listener in ocrListeners) {
            runCatching { listener(shotId, finalUri, state) }
        }
    }

    private fun cleanStaleArtifacts(context: Context) {
        context.cacheDir.listFiles()?.forEach { entry ->
            when {
                entry.isFile && STALE_CACHE_FILE_PREFIXES.any { entry.name.startsWith(it) } -> {
                    entry.delete()
                }
                entry.isDirectory && STALE_CACHE_DIR_PREFIXES.any { entry.name.startsWith(it) } -> {
                    entry.deleteRecursively()
                }
            }
        }
        UnsavedRecovery.cleanTempFiles(context)
    }
}
