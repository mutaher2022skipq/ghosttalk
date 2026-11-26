package com.ghosttalk.app.dsp

import com.ghosttalk.app.protocol.MessageType
import java.io.ByteArrayOutputStream
import kotlin.math.*

/**
 * Acoustic BFSK streaming demodulator — matches Python's AcousticDemodulator
 * (core/dsp/demodulation.py, feed_streaming_samples).
 *
 * On-air frame:
 *   [pilot] [Barker-13] [AA AA 3D 4E] [13-byte header] [payload] [CRC16] [7E]
 *
 * State machine:
 *   SEARCH : find Barker-13 immediately followed by the AA AA 3D 4E frame head
 *            (checked at 4 sub-symbol timing offsets; the head check rejects noise hits).
 *   LOCKED : buffer is trimmed to start exactly at the Barker code. Read payload_len
 *            from the header, wait for the full frame, emit exactly that frame's bytes.
 */
class AcousticDemodulator(
    val sampleRate: Int   = 16000,
    val freqMark: Double  = 1800.0,
    val freqSpace: Double = 2200.0,
    val symbolRate: Int   = 100,
    private val syncThreshold: Double = 0.60
) {
    companion object {
        private val BARKER_13 = doubleArrayOf(1.0,1.0,1.0,1.0,1.0,-1.0,-1.0,1.0,1.0,-1.0,1.0,-1.0,1.0)
        private val FRAME_HEAD = intArrayOf(0xAA, 0xAA, 0x3D, 0x4E)
        private const val HEAD_BYTES = 17         // preamble(2) + sync(2) + header(13)
        private const val TAIL_BYTES = 3          // crc(2) + trailer(1)
        private const val MAX_PAYLOAD = 1024
        private const val MAX_HEAD_BIT_ERRORS = 3
    }

    val samplesPerSymbol: Int = sampleRate / symbolRate
    private val barkerNorm: Double = sqrt(BARKER_13.sumOf { it * it })

    private val cosMarkRef  = DoubleArray(samplesPerSymbol) { cos(2.0 * PI * freqMark  * it / sampleRate) }
    private val sinMarkRef  = DoubleArray(samplesPerSymbol) { sin(2.0 * PI * freqMark  * it / sampleRate) }
    private val cosSpaceRef = DoubleArray(samplesPerSymbol) { cos(2.0 * PI * freqSpace * it / sampleRate) }
    private val sinSpaceRef = DoubleArray(samplesPerSymbol) { sin(2.0 * PI * freqSpace * it / sampleRate) }

    // Growable sample buffer (primitive floats, no boxing)
    private var buf = FloatArray(sampleRate * 4)
    private var len = 0
    private var locked = false

    private val searchSamples = (BARKER_13.size + FRAME_HEAD.size * 8 + 2) * samplesPerSymbol

    /**
     * Feed new PCM samples (float32, -1..1) from the microphone.
     * Returns the bytes of every complete frame received (empty if none yet).
     */
    @Synchronized
    fun feedSamples(newSamples: FloatArray): ByteArray {
        append(newSamples)
        val out = ByteArrayOutputStream()
        val sps = samplesPerSymbol
        val nBarker = BARKER_13.size

        while (true) {
            if (!locked) {
                if (len < searchSamples) break
                val start = findFrameStart()
                if (start == null) {
                    // Keep a tail long enough to hold a frame start that is still arriving
                    if (len > searchSamples) dropFront(len - searchSamples)
                    break
                }
                dropFront(start)
                locked = true
                continue
            }

            // LOCKED: buffer starts exactly at the Barker code
            val headerSymbols = nBarker + HEAD_BYTES * 8
            if (len < headerSymbols * sps) break
            val head = bitsToBytes(symbolMetrics(0, headerSymbols), nBarker, HEAD_BYTES)
            val version    = head[4].toInt() and 0xFF
            val msgType    = head[13].toInt() and 0xFF
            val payloadLen = ((head[15].toInt() and 0xFF) shl 8) or (head[16].toInt() and 0xFF)

            val headOk = (head[2].toInt() and 0xFF) == FRAME_HEAD[2] &&
                         (head[3].toInt() and 0xFF) == FRAME_HEAD[3] &&
                         version == 1 &&
                         MessageType.isValid(msgType) &&
                         payloadLen <= MAX_PAYLOAD
            if (!headOk) {
                // False lock: skip one symbol and search again
                dropFront(sps)
                locked = false
                continue
            }

            val totalBytes = HEAD_BYTES + payloadLen + TAIL_BYTES
            val frameSymbols = nBarker + totalBytes * 8
            if (len < frameSymbols * sps) break   // wait for the rest of the frame

            out.write(bitsToBytes(symbolMetrics(0, frameSymbols), nBarker, totalBytes))
            dropFront(frameSymbols * sps)
            locked = false
        }
        return out.toByteArray()
    }

    @Synchronized
    fun reset() {
        len = 0
        locked = false
    }

    // -----------------------------------------------------------------------
    // Frame search
    // -----------------------------------------------------------------------

    /** Sample index where a Barker code + valid frame head begins, or null. */
    private fun findFrameStart(): Int? {
        val sps = samplesPerSymbol
        val nBarker = BARKER_13.size
        val headSymbols = FRAME_HEAD.size * 8

        var bestStart = -1
        var bestCorr = 0.0

        for (sub in intArrayOf(0, sps / 4, sps / 2, 3 * sps / 4)) {
            val nSym = (len - sub) / sps
            if (nSym < nBarker + headSymbols) continue
            val metrics = DoubleArray(nSym) { symbolMetric(sub + it * sps) }

            for (s in 0..(nSym - nBarker - headSymbols)) {
                val corr = correlateBarker(metrics, s)
                if (corr < syncThreshold) continue
                if (headBitErrors(metrics, s + nBarker) > MAX_HEAD_BIT_ERRORS) continue

                val start = sub + s * sps
                // Keep the earliest frame; among hits for that same frame, the best alignment
                if (bestStart < 0 || start < bestStart - sps ||
                    (abs(start - bestStart) < sps && corr > bestCorr)) {
                    bestStart = start
                    bestCorr = corr
                }
                break   // earliest valid hit for this timing offset
            }
        }
        return if (bestStart >= 0) bestStart else null
    }

    private fun headBitErrors(metrics: DoubleArray, from: Int): Int {
        var errors = 0
        for (b in FRAME_HEAD.indices) {
            for (bit in 0 until 8) {
                val expected = (FRAME_HEAD[b] shr (7 - bit)) and 1
                val got = if (metrics[from + b * 8 + bit] >= 0) 1 else 0
                if (expected != got) errors++
            }
        }
        return errors
    }

    private fun correlateBarker(metrics: DoubleArray, start: Int): Double {
        var dot = 0.0
        var normSq = 0.0
        for (i in BARKER_13.indices) {
            val m = metrics[start + i]
            dot += m * BARKER_13[i]
            normSq += m * m
        }
        val norm = sqrt(normSq)
        return if (norm < 1e-6) 0.0 else dot / (barkerNorm * norm)
    }

    // -----------------------------------------------------------------------
    // Symbol detection
    // -----------------------------------------------------------------------

    private fun symbolMetrics(fromSample: Int, count: Int): DoubleArray =
        DoubleArray(count) { symbolMetric(fromSample + it * samplesPerSymbol) }

    /** Soft metric for one symbol window: > 0 means mark (bit 1), < 0 means space (bit 0). */
    private fun symbolMetric(start: Int): Double {
        var iM = 0.0; var qM = 0.0; var iS = 0.0; var qS = 0.0
        for (i in 0 until samplesPerSymbol) {
            val s = buf[start + i].toDouble()
            iM += s * cosMarkRef[i];  qM += s * sinMarkRef[i]
            iS += s * cosSpaceRef[i]; qS += s * sinSpaceRef[i]
        }
        val pM = iM * iM + qM * qM
        val pS = iS * iS + qS * qS
        return (pM - pS) / (pM + pS + 1e-9)
    }

    /** Packs hard decisions (MSB first) starting at symbol [fromSymbol]. */
    private fun bitsToBytes(metrics: DoubleArray, fromSymbol: Int, numBytes: Int): ByteArray {
        val out = ByteArray(numBytes)
        for (i in 0 until numBytes) {
            var byte = 0
            for (bit in 0 until 8) {
                byte = (byte shl 1) or (if (metrics[fromSymbol + i * 8 + bit] >= 0) 1 else 0)
            }
            out[i] = byte.toByte()
        }
        return out
    }

    // -----------------------------------------------------------------------
    // Buffer helpers
    // -----------------------------------------------------------------------

    private fun append(samples: FloatArray) {
        if (len + samples.size > buf.size) {
            buf = buf.copyOf(maxOf(buf.size * 2, len + samples.size))
        }
        System.arraycopy(samples, 0, buf, len, samples.size)
        len += samples.size
    }

    private fun dropFront(n: Int) {
        val k = n.coerceIn(0, len)
        System.arraycopy(buf, k, buf, 0, len - k)
        len -= k
    }
}
