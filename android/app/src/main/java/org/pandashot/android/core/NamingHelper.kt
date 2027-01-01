package org.pandashot.android.core

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object NamingHelper {

    fun formatLocalTimestamp(date: Date = Date()): String {
        val fmt = SimpleDateFormat("yyyy-MM-dd HH.mm", Locale.US)
        return fmt.format(date)
    }

    fun sanitizeTitle(rawTitle: String, fallback: String = "Screen"): String {
        return NativeCore.nativeSanitizeTitle(rawTitle, fallback)
    }

    fun buildPdfFilename(sanitizedTitle: String, timestamp: String, suffix: Int = 1): String {
        return NativeCore.nativeBuildPdfFilename(sanitizedTitle, timestamp, suffix.coerceAtLeast(1))
    }
}
