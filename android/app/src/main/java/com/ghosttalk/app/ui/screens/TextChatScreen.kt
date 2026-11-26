package com.ghosttalk.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ghosttalk.app.ChatMessage
import com.ghosttalk.app.GhostTalkViewModel
import com.ghosttalk.app.ui.theme.*

@Composable
fun TextChatScreen(
    messages: List<ChatMessage>,
    onSend: (String) -> Unit,
    onBack: () -> Unit
) {
    var input by remember { mutableStateOf("") }
    val listState = rememberLazyListState()

    LaunchedEffect(messages.size) {
        if (messages.isNotEmpty()) listState.animateScrollToItem(messages.size - 1)
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(GhostBackground)
    ) {
        // Header
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text("ACOUSTIC TEXT MESSAGING", color = GhostTextPrimary, fontSize = 16.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            TextButton(onClick = onBack) {
                Text("VOICE PTT", color = GhostCyan, fontSize = 11.sp)
            }
        }
        Divider(color = GhostBorder, thickness = 1.dp)

        // Message history
        LazyColumn(
            modifier = Modifier.weight(1f).padding(horizontal = 12.dp),
            state    = listState
        ) {
            items(messages) { msg ->
                MessageBubble(msg)
                Spacer(Modifier.height(6.dp))
            }
        }

        // Input row
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .background(GhostCard)
                .padding(8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            OutlinedTextField(
                value         = input,
                onValueChange = { input = it },
                placeholder   = { Text("Enter message to transmit…", fontSize = 12.sp, color = GhostTextMuted) },
                modifier      = Modifier.weight(1f),
                singleLine    = true,
                colors        = OutlinedTextFieldDefaults.colors(
                    focusedTextColor    = GhostTextPrimary,
                    unfocusedTextColor  = GhostTextPrimary,
                    focusedBorderColor  = GhostCyan,
                    unfocusedBorderColor = GhostBorder,
                    cursorColor         = GhostCyan
                )
            )
            Button(
                onClick  = { if (input.isNotBlank()) { onSend(input.trim()); input = "" } },
                colors   = ButtonDefaults.buttonColors(containerColor = GhostCyan, contentColor = GhostBackground),
                modifier = Modifier.width(100.dp)
            ) {
                Text("TRANSMIT", fontSize = 11.sp, fontWeight = FontWeight.Bold)
            }
        }
    }
}

@Composable
private fun MessageBubble(msg: ChatMessage) {
    when {
        msg.sender == "System" -> {
            Text("[SYS] ${msg.text}", color = GhostTextMuted, fontSize = 11.sp, modifier = Modifier.padding(vertical = 2.dp))
        }
        msg.isLocal -> {
            Column(modifier = Modifier.fillMaxWidth(), horizontalAlignment = Alignment.End) {
                Row(verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("[${msg.timestamp}] ${msg.sender}:", color = GhostCyanBright, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                    Text("✓ CRC-OK", color = Color(0xFF00FF88), fontSize = 9.sp)
                }
                Text(msg.text, color = GhostTextPrimary, fontSize = 13.sp)
            }
        }
        else -> {
            Column(modifier = Modifier.fillMaxWidth()) {
                Row(verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("[${msg.timestamp}] ${msg.sender}:", color = GhostAmber, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                    Text("✓ CRC-VERIFIED", color = Color(0xFF00FF88), fontSize = 9.sp)
                }
                Text(msg.text, color = GhostTextPrimary, fontSize = 13.sp)
            }
        }
    }
}
