package com.ghosttalk.app.dsp

import kotlin.math.*

/**
 * Acoustic CPFSK Modulator — Kotlin port of Python's AcousticModulator.
 *
 * Bit 1 → freq_mark (1800 Hz), Bit 0 → freq_space (2200 Hz)
 * Adds 40ms pilot tone + 13-bit Barker sync preamble.
 * Continuous-phase: phase is preserved across symbol boundaries.
 */
class AcousticModulator(
    val sampleRate: Int   = 16000,
    val freqMark: Double  = 1800.0,
    val freqSpace: Double = 2200.0,
    val freqPilot: Double = 1400.0,
    val symbolRate: Int   = 100,
    amplitude: Double     = 0.5
) {
    val samplesPerSymbol: Int = sampleRate / symbolRate
    private val amp: Double = amplitude.coerceIn(0.05, 0.85)

    // Barker-13 bits — same as Python BARKER_13_BITS
    private val barkerBits = intArrayOf(1,1,1,1,1,0,0,1,1,0,1,0,1)

    /**
     * Modulates [data] bytes into a PCM float32 audio waveform (values -1.0 .. 1.0).
     * Returns FloatArray at [sampleRate] Hz, mono.
     */
    fun modulateBytes(data: ByteArray, includePreamble: Boolean = true): FloatArray {
        val bits = mutableListOf<Int>()
        val output = mutableListOf<FloatArray>()
        var currentPhase = 0.0

        if (includePreamble) {
            // 1. Pilot tone 40ms
            val pilotSamples = (sampleRate * 0.04).toInt()
            val pilot = FloatArray(pilotSamples)
            for (i in 0 until pilotSamples) {
                val t = i.toDouble() / sampleRate
                pilot[i] = (sin(2.0 * PI * freqPilot * t)).toFloat()
            }
            // Fade-in first 200 samples
            val fadeLen = minOf(200, pilotSamples)
            for (i in 0 until fadeLen) {
                pilot[i] *= (i.toDouble() / fadeLen).toFloat()
            }
            output.add(pilot)
            currentPhase = (2.0 * PI * freqPilot * (pilotSamples.toDouble() / sampleRate)) % (2.0 * PI)

            // 2. Barker-13 sync sequence
            bits.addAll(barkerBits.toList())
        }

        // 3. Payload bytes → bits (MSB first)
        for (b in data) {
            val byte = b.toInt() and 0xFF
            for (shift in 7 downTo 0) {
                bits.add((byte shr shift) and 1)
            }
        }

        // 4. CPFSK symbol generation with raised-cosine pulse shaping
        val sps = samplesPerSymbol
        val t = DoubleArray(sps) { it.toDouble() / sampleRate }

        // Raised-cosine taper window
        val edgeLen = maxOf(2, (sps * 0.1).toInt())
        val window = DoubleArray(sps) { 1.0 }
        for (i in 0 until edgeLen) {
            val taper = 0.5 * (1.0 - cos(PI * i.toDouble() / edgeLen))
            window[i] = taper
            window[sps - 1 - i] = taper
        }

        for (bit in bits) {
            val freq = if (bit == 1) freqMark else freqSpace
            val symbol = FloatArray(sps)
            for (i in 0 until sps) {
                val phase = currentPhase + 2.0 * PI * freq * t[i]
                symbol[i] = (sin(phase) * window[i]).toFloat()
            }
            currentPhase = (currentPhase + 2.0 * PI * freq * (sps.toDouble() / sampleRate)) % (2.0 * PI)
            output.add(symbol)
        }

        if (includePreamble) {
            // Trailing silence 20ms
            output.add(FloatArray((sampleRate * 0.02).toInt()))
        }

        // Concatenate and apply amplitude
        val totalSamples = output.sumOf { it.size }
        val result = FloatArray(totalSamples)
        var pos = 0
        for (chunk in output) {
            for (s in chunk) result[pos++] = (s * amp).toFloat()
        }
        return result
    }

    /**
     * Converts FloatArray PCM [-1,1] to Int16Array for AudioTrack.
     */
    fun floatToInt16(samples: FloatArray): ShortArray {
        return ShortArray(samples.size) { i ->
            (samples[i].coerceIn(-1.0f, 1.0f) * 32767).toInt().toShort()
        }
    }
}
