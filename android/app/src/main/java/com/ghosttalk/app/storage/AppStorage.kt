package com.ghosttalk.app.storage

import android.content.Context
import android.content.SharedPreferences

/**
 * Local persistent settings — mirrors Python's AppSettings / SettingsStorage.
 */
class AppStorage(context: Context) {

    private val prefs: SharedPreferences =
        context.getSharedPreferences("ghosttalk_prefs", Context.MODE_PRIVATE)

    fun loadOrCreateSenderId(): Int {
        val existing = prefs.getInt("sender_id", -1)
        if (existing != -1) return existing
        // Generate a new random 16-bit sender ID
        val newId = (System.currentTimeMillis() and 0xFFFF).toInt()
        prefs.edit().putInt("sender_id", newId).apply()
        return newId
    }

    fun getSampleRate(): Int = prefs.getInt("sample_rate", 16000)
    fun getSymbolRate(): Int = prefs.getInt("symbol_rate", 100)
    fun getFreqMark(): Float = prefs.getFloat("freq_mark", 1800f)
    fun getFreqSpace(): Float = prefs.getFloat("freq_space", 2200f)
    fun getVolume(): Float = prefs.getFloat("volume", 0.65f)

    fun saveSampleRate(v: Int)  { prefs.edit().putInt("sample_rate", v).apply() }
    fun saveSymbolRate(v: Int)  { prefs.edit().putInt("symbol_rate", v).apply() }
    fun saveFreqMark(v: Float)  { prefs.edit().putFloat("freq_mark", v).apply() }
    fun saveFreqSpace(v: Float) { prefs.edit().putFloat("freq_space", v).apply() }
    fun saveVolume(v: Float)    { prefs.edit().putFloat("volume", v).apply() }
}
