package com.ghosttalk.app

import android.Manifest
import android.app.Application
import android.content.pm.PackageManager
import android.util.Log
import androidx.core.content.ContextCompat
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.ghosttalk.app.audio.AudioEngine
import com.ghosttalk.app.audio.VoiceCodec
import com.ghosttalk.app.communication.CommunicationSession
import com.ghosttalk.app.communication.FloorState
import com.ghosttalk.app.communication.PairingManager
import com.ghosttalk.app.communication.ReconnectManager
import com.ghosttalk.app.communication.VoiceMessage
import com.ghosttalk.app.storage.KnownDevice
import com.ghosttalk.app.storage.KnownDevicesStore
import com.ghosttalk.app.crypto.SessionCipher
import com.ghosttalk.app.protocol.FrameCodec
import com.ghosttalk.app.protocol.MessageType
import com.ghosttalk.app.protocol.Packet
import com.ghosttalk.app.protocol.StreamParser
import com.ghosttalk.app.storage.AppStorage
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Random

private const val TAG = "GhostTalk.ViewModel"

// -----------------------------------------------------------------------
// App-wide navigation state
// -----------------------------------------------------------------------
enum class Screen { SPLASH, HOME, SESSION, COMMUNICATION, TEXT_CHAT, SETTINGS, DIAGNOSTICS }
enum class SessionRole { NONE, HOST, CLIENT }

data class ChatMessage(
    val sender: String,
    val text: String,
    val timestamp: String,
    val isLocal: Boolean
)

data class DiagnosticsData(
    val rms: Float    = 0f,
    val peak: Float   = 0f,
    val snrDb: Float  = 0f,
    val peakFreqHz: Float = 0f,
    val isClipping: Boolean = false,
    val packetsSent: Int    = 0,
    val packetsReceived: Int = 0,
    val crcErrors: Int      = 0
)

/**
 * Central AndroidViewModel — wires AudioEngine, PairingManager, CommunicationSession together.
 */
class GhostTalkViewModel(application: Application) : AndroidViewModel(application) {

    // Set by MainActivity to allow triggering system permission dialog from the ViewModel
    var onRequestMicPermission: (() -> Unit)? = null

    // Tracks a pending action to retry after permission is granted
    private var pendingAction: (() -> Unit)? = null

    // ---- Navigation ----
    private val _screen = MutableStateFlow(Screen.SPLASH)
    val screen: StateFlow<Screen> = _screen.asStateFlow()

    // ---- Session state ----
    private val _sessionIdHex   = MutableStateFlow("00000000")
    val sessionIdHex: StateFlow<String> = _sessionIdHex.asStateFlow()

    private val _sasCode        = MutableStateFlow("----")
    val sasCode: StateFlow<String> = _sasCode.asStateFlow()

    private val _peerFingerprint = MutableStateFlow("----")
    val peerFingerprint: StateFlow<String> = _peerFingerprint.asStateFlow()

    private val _isPairingReady  = MutableStateFlow(false)
    val isPairingReady: StateFlow<Boolean> = _isPairingReady.asStateFlow()

    private val _sessionActive   = MutableStateFlow(false)
    val sessionActive: StateFlow<Boolean> = _sessionActive.asStateFlow()

    // ---- Audio levels ----
    private val _rmsLevel = MutableStateFlow(0f)
    val rmsLevel: StateFlow<Float> = _rmsLevel.asStateFlow()

    // ---- Floor state ----
    private val _floorState = MutableStateFlow(FloorState.IDLE)
    val floorState: StateFlow<FloorState> = _floorState.asStateFlow()

    // ---- Voice message status line (recording time, sending, receiving progress) ----
    private val _voiceStatus = MutableStateFlow("")
    val voiceStatus: StateFlow<String> = _voiceStatus.asStateFlow()

    // ---- Chat ----
    private val _chatMessages = MutableStateFlow<List<ChatMessage>>(emptyList())
    val chatMessages: StateFlow<List<ChatMessage>> = _chatMessages.asStateFlow()

    // Last text received, shown on the push-to-talk screen; unread count for the chat button
    private val _lastIncoming = MutableStateFlow<ChatMessage?>(null)
    val lastIncoming: StateFlow<ChatMessage?> = _lastIncoming.asStateFlow()
    private val _unreadCount = MutableStateFlow(0)
    val unreadCount: StateFlow<Int> = _unreadCount.asStateFlow()

    // ---- Diagnostics ----
    private val _diagnostics = MutableStateFlow(DiagnosticsData())
    val diagnostics: StateFlow<DiagnosticsData> = _diagnostics.asStateFlow()

    // ---- Status text shown on pairing screen ----
    private val _statusText = MutableStateFlow("Ready.")
    val statusText: StateFlow<String> = _statusText.asStateFlow()

    // -----------------------------------------------------------------------
    // Core components
    // -----------------------------------------------------------------------

    private val storage     = AppStorage(application)
    private val senderId: Int

    private val streamParser: StreamParser
    private val audioEngine: AudioEngine
    private val pairingManager: PairingManager

    // ---- Remembered devices ----
    private val knownStore = KnownDevicesStore(application)
    private val reconnectManager: ReconnectManager
    private val _knownDevices = MutableStateFlow<List<KnownDevice>>(emptyList())
    val knownDevices: StateFlow<List<KnownDevice>> = _knownDevices.asStateFlow()
    @Volatile private var lastRxVoiceMode = false

    private var activeSession: CommunicationSession? = null
    private var sessionRole = SessionRole.NONE

    init {
        senderId = storage.loadOrCreateSenderId()
        Log.i(TAG, "Local sender ID: ${senderId.toString(16).uppercase().padStart(4, '0')}")

        // Stream parser feeds into routing
        streamParser = StreamParser { packet -> routeIncomingPacket(packet) }

        // Audio engine
        audioEngine = AudioEngine(
            onRawBytesDecoded = { bytes, voiceMode ->
                lastRxVoiceMode = voiceMode    // read by packet handlers inside feed()
                streamParser.feed(bytes)
            },
            onLevelUpdate     = { rms, peak ->
                _rmsLevel.value = rms
                _diagnostics.value = _diagnostics.value.copy(rms = rms, peak = peak)
            }
        )

        // Pairing manager
        pairingManager = PairingManager(
            senderId   = senderId,
            scope      = viewModelScope,
            onTransmit = { packet -> transmitPacket(packet) }
        )
        pairingManager.onBeaconSent = { count ->
            if (!_isPairingReady.value) {
                _statusText.value = "Discovery beacon #$count sent. Waiting for the other device to answer…"
            }
        }
        pairingManager.onSasGenerated = { sas, peerFp ->
            _sasCode.value        = sas
            _peerFingerprint.value = peerFp
            _isPairingReady.value  = true
            _statusText.value = if (sessionRole == SessionRole.CLIENT) {
                "Host $peerFp found. This phone is now beeping its reply. Within ~10 s the other " +
                "device must show the SAME code. Only then press Confirm on both."
            } else {
                "Peer $peerFp answered! Check that both devices show the same code, then press Confirm on both."
            }
            Log.i(TAG, "SAS generated: $sas, peer: $peerFp")
        }
        pairingManager.onPairingComplete = { sessionId, cipher ->
            // The user confirmed the SAS code: remember this device for quick reconnects
            val pk = pairingManager.pairingKey
            val peer = pairingManager.peerSenderId
            if (pk != null && peer != 0) {
                knownStore.remember(peer, pk)
                refreshKnownDevices()
                Log.i(TAG, "Remembered device ${peer.toString(16).uppercase()}")
            }
            activateSession(sessionId, cipher)
        }

        // Reconnect to remembered devices
        reconnectManager = ReconnectManager(
            localId  = senderId,
            store    = knownStore,
            scope    = viewModelScope,
            transmit = { packet, voiceMode ->
                if (voiceMode) audioEngine.transmitBurst(listOf(FrameCodec.encode(packet))) {}
                else transmitPacket(packet)
            }
        )
        reconnectManager.onStatus = { text -> _statusText.value = text }
        reconnectManager.onFailed = { text -> _statusText.value = text }
        reconnectManager.onConnected = { sessionId, cipher, _ ->
            refreshKnownDevices()
            activateSession(sessionId, cipher)
        }
        refreshKnownDevices()
    }

    private fun refreshKnownDevices() {
        _knownDevices.value = knownStore.all()
    }

    /** CONNECT on a remembered device. The other device must press LISTEN & JOIN. */
    fun connectKnownDevice(peerId: Int) {
        if (!hasMicPermission()) {
            _statusText.value = "Microphone permission required. Please grant it and try again."
            pendingAction = { connectKnownDevice(peerId) }
            onRequestMicPermission?.invoke()
            return
        }
        sessionRole = SessionRole.HOST
        pairingManager.reset()
        _isPairingReady.value = false
        _sessionIdHex.value = "CALLING…"
        if (!audioEngine.startListening()) {
            _statusText.value = "Failed to open microphone. Check app permissions in Settings."
            return
        }
        if (!reconnectManager.connect(peerId)) {
            _statusText.value = "This device is no longer remembered. Pair again with CREATE SESSION."
            return
        }
        _screen.value = Screen.SESSION
    }

    fun forgetDevice(peerId: Int) {
        knownStore.forget(peerId)
        refreshKnownDevices()
    }

    // -----------------------------------------------------------------------
    // Navigation helpers
    // -----------------------------------------------------------------------

    fun navigateTo(screen: Screen) {
        if (screen == Screen.TEXT_CHAT) _unreadCount.value = 0
        _screen.value = screen
    }

    fun goHome() {
        leaveSession()
        _screen.value = Screen.HOME
    }

    // -----------------------------------------------------------------------
    // Session lifecycle
    // -----------------------------------------------------------------------

    fun createSession() {
        if (!hasMicPermission()) {
            _statusText.value = "Microphone permission required. Please grant it and try again."
            pendingAction = { createSession() }
            onRequestMicPermission?.invoke()
            return
        }
        sessionRole = SessionRole.HOST
        reconnectManager.reset()
        // Random 32-bit session ID in the range 0x10000000..0x8FFFFFFE (always positive, 8 hex digits)
        val sessionId = 0x10000000L + Random().nextInt(Int.MAX_VALUE).toLong() % 0x70000000L
        _sessionIdHex.value = sessionId.toString(16).uppercase().padStart(8, '0')
        _isPairingReady.value = false
        _statusText.value = "Transmitting acoustic discovery beacon…"
        val started = audioEngine.startListening()
        if (!started) {
            _statusText.value = "Failed to open microphone. Check app permissions in Settings."
            return
        }
        pairingManager.startHostPairing(sessionId)
        _screen.value = Screen.SESSION
    }

    fun joinSession() {
        if (!hasMicPermission()) {
            _statusText.value = "Microphone permission required. Please grant it and try again."
            pendingAction = { joinSession() }
            onRequestMicPermission?.invoke()
            return
        }
        sessionRole = SessionRole.CLIENT
        _isPairingReady.value = false
        _statusText.value = "Listening for the host's discovery beacon… (a beacon takes ~5 s to arrive)"
        _sessionIdHex.value = "LISTEN…"
        pairingManager.startClientPairing()
        reconnectManager.listen()     // also answer remembered devices pressing CONNECT
        val started = audioEngine.startListening()
        if (!started) {
            _statusText.value = "Failed to open microphone. Check app permissions in Settings."
            return
        }
        _screen.value = Screen.SESSION
    }

    /** Called by MainActivity when the permission dialog result comes back. */
    fun onMicPermissionResult(granted: Boolean) {
        if (granted) {
            pendingAction?.invoke()
        }
        pendingAction = null
    }

    private fun hasMicPermission(): Boolean =
        ContextCompat.checkSelfPermission(
            getApplication(),
            Manifest.permission.RECORD_AUDIO
        ) == PackageManager.PERMISSION_GRANTED

    fun confirmSas() {
        pairingManager.confirmPairing()
    }

    private fun activateSession(sessionId: Long, cipher: SessionCipher?) {
        if (activeSession?.sessionId == sessionId) return   // already active (repeated request)
        Log.i(TAG, "Session ${sessionId.toString(16).uppercase()} activated, cipher=${cipher != null}")
        activeSession?.close()
        activeSession = CommunicationSession(
            sessionId     = sessionId,
            localSenderId = senderId,
            cipher        = cipher,
            onTransmit    = { packet -> transmitPacket(packet) },
            scope         = viewModelScope,
            onTransmitCopies = { packet, copies ->
                audioEngine.transmitCopies(FrameCodec.encode(packet), copies)
            }
        ).also { sess ->
            sess.onFloorChanged = { state -> _floorState.value = state }
            sess.onVoiceProgress = { received, total ->
                _voiceStatus.value = "Receiving voice message… $received/$total parts"
            }
            sess.onVoiceMessage = { pcm8k, received, total ->
                val seconds = pcm8k.size / VoiceCodec.SAMPLE_RATE.toDouble()
                _voiceStatus.value = if (received == total) {
                    "Playing %.1f s voice message.".format(seconds)
                } else {
                    "Playing %.1f s voice message (%d of %d parts lost — move closer).".format(
                        seconds, total - received, total)
                }
                viewModelScope.launch(Dispatchers.Default) {
                    audioEngine.playSpeech(VoiceCodec.upsample8kTo16kNormalized(pcm8k))
                }
            }
            sess.onTextReceived = { text, sid ->
                val msg = ChatMessage(
                    sender    = "Node ${sid.toString(16).uppercase().padStart(4,'0')}",
                    text      = text,
                    timestamp = java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.getDefault())
                                    .format(java.util.Date()),
                    isLocal   = false
                )
                _chatMessages.value = _chatMessages.value + msg
                _lastIncoming.value = msg
                if (_screen.value != Screen.TEXT_CHAT) _unreadCount.value = _unreadCount.value + 1
            }
            sess.onVoiceReceived = { pcm ->
                audioEngine.playSpeech(pcm)
            }
        }

        val hexId = sessionId.toString(16).uppercase().padStart(8, '0')
        _sessionIdHex.value = "${hexId.substring(0,4)}-${hexId.substring(4)}"
        _sessionActive.value = true
        audioEngine.startListening()  // ensure listening if not already
        _screen.value = Screen.COMMUNICATION
    }

    fun leaveSession() {
        pairingManager.reset()
        reconnectManager.reset()
        refreshKnownDevices()
        recordingTicker?.cancel()
        audioEngine.stopRecording()
        activeSession?.close()
        activeSession = null
        _voiceStatus.value = ""
        _sessionActive.value = false
        _isPairingReady.value = false
        _floorState.value = FloorState.IDLE
        audioEngine.stopListening()
        streamParser.reset()
        _statusText.value = "Ready."
        _sasCode.value = "----"
        _peerFingerprint.value = "----"
        _chatMessages.value = emptyList()
        _lastIncoming.value = null
        _unreadCount.value = 0
    }

    // -----------------------------------------------------------------------
    // Push-to-Talk
    // -----------------------------------------------------------------------

    // Voice-message walkie-talkie: hold TALK to record, release to send.

    private var recordingTicker: Job? = null

    fun onPttPressed() {
        val sess = activeSession ?: return
        if (!sess.startTalk()) return
        _floorState.value = FloorState.TRANSMITTING
        audioEngine.startRecording(VoiceMessage.MAX_MESSAGE_SECONDS)
        recordingTicker?.cancel()
        recordingTicker = viewModelScope.launch {
            while (true) {
                val rec = audioEngine.recordedSeconds
                _voiceStatus.value = if (rec >= VoiceMessage.MAX_MESSAGE_SECONDS - 0.05) {
                    "Maximum 5 s reached — release TALK to send."
                } else {
                    "Recording… %.1f s / 5 s".format(rec)
                }
                delay(100)
            }
        }
    }

    fun onPttReleased() {
        val sess = activeSession ?: return
        if (sess.floorControl.state.value != FloorState.TRANSMITTING) return
        recordingTicker?.cancel()
        val pcm = audioEngine.stopRecording()

        if (pcm.size < AudioEngine.TARGET_SAMPLE_RATE * 3 / 10) {
            sess.cancelTalk()
            _floorState.value = sess.floorControl.state.value
            _voiceStatus.value = "Too short — hold TALK while you speak."
            return
        }
        _voiceStatus.value = "Encoding voice message…"

        viewModelScope.launch {
            val frames = withContext(Dispatchers.Default) { CommunicationSession.encodeVoice(pcm) }
            if (activeSession !== sess) return@launch           // session ended meanwhile
            val packets = sess.buildVoicePackets(frames)
            if (packets.isEmpty()) {
                sess.cancelTalk()
                _floorState.value = sess.floorControl.state.value
                _voiceStatus.value = "Recording was silent — nothing sent."
                return@launch
            }
            sess.floorControl.beginSending()
            _floorState.value = FloorState.SENDING
            sess.markVoiceSent(packets.size)

            val seconds = frames.size * VoiceCodec.FRAME_SIZE / VoiceCodec.SAMPLE_RATE.toDouble()
            val airSeconds = audioEngine.transmitBurst(packets.map { FrameCodec.encode(it) }) {
                viewModelScope.launch {
                    sess.floorControl.finishSending()
                    if (activeSession === sess) {
                        _floorState.value = sess.floorControl.state.value
                        _voiceStatus.value = "Voice message sent."
                    }
                }
            }
            _voiceStatus.value = "Sending %.1f s voice message — about %.0f s on air. Keep devices close and quiet."
                .format(seconds, airSeconds)
        }
    }

    // -----------------------------------------------------------------------
    // Text messaging
    // -----------------------------------------------------------------------

    fun sendTextMessage(text: String) {
        val sess = activeSession
        if (sess == null) {
            addSystemMessage("No active session.")
            return
        }
        val timestamp = java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.getDefault())
                            .format(java.util.Date())
        if (!sess.sendTextMessage(text)) {
            addSystemMessage("Message not sent: it is too long (limit about 495 bytes).")
            return
        }
        val msg = ChatMessage(sender = "You", text = text, timestamp = timestamp, isLocal = true)
        _chatMessages.value = _chatMessages.value + msg
    }

    private fun addSystemMessage(text: String) {
        val msg = ChatMessage(sender = "System", text = text, timestamp = "", isLocal = false)
        _chatMessages.value = _chatMessages.value + msg
    }

    // -----------------------------------------------------------------------
    // Routing incoming packets
    // -----------------------------------------------------------------------

    private fun routeIncomingPacket(packet: Packet) {
        Log.d(TAG, "Routing: ${packet.summary()}")
        when (packet.msgType) {
            MessageType.PAIR_REQUEST,
            MessageType.PAIR_ACCEPT -> pairingManager.handlePacket(packet)

            MessageType.RECONNECT_REQUEST,
            MessageType.RECONNECT_ACCEPT -> reconnectManager.handlePacket(packet, lastRxVoiceMode)

            else -> {
                val sess = activeSession
                if (sess != null && packet.sessionId == sess.sessionId) {
                    sess.handleIncomingPacket(packet)
                    // Update floor state from session
                    _floorState.value = sess.floorControl.state.value
                    // Update diagnostics stats
                    val s = sess.stats
                    _diagnostics.value = _diagnostics.value.copy(
                        packetsSent     = s.packetsSent,
                        packetsReceived = s.packetsReceived,
                        crcErrors       = s.crcErrors
                    )
                }
            }
        }
    }

    // -----------------------------------------------------------------------
    // Frame transmission
    // -----------------------------------------------------------------------

    private fun transmitPacket(packet: Packet) {
        val frameBytes = FrameCodec.encode(packet)
        audioEngine.transmit(frameBytes)
    }

    // -----------------------------------------------------------------------
    // Fingerprint
    // -----------------------------------------------------------------------

    fun getLocalFingerprint(): String {
        val hex = senderId.toString(16).uppercase().padStart(4, '0')
        return "${hex.substring(0,2)}-${hex.substring(2)}"
    }

    // -----------------------------------------------------------------------
    // Cleanup
    // -----------------------------------------------------------------------

    override fun onCleared() {
        super.onCleared()
        audioEngine.shutdown()
    }
}
