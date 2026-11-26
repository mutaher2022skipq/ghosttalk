package com.ghosttalk.app.storage

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import android.util.Log
import org.json.JSONArray
import org.json.JSONObject
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

private const val TAG = "GhostTalk.KnownDevices"

data class KnownDevice(
    val peerId: Int,
    val pairingKey: ByteArray,
    val pairedAt: Long,
    val lastConnected: Long,
    val name: String = ""
) {
    val label: String get() = name.ifEmpty { "Device " + peerId.toString(16).uppercase().padStart(4, '0') }
}

/**
 * Remembered ("known") devices — same idea as Python storage/known_devices.py.
 *
 * Pairing keys are encrypted with an AES-256-GCM key held in the Android Keystore
 * (hardware-backed on most phones), so the key file is useless if copied off the phone.
 * Stored in app-private SharedPreferences; nothing ever leaves the device.
 */
class KnownDevicesStore(context: Context) {

    private val prefs = context.getSharedPreferences("ghosttalk_known_devices", Context.MODE_PRIVATE)
    private val devices = LinkedHashMap<Int, KnownDevice>()

    init { load() }

    // -----------------------------------------------------------------------
    // Android Keystore wrapping key
    // -----------------------------------------------------------------------

    private val keyAlias = "ghosttalk_known_devices_v1"

    private fun wrappingKey(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getEntry(keyAlias, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        gen.init(
            KeyGenParameterSpec.Builder(keyAlias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build()
        )
        return gen.generateKey()
    }

    private fun seal(plain: ByteArray): Pair<String, String> {
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE, wrappingKey())
        val ct = c.doFinal(plain)
        return Base64.encodeToString(c.iv, Base64.NO_WRAP) to Base64.encodeToString(ct, Base64.NO_WRAP)
    }

    private fun open(ivB64: String, ctB64: String): ByteArray {
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, wrappingKey(), GCMParameterSpec(128, Base64.decode(ivB64, Base64.NO_WRAP)))
        return c.doFinal(Base64.decode(ctB64, Base64.NO_WRAP))
    }

    // -----------------------------------------------------------------------
    // Persistence
    // -----------------------------------------------------------------------

    @Synchronized
    private fun load() {
        devices.clear()
        val raw = prefs.getString("devices", null) ?: return
        try {
            val arr = JSONArray(raw)
            for (i in 0 until arr.length()) {
                try {
                    val o = arr.getJSONObject(i)
                    val key = open(o.getString("iv"), o.getString("key"))
                    if (key.size != 32) continue
                    val d = KnownDevice(
                        peerId = o.getInt("peer_id"),
                        pairingKey = key,
                        pairedAt = o.optLong("paired_at", 0L),
                        lastConnected = o.optLong("last_connected", 0L),
                        name = o.optString("name", "")
                    )
                    devices[d.peerId] = d
                } catch (e: Exception) {
                    Log.w(TAG, "Skipping unreadable device record: ${e.message}")
                }
            }
        } catch (e: Exception) {
            Log.w(TAG, "Known-devices file unreadable: ${e.message}")
        }
    }

    @Synchronized
    private fun save() {
        val arr = JSONArray()
        for (d in devices.values) {
            val (iv, ct) = seal(d.pairingKey)
            arr.put(JSONObject().apply {
                put("peer_id", d.peerId)
                put("iv", iv)
                put("key", ct)
                put("paired_at", d.pairedAt)
                put("last_connected", d.lastConnected)
                put("name", d.name)
            })
        }
        prefs.edit().putString("devices", arr.toString()).apply()
    }

    // -----------------------------------------------------------------------
    // API
    // -----------------------------------------------------------------------

    @Synchronized
    fun remember(peerId: Int, pairingKey: ByteArray) {
        val now = System.currentTimeMillis()
        val old = devices[peerId]
        devices[peerId] = KnownDevice(peerId, pairingKey.copyOf(), now, now, old?.name ?: "")
        try { save() } catch (e: Exception) { Log.e(TAG, "Could not save device: ${e.message}") }
    }

    @Synchronized
    fun get(peerId: Int): KnownDevice? = devices[peerId]

    @Synchronized
    fun all(): List<KnownDevice> = devices.values.sortedByDescending { maxOf(it.lastConnected, it.pairedAt) }

    @Synchronized
    fun touch(peerId: Int) {
        val d = devices[peerId] ?: return
        devices[peerId] = d.copy(lastConnected = System.currentTimeMillis())
        try { save() } catch (e: Exception) { Log.e(TAG, "Could not save device: ${e.message}") }
    }

    @Synchronized
    fun forget(peerId: Int) {
        if (devices.remove(peerId) != null) {
            try { save() } catch (e: Exception) { Log.e(TAG, "Could not save device: ${e.message}") }
        }
    }
}
