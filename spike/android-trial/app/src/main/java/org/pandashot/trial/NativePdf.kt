package org.pandashot.trial

object NativePdf {
    init {
        System.loadLibrary("pandashot_core")
    }

    external fun nativeBuildPdfFromPng(
        pngPath: String,
        pdfOutPath: String,
        scale: Double,
        tsvPath: String?,
    ): String
}
