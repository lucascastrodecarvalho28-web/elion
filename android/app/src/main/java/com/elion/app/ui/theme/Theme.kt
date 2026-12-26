package com.elion.app.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val ElionLightColors = lightColorScheme(
    primary = Color(0xFF1E4E79),
    onPrimary = Color(0xFFFFFFFF),
    primaryContainer = Color(0xFFD7E7F7),
    onPrimaryContainer = Color(0xFF0F2D4A),
    secondary = Color(0xFF4A6075),
    onSecondary = Color(0xFFFFFFFF),
    tertiary = Color(0xFF2E6F5E),
    onTertiary = Color(0xFFFFFFFF),
    background = Color(0xFFF8F9FB),
    onBackground = Color(0xFF161B22),
    surface = Color(0xFFFFFFFF),
    onSurface = Color(0xFF161B22),
    surfaceVariant = Color(0xFFEAEFF4),
    onSurfaceVariant = Color(0xFF2F3A46),
    error = Color(0xFFB3261E),
    onError = Color(0xFFFFFFFF),
    errorContainer = Color(0xFFF9DEDC),
    onErrorContainer = Color(0xFF410E0B),
    outline = Color(0xFF74818F),
)

private val ElionDarkColors = darkColorScheme(
    primary = Color(0xFF9EC5EA),
    onPrimary = Color(0xFF0D2740),
    primaryContainer = Color(0xFF1C3D5E),
    onPrimaryContainer = Color(0xFFE3F0FC),
    secondary = Color(0xFFB2C5D8),
    onSecondary = Color(0xFF1D3144),
    tertiary = Color(0xFF8FD3BE),
    onTertiary = Color(0xFF0D372C),
    background = Color(0xFF11151B),
    onBackground = Color(0xFFE6EBF1),
    surface = Color(0xFF171C24),
    onSurface = Color(0xFFE6EBF1),
    surfaceVariant = Color(0xFF242C37),
    onSurfaceVariant = Color(0xFFD1DAE4),
    error = Color(0xFFF2B8B5),
    onError = Color(0xFF601410),
    errorContainer = Color(0xFF5C1B17),
    onErrorContainer = Color(0xFFF9DEDC),
    outline = Color(0xFF7D8A98),
)

@Composable
fun ElionTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) ElionDarkColors else ElionLightColors,
        content = content,
    )
}
