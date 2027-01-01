package org.pandashot.android.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.os.Build
import android.os.Bundle
import android.util.SizeF
import android.view.View
import android.widget.RemoteViews
import org.pandashot.android.MainActivity
import org.pandashot.android.R
import org.pandashot.android.core.AppRuntime
import org.pandashot.android.core.AppSettings
import org.pandashot.android.core.SettingsState
import org.pandashot.android.core.ShotItem
import org.pandashot.android.core.ShotRepository
import java.util.Locale

enum class WidgetTier {
    COMPACT,
    MEDIUM,
    FULL,
}

class PandaShotWidgetProvider : AppWidgetProvider() {

    companion object {
        private const val REQ_HOME = 4101
        private const val REQ_CONVERT_LATEST = 4102
        private const val REQ_PICK_SHOT = 4103
        private const val REQ_OPEN_LATEST = 4104
        private const val REQ_SHARE_LATEST = 4105

        const val MEDIUM_MIN_HEIGHT_DP = 125f
        const val FULL_MIN_HEIGHT_DP = 215f

        @Volatile
        private var lastRenderKey: String? = null

        fun selectTierForHeight(heightDp: Float): WidgetTier = when {
            heightDp < MEDIUM_MIN_HEIGHT_DP -> WidgetTier.COMPACT
            heightDp < FULL_MIN_HEIGHT_DP -> WidgetTier.MEDIUM
            else -> WidgetTier.FULL
        }

        fun componentName(context: Context): ComponentName {
            return ComponentName(context, PandaShotWidgetProvider::class.java)
        }

        fun canRequestPin(context: Context): Boolean {
            return runCatching {
                AppWidgetManager.getInstance(context).isRequestPinAppWidgetSupported
            }.getOrDefault(false)
        }

        fun requestPinWidget(context: Context): Boolean {
            return runCatching {
                val manager = AppWidgetManager.getInstance(context)
                if (!manager.isRequestPinAppWidgetSupported) return false
                manager.requestPinAppWidget(componentName(context), null, null)
            }.getOrDefault(false)
        }

        fun requestUpdate(context: Context) {
            val appCtx = context.applicationContext
            val ids = runCatching {
                AppWidgetManager.getInstance(appCtx).getAppWidgetIds(componentName(appCtx))
            }.getOrNull() ?: return
            if (ids.isEmpty()) return

            lastRenderKey = null
            AppRuntime.widgetExecutor.execute {
                val settings = AppSettings.load(appCtx)
                val shots = ShotRepository.listRecentShots(appCtx)
                applyToWidgets(appCtx, AppWidgetManager.getInstance(appCtx), ids, shots, settings, force = true)
            }
        }

        fun updateWithShots(context: Context, shots: List<ShotItem>, settings: SettingsState) {
            val appCtx = context.applicationContext
            val manager = runCatching { AppWidgetManager.getInstance(appCtx) }.getOrNull() ?: return
            val ids = runCatching { manager.getAppWidgetIds(componentName(appCtx)) }.getOrNull() ?: return
            if (ids.isEmpty()) return
            applyToWidgets(appCtx, manager, ids, shots, settings, force = false)
        }

        private fun applyToWidgets(
            context: Context,
            manager: AppWidgetManager,
            appWidgetIds: IntArray,
            shots: List<ShotItem>,
            settings: SettingsState,
            force: Boolean,
        ) {
            val latest = shots.firstOrNull()
            val nightMask = context.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK
            val optionsById = appWidgetIds.associateWith { widgetId ->
                runCatching { manager.getAppWidgetOptions(widgetId) }.getOrNull()
            }
            val key = buildString {
                append(settings.language)
                append('|')
                append(settings.screenshotsTreeUri != null)
                append('|')
                append(nightMask)
                append('|')
                append(shots.size)
                append('|')
                append(latest?.uri?.toString().orEmpty())
                append('|')
                append(latest?.displayName.orEmpty())
                append('|')
                for (widgetId in appWidgetIds) {
                    val o = optionsById[widgetId]
                    append(widgetId)
                    append(':')
                    append(o?.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH, 0) ?: 0)
                    append('x')
                    append(o?.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_HEIGHT, 0) ?: 0)
                    append('/')
                    append(o?.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_WIDTH, 0) ?: 0)
                    append('x')
                    append(o?.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT, 0) ?: 0)
                    append(',')
                }
            }
            if (!force && key == lastRenderKey) return
            lastRenderKey = key

            for (widgetId in appWidgetIds) {
                val views = buildRemoteViews(context, latest, settings, optionsById[widgetId])
                runCatching { manager.updateAppWidget(widgetId, views) }
            }
        }

        private fun localizedContext(context: Context, langCode: String): Context {
            val locale = Locale(langCode)
            val config = Configuration(context.resources.configuration)
            config.setLocale(locale)
            return context.createConfigurationContext(config)
        }

        internal fun buildRemoteViewsForTest(
            context: Context,
            latest: ShotItem?,
            settings: SettingsState,
            options: Bundle?,
        ): RemoteViews = buildRemoteViews(context, latest, settings, options)

        internal fun buildSizeMapForTest(
            context: Context,
            latest: ShotItem?,
            settings: SettingsState,
        ): Map<Pair<Float, Float>, RemoteViews> {
            val loc = localizedContext(context, settings.language)
            val compact = buildTierViews(context, loc, latest, settings, WidgetTier.COMPACT)
            val medium = buildTierViews(context, loc, latest, settings, WidgetTier.MEDIUM)
            val full = buildTierViews(context, loc, latest, settings, WidgetTier.FULL)
            return linkedMapOf(
                (100f to 40f) to compact,
                (100f to MEDIUM_MIN_HEIGHT_DP) to medium,
                (100f to FULL_MIN_HEIGHT_DP) to full,
            )
        }

        private fun buildRemoteViews(
            context: Context,
            latest: ShotItem?,
            settings: SettingsState,
            options: Bundle?,
        ): RemoteViews {
            val loc = localizedContext(context, settings.language)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                val sizeMap = buildSizeMapForTest(context, latest, settings)
                    .mapKeys { SizeF(it.key.first, it.key.second) }
                return RemoteViews(sizeMap)
            }
            val landH = options?.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_HEIGHT, 0) ?: 0
            val portH = options?.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT, 0) ?: 0
            val resolvedLandH = if (landH > 0) landH else 100
            val resolvedPortH = if (portH > 0) portH else 160
            val landscapeViews = buildTierViews(
                context,
                loc,
                latest,
                settings,
                selectTierForHeight(resolvedLandH.toFloat()),
            )
            val portraitViews = buildTierViews(
                context,
                loc,
                latest,
                settings,
                selectTierForHeight(resolvedPortH.toFloat()),
            )
            return RemoteViews(landscapeViews, portraitViews)
        }

        private fun buildTierViews(
            context: Context,
            loc: Context,
            latest: ShotItem?,
            settings: SettingsState,
            tier: WidgetTier,
        ): RemoteViews {
            val layoutId = when (tier) {
                WidgetTier.COMPACT -> R.layout.widget_pandashot_compact
                WidgetTier.MEDIUM -> R.layout.widget_pandashot_medium
                WidgetTier.FULL -> R.layout.widget_pandashot
            }
            val views = RemoteViews(context.packageName, layoutId)

            views.setTextViewText(R.id.widget_title, loc.getString(R.string.app_name))
            val subtitleRes = if (settings.screenshotsTreeUri != null) {
                R.string.widget_subtitle_ready
            } else {
                R.string.widget_subtitle_offline
            }
            views.setTextViewText(R.id.widget_subtitle, loc.getString(subtitleRes))
            views.setTextViewText(R.id.widget_btn_convert_label, loc.getString(R.string.widget_action_convert_latest))
            views.setTextViewText(R.id.widget_btn_pick_label, loc.getString(R.string.widget_action_pick_shot))
            if (tier == WidgetTier.FULL) {
                views.setTextViewText(R.id.widget_btn_convert_sub, loc.getString(R.string.widget_action_convert_sub))
                views.setTextViewText(R.id.widget_btn_pick_sub, loc.getString(R.string.widget_action_pick_sub))
            }

            views.setOnClickPendingIntent(
                R.id.widget_header,
                activityPendingIntent(context, REQ_HOME, Intent(context, MainActivity::class.java)),
            )

            val convertIntent = Intent(context, MainActivity::class.java).apply {
                putExtra(MainActivity.EXTRA_WIDGET_ACTION, MainActivity.WIDGET_ACTION_CONVERT_LATEST)
            }
            views.setOnClickPendingIntent(
                R.id.widget_btn_convert,
                activityPendingIntent(context, REQ_CONVERT_LATEST, convertIntent),
            )

            val pickIntent = Intent(context, MainActivity::class.java).apply {
                putExtra(MainActivity.EXTRA_OPEN_PICKER, true)
            }
            views.setOnClickPendingIntent(
                R.id.widget_btn_pick,
                activityPendingIntent(context, REQ_PICK_SHOT, pickIntent),
            )

            if (tier != WidgetTier.COMPACT) {
                views.setViewVisibility(R.id.widget_latest_row, View.VISIBLE)
                if (latest != null) {
                    views.setTextViewText(R.id.widget_latest_label, loc.getString(R.string.widget_latest_label))
                    views.setTextViewText(R.id.widget_latest_name, latest.displayName)
                    views.setViewVisibility(R.id.widget_latest_share, View.VISIBLE)
                    views.setContentDescription(R.id.widget_latest_share, loc.getString(R.string.action_share))

                    val openIntent = Intent(context, MainActivity::class.java).apply {
                        putExtra(MainActivity.EXTRA_OPEN_SHOT_URI, latest.uri.toString())
                    }
                    views.setOnClickPendingIntent(
                        R.id.widget_latest_open_area,
                        activityPendingIntent(context, REQ_OPEN_LATEST, openIntent),
                    )

                    val shareIntent = Intent(context, MainActivity::class.java).apply {
                        putExtra(MainActivity.EXTRA_OPEN_SHOT_URI, latest.uri.toString())
                        putExtra(MainActivity.EXTRA_OPEN_SHOT_SHARE, true)
                    }
                    views.setOnClickPendingIntent(
                        R.id.widget_latest_share,
                        activityPendingIntent(context, REQ_SHARE_LATEST, shareIntent),
                    )
                } else {
                    views.setTextViewText(R.id.widget_latest_label, loc.getString(R.string.widget_latest_label))
                    views.setTextViewText(R.id.widget_latest_name, loc.getString(R.string.widget_empty_latest))
                    views.setViewVisibility(R.id.widget_latest_share, View.GONE)
                    views.setOnClickPendingIntent(
                        R.id.widget_latest_open_area,
                        activityPendingIntent(context, REQ_HOME, Intent(context, MainActivity::class.java)),
                    )
                }
            }

            return views
        }

        private fun activityPendingIntent(
            context: Context,
            requestCode: Int,
            intent: Intent,
        ): PendingIntent {
            intent.addFlags(
                Intent.FLAG_ACTIVITY_NEW_TASK or
                    Intent.FLAG_ACTIVITY_CLEAR_TOP or
                    Intent.FLAG_ACTIVITY_SINGLE_TOP
            )
            return PendingIntent.getActivity(
                context,
                requestCode,
                intent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
        }
    }

    override fun onUpdate(
        context: Context,
        appWidgetManager: AppWidgetManager,
        appWidgetIds: IntArray,
    ) {
        val pendingResult = goAsync()
        val appCtx = context.applicationContext
        AppRuntime.widgetExecutor.execute {
            try {
                val settings = AppSettings.load(appCtx)
                val shots = ShotRepository.listRecentShots(appCtx)
                applyToWidgets(appCtx, appWidgetManager, appWidgetIds, shots, settings, force = true)
            } finally {
                pendingResult.finish()
            }
        }
    }

    override fun onAppWidgetOptionsChanged(
        context: Context,
        appWidgetManager: AppWidgetManager,
        appWidgetId: Int,
        newOptions: Bundle,
    ) {
        val pendingResult = goAsync()
        val appCtx = context.applicationContext
        AppRuntime.widgetExecutor.execute {
            try {
                val settings = AppSettings.load(appCtx)
                val shots = ShotRepository.listRecentShots(appCtx)
                val views = buildRemoteViews(appCtx, shots.firstOrNull(), settings, newOptions)
                appWidgetManager.updateAppWidget(appWidgetId, views)
            } finally {
                pendingResult.finish()
            }
        }
    }
}
