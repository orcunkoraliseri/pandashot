package org.pandashot.android.ocr

import android.app.Service
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.Message
import android.os.Messenger
import android.os.Process
import org.json.JSONObject

class OcrService : Service() {

    companion object {
        const val MSG_GET_PID = 1
        const val MSG_PID_REPLY = 2
        const val MSG_RUN_OCR_PNG = 3
        const val MSG_RUN_OCR_RGB = 4
        const val MSG_OCR_DONE = 5

        const val KEY_PID = "pid"
        const val KEY_INPUT_PATH = "input_path"
        const val KEY_WIDTH = "width"
        const val KEY_HEIGHT = "height"
        const val KEY_TESSDATA_DIR = "tessdata_dir"
        const val KEY_LANG_SPEC = "lang_spec"
        const val KEY_SCALE = "scale"
        const val KEY_TSV_OUT_PATH = "tsv_out_path"
        const val KEY_FORCE_HANG_MS = "force_hang_ms"
        const val KEY_RESULT_JSON = "result_json"
    }

    private val incomingHandler = object : Handler(Looper.getMainLooper()) {
        override fun handleMessage(msg: Message) {
            val replyTo = msg.replyTo ?: return
            when (msg.what) {
                MSG_GET_PID -> {
                    val reply = Message.obtain(null, MSG_PID_REPLY)
                    reply.data = Bundle().apply {
                        putInt(KEY_PID, Process.myPid())
                    }
                    runCatching { replyTo.send(reply) }
                }
                MSG_RUN_OCR_PNG, MSG_RUN_OCR_RGB -> {
                    val isRgb = (msg.what == MSG_RUN_OCR_RGB)
                    val data = Bundle(msg.data)
                    Thread {
                        val resultJson = try {
                            if (isRgb) {
                                NativeOcr.nativeRecognizeRgb(
                                    rgbPath = data.getString(KEY_INPUT_PATH).orEmpty(),
                                    width = data.getInt(KEY_WIDTH, 0),
                                    height = data.getInt(KEY_HEIGHT, 0),
                                    tessdataDir = data.getString(KEY_TESSDATA_DIR).orEmpty(),
                                    langSpec = data.getString(KEY_LANG_SPEC) ?: "eng+tur+fra",
                                    scale = data.getDouble(KEY_SCALE, 3.0),
                                    tsvOutPath = data.getString(KEY_TSV_OUT_PATH).orEmpty(),
                                    forceHangMs = data.getLong(KEY_FORCE_HANG_MS, 0L),
                                )
                            } else {
                                NativeOcr.nativeRecognizePng(
                                    pngPath = data.getString(KEY_INPUT_PATH).orEmpty(),
                                    tessdataDir = data.getString(KEY_TESSDATA_DIR).orEmpty(),
                                    langSpec = data.getString(KEY_LANG_SPEC) ?: "eng+tur+fra",
                                    scale = data.getDouble(KEY_SCALE, 3.0),
                                    tsvOutPath = data.getString(KEY_TSV_OUT_PATH).orEmpty(),
                                    forceHangMs = data.getLong(KEY_FORCE_HANG_MS, 0L),
                                )
                            }
                        } catch (t: Throwable) {
                            JSONObject()
                                .put("ok", false)
                                .put("error", t.message ?: t.javaClass.simpleName)
                                .toString()
                        }
                        val reply = Message.obtain(null, MSG_OCR_DONE)
                        reply.data = Bundle().apply {
                            putInt(KEY_PID, Process.myPid())
                            putString(KEY_RESULT_JSON, resultJson)
                        }
                        runCatching { replyTo.send(reply) }
                    }.start()
                }
                else -> super.handleMessage(msg)
            }
        }
    }

    private val messenger = Messenger(incomingHandler)

    override fun onBind(intent: Intent?): IBinder = messenger.binder
}
