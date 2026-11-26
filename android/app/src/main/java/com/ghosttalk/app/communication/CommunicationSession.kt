package com.ghosttalk.app.communication

import android.util.Log
import com.ghosttalk.app.audio.ImaAdpcm
import com.ghosttalk.app.audio.VoiceCodec
import com.ghosttalk.app.crypto.SessionCipher
import com.ghosttalk.app.protocol.MessageType
import com.ghosttalk.app.protocol.Packet
import com.ghosttalk.app.protocol.PacketFlags
import kotlinx.coroutines.CoroutineScope

private const val TAG = "GhostTalk.Session"

data class SessionStats(
    val packetsSent: Int     = 0,
    val packetsReceived: Int = 0,
    val crcErrors: Int       = 0,
    val packetLossCount: Int = 0,
    val lastSeqReceived: Int = 0
)

/**
 * Active two-way communication session. Mirrors Python's CommunicationSession.
 *
 * Push-to-talk is a voice-message walkie-talkie:
 *   TALK pressed  -> startTalk(): floor = TRANSMITTING, the app records the microphone
 *   TALK released -> buildVoicePackets(pcm): GT-LPC8 encode + encrypted fragments,
 *                    sent in voice mode (MFSK) by the caller; floor = SENDING
 *   receiver      -> reassembles fragments, onVoiceMessage(pcm8k, received, total)
 */
class CommunicationSession(
    val sessionId: Long,
    val localSenderId: Int,
    private val onTransmit: (Packet) -> Unit,
    private val cipher: SessionCipher? = null,
    scope: CoroutineScope,
    /** Sends one packet as several identical copies (text). Falls back to onTransmit. */
    private val onTransmitCopies: ((Packet, Int) -> Unit)? = null
) {
    val floorControl = FloorControl()
    val isEncrypted: Boolean get() = cipher != null

    private var nextSeq = 1
    private var nextVoiceId = 0
    // (senderId, seqNum) of packets already accepted, oldest first (duplicate dropping)
    private val recentRx = LinkedHashSet<Long>()
    private var _stats  = SessionStats()
    val stats: SessionStats get() = _stats

    // Callbacks to UI / ViewModel
    var onTextReceived:  ((text: String, senderId: Int) -> Unit)? = null
    var onVoiceReceived: ((pcmShort: ShortArray) -> Unit)? = null           // legacy ADPCM
    var onVoiceProgress: ((received: Int, total: Int) -> Unit)? = null
    var onVoiceMessage:  ((pcm8k: FloatArray, received: Int, total: Int) -> Unit)? = null
    var onFloorChanged:  ((FloorState) -> Unit)? = null

    private val reassembler = VoiceReassembler(
        scope,
        onProgress = { received, total ->
            if (floorControl.state.value != FloorState.RECEIVING) {
                floorControl.grantPeerFloor()
                onFloorChanged?.invoke(FloorState.RECEIVING)
            }
            onVoiceProgress?.invoke(received, total)
        },
        onComplete = { frames, received, total ->
            floorControl.releasePeerFloor()
            onFloorChanged?.invoke(floorControl.state.value)
            try {
                val pcm = VoiceCodec.decode(frames)
                Log.i(TAG, "Voice message received: ${pcm.size / 8000.0}s, $received/$total fragments")
                onVoiceMessage?.invoke(pcm, received, total)
            } catch (e: Exception) {
                Log.e(TAG, "Voice decode failed: ${e.message}")
            }
        }
    )

    // -----------------------------------------------------------------------
    // Sending
    // -----------------------------------------------------------------------

    private fun takeSeq(): Int {
        val seq = nextSeq
        nextSeq = (nextSeq + 1) and 0xFFFF
        if (nextSeq == 0) nextSeq = 1
        return seq
    }

    private fun makePacket(type: MessageType, plain: ByteArray, baseFlags: Int): Packet {
        val seq = takeSeq()
        var payload = plain
        var flags = baseFlags
        if (cipher != null) {
            payload = cipher.encrypt(plain, seq.toLong()).first
            flags = flags or PacketFlags.ENCRYPTED
        }
        return Packet(
            sessionId = sessionId, senderId = localSenderId, seqNum = seq,
            msgType = type, flags = flags, payload = payload
        )
    }

    fun sendTextMessage(text: String): Boolean {
        val data = text.toByteArray(Charsets.UTF_8)
        if (data.size > MAX_TEXT_BYTES) {
            Log.w(TAG, "Text too long (${data.size} bytes, max $MAX_TEXT_BYTES); not sent")
            return false
        }
        val pkt = makePacket(MessageType.TEXT_MESSAGE, data, PacketFlags.NONE)
        _stats = _stats.copy(packetsSent = _stats.packetsSent + 1)
        Log.i(TAG, "Sending text (${data.size} bytes, seq=${pkt.seqNum}, $TEXT_COPIES copies)")
        // Same ciphertext and nonce each time: a retransmission, not a nonce reuse
        val copies = onTransmitCopies
        if (copies != null) copies(pkt, TEXT_COPIES) else onTransmit(pkt)
        return true
    }

    /** TALK pressed: takes the floor. The caller records the microphone until release. */
    fun startTalk(): Boolean = floorControl.requestFloor()

    /** TALK released without a usable recording. */
    fun cancelTalk() = floorControl.releaseFloor()

    companion object {
        /** Each text frame is played this many times. Must match Python session.TEXT_COPIES. */
        const val TEXT_COPIES = 2
        /** Frame payload limit is 512 bytes; AES-GCM adds a 16-byte tag. */
        const val MAX_TEXT_BYTES = 512 - 16
        private const val RECENT_RX_LIMIT = 64

        /**
         * CPU-heavy step: 16 kHz recording -> GT-LPC8 frames (silence trimmed).
         * Pure function, safe to run on a background dispatcher.
         */
        fun encodeVoice(pcm16k: ShortArray): List<Long> {
            val maxLen = (VoiceMessage.MAX_MESSAGE_SECONDS * 16000).toInt()
            val clipped = if (pcm16k.size > maxLen) pcm16k.copyOf(maxLen) else pcm16k
            return VoiceMessage.trimSilence(VoiceCodec.encode(VoiceCodec.downsample16kTo8k(clipped)))
        }
    }

    /**
     * Splits encoded frames into encrypted VOICE_DATA fragment packets.
     * Call on the main thread (uses the sequence counter and cipher).
     */
    fun buildVoicePackets(frames: List<Long>): List<Packet> {
        if (frames.isEmpty()) return emptyList()

        val voiceId = nextVoiceId
        nextVoiceId = (nextVoiceId + 1) and 0xFF
        val payloads = VoiceMessage.splitIntoPayloads(frames, voiceId)
        return payloads.mapIndexed { i, payload ->
            var flags = PacketFlags.COMPRESSED or PacketFlags.IS_FRAGMENT
            if (i == payloads.size - 1) flags = flags or PacketFlags.LAST_FRAGMENT
            makePacket(MessageType.VOICE_DATA, payload, flags)
        }
    }

    fun markVoiceSent(count: Int) {
        _stats = _stats.copy(packetsSent = _stats.packetsSent + count)
    }

    // -----------------------------------------------------------------------
    // Receiving
    // -----------------------------------------------------------------------

    fun handleIncomingPacket(packet: Packet) {
        if (packet.sessionId != sessionId) {
            Log.w(TAG, "Ignored packet for wrong session ${packet.sessionId.toString(16).uppercase()}")
            return
        }

        // Text frames are sent more than once; keep the first copy only
        val rxKey = (packet.senderId.toLong() shl 16) or packet.seqNum.toLong()
        if (rxKey in recentRx) {
            Log.d(TAG, "Dropped duplicate copy of seq=${packet.seqNum}")
            return
        }

        // Packet loss tracking
        val prevSeq = _stats.lastSeqReceived
        val gap = if (prevSeq > 0) packet.seqNum - (prevSeq + 1) else 0
        _stats = _stats.copy(
            packetsReceived  = _stats.packetsReceived + 1,
            packetLossCount  = _stats.packetLossCount + maxOf(0, gap),
            lastSeqReceived  = packet.seqNum
        )

        // In an encrypted session every packet must be encrypted. The session ID is
        // sent over the air, so anyone nearby could otherwise inject plaintext messages.
        if (cipher != null && !packet.isEncrypted) {
            Log.w(TAG, "Dropped unencrypted packet seq=${packet.seqNum} in an encrypted session")
            return
        }

        // Decrypt if needed
        var payload = packet.payload
        if (packet.isEncrypted) {
            if (cipher == null) { Log.e(TAG, "Encrypted packet but no cipher!"); return }
            try {
                payload = cipher.decrypt(payload, packet.seqNum.toLong())
            } catch (e: Exception) {
                Log.e(TAG, "Decrypt failed for seq=${packet.seqNum}: ${e.message}")
                _stats = _stats.copy(crcErrors = _stats.crcErrors + 1)
                return
            }
        }

        // Remember only authenticated packets, so a forged frame cannot block the real one
        recentRx.add(rxKey)
        while (recentRx.size > RECENT_RX_LIMIT) recentRx.remove(recentRx.first())

        when (packet.msgType) {
            MessageType.TEXT_MESSAGE -> {
                val text = payload.toString(Charsets.UTF_8)
                Log.i(TAG, "Received text (${text.length} chars)")
                onTextReceived?.invoke(text, packet.senderId)
            }
            MessageType.TALK_START -> {
                Log.i(TAG, "Peer started talking")
                floorControl.grantPeerFloor()
                onFloorChanged?.invoke(FloorState.RECEIVING)
            }
            MessageType.VOICE_DATA -> {
                if ((packet.flags and PacketFlags.IS_FRAGMENT) != 0) {
                    try {
                        reassembler.add(packet.senderId, payload)
                    } catch (e: IllegalArgumentException) {
                        Log.w(TAG, "Bad voice fragment: ${e.message}")
                    }
                } else {
                    onVoiceReceived?.invoke(ImaAdpcm.decode(payload))
                }
            }
            MessageType.TALK_END -> {
                Log.i(TAG, "Peer ended talking")
                floorControl.releasePeerFloor()
                onFloorChanged?.invoke(floorControl.state.value)
            }
            MessageType.DISCONNECT -> {
                Log.i(TAG, "Peer disconnected")
            }
            else -> { /* other packet types */ }
        }
    }

    fun close() = reassembler.cancelAll()
}
