package org.pandashot.android.ui

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.SideEffect
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat

private val PandaLightColorScheme = lightColorScheme(
    primary = Color(0xFF1F5D46),
    onPrimary = Color(0xFFFFFFFF),
    primaryContainer = Color(0xFFD2EFE2),
    onPrimaryContainer = Color(0xFF0A2A1E),
    secondary = Color(0xFF455E54),
    onSecondary = Color(0xFFFFFFFF),
    secondaryContainer = Color(0xFFDDEAE3),
    onSecondaryContainer = Color(0xFF152922),
    tertiary = Color(0xFF3E5E72),
    onTertiary = Color(0xFFFFFFFF),
    tertiaryContainer = Color(0xFFD6EAF7),
    onTertiaryContainer = Color(0xFF122633),
    background = Color(0xFFF8FAF8),
    onBackground = Color(0xFF161A18),
    surface = Color(0xFFF8FAF8),
    onSurface = Color(0xFF161A18),
    surfaceVariant = Color(0xFFE6ECE8),
    onSurfaceVariant = Color(0xFF414A45),
    error = Color(0xFFBA1A1A),
    onError = Color(0xFFFFFFFF),
    errorContainer = Color(0xFFFFDAD6),
    onErrorContainer = Color(0xFF410002),
)

private val PandaDarkColorScheme = darkColorScheme(
    primary = Color(0xFF8CD5B5),
    onPrimary = Color(0xFF073827),
    primaryContainer = Color(0xFF174B38),
    onPrimaryContainer = Color(0xFFD2EFE2),
    secondary = Color(0xFFB3CCC0),
    onSecondary = Color(0xFF1E352C),
    secondaryContainer = Color(0xFF344B42),
    onSecondaryContainer = Color(0xFFDDEAE3),
    tertiary = Color(0xFFA9CBE0),
    onTertiary = Color(0xFF113345),
    tertiaryContainer = Color(0xFF284A5D),
    onTertiaryContainer = Color(0xFFD6EAF7),
    background = Color(0xFF111413),
    onBackground = Color(0xFFE2E6E3),
    surface = Color(0xFF111413),
    onSurface = Color(0xFFE2E6E3),
    surfaceVariant = Color(0xFF252B28),
    onSurfaceVariant = Color(0xFFBFC9C3),
    error = Color(0xFFFFB4AB),
    onError = Color(0xFF690005),
    errorContainer = Color(0xFF93000A),
    onErrorContainer = Color(0xFFFFDAD6),
)

private tailrec fun Context.findActivity(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.findActivity()
    else -> null
}

@Composable
fun PandaShotTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    val colorScheme = if (darkTheme) PandaDarkColorScheme else PandaLightColorScheme
    val view = LocalView.current
    if (!view.isInEditMode) {
        SideEffect {
            val window = view.context.findActivity()?.window
            if (window != null) {
                val controller = WindowCompat.getInsetsController(window, view)
                controller.isAppearanceLightStatusBars = !darkTheme
                controller.isAppearanceLightNavigationBars = !darkTheme
            }
        }
    }
    MaterialTheme(
        colorScheme = colorScheme,
        content = content,
    )
}
