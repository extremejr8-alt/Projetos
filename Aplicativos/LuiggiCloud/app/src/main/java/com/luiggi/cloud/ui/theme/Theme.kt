package com.luiggi.cloud.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable

private val CloudDarkColorScheme = darkColorScheme(
    primary = CloudPrimary,
    onPrimary = CloudBackground,
    background = CloudBackground,
    onBackground = CloudOnBackground,
    surface = CloudSurface,
    onSurface = CloudOnBackground,
    onSurfaceVariant = CloudMuted,
)

@Composable
fun LuiggiCloudTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = CloudDarkColorScheme,
        content = content,
    )
}
