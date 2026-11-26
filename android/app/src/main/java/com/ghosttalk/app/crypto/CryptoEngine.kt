package com.ghosttalk.app.crypto

import org.bouncycastle.crypto.agreement.X25519Agreement
import org.bouncycastle.crypto.generators.X25519KeyPairGenerator
import org.bouncycastle.crypto.params.X25519KeyGenerationParameters
import org.bouncycastle.crypto.params.X25519PrivateKeyParameters
import org.bouncycastle.crypto.params.X25519PublicKeyParameters
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec
import kotlin.experimental.xor

/**
 * X25519 key exchange + HKDF-SHA256 + AES-256-GCM session cipher.
 * Mirrors Python's KeyExchange + SessionCipher exactly:
 *   - Same HKDF salt: "GhostTalk-Acoustic-Session-Salt"
 *   - Same context binding: "GhostTalk-v1-ECDH:" || pubA || pubB
 *   - Same nonce: salt(4B) || seqNum(8B big-endian)
 *   - Same SAS derivation: SHA-256(sharedSecret || context)[0:4] % 10000
 */
class CryptoEngine {

    // -----------------------------------------------------------------------
    // Key pair
    // -----------------------------------------------------------------------

    private val privateKey: X25519PrivateKeyParameters
    val publicKeyBytes: ByteArray

    init {
        val gen = X25519KeyPairGenerator()
        gen.init(X25519KeyGenerationParameters(SecureRandom()))
        val kp = gen.generateKeyPair()
        privateKey = kp.private as X25519PrivateKeyParameters
        publicKeyBytes = (kp.public as X25519PublicKeyParameters).encoded
    }

    // -----------------------------------------------------------------------
    // Key exchange
    // -----------------------------------------------------------------------

    data class SessionKeys(
        val cipher: SessionCipher,
        val sasCode: String,
        /** Long-term key for "remembered devices"; save it only after the SAS is confirmed. */
        val pairingKey: ByteArray
    )

    /**
     * Performs ECDH and derives session keys.
     * [isInitiator] = true for the HOST (Device A).
     */
    fun deriveSession(peerPublicBytes: ByteArray, isInitiator: Boolean): SessionKeys {
        val peerKey = X25519PublicKeyParameters(peerPublicBytes, 0)

        // ECDH shared secret
        val agreement = X25519Agreement()
        agreement.init(privateKey)
        val sharedSecret = ByteArray(agreement.agreementSize)
        agreement.calculateAgreement(peerKey, sharedSecret, 0)

        // Context binding (protocol v2) — same as Python handshake.py
        val myPub   = publicKeyBytes
        val peerPub = peerPublicBytes
        val prefix  = "GhostTalk-v2-ECDH:".toByteArray(Charsets.UTF_8)
        val context = if (isInitiator) {
            prefix + myPub + peerPub
        } else {
            prefix + peerPub + myPub
        }

        // HKDF-SHA256 → 104 bytes: [0:72] directional session keys, [72:104] pairing key
        val hkdfSalt = "GhostTalk-Acoustic-Session-Salt".toByteArray(Charsets.UTF_8)
        val okm = KeyDerivation.hkdfSha256(sharedSecret, hkdfSalt, context, 104)
        val cipher = KeyDerivation.directionalCipher(okm, isInitiator)
        val pairingKey = okm.copyOfRange(72, 104)

        // 4-digit SAS code
        val sasHash = sha256(sharedSecret + context)
        val sasNum  = ((sasHash[0].toInt() and 0xFF shl 24) or
                       (sasHash[1].toInt() and 0xFF shl 16) or
                       (sasHash[2].toInt() and 0xFF shl 8)  or
                       (sasHash[3].toInt() and 0xFF)).toLong() and 0xFFFFFFFFL
        val sasCode = (sasNum % 10000).toString().padStart(4, '0')

        return SessionKeys(cipher, sasCode, pairingKey)
    }

    private fun sha256(data: ByteArray): ByteArray {
        return java.security.MessageDigest.getInstance("SHA-256").digest(data)
    }
}

/**
 * Key derivation shared by pairing and reconnection — same as Python core/crypto/keys.py.
 *
 * Directional keys: 72 bytes of HKDF output =
 *   [0:32] key initiator→responder  [32:36] salt initiator→responder
 *   [36:68] key responder→initiator [68:72] salt responder→initiator
 * so the two devices never encrypt with the same (key, nonce) pair.
 */
object KeyDerivation {
    fun hkdfSha256(ikm: ByteArray, salt: ByteArray, info: ByteArray, length: Int): ByteArray {
        val prk = hmacSha256(salt, ikm)                       // extract
        val out = java.io.ByteArrayOutputStream()
        var prev = byteArrayOf()
        var counter = 1
        while (out.size() < length) {                         // expand
            prev = hmacSha256(prk, prev + info + byteArrayOf(counter.toByte()))
            out.write(prev)
            counter++
        }
        return out.toByteArray().copyOf(length)
    }

    fun hmacSha256(key: ByteArray, data: ByteArray): ByteArray {
        val mac = javax.crypto.Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(key, "HmacSHA256"))
        return mac.doFinal(data)
    }

    fun directionalCipher(okm: ByteArray, isInitiator: Boolean): SessionCipher {
        require(okm.size >= 72) { "need 72 bytes of key material" }
        val i2rKey = okm.copyOfRange(0, 32);  val i2rSalt = okm.copyOfRange(32, 36)
        val r2iKey = okm.copyOfRange(36, 68); val r2iSalt = okm.copyOfRange(68, 72)
        return if (isInitiator) SessionCipher(i2rKey, i2rSalt, r2iKey, r2iSalt)
               else SessionCipher(r2iKey, r2iSalt, i2rKey, i2rSalt)
    }
}

// -----------------------------------------------------------------------
// Session Cipher (AES-256-GCM, one key per direction, replay protection)
// -----------------------------------------------------------------------

class SessionCipher(
    sendKey: ByteArray,
    private val sendSalt: ByteArray,
    recvKey: ByteArray,
    private val recvSalt: ByteArray
) {
    private val sendSecret = SecretKeySpec(sendKey, "AES")
    private val recvSecret = SecretKeySpec(recvKey, "AES")
    private var sendSeq    = 0L
    private val seenSeqs   = mutableSetOf<Long>()
    private var maxSeenSeq = -1L
    private val replayWindow = 128

    /**
     * Encrypts [plaintext]. Returns ciphertext with 16-byte GCM tag appended.
     */
    fun encrypt(plaintext: ByteArray, seqNum: Long? = null): Pair<ByteArray, Long> {
        val seq = seqNum ?: sendSeq++
        val nonce = makeNonce(sendSalt, seq)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, sendSecret, GCMParameterSpec(128, nonce))
        val ciphertext = cipher.doFinal(plaintext)
        return Pair(ciphertext, seq)
    }

    /**
     * Decrypts and verifies [ciphertext] for [seqNum].
     * Throws [SecurityException] on replay or authentication failure.
     */
    fun decrypt(ciphertext: ByteArray, seqNum: Long): ByteArray {
        if (seqNum in seenSeqs)
            throw SecurityException("Replay detected: seq=$seqNum already processed")
        if (maxSeenSeq >= 0 && seqNum < maxSeenSeq - replayWindow)
            throw SecurityException("Replay rejected: seq=$seqNum outside window")

        val nonce = makeNonce(recvSalt, seqNum)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, recvSecret, GCMParameterSpec(128, nonce))
        val plaintext = cipher.doFinal(ciphertext)

        seenSeqs.add(seqNum)
        if (seqNum > maxSeenSeq) maxSeenSeq = seqNum

        // Prune old sequences
        val cutoff = maxSeenSeq - replayWindow
        seenSeqs.removeAll { it < cutoff }

        return plaintext
    }

    /** Nonce = salt(4B) || seqNum(8B big-endian) = 12 bytes total */
    private fun makeNonce(salt: ByteArray, seq: Long): ByteArray {
        val nonce = ByteArray(12)
        nonce[0] = salt[0]; nonce[1] = salt[1]; nonce[2] = salt[2]; nonce[3] = salt[3]
        // Big-endian 8-byte sequence number
        for (i in 0..7) nonce[4 + i] = ((seq shr (56 - i * 8)) and 0xFF).toByte()
        return nonce
    }
}
