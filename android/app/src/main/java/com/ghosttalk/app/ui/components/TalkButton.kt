package com.ghosttalk.app.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ghosttalk.app.communication.FloorState

/**
 * Circular Push-to-Talk button — matches Python's TalkButton widget.
 * Hold to record a voice message, release to send it.
 */
@Composable
fun TalkButton(
    floorState: FloorState,
    onPress: () -> Unit,
    onRelease: () -> Unit,
    modifier: Modifier = Modifier
) {
    // The gesture detector must NOT restart when floorState changes (pressing changes it),
    // otherwise the release is never seen. Read the latest values through updated state.
    val currentState by rememberUpdatedState(floorState)
    val currentOnPress by rememberUpdatedState(onPress)
    val currentOnRelease by rememberUpdatedState(onRelease)

    val outerRingColor: Color
    val innerColor: Color
    val mainText: String
    val subText: String

    when (floorState) {
        FloorState.TRANSMITTING -> {
            outerRingColor = Color(0xB400FFAA); innerColor = Color(0xFF00B478)
            mainText = "RECORDING";             subText   = "RELEASE TO SEND"
        }
        FloorState.SENDING -> {
            outerRingColor = Color(0xB400C8FF); innerColor = Color(0xFF006496)
            mainText = "SENDING…";              subText   = "PLEASE WAIT"
        }
        FloorState.RECEIVING -> {
            outerRingColor = Color(0xB4FFAA00); innerColor = Color(0xFFA06400)
            mainText = "RECEIVING…";            subText   = "FLOOR BUSY"
        }
        FloorState.IDLE -> {
            outerRingColor = Color(0x6400E5BF); innerColor = Color(0xFF141E2A)
            mainText = "PUSH TO TALK";          subText   = "HOLD TO SPEAK"
        }
    }

    Box(
        modifier = modifier
            .size(160.dp)
            .pointerInput(Unit) {
                detectTapGestures(
                    onPress = { _ ->
                        if (currentState == FloorState.IDLE) {
                            currentOnPress()
                            tryAwaitRelease()
                            currentOnRelease()
                        }
                    }
                )
            },
        contentAlignment = Alignment.Center
    ) {
        Canvas(modifier = Modifier.fillMaxSize()) {
            val cx     = size.width / 2f
            val cy     = size.height / 2f
            val radius = minOf(size.width, size.height) / 2f - 12f

            // Outer glow
            drawCircle(color = outerRingColor, radius = radius + 10f, center = Offset(cx, cy))
            // Main circle
            drawCircle(color = innerColor, radius = radius, center = Offset(cx, cy))
            // Inner border ring
            drawCircle(color = outerRingColor, radius = radius - 6f, center = Offset(cx, cy), style = Stroke(width = 2f))
        }

        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(mainText, color = Color.White,        fontSize = 11.sp, fontWeight = FontWeight.Bold)
            Text(subText,  color = Color(0xFFB4C8DC), fontSize = 8.sp)
        }
    }
}
