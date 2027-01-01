package org.pandashot.android.core

import android.content.Context
import org.json.JSONObject
import java.io.File
import java.util.Locale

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
    val recoveredFromCorruption: Boolean = false,
)

object AppSettings {

    private const val SETTINGS_FILE = "settings.json"
    private val SUPPORTED_LANGS = setOf("en", "tr", "fr")

    fun defaultLanguage(): String {
        val sys = Locale.getDefault().language.lowercase(Locale.US)
        return if (sys in SUPPORTED_LANGS) sys else "en"
    }

    fun settingsFile(context: Context): File = File(context.filesDir, SETTINGS_FILE)

    fun load(context: Context): SettingsState {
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
            SettingsState(
                language = lang,
                cropBeforeSaving = cropFirst,
                lastExportFormat = fmt,
                customTreeUri = tree,
                customFolderLabel = label,
                recoveredFromCorruption = false,
            )
        } catch (_: Throwable) {
            val fallback = SettingsState(
                language = defaultLanguage(),
                recoveredFromCorruption = true,
            )
            save(context, fallback.copy(recoveredFromCorruption = false))
            fallback
        }
    }

    fun save(context: Context, state: SettingsState) {
        val lang = if (state.language in SUPPORTED_LANGS) state.language else "en"
        val j = JSONObject()
            .put("language", lang)
            .put("crop_before_saving", state.cropBeforeSaving)
            .put("last_export_format", state.lastExportFormat.id)
            .put("custom_tree_uri", state.customTreeUri ?: JSONObject.NULL)
            .put("custom_folder_label", state.customFolderLabel ?: JSONObject.NULL)
        val file = settingsFile(context)
        val tmp = File(context.filesDir, "$SETTINGS_FILE.tmp")
        tmp.writeText(j.toString(2), Charsets.UTF_8)
        tmp.renameTo(file)
    }
}
