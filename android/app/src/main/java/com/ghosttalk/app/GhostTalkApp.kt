package com.ghosttalk.app

import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import com.ghosttalk.app.ui.screens.*

/**
 * Root composable — drives screen navigation from ViewModel state.
 * Mirrors Python's MainWindow QStackedWidget pattern.
 */
@Composable
fun GhostTalkApp(viewModel: GhostTalkViewModel) {

    val screen           by viewModel.screen.collectAsState()
    val sessionIdHex     by viewModel.sessionIdHex.collectAsState()
    val sasCode          by viewModel.sasCode.collectAsState()
    val peerFp           by viewModel.peerFingerprint.collectAsState()
    val isPairingReady   by viewModel.isPairingReady.collectAsState()
    val statusText       by viewModel.statusText.collectAsState()
    val rmsLevel         by viewModel.rmsLevel.collectAsState()
    val floorState       by viewModel.floorState.collectAsState()
    val chatMessages     by viewModel.chatMessages.collectAsState()
    val diagnostics      by viewModel.diagnostics.collectAsState()
    val sessionActive    by viewModel.sessionActive.collectAsState()
    val voiceStatus      by viewModel.voiceStatus.collectAsState()
    val knownDevices     by viewModel.knownDevices.collectAsState()
    val lastIncoming     by viewModel.lastIncoming.collectAsState()
    val unreadCount      by viewModel.unreadCount.collectAsState()

    when (screen) {
        Screen.SPLASH -> SplashScreen(
            onInitialize = { viewModel.navigateTo(Screen.HOME) }
        )

        Screen.HOME -> HomeScreen(
            fingerprint     = viewModel.getLocalFingerprint(),
            statusText      = statusText,
            knownDevices    = knownDevices,
            onCreateSession = { viewModel.createSession() },
            onJoinSession   = { viewModel.joinSession() },
            onConnectDevice = { id -> viewModel.connectKnownDevice(id) },
            onForgetDevice  = { id -> viewModel.forgetDevice(id) },
            onSettings      = { viewModel.navigateTo(Screen.SETTINGS) },
            onDiagnostics   = { viewModel.navigateTo(Screen.DIAGNOSTICS) }
        )

        Screen.SESSION -> SessionScreen(
            sessionIdHex   = sessionIdHex,
            statusText     = statusText,
            sasCode        = sasCode,
            isPairingReady = isPairingReady,
            peerFingerprint = peerFp,
            onConfirmSas   = { viewModel.confirmSas() },
            onCancel       = { viewModel.goHome() }
        )

        Screen.COMMUNICATION -> {
            val sess = viewModel // expose stats via diagnostics
            val sent = diagnostics.packetsSent
            val recv = diagnostics.packetsReceived
            val crc  = diagnostics.crcErrors
            val loss = if (recv + crc > 0) crc.toFloat() / (recv + crc) * 100f else 0f

            CommunicationScreen(
                sessionIdHex      = sessionIdHex,
                rmsLevel          = rmsLevel,
                floorState        = floorState,
                voiceStatus       = voiceStatus,
                packetsSent       = sent,
                packetsReceived   = recv,
                crcErrors         = crc,
                packetLossPercent = loss,
                lastIncomingSender = lastIncoming?.sender,
                lastIncomingText  = lastIncoming?.text,
                unreadCount       = unreadCount,
                onPttPressed      = { viewModel.onPttPressed() },
                onPttReleased     = { viewModel.onPttReleased() },
                onTextChat        = { viewModel.navigateTo(Screen.TEXT_CHAT) },
                onDisconnect      = { viewModel.goHome() }
            )
        }

        Screen.TEXT_CHAT -> TextChatScreen(
            messages = chatMessages,
            onSend   = { text -> viewModel.sendTextMessage(text) },
            onBack   = { viewModel.navigateTo(Screen.COMMUNICATION) }
        )

        Screen.SETTINGS -> SettingsScreen(
            sampleRate = 16000,
            symbolRate = 100,
            freqMark   = 1800f,
            freqSpace  = 2200f,
            volume     = 0.65f,
            onSave     = { sr, baud, mark, space, vol ->
                viewModel.navigateTo(Screen.HOME)
            },
            onBack = { viewModel.navigateTo(Screen.HOME) }
        )

        Screen.DIAGNOSTICS -> DiagnosticsScreen(
            data       = diagnostics,
            sampleRate = 16000,
            onBack     = { viewModel.navigateTo(Screen.HOME) }
        )
    }
}
