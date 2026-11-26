package com.ghosttalk.app.communication

import android.util.Log
import com.ghosttalk.app.crypto.CryptoEngine
import com.ghosttalk.app.crypto.SessionCipher
import com.ghosttalk.app.protocol.MessageType
import com.ghosttalk.app.protocol.Packet
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private const val TAG = "GhostTalk.Pairing"

// A pairing frame is ~4.4 s on air and the reply is another ~4.4 s, so the host
// waits long enough for a full reply before repeating. Must match Python pairing.py.
private const val BEACON_INTERVAL_MS = 11_000L
private const val MAX_BEACONS = 12

/**
 * Coordinates acoustic discovery and X25519 key exchange. Same flow as Python's PairingManager:
 *
 *   HOST   : sends PAIR_REQUEST(pubkey) every 11 s until a PAIR_ACCEPT arrives
 *   CLIENT : on PAIR_REQUEST -> derives keys, replies PAIR_ACCEPT(pubkey), shows SAS
 *   HOST   : on PAIR_ACCEPT  -> derives keys, stops beacon, shows SAS
 *   BOTH   : users compare the 4-digit SAS and press Confirm to enter the session
 */
class PairingManager(
    private val senderId: Int,
    private val scope: CoroutineScope,
    private val onTransmit: (Packet) -> Unit
) {
    private var crypto = CryptoEngine()
    var sessionCipher: SessionCipher? = null
        private set
    var sasCode: String = ""
        private set
    var isInitiator: Boolean = false
        private set
    var peerPublicKey: ByteArray? = null
        private set
    var peerFingerprintHex: String = ""
        private set
    var peerSenderId: Int = 0
        private set
    /** Long-term key for "remembered devices"; saved only after the user confirms the SAS. */
    var pairingKey: ByteArray? = null
        private set
    var currentSessionId: Long = 0L
        private set

    private var beaconJob: Job? = null
    private var replyPacket: Packet? = null

    var onSasGenerated: ((sas: String, peerFp: String) -> Unit)? = null
    var onPairingComplete: ((sessionId: Long, cipher: SessionCipher) -> Unit)? = null
    var onBeaconSent: ((count: Int) -> Unit)? = null

    // -----------------------------------------------------------------------
    // Lifecycle
    // -----------------------------------------------------------------------

    /** Stops any beacon and forgets pairing state. */
    fun reset() {
        beaconJob?.cancel()
        beaconJob = null
        crypto = CryptoEngine()
        sessionCipher = null
        sasCode = ""
        isInitiator = false
        peerPublicKey = null
        peerFingerprintHex = ""
        peerSenderId = 0
        pairingKey = null
        currentSessionId = 0L
        replyPacket = null
    }

    fun startHostPairing(sessionId: Long) {
        reset()
        isInitiator = true
        currentSessionId = sessionId

        val beacon = Packet(
            sessionId = sessionId,
            senderId  = senderId,
            seqNum    = 1,
            msgType   = MessageType.PAIR_REQUEST,
            payload   = crypto.publicKeyBytes
        )
        beaconJob = scope.launch {
            for (i in 1..MAX_BEACONS) {
                if (sessionCipher != null) break
                Log.i(TAG, "Broadcasting PAIR_REQUEST #$i for session ${sessionId.toString(16).uppercase()}")
                onTransmit(beacon)
                onBeaconSent?.invoke(i)
                delay(BEACON_INTERVAL_MS)
            }
        }
    }

    fun startClientPairing() {
        reset()
        isInitiator = false
    }

    // -----------------------------------------------------------------------
    // Incoming packet handling (both sides)
    // -----------------------------------------------------------------------

    fun handlePacket(packet: Packet) {
        when (packet.msgType) {
            MessageType.PAIR_REQUEST -> handlePairRequest(packet)
            MessageType.PAIR_ACCEPT  -> handlePairAccept(packet)
            else -> { /* Not a pairing packet */ }
        }
    }

    private fun handlePairRequest(packet: Packet) {
        if (isInitiator) {
            Log.i(TAG, "Ignoring PAIR_REQUEST while hosting (both devices pressed Create?)")
            return
        }

        // Repeated beacon from the same host: resend the same answer, keep the same SAS
        val reply = replyPacket
        if (reply != null && packet.sessionId == currentSessionId &&
            peerPublicKey?.contentEquals(packet.payload) == true) {
            Log.i(TAG, "Repeated PAIR_REQUEST, re-sending PAIR_ACCEPT")
            onTransmit(reply)
            return
        }

        Log.i(TAG, "Received PAIR_REQUEST from ${packet.senderId.toString(16).uppercase()}")
        currentSessionId   = packet.sessionId
        peerPublicKey      = packet.payload
        peerFingerprintHex = packet.senderId.toString(16).uppercase().padStart(4, '0')

        val keys = crypto.deriveSession(packet.payload, isInitiator = false)
        sessionCipher = keys.cipher
        sasCode = keys.sasCode
        pairingKey = keys.pairingKey
        peerSenderId = packet.senderId

        val accept = Packet(
            sessionId = currentSessionId,
            senderId  = senderId,
            seqNum    = 2,
            msgType   = MessageType.PAIR_ACCEPT,
            payload   = crypto.publicKeyBytes
        )
        replyPacket = accept
        onTransmit(accept)
        onSasGenerated?.invoke(sasCode, peerFingerprintHex)
    }

    private fun handlePairAccept(packet: Packet) {
        if (!isInitiator) return
        if (packet.sessionId != currentSessionId) return
        if (sessionCipher != null) return   // duplicate accept

        Log.i(TAG, "Received PAIR_ACCEPT from ${packet.senderId.toString(16).uppercase()}")
        beaconJob?.cancel()
        beaconJob = null
        peerPublicKey      = packet.payload
        peerFingerprintHex = packet.senderId.toString(16).uppercase().padStart(4, '0')

        val keys = crypto.deriveSession(packet.payload, isInitiator = true)
        sessionCipher = keys.cipher
        sasCode = keys.sasCode
        pairingKey = keys.pairingKey
        peerSenderId = packet.senderId
        onSasGenerated?.invoke(sasCode, peerFingerprintHex)
    }

    /** User pressed "Confirm SAS" — activate cipher and notify. */
    fun confirmPairing() {
        val cipher = sessionCipher ?: return
        onPairingComplete?.invoke(currentSessionId, cipher)
    }
}
