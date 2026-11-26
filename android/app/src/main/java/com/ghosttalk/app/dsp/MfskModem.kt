package com.ghosttalk.app.dsp

import com.ghosttalk.app.protocol.MessageType
import java.io.ByteArrayOutputStream
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/**
 * 17-tone IFK "voice mode" modem — port of Python core/dsp/mfsk.py (same on-air format).
 *
 *   Tones  : f_k = 1500 + 100*k Hz, k = 0..16; symbol = 10 ms (160 samples @ 16 kHz)
 *   Sync   : 16 symbols, absolute tones = Welch-Costas array COSTAS_16 (ends on tone 0)
 *   Data   : byte -> 2 nibbles (high first); IFK: tone[n] = (tone[n-1] + 1 + nibble) mod 17
 *   On air : [40 ms pilot 1400 Hz] [sync] [data] [20 ms silence]
 *
 * The receiver picks the strongest tone except the previous one (where the room echo is).
 */
object Mfsk {
    const val TONES = 17
    const val BASE_HZ = 1500.0
    const val SPACING_HZ = 100.0
    const val SYMBOL_RATE = 100
    const val PILOT_HZ = 1400.0
    val COSTAS_16 = intArrayOf(2, 8, 9, 12, 4, 14, 10, 15, 13, 7, 6, 3, 11, 1, 5, 0)

    fun toneHz(k: Int): Double = BASE_HZ + SPACING_HZ * k

    fun bytesToNibbles(data: ByteArray): IntArray {
        val out = IntArray(data.size * 2)
        for (i in data.indices) {
            val b = data[i].toInt() and 0xFF
            out[2 * i] = b shr 4
            out[2 * i + 1] = b and 0x0F
        }
        return out
    }

    fun nibblesToBytes(n: IntArray, count: Int = n.size): ByteArray =
        ByteArray(count / 2) { i -> ((n[2 * i] shl 4) or n[2 * i + 1]).toByte() }
}

class MfskModulator(val sampleRate: Int = 16000, amplitude: Double = 0.85) {
    private val sps = sampleRate / Mfsk.SYMBOL_RATE
    private val amp = amplitude.coerceIn(0.05, 1.0)
    private val symbolWaves: Array<FloatArray>

    init {
        val edge = maxOf(2, (sps * 0.1).toInt())
        val window = DoubleArray(sps) { 1.0 }
        for (i in 0 until edge) {
            val taper = 0.5 * (1.0 - cos(PI * i / edge))
            window[i] = taper
            window[sps - 1 - i] = taper
        }
        symbolWaves = Array(Mfsk.TONES) { k ->
            val f = Mfsk.toneHz(k)
            FloatArray(sps) { n -> (sin(2.0 * PI * f * n / sampleRate) * window[n]).toFloat() }
        }
    }

    /** Modulates one complete protocol frame (FrameCodec.encode output). */
    fun modulateFrame(frameBytes: ByteArray): FloatArray {
        val pilotLen = (sampleRate * 0.04).toInt()
        val tailLen = (sampleRate * 0.02).toInt()
        val nibbles = Mfsk.bytesToNibbles(frameBytes)
        val nSym = Mfsk.COSTAS_16.size + nibbles.size
        val out = FloatArray(pilotLen + nSym * sps + tailLen)

        val fade = minOf(200, pilotLen)
        for (i in 0 until pilotLen) {
            var s = sin(2.0 * PI * Mfsk.PILOT_HZ * i / sampleRate)
            if (i < fade) s *= i.toDouble() / fade
            out[i] = (s * amp).toFloat()
        }

        var pos = pilotLen
        fun put(tone: Int) {
            val wave = symbolWaves[tone]
            for (i in 0 until sps) out[pos + i] = (wave[i] * amp).toFloat()
            pos += sps
        }
        for (t in Mfsk.COSTAS_16) put(t)
        var prev = Mfsk.COSTAS_16.last()
        for (d in nibbles) {
            prev = (prev + 1 + d) % Mfsk.TONES
            put(prev)
        }
        return out   // tail stays zero (silence)
    }
}

class MfskDemodulator(val sampleRate: Int = 16000) {
    companion object {
        private val FRAME_HEAD = intArrayOf(0xAA, 0xAA, 0x3D, 0x4E)
        private val HEAD_NIBBLES = intArrayOf(0xA, 0xA, 0xA, 0xA, 0x3, 0xD, 0x4, 0xE)
        private const val HEAD_BYTES = 17
        private const val TAIL_BYTES = 3
        private const val MAX_PAYLOAD = 1024
        private const val SYNC_THRESHOLD = 0.35
        private const val MAX_HEAD_NIBBLE_ERRORS = 2
    }

    private val sps = sampleRate / Mfsk.SYMBOL_RATE
    private val nSync = Mfsk.COSTAS_16.size
    private val cosRef = Array(Mfsk.TONES) { k -> DoubleArray(sps) { n -> cos(2.0 * PI * Mfsk.toneHz(k) * n / sampleRate) } }
    private val sinRef = Array(Mfsk.TONES) { k -> DoubleArray(sps) { n -> sin(2.0 * PI * Mfsk.toneHz(k) * n / sampleRate) } }
    private val syncPrev = IntArray(nSync) { j -> if (j == 0) -1 else Mfsk.COSTAS_16[j - 1] }
    private val searchSamples = (nSync + HEAD_NIBBLES.size + 2) * sps

    private var buf = FloatArray(sampleRate * 4)
    private var len = 0
    private var locked = false

    @Synchronized
    fun reset() {
        len = 0
        locked = false
    }

    /** Feeds microphone samples; returns the bytes of every complete frame received. */
    @Synchronized
    fun feedSamples(newSamples: FloatArray): ByteArray {
        append(newSamples)
        val out = ByteArrayOutputStream()
        while (true) {
            if (!locked) {
                if (len < searchSamples) break
                val start = findFrameStart()
                if (start == null) {
                    if (len > searchSamples) dropFront(len - searchSamples)
                    break
                }
                dropFront(start)
                locked = true
                continue
            }

            val headerSyms = nSync + HEAD_BYTES * 2
            if (len < headerSyms * sps) break
            val head = Mfsk.nibblesToBytes(decodeAfterSync(0, HEAD_BYTES * 2))
            val version = head[4].toInt() and 0xFF
            val msgType = head[13].toInt() and 0xFF
            val payloadLen = ((head[15].toInt() and 0xFF) shl 8) or (head[16].toInt() and 0xFF)
            val headOk = (head[2].toInt() and 0xFF) == FRAME_HEAD[2] &&
                         (head[3].toInt() and 0xFF) == FRAME_HEAD[3] &&
                         version == 1 && MessageType.isValid(msgType) && payloadLen <= MAX_PAYLOAD
            if (!headOk) {
                dropFront(sps)
                locked = false
                continue
            }

            val total = HEAD_BYTES + payloadLen + TAIL_BYTES
            val frameSyms = nSync + total * 2
            if (len < frameSyms * sps) break
            out.write(Mfsk.nibblesToBytes(decodeAfterSync(0, total * 2)))
            dropFront(frameSyms * sps)
            locked = false
        }
        return out.toByteArray()
    }

    // -----------------------------------------------------------------------

    /** Tone energies for the symbol starting at sample [start]. */
    private fun energies(start: Int): DoubleArray {
        val e = DoubleArray(Mfsk.TONES)
        for (k in 0 until Mfsk.TONES) {
            val c = cosRef[k]; val s = sinRef[k]
            var i = 0.0; var q = 0.0
            for (n in 0 until sps) {
                val x = buf[start + n].toDouble()
                i += x * c[n]; q += x * s[n]
            }
            e[k] = i * i + q * q
        }
        return e
    }

    /** IFK-decodes [count] nibbles after the sync that starts at sample [syncStart]. */
    private fun decodeAfterSync(syncStart: Int, count: Int): IntArray {
        val out = IntArray(count)
        var prev = Mfsk.COSTAS_16.last()
        for (n in 0 until count) {
            val e = energies(syncStart + (nSync + n) * sps)
            e[prev] = -1.0
            var best = 0
            for (k in 1 until Mfsk.TONES) if (e[k] > e[best]) best = k
            out[n] = minOf(Math.floorMod(best - prev - 1, Mfsk.TONES), 15)
            prev = best
        }
        return out
    }

    private fun findFrameStart(): Int? {
        val need = nSync + HEAD_NIBBLES.size
        var bestStart = -1
        var bestScore = 0.0
        val step = maxOf(1, sps / 8)
        var sub = 0
        while (sub < sps) {
            val nSym = (len - sub) / sps
            if (nSym >= need) {
                // Share of each sync tone per symbol, ignoring the previous sync tone's echo
                val shares = Array(nSym) { DoubleArray(0) }
                for (s in 0 until nSym) shares[s] = energies(sub + s * sps)
                for (s in 0..(nSym - need)) {
                    var score = 0.0
                    for (j in 0 until nSync) {
                        val e = shares[s + j]
                        var total = 0.0
                        for (k in 0 until Mfsk.TONES) total += e[k]
                        val p = syncPrev[j]
                        if (p >= 0) total -= e[p]
                        score += e[Mfsk.COSTAS_16[j]] / (total + 1e-12)
                    }
                    score /= nSync
                    if (score < SYNC_THRESHOLD) continue
                    val head = decodeAfterSync(sub + s * sps, HEAD_NIBBLES.size)
                    var errors = 0
                    for (i in HEAD_NIBBLES.indices) if (head[i] != HEAD_NIBBLES[i]) errors++
                    if (errors > MAX_HEAD_NIBBLE_ERRORS) continue

                    val start = sub + s * sps
                    if (bestStart < 0 || start < bestStart - sps ||
                        (kotlin.math.abs(start - bestStart) < sps && score > bestScore)) {
                        bestStart = start
                        bestScore = score
                    }
                    break   // earliest valid hit for this timing offset
                }
            }
            sub += step
        }
        return if (bestStart >= 0) bestStart else null
    }

    private fun append(samples: FloatArray) {
        if (len + samples.size > buf.size) buf = buf.copyOf(maxOf(buf.size * 2, len + samples.size))
        System.arraycopy(samples, 0, buf, len, samples.size)
        len += samples.size
    }

    private fun dropFront(n: Int) {
        val k = n.coerceIn(0, len)
        System.arraycopy(buf, k, buf, 0, len - k)
        len -= k
    }
}
