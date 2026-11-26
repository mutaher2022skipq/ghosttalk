package com.ghosttalk.app.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// GhostTalk tactical dark palette — matches Python QSS theme
val GhostBackground  = Color(0xFF0B0F14)
val GhostSurface     = Color(0xFF101820)
val GhostCard        = Color(0xFF131D27)
val GhostCyan        = Color(0xFF00E5BF)
val GhostCyanBright  = Color(0xFF00FFCC)
val GhostGreen       = Color(0xFF00FF88)
val GhostAmber       = Color(0xFFFFAA00)
val GhostRed         = Color(0xFFFF4444)
val GhostTextPrimary = Color(0xFFE0E6ED)
val GhostTextMuted   = Color(0xFF7B8E9E)
val GhostBorder      = Color(0xFF1F2C3A)
val GhostAccent      = Color(0xFF00B396)

private val DarkColors = darkColorScheme(
    primary          = GhostCyan,
    onPrimary        = GhostBackground,
    secondary        = GhostGreen,
    onSecondary      = GhostBackground,
    background       = GhostBackground,
    onBackground     = GhostTextPrimary,
    surface          = GhostCard,
    onSurface        = GhostTextPrimary,
    surfaceVariant   = Color(0xFF162030),
    error            = GhostRed,
    onError          = Color.White,
    outline          = GhostBorder
)

@Composable
fun GhostTalkTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = DarkColors,
        content     = content
    )
}
