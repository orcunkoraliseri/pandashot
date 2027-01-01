package org.pandashot.android.ocr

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

    external fun nativeRecognizeRgb(
        rgbPath: String,
        width: Int,
        height: Int,
        tessdataDir: String,
        langSpec: String,
        scale: Double,
        tsvOutPath: String,
        forceHangMs: Long,
    ): String
}
