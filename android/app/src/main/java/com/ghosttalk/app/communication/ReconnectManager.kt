package com.ghosttalk.app.communication

import android.util.Log
import com.ghosttalk.app.crypto.KeyDerivation
import com.ghosttalk.app.crypto.SessionCipher
import com.ghosttalk.app.protocol.MessageType
import com.ghosttalk.app.protocol.Packet
import com.ghosttalk.app.storage.KnownDevicesStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.security.SecureRandom

private const val TAG = "GhostTalk.Reconnect"

/**
 * Reconnect to a remembered device without comparing codes — same protocol as
 * Python communication/reconnect.py:
 *
 *   REQUEST (sender = initiator I):  R_id(2) || nI(6) || tagI(8)
 *   ACCEPT  (sender = responder R):  nR(6) || tagR(8)
 *   tagI = HMAC(PK, "GT-RQ" || sid || I || R || nI)[0:8]
 *   tagR = HMAC(PK, "GT-AC" || sid || I || R || nI || nR)[0:8]
 *   keys = HKDF(PK, "GhostTalk-Reconnect-Salt", "GT-RK" || sid || I || R || nI || nR, 72)
 *
 * Retries alternate voice mode (odd attempts) and text mode; the responder replies in
 * the mode it heard. All calls happen on the main thread.
 */
class ReconnectManager(
    private val localId: Int,
    private val store: KnownDevicesStore,
    private val scope: CoroutineScope,
    /** (packet, voiceMode) -> transmit */
    private val transmit: (Packet, Boolean) -> Unit
) {
    companion object {
        const val NONCE_LEN = 6
        const val TAG_LEN = 8
        const val REQUEST_LEN = 2 + NONCE_LEN + TAG_LEN
        const val ACCEPT_LEN = NONCE_LEN + TAG_LEN
        const val MAX_ATTEMPTS = 8
        const val WAIT_AFTER_VOICE_MODE_MS = 4_000L
        const val WAIT_AFTER_TEXT_MODE_MS = 9_000L
        private val SALT = "GhostTalk-Reconnect-Salt".toByteArray(Charsets.UTF_8)

        private fun ids(sid: Long, initiator: Int, responder: Int): ByteArray =
            ByteBuffer.allocate(8).putInt(sid.toInt()).putShort(initiator.toShort())
                .putShort(responder.toShort()).array()

        fun requestTag(pk: ByteArray, sid: Long, i: Int, r: Int, nI: ByteArray): ByteArray =
            KeyDerivation.hmacSha256(pk, "GT-RQ".toByteArray() + ids(sid, i, r) + nI).copyOf(TAG_LEN)

        fun acceptTag(pk: ByteArray, sid: Long, i: Int, r: Int, nI: ByteArray, nR: ByteArray): ByteArray =
            KeyDerivation.hmacSha256(pk, "GT-AC".toByteArray() + ids(sid, i, r) + nI + nR).copyOf(TAG_LEN)

        fun sessionCipher(pk: ByteArray, sid: Long, i: Int, r: Int, nI: ByteArray, nR: ByteArray,
                          isInitiator: Boolean): SessionCipher {
            val info = "GT-RK".toByteArray() + ids(sid, i, r) + nI + nR
            return KeyDerivation.directionalCipher(KeyDerivation.hkdfSha256(pk, SALT, info, 72), isInitiator)
        }
    }

    var onStatus: ((String) -> Unit)? = null
    var onFailed: ((String) -> Unit)? = null
    var onConnected: ((sessionId: Long, cipher: SessionCipher, peerId: Int) -> Unit)? = null

    private val random = SecureRandom()

    // Initiator state
    var callingPeer: Int? = null
        private set
    private var sid = 0L
    private var nI = ByteArray(0)
    private var request: Packet? = null
    private var attempt = 0
    private var retryJob: Job? = null

    // Responder state
    private var listening = false
    private val answered = HashMap<String, Packet>()

    fun reset() {
        retryJob?.cancel(); retryJob = null
        callingPeer = null
        request = null
        listening = false
        answered.clear()
    }

    /** Responder: accept reconnect requests from remembered devices. */
    fun listen() {
        retryJob?.cancel(); retryJob = null
        callingPeer = null
        request = null
        listening = true
    }

    /** Initiator: start calling a remembered device. Returns false if it is not remembered. */
    fun connect(peerId: Int): Boolean {
        val dev = store.get(peerId) ?: return false
        reset()
        callingPeer = peerId
        sid = 0x10000000L + (random.nextInt(Int.MAX_VALUE).toLong() % 0x70000000L)
        nI = ByteArray(NONCE_LEN).also { random.nextBytes(it) }
        val payload = ByteBuffer.allocate(2).putShort(peerId.toShort()).array() + nI +
                      requestTag(dev.pairingKey, sid, localId, peerId, nI)
        request = Packet(sessionId = sid, senderId = localId, seqNum = 1,
                         msgType = MessageType.RECONNECT_REQUEST, payload = payload)
        attempt = 0
        sendAttempt()
        return true
    }

    private fun hex(id: Int) = id.toString(16).uppercase().padStart(4, '0')

    private fun sendAttempt() {
        val req = request ?: return
        val peer = callingPeer ?: return
        if (attempt >= MAX_ATTEMPTS) {
            request = null
            callingPeer = null
            val msg = "Device ${hex(peer)} did not answer. On that device press LISTEN & JOIN, " +
                      "keep the devices close, then try again."
            Log.w(TAG, msg)
            onFailed?.invoke(msg)
            return
        }
        attempt++
        val voiceMode = attempt % 2 == 1
        val mode = if (voiceMode) "voice mode" else "text mode"
        Log.i(TAG, "RECONNECT_REQUEST #$attempt to ${hex(peer)} ($mode)")
        onStatus?.invoke("Calling device ${hex(peer)}… attempt $attempt/$MAX_ATTEMPTS ($mode). " +
                         "On the other device press LISTEN & JOIN.")
        transmit(req, voiceMode)
        retryJob = scope.launch {
            delay(if (voiceMode) WAIT_AFTER_VOICE_MODE_MS else WAIT_AFTER_TEXT_MODE_MS)
            sendAttempt()
        }
    }

    fun handlePacket(packet: Packet, voiceMode: Boolean) {
        when (packet.msgType) {
            MessageType.RECONNECT_REQUEST -> handleRequest(packet, voiceMode)
            MessageType.RECONNECT_ACCEPT  -> handleAccept(packet)
            else -> {}
        }
    }

    private fun handleRequest(packet: Packet, voiceMode: Boolean) {
        val p = packet.payload
        if (p.size != REQUEST_LEN) return
        val target = ((p[0].toInt() and 0xFF) shl 8) or (p[1].toInt() and 0xFF)
        if (target != localId) return
        val reqNonce = p.copyOfRange(2, 2 + NONCE_LEN)
        val tag = p.copyOfRange(2 + NONCE_LEN, REQUEST_LEN)
        val key = packet.sessionId.toString() + ":" + reqNonce.joinToString("") { "%02x".format(it) }

        answered[key]?.let {
            Log.i(TAG, "Repeated RECONNECT_REQUEST, re-sending RECONNECT_ACCEPT")
            transmit(it, voiceMode)
            return
        }
        if (callingPeer != null || !listening) return

        val dev = store.get(packet.senderId)
        if (dev == null) {
            onStatus?.invoke("Device ${hex(packet.senderId)} wants to reconnect but is not remembered here. " +
                             "Pair again (CREATE + LISTEN & JOIN).")
            return
        }
        val expected = requestTag(dev.pairingKey, packet.sessionId, packet.senderId, localId, reqNonce)
        if (!MessageDigest.isEqual(tag, expected)) {
            Log.w(TAG, "RECONNECT_REQUEST from ${hex(packet.senderId)} failed authentication")
            return
        }

        val nR = ByteArray(NONCE_LEN).also { random.nextBytes(it) }
        val accept = Packet(
            sessionId = packet.sessionId, senderId = localId, seqNum = 2,
            msgType = MessageType.RECONNECT_ACCEPT,
            payload = nR + acceptTag(dev.pairingKey, packet.sessionId, packet.senderId, localId, reqNonce, nR)
        )
        val cipher = sessionCipher(dev.pairingKey, packet.sessionId, packet.senderId, localId, reqNonce, nR, false)
        answered[key] = accept
        listening = false
        Log.i(TAG, "Remembered device ${hex(packet.senderId)} authenticated, accepting")
        transmit(accept, voiceMode)
        store.touch(packet.senderId)
        onConnected?.invoke(packet.sessionId, cipher, packet.senderId)
    }

    private fun handleAccept(packet: Packet) {
        val peer = callingPeer ?: return
        if (request == null || packet.sessionId != sid || packet.senderId != peer) return
        if (packet.payload.size != ACCEPT_LEN) return
        val dev = store.get(peer) ?: return
        val nR = packet.payload.copyOfRange(0, NONCE_LEN)
        val tag = packet.payload.copyOfRange(NONCE_LEN, ACCEPT_LEN)
        if (!MessageDigest.isEqual(tag, acceptTag(dev.pairingKey, sid, localId, peer, nI, nR))) {
            Log.w(TAG, "RECONNECT_ACCEPT failed authentication")
            return
        }
        val cipher = sessionCipher(dev.pairingKey, sid, localId, peer, nI, nR, true)
        retryJob?.cancel(); retryJob = null
        request = null
        callingPeer = null
        Log.i(TAG, "Reconnected to ${hex(peer)}")
        store.touch(peer)
        onConnected?.invoke(sid, cipher, peer)
    }
}
