package com.ghosttalk.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.GraphicEq
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Speed
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ghosttalk.app.storage.KnownDevice
import com.ghosttalk.app.ui.theme.*
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@Composable
fun HomeScreen(
    fingerprint: String,
    statusText: String,
    knownDevices: List<KnownDevice>,
    onCreateSession: () -> Unit,
    onJoinSession: () -> Unit,
    onConnectDevice: (Int) -> Unit,
    onForgetDevice: (Int) -> Unit,
    onSettings: () -> Unit,
    onDiagnostics: () -> Unit
) {
    var forgetCandidate by remember { mutableStateOf<KnownDevice?>(null) }
    forgetCandidate?.let { dev ->
        AlertDialog(
            onDismissRequest = { forgetCandidate = null },
            title = { Text("Forget ${dev.label}?") },
            text = { Text("You will need to pair again and compare codes to talk to it. Also press FORGET on the other device.") },
            confirmButton = {
                TextButton(onClick = { onForgetDevice(dev.peerId); forgetCandidate = null }) {
                    Text("FORGET", color = GhostRed)
                }
            },
            dismissButton = { TextButton(onClick = { forgetCandidate = null }) { Text("CANCEL") } }
        )
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(GhostBackground)
            .verticalScroll(rememberScrollState())
            .padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        // Header
        Column {
            Text(
                "GHOSTTALK",
                color = GhostCyanBright,
                fontSize = 26.sp,
                fontWeight = FontWeight.Bold,
                fontFamily = FontFamily.Monospace,
                letterSpacing = 4.sp
            )
            Text(
                "Acoustic Physical Communication",
                color = GhostTextMuted,
                fontSize = 11.sp,
                letterSpacing = 1.sp
            )
        }

        // Status banner — only show when there's something to say
        if (statusText.isNotBlank() && statusText != "Ready.") {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(Color(0xFF1A1F2A), RoundedCornerShape(6.dp))
                    .border(1.dp, GhostAmber.copy(alpha = 0.5f), RoundedCornerShape(6.dp))
                    .padding(10.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Icon(Icons.Default.Mic, contentDescription = null, tint = GhostAmber, modifier = Modifier.size(16.dp))
                Text(statusText, color = GhostAmber, fontSize = 11.sp)
            }
        }

        // Node identity card
        GhostCard {
            Text("LOCAL NODE", color = GhostTextMuted, fontSize = 9.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.sp)
            Spacer(Modifier.height(6.dp))
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(
                    modifier = Modifier
                        .size(40.dp)
                        .background(GhostCyan.copy(alpha = 0.15f), RoundedCornerShape(8.dp))
                        .border(1.dp, GhostCyan.copy(alpha = 0.4f), RoundedCornerShape(8.dp)),
                    contentAlignment = Alignment.Center
                ) {
                    Text("GT", color = GhostCyan, fontSize = 14.sp, fontWeight = FontWeight.Bold, fontFamily = FontFamily.Monospace)
                }
                Column {
                    Text("FINGERPRINT", color = GhostTextMuted, fontSize = 9.sp)
                    Text(
                        fingerprint,
                        color = GhostCyanBright,
                        fontSize = 22.sp,
                        fontWeight = FontWeight.Bold,
                        fontFamily = FontFamily.Monospace
                    )
                }
            }
        }

        // Session operations
        GhostCard {
            Text("SESSION OPERATIONS", color = GhostCyan, fontWeight = FontWeight.Bold, fontSize = 10.sp, letterSpacing = 1.sp)
            Spacer(Modifier.height(12.dp))

            // Create session button
            Button(
                onClick  = onCreateSession,
                modifier = Modifier.fillMaxWidth().height(52.dp),
                shape    = RoundedCornerShape(8.dp),
                colors   = ButtonDefaults.buttonColors(containerColor = GhostCyan, contentColor = GhostBackground)
            ) {
                Icon(Icons.Default.GraphicEq, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(8.dp))
                Column {
                    Text("CREATE SESSION  (HOST)", fontWeight = FontWeight.Bold, fontSize = 12.sp)
                }
            }

            Spacer(Modifier.height(10.dp))

            // Join session button
            OutlinedButton(
                onClick  = onJoinSession,
                modifier = Modifier.fillMaxWidth().height(52.dp),
                shape    = RoundedCornerShape(8.dp),
                colors   = ButtonDefaults.outlinedButtonColors(contentColor = GhostCyanBright),
                border   = ButtonDefaults.outlinedButtonBorder.copy()
            ) {
                Icon(Icons.Default.Mic, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(8.dp))
                Text("LISTEN & JOIN SESSION  (CLIENT)", fontWeight = FontWeight.Bold, fontSize = 12.sp)
            }
        }

        // Remembered devices: reconnect without comparing codes
        GhostCard {
            Text("REMEMBERED DEVICES", color = GhostCyan, fontWeight = FontWeight.Bold, fontSize = 10.sp, letterSpacing = 1.sp)
            Spacer(Modifier.height(6.dp))
            if (knownDevices.isEmpty()) {
                Text(
                    "None yet. Pair once with CREATE + LISTEN & JOIN and confirm the code; " +
                    "the device then appears here for quick reconnects.",
                    color = GhostTextMuted, fontSize = 11.sp
                )
            } else {
                Text(
                    "Tap CONNECT here, and LISTEN & JOIN on the other device. No code check needed.",
                    color = GhostTextMuted, fontSize = 11.sp
                )
                val fmt = remember { SimpleDateFormat("dd MMM HH:mm", Locale.getDefault()) }
                for (dev in knownDevices) {
                    Spacer(Modifier.height(8.dp))
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(dev.label, color = GhostCyanBright, fontSize = 14.sp,
                                 fontWeight = FontWeight.Bold, fontFamily = FontFamily.Monospace)
                            Text("last used " + fmt.format(Date(maxOf(dev.lastConnected, dev.pairedAt))),
                                 color = GhostTextMuted, fontSize = 10.sp)
                        }
                        Button(
                            onClick = { onConnectDevice(dev.peerId) },
                            shape   = RoundedCornerShape(8.dp),
                            colors  = ButtonDefaults.buttonColors(containerColor = GhostCyan, contentColor = GhostBackground)
                        ) { Text("CONNECT", fontWeight = FontWeight.Bold, fontSize = 11.sp) }
                        Spacer(Modifier.width(6.dp))
                        TextButton(onClick = { forgetCandidate = dev }) {
                            Text("FORGET", color = GhostRed, fontSize = 11.sp)
                        }
                    }
                }
            }
        }

        // Channel info
        GhostCard {
            Row(
                Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(Modifier.weight(1f)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Box(
                            modifier = Modifier
                                .size(8.dp)
                                .background(GhostGreen, RoundedCornerShape(4.dp))
                        )
                        Text("ACOUSTIC  [ACTIVE]", color = GhostGreen, fontWeight = FontWeight.Bold, fontSize = 10.sp, letterSpacing = 1.sp)
                    }
                    Spacer(Modifier.height(4.dp))
                    Text("BFSK · 1800/2200 Hz · 100 baud · 16 kHz", color = GhostTextMuted, fontSize = 10.sp, fontFamily = FontFamily.Monospace)
                    Text("X25519 + AES-256-GCM encryption", color = GhostTextMuted, fontSize = 10.sp)
                }
            }
            Spacer(Modifier.height(10.dp))
            HorizontalDivider(color = GhostBorder)
            Spacer(Modifier.height(10.dp))
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Box(
                    modifier = Modifier
                        .size(8.dp)
                        .background(Color(0xFF4A5A6A), RoundedCornerShape(4.dp))
                )
                Text("OPTICAL  [COMING SOON]", color = Color(0xFF4A5A6A), fontWeight = FontWeight.Bold, fontSize = 10.sp, letterSpacing = 1.sp)
            }
            Text("Screen/LED Modulator · Camera Demodulator", color = Color(0xFF3A4A5A), fontSize = 10.sp)
        }

        // Bottom nav row
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            HomeNavButton(
                label    = "SETTINGS",
                icon     = Icons.Default.Settings,
                onClick  = onSettings,
                modifier = Modifier.weight(1f)
            )
            HomeNavButton(
                label    = "DIAGNOSTICS",
                icon     = Icons.Default.Speed,
                onClick  = onDiagnostics,
                modifier = Modifier.weight(1f)
            )
        }

        Spacer(Modifier.height(8.dp))
    }
}

@Composable
private fun HomeNavButton(
    label: String,
    icon: ImageVector,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    OutlinedButton(
        onClick  = onClick,
        modifier = modifier.height(44.dp),
        shape    = RoundedCornerShape(8.dp),
        colors   = ButtonDefaults.outlinedButtonColors(contentColor = GhostTextMuted)
    ) {
        Icon(icon, contentDescription = null, modifier = Modifier.size(14.dp))
        Spacer(Modifier.width(6.dp))
        Text(label, fontSize = 10.sp, fontWeight = FontWeight.Bold)
    }
}

@Composable
fun GhostCard(content: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .background(GhostCard, RoundedCornerShape(10.dp))
            .border(1.dp, GhostBorder, RoundedCornerShape(10.dp))
            .padding(16.dp),
        content = content
    )
}
