package com.ghosttalk.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ghosttalk.app.ui.theme.*

/**
 * Session pairing screen — mirrors Python's SessionScreen.
 * Shows session ID, acoustic beacon progress and the SAS code card.
 * There is deliberately no manual (unencrypted) join: every session comes from
 * SAS-confirmed pairing or a remembered-device reconnect.
 */
@Composable
fun SessionScreen(
    sessionIdHex: String,
    statusText: String,
    sasCode: String,
    isPairingReady: Boolean,
    peerFingerprint: String,
    onConfirmSas: () -> Unit,
    onCancel: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(GhostBackground)
            .padding(24.dp)
    ) {
        Text("SESSION PAIRING", color = GhostTextPrimary, fontSize = 20.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(4.dp))
        Text(statusText, color = GhostCyan, fontSize = 12.sp)
        Spacer(Modifier.height(16.dp))

        // Session ID card
        GhostCard {
            Text("SESSION IDENTIFIER:", color = GhostTextMuted, fontSize = 10.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(6.dp))
            Text(
                text          = sessionIdHex,
                color         = GhostTextPrimary,
                fontSize      = 26.sp,
                fontWeight    = FontWeight.Bold,
                fontFamily    = FontFamily.Monospace,
                letterSpacing = 2.sp
            )
        }
        Spacer(Modifier.height(12.dp))

        // Indeterminate progress bar
        LinearProgressIndicator(
            modifier = Modifier.fillMaxWidth().height(4.dp),
            color    = GhostCyan,
            trackColor = GhostBorder
        )
        Spacer(Modifier.height(16.dp))

        // SAS verification card — visible after peer detected
        if (isPairingReady) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(Color(0xFF17222F), RoundedCornerShape(8.dp))
                    .padding(16.dp),
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                Text("VERIFY PAIRING CODE (SAS):", color = GhostTextMuted, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                Text("Peer: $peerFingerprint", color = GhostTextMuted, fontSize = 10.sp)
                Spacer(Modifier.height(8.dp))
                Text(
                    text          = sasCode,
                    color         = GhostCyanBright,
                    fontSize      = 36.sp,
                    fontWeight    = FontWeight.Bold,
                    fontFamily    = FontFamily.Monospace,
                    letterSpacing = 6.sp,
                    textAlign     = TextAlign.Center
                )
                Spacer(Modifier.height(4.dp))
                Text(
                    "Match this 4-digit code on BOTH devices before confirming.",
                    color = GhostTextMuted, fontSize = 11.sp, textAlign = TextAlign.Center
                )
                Spacer(Modifier.height(12.dp))
                Button(
                    onClick  = onConfirmSas,
                    modifier = Modifier.fillMaxWidth().height(44.dp),
                    colors   = ButtonDefaults.buttonColors(containerColor = GhostCyan, contentColor = GhostBackground)
                ) {
                    Text("CONFIRM SECURITY CODE & ENTER", fontWeight = FontWeight.Bold, fontSize = 11.sp)
                }
            }
            Spacer(Modifier.height(16.dp))
        }

        OutlinedButton(
            onClick  = onCancel,
            modifier = Modifier.fillMaxWidth(),
            colors   = ButtonDefaults.outlinedButtonColors(contentColor = GhostTextMuted)
        ) {
            Text("CANCEL & RETURN", fontSize = 12.sp)
        }
    }
}
