package org.pandashot.android.core

import android.content.Context
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.util.Locale
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

enum class ExportFormat(val id: String, val mimeType: String, val ext: String) {
    PDF("pdf", "application/pdf", "pdf"),
    PNG("png", "image/png", "png"),
    JPEG("jpeg", "image/jpeg", "jpg");

    companion object {
        fun fromId(raw: String?): ExportFormat {
            return entries.firstOrNull { it.id.equals(raw?.trim(), ignoreCase = true) } ?: PDF
        }
    }
}

data class SettingsState(
    val language: String = "en",
    val cropBeforeSaving: Boolean = false,
    val lastExportFormat: ExportFormat = ExportFormat.PDF,
    val customTreeUri: String? = null,
    val customFolderLabel: String? = null,
    val screenshotsTreeUri: String? = null,
    val screenshotsFolderLabel: String? = null,
    val lastConvertedScreenshotKey: String? = null,
    val lastConvertedShotUri: String? = null,
    val recoveredFromCorruption: Boolean = false,
)

object AppSettings {

    private const val SETTINGS_FILE = "settings.json"
    private val SUPPORTED_LANGS = setOf("en", "tr", "fr")
    private val settingsLock = ReentrantLock()

    fun defaultLanguage(): String {
        val sys = Locale.getDefault().language.lowercase(Locale.US)
        return if (sys in SUPPORTED_LANGS) sys else "en"
    }

    fun settingsFile(context: Context): File = File(context.filesDir, SETTINGS_FILE)

    fun load(context: Context): SettingsState = settingsLock.withLock {
        loadUnlocked(context)
    }

    fun save(context: Context, state: SettingsState) = settingsLock.withLock {
        saveUnlocked(context, state)
    }

    /**
     * Atomically reloads the latest settings from disk, applies [transform], persists the result
     * with fsync + atomic rename, and returns it so multiple windows never overwrite each other.
     */
    fun update(context: Context, transform: (SettingsState) -> SettingsState): SettingsState =
        settingsLock.withLock {
            val current = loadUnlocked(context)
            val updated = transform(current).copy(recoveredFromCorruption = false)
            saveUnlocked(context, updated)
            updated
        }

    private fun loadUnlocked(context: Context): SettingsState {
        val file = settingsFile(context)
        if (!file.isFile) {
            return SettingsState(language = defaultLanguage())
        }
        return try {
            val j = JSONObject(file.readText(Charsets.UTF_8))
            val rawLang = j.optString("language", defaultLanguage()).trim().lowercase(Locale.US)
            val lang = if (rawLang in SUPPORTED_LANGS) rawLang else defaultLanguage()
            val cropFirst = j.optBoolean("crop_before_saving", false)
            val fmt = ExportFormat.fromId(j.optString("last_export_format", "pdf"))
            val tree = j.optString("custom_tree_uri", "").takeIf { it.isNotBlank() && it != "null" }
            val label = j.optString("custom_folder_label", "").takeIf { it.isNotBlank() && it != "null" }
            val ssTree = j.optString("screenshots_tree_uri", "").takeIf { it.isNotBlank() && it != "null" }
            val ssLabel = j.optString("screenshots_folder_label", "").takeIf { it.isNotBlank() && it != "null" }
            val lastConvKey = j.optString("last_converted_screenshot_key", "").takeIf { it.isNotBlank() && it != "null" }
            val lastConvUri = j.optString("last_converted_shot_uri", "").takeIf { it.isNotBlank() && it != "null" }
            SettingsState(
                language = lang,
                cropBeforeSaving = cropFirst,
                lastExportFormat = fmt,
                customTreeUri = tree,
                customFolderLabel = label,
                screenshotsTreeUri = ssTree,
                screenshotsFolderLabel = ssLabel,
                lastConvertedScreenshotKey = lastConvKey,
                lastConvertedShotUri = lastConvUri,
                recoveredFromCorruption = false,
            )
        } catch (_: Throwable) {
            val fallback = SettingsState(
                language = defaultLanguage(),
                recoveredFromCorruption = true,
            )
            saveUnlocked(context, fallback.copy(recoveredFromCorruption = false))
            fallback
        }
    }

    private fun saveUnlocked(context: Context, state: SettingsState) {
        val lang = if (state.language in SUPPORTED_LANGS) state.language else "en"
        val j = JSONObject()
            .put("language", lang)
            .put("crop_before_saving", state.cropBeforeSaving)
            .put("last_export_format", state.lastExportFormat.id)
            .put("custom_tree_uri", state.customTreeUri ?: JSONObject.NULL)
            .put("custom_folder_label", state.customFolderLabel ?: JSONObject.NULL)
            .put("screenshots_tree_uri", state.screenshotsTreeUri ?: JSONObject.NULL)
            .put("screenshots_folder_label", state.screenshotsFolderLabel ?: JSONObject.NULL)
            .put("last_converted_screenshot_key", state.lastConvertedScreenshotKey ?: JSONObject.NULL)
            .put("last_converted_shot_uri", state.lastConvertedShotUri ?: JSONObject.NULL)
        val file = settingsFile(context)
        val tmp = File(context.filesDir, "$SETTINGS_FILE.tmp")
        val bytes = j.toString(2).toByteArray(Charsets.UTF_8)
        FileOutputStream(tmp).use { out ->
            out.write(bytes)
            out.flush()
            out.fd.sync()
        }
        tmp.renameTo(file)
    }
}
