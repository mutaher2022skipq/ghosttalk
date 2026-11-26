package com.ghosttalk.app.audio

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.util.Log
import com.ghosttalk.app.dsp.AcousticDemodulator
import com.ghosttalk.app.dsp.AcousticModulator
import com.ghosttalk.app.dsp.MfskDemodulator
import com.ghosttalk.app.dsp.MfskModulator
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

private const val TAG = "GhostTalk.AudioEngine"

/**
 * Central audio I/O engine — Android port of Python's AudioManager + AcousticChannel.
 *
 * Uses AudioRecord for capture and AudioTrack for playback.
 * Sample rate: 16000 Hz (matches Python desktop app).
 * Fallback: 44100 Hz with software downsampling if 16000 Hz not supported.
 */
class AudioEngine(
    /** (frame bytes, true if received in voice mode / MFSK) */
    private val onRawBytesDecoded: (ByteArray, Boolean) -> Unit,
    private val onLevelUpdate: (rms: Float, peak: Float) -> Unit
) {
    companion object {
        const val TARGET_SAMPLE_RATE = 16000
        const val CHANNEL_IN  = AudioFormat.CHANNEL_IN_MONO
        const val CHANNEL_OUT = AudioFormat.CHANNEL_OUT_MONO
        const val ENCODING    = AudioFormat.ENCODING_PCM_16BIT
    }

    // 0.85 is the modulator's maximum; phone speakers are small, so transmit as loud as is clean
    private val modulator   = AcousticModulator(sampleRate = TARGET_SAMPLE_RATE, amplitude = 0.85)
    private val demodulator = AcousticDemodulator(sampleRate = TARGET_SAMPLE_RATE)
    // 17-tone IFK "voice mode" modem for voice-message fragments
    private val mfskModulator   = MfskModulator(sampleRate = TARGET_SAMPLE_RATE, amplitude = 0.85)
    private val mfskDemodulator = MfskDemodulator(sampleRate = TARGET_SAMPLE_RATE)

    // Push-to-talk recording buffer (written by the capture loop)
    private val recLock = Any()
    @Volatile private var isRecording = false
    private var recBuffer = ShortArray(0)
    private var recLength = 0
    private var recMaxSamples = 5 * TARGET_SAMPLE_RATE

    private var audioRecord: AudioRecord? = null
    private var captureJob: Job? = null
    private val scope = CoroutineScope(Dispatchers.IO + SupervisorJob())

    @Volatile private var isListening  = false
    @Volatile private var isTransmitting = false

    private val _rmsLevel = MutableStateFlow(0f)
    val rmsLevel: StateFlow<Float> = _rmsLevel

    // -----------------------------------------------------------------------
    // Listening
    // -----------------------------------------------------------------------

    fun startListening(): Boolean {
        if (isListening) return true
        demodulator.reset()
        mfskDemodulator.reset()

        return try {
            val minBuf = AudioRecord.getMinBufferSize(TARGET_SAMPLE_RATE, CHANNEL_IN, ENCODING)
            if (minBuf == AudioRecord.ERROR || minBuf == AudioRecord.ERROR_BAD_VALUE) {
                Log.e(TAG, "getMinBufferSize failed — hardware may not support $TARGET_SAMPLE_RATE Hz")
                return false
            }
            val bufSize = maxOf(minBuf, TARGET_SAMPLE_RATE / 10 * 2)

            // Use a raw-ish mic source. VOICE_COMMUNICATION applies echo cancellation and
            // noise suppression, which treat our steady FSK tones as noise and erase them.
            var record = AudioRecord(
                MediaRecorder.AudioSource.MIC,
                TARGET_SAMPLE_RATE, CHANNEL_IN, ENCODING, bufSize
            )

            // Fallback: VOICE_RECOGNITION (also unprocessed on most devices)
            if (record.state != AudioRecord.STATE_INITIALIZED) {
                Log.w(TAG, "MIC source failed, falling back to VOICE_RECOGNITION")
                record.release()
                record = AudioRecord(
                    MediaRecorder.AudioSource.VOICE_RECOGNITION,
                    TARGET_SAMPLE_RATE, CHANNEL_IN, ENCODING, bufSize
                )
            }

            // Both sources failed — do not proceed
            if (record.state != AudioRecord.STATE_INITIALIZED) {
                Log.e(TAG, "AudioRecord failed to initialize on both sources")
                record.release()
                return false
            }

            record.startRecording()

            // Verify recording actually started
            if (record.recordingState != AudioRecord.RECORDSTATE_RECORDING) {
                Log.e(TAG, "AudioRecord.startRecording() did not enter RECORDING state")
                record.stop()
                record.release()
                return false
            }

            audioRecord = record
            isListening = true
            captureJob = scope.launch { captureLoop(bufSize / 2) }
            Log.i(TAG, "Listening started at $TARGET_SAMPLE_RATE Hz")
            true
        } catch (e: SecurityException) {
            Log.e(TAG, "RECORD_AUDIO permission denied: ${e.message}")
            isListening = false
            false
        } catch (e: IllegalArgumentException) {
            Log.e(TAG, "AudioRecord bad argument: ${e.message}")
            isListening = false
            false
        } catch (e: IllegalStateException) {
            Log.e(TAG, "AudioRecord illegal state: ${e.message}")
            isListening = false
            false
        } catch (e: Exception) {
            Log.e(TAG, "AudioRecord unexpected error: ${e.message}")
            isListening = false
            false
        }
    }

    private suspend fun captureLoop(readSamples: Int) = withContext(Dispatchers.IO) {
        val shortBuf = ShortArray(readSamples)
        Log.d(TAG, "Capture loop started, reading $readSamples samples/chunk")
        while (isListening && isActive) {
            val read = audioRecord?.read(shortBuf, 0, readSamples) ?: break
            if (read <= 0) continue
            if (isTransmitting) continue   // ignore own output feedback

            if (isRecording) {
                synchronized(recLock) {
                    val n = minOf(read, recMaxSamples - recLength)
                    if (n > 0) {
                        System.arraycopy(shortBuf, 0, recBuffer, recLength, n)
                        recLength += n
                    }
                }
            }

            val floats = FloatArray(read) { shortBuf[it].toFloat() / 32768f }

            // Level meter
            val rms = kotlin.math.sqrt(floats.map { it * it }.average().toFloat())
            val peak = floats.maxOf { kotlin.math.abs(it) }
            onLevelUpdate(rms, peak)
            _rmsLevel.value = rms

            // Demodulate: BFSK (pairing, text) and MFSK (voice) receivers both listen
            val decoded = demodulator.feedSamples(floats)
            if (decoded.isNotEmpty()) {
                withContext(Dispatchers.Main) { onRawBytesDecoded(decoded, false) }
            }
            val decodedVoice = mfskDemodulator.feedSamples(floats)
            if (decodedVoice.isNotEmpty()) {
                withContext(Dispatchers.Main) { onRawBytesDecoded(decodedVoice, true) }
            }
        }
        Log.d(TAG, "Capture loop ended")
    }

    fun stopListening() {
        isListening = false
        captureJob?.cancel()
        captureJob = null
        audioRecord?.stop()
        audioRecord?.release()
        audioRecord = null
        Log.i(TAG, "Listening stopped")
    }

    // -----------------------------------------------------------------------
    // Playback / Transmission
    // -----------------------------------------------------------------------

    /**
     * Modulates [frameBytes] into audio and plays it through the speaker.
     * Runs in a background coroutine so it never blocks the UI thread.
     */
    // Serialises transmissions so two frames never play over each other
    private val txMutex = Mutex()

    fun transmit(frameBytes: ByteArray) {
        scope.launch(Dispatchers.IO) {
            txMutex.withLock {
                isTransmitting = true
                // Half-duplex: a partially received frame is lost while we talk
                demodulator.reset()
                mfskDemodulator.reset()
                try {
                    val pcmFloat = modulator.modulateBytes(frameBytes)
                    val pcmShort = modulator.floatToInt16(pcmFloat)
                    playPcmBlocking(pcmShort)
                    val durationSec = "%.2f".format(pcmFloat.size.toDouble() / TARGET_SAMPLE_RATE)
                    Log.i(TAG, "Transmitted ${frameBytes.size} bytes → ${pcmFloat.size} samples (${durationSec}s)")
                } catch (e: Exception) {
                    Log.e(TAG, "Transmission error: ${e.message}")
                } finally {
                    delay(100) // let room echo die down before listening again
                    demodulator.reset()
                    mfskDemodulator.reset()
                    isTransmitting = false
                }
            }
        }
    }

    /**
     * Plays the same BFSK frame [copies] times as one sound, 0.3 s of silence between.
     * Text has no ACK, so a repeat gives the receiver a second chance. Same as Python
     * AcousticChannel.transmit_copies.
     */
    fun transmitCopies(frameBytes: ByteArray, copies: Int) {
        scope.launch(Dispatchers.IO) {
            txMutex.withLock {
                isTransmitting = true
                demodulator.reset()
                mfskDemodulator.reset()
                try {
                    val one = modulator.floatToInt16(modulator.modulateBytes(frameBytes))
                    val gap = (TARGET_SAMPLE_RATE * 0.3).toInt()
                    val n = maxOf(1, copies)
                    val pcm = ShortArray(one.size * n + gap * (n - 1))
                    var pos = 0
                    for (i in 0 until n) {
                        if (i > 0) pos += gap
                        System.arraycopy(one, 0, pcm, pos, one.size)
                        pos += one.size
                    }
                    playPcmBlocking(pcm)
                    Log.i(TAG, "Transmitted $n copies of ${frameBytes.size} bytes " +
                        "(${"%.2f".format(pcm.size.toDouble() / TARGET_SAMPLE_RATE)}s)")
                } catch (e: Exception) {
                    Log.e(TAG, "Transmission error: ${e.message}")
                } finally {
                    delay(100)
                    demodulator.reset()
                    mfskDemodulator.reset()
                    isTransmitting = false
                }
            }
        }
    }

    /**
     * Voice mode: modulates several frames with the MFSK modem and plays them as one
     * continuous sound. Returns the on-air duration in seconds immediately; [onDone]
     * runs (on a background thread) when playback has finished.
     */
    fun transmitBurst(frames: List<ByteArray>, onDone: () -> Unit): Double {
        val gap = FloatArray((TARGET_SAMPLE_RATE * 0.03).toInt())
        val parts = ArrayList<FloatArray>()
        for (f in frames) {
            parts.add(mfskModulator.modulateFrame(f))
            parts.add(gap)
        }
        val total = parts.sumOf { it.size }
        val pcm = ShortArray(total)
        var pos = 0
        for (p in parts) for (s in p) pcm[pos++] = (s.coerceIn(-1f, 1f) * 32767).toInt().toShort()
        val durationSec = total.toDouble() / TARGET_SAMPLE_RATE

        scope.launch(Dispatchers.IO) {
            txMutex.withLock {
                isTransmitting = true
                demodulator.reset()
                mfskDemodulator.reset()
                try {
                    Log.i(TAG, "Voice-mode transmitting ${frames.size} fragments (${"%.1f".format(durationSec)}s)")
                    playPcmBlocking(pcm)
                } catch (e: Exception) {
                    Log.e(TAG, "Voice transmission error: ${e.message}")
                } finally {
                    delay(100)
                    demodulator.reset()
                    mfskDemodulator.reset()
                    isTransmitting = false
                    onDone()
                }
            }
        }
        return durationSec
    }

    // -----------------------------------------------------------------------
    // Push-to-talk recording
    // -----------------------------------------------------------------------

    fun startRecording(maxSeconds: Double) {
        synchronized(recLock) {
            recMaxSamples = (maxSeconds * TARGET_SAMPLE_RATE).toInt()
            recBuffer = ShortArray(recMaxSamples)
            recLength = 0
        }
        isRecording = true
    }

    /** Stops recording and returns the 16 kHz samples captured since startRecording(). */
    fun stopRecording(): ShortArray {
        isRecording = false
        synchronized(recLock) {
            val out = recBuffer.copyOf(recLength)
            recBuffer = ShortArray(0)
            recLength = 0
            return out
        }
    }

    val recordedSeconds: Double
        get() = synchronized(recLock) { recLength.toDouble() / TARGET_SAMPLE_RATE }

    /**
     * Plays raw PCM speech (decoded voice frame) through the speaker.
     */
    fun playSpeech(pcmShort: ShortArray) {
        scope.launch(Dispatchers.IO) {
            playPcmBlocking(pcmShort)
        }
    }

    private fun playPcmBlocking(pcm: ShortArray) {
        if (pcm.isEmpty()) return
        val minBuf = AudioTrack.getMinBufferSize(TARGET_SAMPLE_RATE, CHANNEL_OUT, ENCODING)
        // Streaming mode: works for long voice bursts (static buffers have size limits)
        val bufSize = maxOf(minBuf * 4, TARGET_SAMPLE_RATE / 5 * 2)

        val track = AudioTrack.Builder()
            .setAudioAttributes(
                // USAGE_MEDIA plays through the loudspeaker at media volume.
                // USAGE_VOICE_COMMUNICATION can route to the quiet earpiece instead.
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                    .build()
            )
            .setAudioFormat(
                AudioFormat.Builder()
                    .setSampleRate(TARGET_SAMPLE_RATE)
                    .setChannelMask(CHANNEL_OUT)
                    .setEncoding(ENCODING)
                    .build()
            )
            .setBufferSizeInBytes(bufSize)
            .setTransferMode(AudioTrack.MODE_STREAM)
            .build()

        try {
            track.play()
            var written = 0
            while (written < pcm.size) {
                val n = track.write(pcm, written, pcm.size - written)   // blocks until queued
                if (n <= 0) break
                written += n
            }
            // Wait until the queued audio has actually been played
            val deadline = System.currentTimeMillis() +
                (pcm.size.toLong() * 1000L) / TARGET_SAMPLE_RATE + 1000L
            while (track.playbackHeadPosition < written && System.currentTimeMillis() < deadline) {
                Thread.sleep(20)
            }
            track.stop()
        } finally {
            track.release()
        }
    }

    fun shutdown() {
        stopListening()
        scope.cancel()
    }
}
