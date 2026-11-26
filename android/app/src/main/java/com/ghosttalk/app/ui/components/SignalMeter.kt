package com.ghosttalk.app.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.ghosttalk.app.ui.theme.*

/**
 * 20-segment VU meter matching the Python SignalMeter widget.
 * Cyan → Green → Amber → Red gradient.
 */
@Composable
fun SignalMeter(level: Float, modifier: Modifier = Modifier) {
    val segments  = 20
    val clampedLevel = level.coerceIn(0f, 1f)
    val activeSegs = (clampedLevel * segments).toInt()

    Canvas(
        modifier = modifier
            .fillMaxWidth()
            .height(20.dp)
    ) {
        val spacing = 3f
        val segW    = (size.width - (segments - 1) * spacing) / segments

        for (i in 0 until segments) {
            val x     = i * (segW + spacing)
            val ratio = i.toFloat() / segments
            val activeColor = when {
                ratio < 0.6f -> GhostCyan
                ratio < 0.8f -> GhostGreen
                ratio < 0.9f -> GhostAmber
                else         -> GhostRed
            }
            val color = if (i < activeSegs) activeColor else Color(0xFF192330)
            drawRect(
                color    = color,
                topLeft  = Offset(x, 2f),
                size     = Size(segW, size.height - 4f)
            )
        }
    }
}
