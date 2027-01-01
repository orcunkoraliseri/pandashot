package org.pandashot.trial

object NativeOcr {
    init {
        System.loadLibrary("pandashot_ocr")
    }

    external fun nativeRecognizePng(
        pngPath: String,
        tessdataDir: String,
        langSpec: String,
        scale: Double,
        tsvOutPath: String,
        forceHangMs: Long,
    ): String
}
