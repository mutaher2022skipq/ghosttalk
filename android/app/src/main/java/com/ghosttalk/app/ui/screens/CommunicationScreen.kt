package com.ghosttalk.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Chat
import androidx.compose.material.icons.filled.LinkOff
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ghosttalk.app.communication.FloorState
import com.ghosttalk.app.ui.components.SignalMeter
import com.ghosttalk.app.ui.components.StatusCard
import com.ghosttalk.app.ui.components.TalkButton
import com.ghosttalk.app.ui.theme.*

/**
 * Push-to-Talk walkie-talkie screen.
 */
@Composable
fun CommunicationScreen(
    sessionIdHex: String,
    rmsLevel: Float,
    floorState: FloorState,
    voiceStatus: String,
    packetsSent: Int,
    packetsReceived: Int,
    crcErrors: Int,
    packetLossPercent: Float,
    lastIncomingSender: String?,
    lastIncomingText: String?,
    unreadCount: Int,
    onPttPressed: () -> Unit,
    onPttReleased: () -> Unit,
    onTextChat: () -> Unit,
    onDisconnect: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(GhostBackground)
            .padding(horizontal = 20.dp, vertical = 16.dp)
    ) {
        // ── Top bar ──────────────────────────────────────────────────────
        Row(
            Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(Modifier.weight(1f)) {
                Text("SESSION", color = GhostTextMuted, fontSize = 9.sp, letterSpacing = 1.sp)
                Text(
                    sessionIdHex,
                    color      = GhostCyanBright,
                    fontSize   = 14.sp,
                    fontFamily = FontFamily.Monospace,
                    fontWeight = FontWeight.Bold
                )
            }
            TextButton(onClick = onDisconnect) {
                Icon(Icons.Default.LinkOff, contentDescription = null, tint = GhostRed, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(4.dp))
                Text("DISCONNECT", color = GhostRed, fontSize = 11.sp, fontWeight = FontWeight.Bold)
            }
        }

        Spacer(Modifier.height(10.dp))

        // Clearly labelled entry point to text messaging
        Button(
            onClick  = onTextChat,
            modifier = Modifier.fillMaxWidth().height(48.dp),
            shape    = RoundedCornerShape(8.dp),
            colors   = ButtonDefaults.buttonColors(containerColor = GhostCyan, contentColor = GhostBackground)
        ) {
            Icon(Icons.Default.Chat, contentDescription = null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(8.dp))
            Text(
                if (unreadCount > 0) "OPEN TEXT CHAT  ($unreadCount NEW)" else "OPEN TEXT CHAT",
                fontWeight = FontWeight.Bold, fontSize = 12.sp
            )
        }

        // Last text received, so it is visible without opening the chat
        if (lastIncomingText != null) {
            Spacer(Modifier.height(10.dp))
            Column(
                Modifier
                    .fillMaxWidth()
                    .background(GhostGreen.copy(alpha = 0.10f), RoundedCornerShape(8.dp))
                    .border(1.dp, GhostGreen, RoundedCornerShape(8.dp))
                    .padding(12.dp)
            ) {
                Text(
                    "NEW TEXT MESSAGE FROM ${lastIncomingSender?.uppercase() ?: "PEER"}",
                    color = GhostGreen, fontSize = 10.sp, fontWeight = FontWeight.Bold
                )
                Spacer(Modifier.height(4.dp))
                Text(lastIncomingText, color = GhostTextPrimary, fontSize = 15.sp)
            }
        }

        Spacer(Modifier.height(10.dp))

        // ── Signal quality ────────────────────────────────────────────────
        GhostCard {
            Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Column(Modifier.weight(1f)) {
                    Text("CHANNEL QUALITY", color = GhostTextMuted, fontSize = 9.sp, letterSpacing = 1.sp)
                    Spacer(Modifier.height(6.dp))
                    SignalMeter(level = rmsLevel * 4f)
                }
                // Live RMS readout
                Column(horizontalAlignment = Alignment.End) {
                    Text("RMS", color = GhostTextMuted, fontSize = 9.sp)
                    Text(
                        "%.3f".format(rmsLevel),
                        color      = GhostCyan,
                        fontSize   = 13.sp,
                        fontFamily = FontFamily.Monospace,
                        fontWeight = FontWeight.Bold
                    )
                }
            }
        }

        Spacer(Modifier.height(12.dp))

        // ── Stats grid ───────────────────────────────────────────────────
        GhostCard {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                StatusCard(
                    "TX", packetsSent.toString(),
                    modifier = Modifier.weight(1f)
                )
                StatusCard(
                    "RX", packetsReceived.toString(),
                    modifier = Modifier.weight(1f)
                )
                StatusCard(
                    "CRC ERR", crcErrors.toString(),
                    valueColor = if (crcErrors > 0) GhostRed else GhostCyanBright,
                    modifier = Modifier.weight(1f)
                )
                StatusCard(
                    "LOSS", "%.1f%%".format(packetLossPercent),
                    modifier = Modifier.weight(1f)
                )
            }
        }

        // ── Spacer pushes PTT to the bottom ──────────────────────────────
        Spacer(Modifier.weight(1f))

        // ── Floor status label ────────────────────────────────────────────
        val (floorLabel, floorColor) = when (floorState) {
            FloorState.TRANSMITTING -> "RECORDING  —  RELEASE TO SEND" to GhostGreen
            FloorState.SENDING      -> "SENDING VOICE MESSAGE…" to GhostCyanBright
            FloorState.RECEIVING    -> "RECEIVING VOICE MESSAGE…" to GhostAmber
            FloorState.IDLE         -> "HOLD TO RECORD A VOICE MESSAGE (MAX 5 s)" to GhostTextMuted
        }
        Text(
            text       = floorLabel,
            color      = floorColor,
            fontSize   = 11.sp,
            fontWeight = FontWeight.Bold,
            modifier   = Modifier.align(Alignment.CenterHorizontally)
        )
        if (voiceStatus.isNotEmpty()) {
            Spacer(Modifier.height(6.dp))
            Text(
                text      = voiceStatus,
                color     = GhostTextMuted,
                fontSize  = 10.sp,
                textAlign = TextAlign.Center,
                modifier  = Modifier.fillMaxWidth()
            )
        }

        Spacer(Modifier.height(16.dp))

        // ── PTT Button — big, thumb-reachable at bottom ───────────────────
        Box(
            Modifier
                .fillMaxWidth()
                .padding(bottom = 24.dp),
            contentAlignment = Alignment.Center
        ) {
            TalkButton(
                floorState = floorState,
                onPress    = onPttPressed,
                onRelease  = onPttReleased
            )
        }
    }
}
