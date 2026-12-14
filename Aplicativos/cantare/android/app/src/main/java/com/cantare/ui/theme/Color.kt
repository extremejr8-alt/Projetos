package com.cantare.ui.theme

import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.graphics.Color

// Paleta de cores do Cantare - inspirada em tons musicais
private val CantarePrimary = Color(0xFF6200EE) // Roxo profundo
private val CantarePrimaryVariant = Color(0xFF3700B3)
private val CantareSecondary = Color(0xFF03DAC6) // Ciano vibrante
private val CantareBackground = Color(0xFFFFFFFF)
private val CantareSurface = Color(0xFFFFFFFF)
private val CantareError = Color(0xFFB00020)

private val DarkCantarePrimary = Color(0xFFBB86FC)
private val DarkCantarePrimaryVariant = Color(0xFF3700B3)
private val DarkCantareSecondary = Color(0xFF03DAC6)
private val DarkCantareBackground = Color(0xFF121212)
private val DarkCantareSurface = Color(0xFF1E1E1E)
private val DarkCantareError = Color(0xFFCF6679)

val LightColorScheme = lightColorScheme(
    primary = CantarePrimary,
    primaryVariant = CantarePrimaryVariant,
    secondary = CantareSecondary,
    background = CantareBackground,
    surface = CantareSurface,
    error = CantareError,
    onPrimary = Color.White,
    onSecondary = Color.Black,
    onBackground = Color.Black,
    onSurface = Color.Black,
    onError = Color.White,
    primaryContainer = Color(0xFFE8DEF8),
    onPrimaryContainer = Color(0xFF1D004B),
    secondaryContainer = Color(0xFFCCF9F3),
    onSecondaryContainer = Color(0xFF003936),
    tertiaryContainer = Color(0xFFFFD9E3),
    onTertiaryContainer = Color(0xFF4A0011),
    surfaceVariant = Color(0xFFE7E0EC),
    onSurfaceVariant = Color(0xFF49454F),
    outline = Color(0xFF79747E),
    outlineVariant = Color(0xFFCAC4D0),
    shadow = Color(0xFF000000),
    scrim = Color(0xFF000000),
    inverseSurface = Color(0xFF313033),
    inverseOnSurface = Color(0xFFF4EFF4),
    inversePrimary = Color(0xFFD0BCFF),
    surfaceTint = CantarePrimary
)

val DarkColorScheme = darkColorScheme(
    primary = Color(0xFFD0BCFF),
    primaryVariant = Color(0xFFBB86FC),
    secondary = Color(0xFF03DAC6),
    background = Color(0xFF121212),
    surface = Color(0xFF1E1E1E),
    error = Color(0xFFCF6679),
    onPrimary = Color.Black,
    onSecondary = Color.Black,
    onBackground = Color.White,
    onSurface = Color.White,
    onError = Color.Black,
    primaryContainer = Color(0xFF4F218C),
    onPrimaryContainer = Color.White,
    secondaryContainer = Color(0xFF006D65),
    onSecondaryContainer = Color.White,
    tertiaryContainer = Color(0xFF633B48),
    onTertiaryContainer = Color.White,
    surfaceVariant = Color(0xFF4A444E),
    onSurfaceVariant = Color(0xFFD8D4DD),
    outline = Color(0xFF938F99),
    outlineVariant = Color(0xFF4A444E),
    shadow = Color(0xFF000000),
    scrim = Color(0xFF000000),
    inverseSurface = Color(0xFFF4EFF4),
    inverseOnSurface = Color(0xFF313033),
    inversePrimary = Color(0xFFD0BCFF),
    surfaceTint = Color(0xFFD0BCFF)
)