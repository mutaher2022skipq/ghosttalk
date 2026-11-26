package com.ghosttalk.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ghosttalk.app.DiagnosticsData
import com.ghosttalk.app.ui.components.SignalMeter
import com.ghosttalk.app.ui.components.StatusCard
import com.ghosttalk.app.ui.theme.*

@Composable
fun DiagnosticsScreen(
    data: DiagnosticsData,
    sampleRate: Int,
    onBack: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(GhostBackground)
            .padding(20.dp)
    ) {
        Row(Modifier.fillMaxWidth()) {
            Text("PHYSICAL ACOUSTIC TELEMETRY", color = GhostTextPrimary, fontSize = 18.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            TextButton(onClick = onBack) {
                Text("BACK", color = GhostCyan)
            }
        }
        Text("Live un-simulated measurements from hardware & DSP engine.", color = GhostTextMuted, fontSize = 11.sp)
        Spacer(Modifier.height(16.dp))

        // VU Meter
        GhostCard {
            Text("AUDIO INPUT SPECTRUM ENVELOPE:", color = GhostTextMuted, fontSize = 10.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(8.dp))
            SignalMeter(level = data.rms * 4f)
        }
        Spacer(Modifier.height(12.dp))

        // Metrics grid
        GhostCard {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                StatusCard("SAMPLE RATE",  "$sampleRate Hz",                        modifier = Modifier.weight(1f))
                StatusCard("RMS LEVEL",    "%.4f".format(data.rms),                 modifier = Modifier.weight(1f))
                StatusCard("PEAK LEVEL",   "%.4f".format(data.peak),                modifier = Modifier.weight(1f))
                StatusCard("PEAK FREQ",    "${data.peakFreqHz.toInt()} Hz",          modifier = Modifier.weight(1f))
            }
            Spacer(Modifier.height(8.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                StatusCard("TX PACKETS",   data.packetsSent.toString(),              modifier = Modifier.weight(1f))
                StatusCard("RX PACKETS",   data.packetsReceived.toString(),          modifier = Modifier.weight(1f))
                StatusCard("CRC ERRORS",   data.crcErrors.toString(),
                    valueColor = if (data.crcErrors > 0) GhostRed else GhostCyanBright,
                    modifier = Modifier.weight(1f))
                StatusCard("CLIPPING",     if (data.isClipping) "SATURATED" else "CLEAN",
                    valueColor = if (data.isClipping) GhostRed else GhostCyanBright,
                    modifier = Modifier.weight(1f))
            }
        }
    }
}
