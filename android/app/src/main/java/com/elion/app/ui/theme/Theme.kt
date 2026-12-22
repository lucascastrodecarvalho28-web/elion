package com.elion.app.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable

private val ElionColors = lightColorScheme()

@Composable
fun ElionTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = ElionColors, content = content)
}
