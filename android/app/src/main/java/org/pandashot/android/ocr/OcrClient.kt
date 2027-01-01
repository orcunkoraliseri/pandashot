package org.pandashot.android.ocr

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.Message
import android.os.Messenger
import android.os.Process
import android.os.SystemClock
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference

data class OcrOutcome(
    val ok: Boolean,
    val ocrPid: Int,
    val timedOut: Boolean,
    val elapsedMs: Long,
    val inverted: Boolean,
    val wordCount: Int,
    val error: String?,
)

object OcrClient {

    const val DEFAULT_TIMEOUT_MS = 20_000L

    fun langSpecForAppLanguage(langCode: String): String {
        return when (langCode.trim().lowercase().substringBefore('-').substringBefore('_')) {
            "tr" -> "tur+eng+fra"
            "fr" -> "fra+eng+tur"
            else -> "eng+tur+fra"
        }
    }

    fun ensureTessdataExtracted(context: Context): File {
        val dstDir = File(context.filesDir, "tessdata")
        if (!dstDir.exists()) dstDir.mkdirs()
        val assetFiles = context.assets.list("tessdata") ?: emptyArray()
        for (name in assetFiles) {
            if (!name.endsWith(".traineddata")) continue
            val outFile = File(dstDir, name)
            if (!outFile.isFile || outFile.length() == 0L) {
                val tmp = File(dstDir, "$name.tmp")
                context.assets.open("tessdata/$name").use { input ->
                    FileOutputStream(tmp).use { output -> input.copyTo(output) }
                }
                tmp.renameTo(outFile)
            }
        }
        return dstDir
    }

    fun recognizePng(
        context: Context,
        pngPath: String,
        tsvOutPath: String,
        langSpec: String,
        scale: Double,
        tessdataDirOverride: String? = null,
        forceHangMs: Long = 0L,
        timeoutMs: Long = DEFAULT_TIMEOUT_MS,
        killBeforeSend: Boolean = false,
    ): OcrOutcome = recognizeInternal(
        context = context,
        isRgb = false,
        inputPath = pngPath,
        width = 0,
        height = 0,
        tsvOutPath = tsvOutPath,
        langSpec = langSpec,
        scale = scale,
        tessdataDirOverride = tessdataDirOverride,
        forceHangMs = forceHangMs,
        timeoutMs = timeoutMs,
        killBeforeSend = killBeforeSend,
    )

    fun recognizeRgb(
        context: Context,
        rgbPath: String,
        width: Int,
        height: Int,
        tsvOutPath: String,
        langSpec: String,
        scale: Double,
        tessdataDirOverride: String? = null,
        forceHangMs: Long = 0L,
        timeoutMs: Long = DEFAULT_TIMEOUT_MS,
        killBeforeSend: Boolean = false,
    ): OcrOutcome = recognizeInternal(
        context = context,
        isRgb = true,
        inputPath = rgbPath,
        width = width,
        height = height,
        tsvOutPath = tsvOutPath,
        langSpec = langSpec,
        scale = scale,
        tessdataDirOverride = tessdataDirOverride,
        forceHangMs = forceHangMs,
        timeoutMs = timeoutMs,
        killBeforeSend = killBeforeSend,
    )

    private fun recognizeInternal(
        context: Context,
        isRgb: Boolean,
        inputPath: String,
        width: Int,
        height: Int,
        tsvOutPath: String,
        langSpec: String,
        scale: Double,
        tessdataDirOverride: String?,
        forceHangMs: Long,
        timeoutMs: Long,
        killBeforeSend: Boolean,
    ): OcrOutcome {
        val startMs = SystemClock.elapsedRealtime()
        val ocrPidRef = AtomicInteger(-1)
        val appCtx = context.applicationContext
        var replyThread: HandlerThread? = null
        var connection: ServiceConnection? = null
        var bound = false

        return try {
            val tessDir = tessdataDirOverride ?: ensureTessdataExtracted(context).absolutePath
            val thread = HandlerThread("OcrReplyThread").apply { start() }
            replyThread = thread

            val connectedLatch = CountDownLatch(1)
            val pidLatch = CountDownLatch(1)
            val doneLatch = CountDownLatch(1)
            val serviceMessengerRef = AtomicReference<Messenger?>()
            val resultJsonRef = AtomicReference<String?>()

            val replyMessenger = Messenger(object : Handler(thread.looper) {
                override fun handleMessage(msg: Message) {
                    when (msg.what) {
                        OcrService.MSG_PID_REPLY -> {
                            ocrPidRef.set(msg.data.getInt(OcrService.KEY_PID, -1))
                            pidLatch.countDown()
                        }
                        OcrService.MSG_OCR_DONE -> {
                            val pid = msg.data.getInt(OcrService.KEY_PID, -1)
                            if (pid > 0) ocrPidRef.set(pid)
                            resultJsonRef.set(msg.data.getString(OcrService.KEY_RESULT_JSON))
                            doneLatch.countDown()
                        }
                    }
                }
            })

            val conn = object : ServiceConnection {
                override fun onServiceConnected(name: ComponentName?, service: IBinder?) {
                    serviceMessengerRef.set(Messenger(service))
                    connectedLatch.countDown()
                }

                override fun onServiceDisconnected(name: ComponentName?) {
                    pidLatch.countDown()
                    doneLatch.countDown()
                }

                override fun onBindingDied(name: ComponentName?) {
                    connectedLatch.countDown()
                    pidLatch.countDown()
                    doneLatch.countDown()
                }

                override fun onNullBinding(name: ComponentName?) {
                    connectedLatch.countDown()
                    pidLatch.countDown()
                    doneLatch.countDown()
                }
            }
            connection = conn

            val bindIntent = Intent(appCtx, OcrService::class.java)
            bound = appCtx.bindService(bindIntent, conn, Context.BIND_AUTO_CREATE)
            if (!bound) {
                return OcrOutcome(
                    ok = false,
                    ocrPid = -1,
                    timedOut = false,
                    elapsedMs = SystemClock.elapsedRealtime() - startMs,
                    inverted = false,
                    wordCount = 0,
                    error = "Failed to bind OcrService",
                )
            }

            if (!connectedLatch.await(5, TimeUnit.SECONDS)) {
                return OcrOutcome(
                    ok = false,
                    ocrPid = -1,
                    timedOut = false,
                    elapsedMs = SystemClock.elapsedRealtime() - startMs,
                    inverted = false,
                    wordCount = 0,
                    error = "Timed out binding OcrService",
                )
            }
            val remote = serviceMessengerRef.get()
                ?: return OcrOutcome(
                    ok = false,
                    ocrPid = -1,
                    timedOut = false,
                    elapsedMs = SystemClock.elapsedRealtime() - startMs,
                    inverted = false,
                    wordCount = 0,
                    error = "Null OcrService messenger",
                )

            val pidMsg = Message.obtain(null, OcrService.MSG_GET_PID).apply {
                replyTo = replyMessenger
            }
            remote.send(pidMsg)
            pidLatch.await(3, TimeUnit.SECONDS)

            if (killBeforeSend) {
                val pidToKill = ocrPidRef.get()
                if (pidToKill > 0) {
                    Process.killProcess(pidToKill)
                    Thread.sleep(250)
                }
            }

            val runMsg = Message.obtain(
                null,
                if (isRgb) OcrService.MSG_RUN_OCR_RGB else OcrService.MSG_RUN_OCR_PNG,
            ).apply {
                replyTo = replyMessenger
                data = Bundle().apply {
                    putString(OcrService.KEY_INPUT_PATH, inputPath)
                    putInt(OcrService.KEY_WIDTH, width)
                    putInt(OcrService.KEY_HEIGHT, height)
                    putString(OcrService.KEY_TESSDATA_DIR, tessDir)
                    putString(OcrService.KEY_LANG_SPEC, langSpec)
                    putDouble(OcrService.KEY_SCALE, scale)
                    putString(OcrService.KEY_TSV_OUT_PATH, tsvOutPath)
                    putLong(OcrService.KEY_FORCE_HANG_MS, forceHangMs)
                }
            }
            remote.send(runMsg)

            val finished = doneLatch.await(timeoutMs, TimeUnit.MILLISECONDS)
            val pid = ocrPidRef.get()
            if (!finished) {
                if (pid > 0) {
                    Process.killProcess(pid)
                }
                return OcrOutcome(
                    ok = false,
                    ocrPid = pid,
                    timedOut = true,
                    elapsedMs = timeoutMs,
                    inverted = false,
                    wordCount = 0,
                    error = "Text recognition timed out after ${timeoutMs / 1000} seconds",
                )
            }

            val rawJson = resultJsonRef.get()
                ?: return OcrOutcome(
                    ok = false,
                    ocrPid = pid,
                    timedOut = false,
                    elapsedMs = SystemClock.elapsedRealtime() - startMs,
                    inverted = false,
                    wordCount = 0,
                    error = "OCR process stopped unexpectedly",
                )
            val parsed = JSONObject(rawJson)
            OcrOutcome(
                ok = parsed.optBoolean("ok", false),
                ocrPid = pid,
                timedOut = false,
                elapsedMs = parsed.optLong("elapsed_ms", 0L),
                inverted = parsed.optBoolean("inverted", false),
                wordCount = parsed.optInt("word_count", 0),
                error = parsed.optString("error").takeIf { it.isNotEmpty() && it != "null" },
            )
        } catch (t: Throwable) {
            OcrOutcome(
                ok = false,
                ocrPid = ocrPidRef.get(),
                timedOut = false,
                elapsedMs = SystemClock.elapsedRealtime() - startMs,
                inverted = false,
                wordCount = 0,
                error = t.message ?: t.javaClass.simpleName,
            )
        } finally {
            if (bound && connection != null) {
                runCatching { appCtx.unbindService(connection) }
            }
            replyThread?.quitSafely()
        }
    }
}
