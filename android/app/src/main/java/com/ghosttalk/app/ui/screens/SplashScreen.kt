package com.ghosttalk.app.ui.screens

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ghosttalk.app.ui.theme.*
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.sin

private val Gold = Color(0xFFFFCC66)

/**
 * Launch screen: "Welcome to GhostTalk" at the top, an animated sound wave and the
 * "Resurrection of the Walkie-Talkie" headline. Same content as the desktop splash.
 */
@Composable
fun SplashScreen(onInitialize: () -> Unit) {
    val headlineAlpha = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        headlineAlpha.animateTo(1f, tween(durationMillis = 1600, easing = FastOutSlowInEasing))
    }
    val waveTransition = rememberInfiniteTransition(label = "wave")
    val wavePhase by waveTransition.animateFloat(
        initialValue = 0f,
        targetValue = (2 * PI).toFloat(),
        animationSpec = infiniteRepeatable(tween(1800, easing = LinearEasing), RepeatMode.Restart),
        label = "wavePhase"
    )

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(listOf(Color(0xFF071018), Color(0xFF0B1620), Color(0xFF050A0F)))
            )
            .padding(horizontal = 28.dp, vertical = 32.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        // Welcome banner at the very top
        Text(
            text = "Welcome to GhostTalk",
            color = GhostCyanBright,
            fontSize = 18.sp,
            fontWeight = FontWeight.Bold,
            letterSpacing = 1.5.sp,
            modifier = Modifier
                .background(GhostCyan.copy(alpha = 0.08f), RoundedCornerShape(20.dp))
                .border(1.dp, GhostAccent, RoundedCornerShape(20.dp))
                .padding(horizontal = 22.dp, vertical = 10.dp)
        )

        Spacer(Modifier.weight(1f))

        Text(
            text = "GHOSTTALK",
            color = Color.White,
            fontSize = 40.sp,
            fontWeight = FontWeight.Bold,
            letterSpacing = 6.sp
        )

        Spacer(Modifier.height(16.dp))

        // Animated sound-wave bars
        Row(
            horizontalArrangement = Arrangement.spacedBy(4.dp),
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.height(48.dp)
        ) {
            for (i in 0 until 19) {
                val h = 8f + 40f * abs(sin(wavePhase + i * 0.45f))
                Box(
                    Modifier
                        .width(6.dp)
                        .height(h.dp)
                        .background(GhostCyan, RoundedCornerShape(3.dp))
                )
            }
        }

        Spacer(Modifier.height(20.dp))

        // Headline card
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            modifier = Modifier
                .alpha(headlineAlpha.value)
                .fillMaxWidth()
                .background(Color(0xD90A1E28), RoundedCornerShape(14.dp))
                .border(2.dp, GhostCyan, RoundedCornerShape(14.dp))
                .padding(vertical = 18.dp, horizontal = 16.dp)
        ) {
            Text(
                text = "RESURRECTION OF THE\nWALKIE-TALKIE",
                color = Gold,
                fontSize = 22.sp,
                fontWeight = FontWeight.Bold,
                letterSpacing = 2.sp,
                lineHeight = 30.sp,
                textAlign = TextAlign.Center
            )
            Spacer(Modifier.height(6.dp))
            Text(
                text = "Communication Beyond Networks",
                color = GhostTextMuted,
                fontSize = 13.sp,
                textAlign = TextAlign.Center
            )
        }

        Spacer(Modifier.height(14.dp))
        Text(
            text = "Encrypted text and voice messages, carried by sound alone.\n" +
                "No Wi-Fi · No cellular · No Bluetooth · No internet",
            color = Color(0xFF6F8698),
            fontSize = 11.sp,
            textAlign = TextAlign.Center,
            lineHeight = 16.sp
        )

        Spacer(Modifier.weight(1f))

        Button(
            onClick = onInitialize,
            modifier = Modifier
                .width(240.dp)
                .height(50.dp),
            colors = ButtonDefaults.buttonColors(
                containerColor = GhostCyan,
                contentColor = GhostBackground
            )
        ) {
            Text(
                text = "INITIALIZE SYSTEM",
                fontWeight = FontWeight.Bold,
                fontSize = 13.sp,
                letterSpacing = 1.sp
            )
        }
        Spacer(Modifier.height(10.dp))
        Text(
            text = "v1.0.0  |  100% AIR-GAPPED",
            color = Color(0xFF4F6374),
            fontSize = 10.sp,
            fontFamily = FontFamily.Monospace
        )
    }
}
