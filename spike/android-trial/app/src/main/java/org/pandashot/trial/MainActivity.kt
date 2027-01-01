package org.pandashot.trial

import android.content.ComponentName
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.Message
import android.os.Messenger
import android.os.Process
import android.provider.MediaStore
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import org.json.JSONObject
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference

class MainActivity : ComponentActivity() {

    private val statusText = mutableStateOf("PandaShot Android Trial Ready")
    private val worker = Executors.newSingleThreadExecutor()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    Column(
                        modifier = Modifier.padding(24.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Text(
                            text = "PandaShot Trial",
                            style = MaterialTheme.typography.headlineMedium,
                        )
                        Text(
                            text = statusText.value,
                            style = MaterialTheme.typography.bodyLarge,
                        )
                    }
                }
            }
        }
        handleIncomingIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIncomingIntent(intent)
    }

    private fun handleIncomingIntent(intent: Intent?) {
        if (intent == null || intent.action != Intent.ACTION_SEND) return
        val streamUri: Uri? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
        } else {
            @Suppress("DEPRECATION")
            intent.getParcelableExtra(Intent.EXTRA_STREAM)
        }
        val runId = intent.getStringExtra("extra_run_id") ?: System.currentTimeMillis().toString()
        val langSpec = intent.getStringExtra("extra_lang") ?: "eng+tur+fra"
        val defaultScale = resources.displayMetrics.densityDpi.toDouble() / 72.0
        val scale = intent.getStringExtra("extra_scale")?.toDoubleOrNull()
            ?: intent.getFloatExtra("extra_scale", -1f).takeIf { it > 0f }?.toDouble()
            ?: intent.getDoubleExtra("extra_scale", defaultScale)
        val forceHangMs = intent.getLongExtra("extra_force_hang_ms", 0L)
        val skipOcr = intent.getBooleanExtra("extra_skip_ocr", false)

        if (streamUri == null) {
            writeResultJson(runId, JSONObject().put("ok", false).put("error", "Missing EXTRA_STREAM URI"))
            return
        }

        statusText.value = "Processing Shot $runId..."
        worker.execute {
            val result = processSharedImage(
                uri = streamUri,
                runId = runId,
                langSpec = langSpec,
                scale = scale,
                forceHangMs = forceHangMs,
                skipOcr = skipOcr,
            )
            writeResultJson(runId, result)
            runOnUiThread {
                statusText.value = if (result.optBoolean("ok")) {
                    "Saved ${result.optString("display_name")} (words=${result.optInt("word_count")}, timedOut=${result.optBoolean("timed_out")})"
                } else {
                    "Error: ${result.optString("error")}"
                }
            }
        }
    }

    private fun ensureTessdataExtracted(): File {
        val dstDir = File(filesDir, "tessdata")
        if (!dstDir.exists()) dstDir.mkdirs()
        val assetFiles = assets.list("tessdata") ?: emptyArray()
        for (name in assetFiles) {
            val outFile = File(dstDir, name)
            if (!outFile.isFile || outFile.length() == 0L) {
                val tmp = File(dstDir, "$name.tmp")
                assets.open("tessdata/$name").use { input ->
                    FileOutputStream(tmp).use { output -> input.copyTo(output) }
                }
                tmp.renameTo(outFile)
            }
        }
        return dstDir
    }

    private fun processSharedImage(
        uri: Uri,
        runId: String,
        langSpec: String,
        scale: Double,
        forceHangMs: Long,
        skipOcr: Boolean,
    ): JSONObject {
        val pngFile = File(cacheDir, "input_$runId.png")
        val stage1Pdf = File(cacheDir, "stage1_$runId.pdf")
        val stage2Pdf = File(cacheDir, "stage2_$runId.pdf")
        val tsvFile = File(cacheDir, "ocr_$runId.tsv")
        try {
            contentResolver.openInputStream(uri)?.use { input ->
                FileOutputStream(pngFile).use { output -> input.copyTo(output) }
            } ?: return JSONObject().put("ok", false).put("error", "Cannot open shared URI: $uri")

            val stage1Res = JSONObject(
                NativePdf.nativeBuildPdfFromPng(pngFile.absolutePath, stage1Pdf.absolutePath, scale, null)
            )
            if (!stage1Res.optBoolean("ok")) {
                return JSONObject().put("ok", false).put("error", "Stage1 PDF failed: ${stage1Res.optString("error")}")
            }

            var finalPdf = stage1Pdf
            var ocrPid = -1
            var timedOut = false
            var ocrElapsedMs = 0L
            var inverted = false
            var wordCount = 0
            var ocrError: String? = null

            if (!skipOcr) {
                val tessdataDir = ensureTessdataExtracted()
                val ocrOutcome = runIsolatedOcr(
                    pngPath = pngFile.absolutePath,
                    tessdataDir = tessdataDir.absolutePath,
                    langSpec = langSpec,
                    scale = scale,
                    tsvOutPath = tsvFile.absolutePath,
                    forceHangMs = forceHangMs,
                    timeoutMs = 20_000L,
                )
                ocrPid = ocrOutcome.ocrPid
                timedOut = ocrOutcome.timedOut
                ocrElapsedMs = ocrOutcome.elapsedMs
                inverted = ocrOutcome.inverted
                wordCount = ocrOutcome.wordCount
                ocrError = ocrOutcome.error

                if (!timedOut && ocrOutcome.ok && tsvFile.isFile) {
                    val stage2Res = JSONObject(
                        NativePdf.nativeBuildPdfFromPng(
                            pngFile.absolutePath,
                            stage2Pdf.absolutePath,
                            scale,
                            tsvFile.absolutePath,
                        )
                    )
                    if (stage2Res.optBoolean("ok")) {
                        finalPdf = stage2Pdf
                        wordCount = stage2Res.optInt("words", wordCount)
                    } else {
                        ocrError = "Stage2 PDF failed: ${stage2Res.optString("error")}"
                    }
                }
            }

            val requestedName = "PandaShot_Trial_${runId}.pdf"
            val (savedUri, actualDisplayName) = savePdfToDocuments(finalPdf, requestedName)
                ?: return JSONObject().put("ok", false).put("error", "Failed to save PDF to Documents/PandaShot")

            return JSONObject()
                .put("ok", true)
                .put("run_id", runId)
                .put("main_pid", Process.myPid())
                .put("ocr_pid", ocrPid)
                .put("timed_out", timedOut)
                .put("ocr_elapsed_ms", ocrElapsedMs)
                .put("inverted", inverted)
                .put("word_count", wordCount)
                .put("ocr_error", ocrError ?: JSONObject.NULL)
                .put("display_name", actualDisplayName)
                .put("media_uri", savedUri.toString())
                .put("pdf_rel_path", "Documents/PandaShot/$actualDisplayName")
                .put("width", stage1Res.optInt("width"))
                .put("height", stage1Res.optInt("height"))
                .put("has_icc", stage1Res.optBoolean("has_icc"))
        } catch (t: Throwable) {
            return JSONObject().put("ok", false).put("error", t.message ?: t.javaClass.simpleName)
        } finally {
            pngFile.delete()
            stage1Pdf.delete()
            stage2Pdf.delete()
            tsvFile.delete()
        }
    }

    private data class OcrOutcome(
        val ok: Boolean,
        val ocrPid: Int,
        val timedOut: Boolean,
        val elapsedMs: Long,
        val inverted: Boolean,
        val wordCount: Int,
        val error: String?,
    )

    private fun runIsolatedOcr(
        pngPath: String,
        tessdataDir: String,
        langSpec: String,
        scale: Double,
        tsvOutPath: String,
        forceHangMs: Long,
        timeoutMs: Long,
    ): OcrOutcome {
        val replyThread = HandlerThread("OcrReplyThread").apply { start() }
        val connectedLatch = CountDownLatch(1)
        val pidLatch = CountDownLatch(1)
        val doneLatch = CountDownLatch(1)
        val serviceMessengerRef = AtomicReference<Messenger?>()
        val ocrPidRef = AtomicInteger(-1)
        val resultJsonRef = AtomicReference<String?>()

        val replyMessenger = Messenger(object : Handler(replyThread.looper) {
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

        val connection = object : ServiceConnection {
            override fun onServiceConnected(name: ComponentName?, service: IBinder?) {
                serviceMessengerRef.set(Messenger(service))
                connectedLatch.countDown()
            }

            override fun onServiceDisconnected(name: ComponentName?) {
                doneLatch.countDown()
            }
        }

        val bindIntent = Intent(this, OcrService::class.java)
        val bound = bindService(bindIntent, connection, Context.BIND_AUTO_CREATE)
        if (!bound) {
            replyThread.quitSafely()
            return OcrOutcome(false, -1, false, 0L, false, 0, "Failed to bind OcrService")
        }

        try {
            if (!connectedLatch.await(5, TimeUnit.SECONDS)) {
                return OcrOutcome(false, -1, false, 0L, false, 0, "Timed out binding OcrService")
            }
            val remote = serviceMessengerRef.get()
                ?: return OcrOutcome(false, -1, false, 0L, false, 0, "Null OcrService messenger")

            val pidMsg = Message.obtain(null, OcrService.MSG_GET_PID).apply {
                replyTo = replyMessenger
            }
            remote.send(pidMsg)
            pidLatch.await(3, TimeUnit.SECONDS)

            val runMsg = Message.obtain(null, OcrService.MSG_RUN_OCR).apply {
                replyTo = replyMessenger
                data = Bundle().apply {
                    putString(OcrService.KEY_PNG_PATH, pngPath)
                    putString(OcrService.KEY_TESSDATA_DIR, tessdataDir)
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
                return OcrOutcome(false, pid, true, timeoutMs, false, 0, "OCR timed out after ${timeoutMs / 1000}s")
            }

            val rawJson = resultJsonRef.get()
                ?: return OcrOutcome(false, pid, false, 0L, false, 0, "OCR service disconnected before reply")
            val parsed = JSONObject(rawJson)
            return OcrOutcome(
                ok = parsed.optBoolean("ok"),
                ocrPid = pid,
                timedOut = false,
                elapsedMs = parsed.optLong("elapsed_ms", 0L),
                inverted = parsed.optBoolean("inverted", false),
                wordCount = parsed.optInt("word_count", 0),
                error = parsed.optString("error").takeIf { it.isNotEmpty() },
            )
        } finally {
            runCatching { unbindService(connection) }
            replyThread.quitSafely()
        }
    }

    private fun savePdfToDocuments(pdfFile: File, displayName: String): Pair<Uri, String>? {
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, displayName)
            put(MediaStore.MediaColumns.MIME_TYPE, "application/pdf")
            put(MediaStore.MediaColumns.RELATIVE_PATH, "${Environment.DIRECTORY_DOCUMENTS}/PandaShot")
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }
        val collection = MediaStore.Files.getContentUri("external")
        val uri = contentResolver.insert(collection, values) ?: return null
        try {
            contentResolver.openOutputStream(uri)?.use { out ->
                FileInputStream(pdfFile).use { input -> input.copyTo(out) }
            } ?: throw IllegalStateException("openOutputStream returned null")
            val done = ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }
            contentResolver.update(uri, done, null, null)
            var actualName = displayName
            contentResolver.query(
                uri,
                arrayOf(MediaStore.MediaColumns.DISPLAY_NAME),
                null,
                null,
                null,
            )?.use { cursor ->
                if (cursor.moveToFirst()) {
                    val idx = cursor.getColumnIndex(MediaStore.MediaColumns.DISPLAY_NAME)
                    if (idx >= 0) {
                        cursor.getString(idx)?.takeIf { it.isNotBlank() }?.let { actualName = it }
                    }
                }
            }
            return Pair(uri, actualName)
        } catch (t: Throwable) {
            contentResolver.delete(uri, null, null)
            throw t
        }
    }

    private fun writeResultJson(runId: String, json: JSONObject) {
        val dir = getExternalFilesDir(null) ?: filesDir
        val tmp = File(dir, "result_${runId}.json.tmp")
        val dst = File(dir, "result_${runId}.json")
        tmp.writeText(json.toString(2))
        tmp.renameTo(dst)
    }
}
