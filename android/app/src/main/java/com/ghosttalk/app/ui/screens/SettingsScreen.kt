package com.ghosttalk.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ghosttalk.app.ui.theme.*

@Composable
fun SettingsScreen(
    sampleRate: Int,
    symbolRate: Int,
    freqMark: Float,
    freqSpace: Float,
    volume: Float,
    onSave: (sampleRate: Int, symbolRate: Int, freqMark: Float, freqSpace: Float, volume: Float) -> Unit,
    onBack: () -> Unit
) {
    var srIndex  by remember { mutableIntStateOf(sampleRates.indexOfFirst { it == sampleRate }.coerceAtLeast(0)) }
    var baudIdx  by remember { mutableIntStateOf(baudRates.indexOfFirst { it == symbolRate }.coerceAtLeast(0)) }
    var mark     by remember { mutableFloatStateOf(freqMark) }
    var space    by remember { mutableFloatStateOf(freqSpace) }
    var vol      by remember { mutableFloatStateOf(volume) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(GhostBackground)
            .padding(24.dp)
    ) {
        Text("HARDWARE & MODULATION CONFIG", color = GhostTextPrimary, fontSize = 18.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(16.dp))

        GhostCard {
            SettingLabel("Sample Rate")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                sampleRates.forEachIndexed { idx, sr ->
                    FilterChip(
                        selected = idx == srIndex,
                        onClick  = { srIndex = idx },
                        label    = { Text("${sr} Hz", fontSize = 11.sp) }
                    )
                }
            }
            Spacer(Modifier.height(12.dp))

            SettingLabel("Symbol Rate (Baud)")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                baudRates.forEachIndexed { idx, baud ->
                    FilterChip(
                        selected = idx == baudIdx,
                        onClick  = { baudIdx = idx },
                        label    = { Text("${baud} baud", fontSize = 11.sp) }
                    )
                }
            }
            Spacer(Modifier.height(12.dp))

            SettingLabel("Mark Frequency (Bit 1): ${mark.toInt()} Hz")
            Slider(value = mark, onValueChange = { mark = it }, valueRange = 500f..4000f,
                colors = SliderDefaults.colors(thumbColor = GhostCyan, activeTrackColor = GhostCyan))
            Spacer(Modifier.height(8.dp))

            SettingLabel("Space Frequency (Bit 0): ${space.toInt()} Hz")
            Slider(value = space, onValueChange = { space = it }, valueRange = 500f..4000f,
                colors = SliderDefaults.colors(thumbColor = GhostCyan, activeTrackColor = GhostCyan))
            Spacer(Modifier.height(8.dp))

            SettingLabel("Output Volume: ${"%.0f%%".format(vol * 100)}")
            Slider(value = vol, onValueChange = { vol = it }, valueRange = 0.1f..1.0f,
                colors = SliderDefaults.colors(thumbColor = GhostCyan, activeTrackColor = GhostCyan))
        }

        Spacer(Modifier.height(16.dp))

        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Button(
                onClick  = { onSave(sampleRates[srIndex], baudRates[baudIdx], mark, space, vol) },
                modifier = Modifier.weight(1f).height(44.dp),
                colors   = ButtonDefaults.buttonColors(containerColor = GhostCyan, contentColor = GhostBackground)
            ) {
                Text("SAVE CONFIGURATION", fontWeight = FontWeight.Bold, fontSize = 11.sp)
            }
            OutlinedButton(
                onClick  = onBack,
                modifier = Modifier.weight(1f).height(44.dp),
                colors   = ButtonDefaults.outlinedButtonColors(contentColor = GhostTextMuted)
            ) {
                Text("RETURN", fontSize = 11.sp)
            }
        }
    }
}

@Composable
private fun SettingLabel(text: String) {
    Text(text, color = GhostTextMuted, fontSize = 11.sp, fontWeight = FontWeight.Bold)
    Spacer(Modifier.height(4.dp))
}

private val sampleRates = listOf(8000, 16000, 44100, 48000)
private val baudRates   = listOf(50, 100, 150, 200)
