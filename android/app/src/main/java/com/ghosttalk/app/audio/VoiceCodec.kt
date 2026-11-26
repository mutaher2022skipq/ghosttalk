package com.ghosttalk.app.audio

import java.util.Random
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.asin
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.log10
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * GT-LPC8 voice codec (1100 bit/s) — port of Python core/codec/lpc_voice.py.
 * The bitstream and quantizer tables are identical, so messages play across devices.
 *
 *   8000 Hz, frame = 320 samples (40 ms), 44 bits per frame, packed MSB-first:
 *     pitch 7 bits (0 = unvoiced, lag = 19 + code), gain 5 bits (0 = silence,
 *     RMS = 10^((2*code - 64)/20)), k1..k8 with 6,5,5,4,4,3,3,2 bits (arcsine-quantized).
 */
object VoiceCodec {
    const val SAMPLE_RATE = 8000
    const val FRAME_SIZE = 320
    const val ORDER = 8
    const val FRAME_BITS = 44

    private val K_BITS = intArrayOf(6, 5, 5, 4, 4, 3, 3, 2)
    private val K_MAX = doubleArrayOf(0.99, 0.97, 0.95, 0.90, 0.90, 0.85, 0.80, 0.70)
    private const val MIN_LAG = 20
    private const val MAX_LAG = 146
    private const val PRE_EMPHASIS = 0.9
    private const val SILENCE_RMS = 0.002
    private const val VOICED_THRESHOLD = 0.5

    private val WINDOW = DoubleArray(FRAME_SIZE) { 0.54 - 0.46 * cos(2.0 * PI * it / (FRAME_SIZE - 1)) }
    private val LAG_WINDOW = DoubleArray(ORDER + 1) {
        val x = 2.0 * PI * 60.0 * it / SAMPLE_RATE
        exp(-0.5 * x * x)
    }

    // -----------------------------------------------------------------------
    // Quantizers (must match lpc_voice.py)
    // -----------------------------------------------------------------------

    fun quantizeK(k: Double, i: Int): Int {
        val a = asin(K_MAX[i])
        val levels = (1 shl K_BITS[i]) - 1
        val x = asin(k.coerceIn(-K_MAX[i], K_MAX[i]))
        return ((x + a) / (2.0 * a) * levels).roundToInt().coerceIn(0, levels)
    }

    fun dequantizeK(code: Int, i: Int): Double {
        val a = asin(K_MAX[i])
        val levels = (1 shl K_BITS[i]) - 1
        return sin(-a + code * 2.0 * a / levels)
    }

    fun quantizeGain(rms: Double): Int {
        if (rms <= 0.0) return 0
        val db = 20.0 * log10(rms)
        return ((db + 64.0) / 2.0).roundToInt().coerceIn(1, 31)
    }

    fun dequantizeGain(code: Int): Double = if (code == 0) 0.0 else 10.0.pow((2.0 * code - 64.0) / 20.0)

    // -----------------------------------------------------------------------
    // Bit packing
    // -----------------------------------------------------------------------

    fun packFrame(pitch: Int, gain: Int, kCodes: IntArray): Long {
        var v = ((pitch and 0x7F).toLong() shl 5) or (gain and 0x1F).toLong()
        for (i in 0 until ORDER) v = (v shl K_BITS[i]) or (kCodes[i] and ((1 shl K_BITS[i]) - 1)).toLong()
        return v
    }

    /** Returns [pitch, gain, k1..k8] codes. */
    fun unpackFrame(value: Long): IntArray {
        val out = IntArray(2 + ORDER)
        var v = value
        for (i in ORDER - 1 downTo 0) {
            out[2 + i] = (v and ((1L shl K_BITS[i]) - 1)).toInt()
            v = v shr K_BITS[i]
        }
        out[1] = (v and 0x1F).toInt()
        out[0] = ((v shr 5) and 0x7F).toInt()
        return out
    }

    fun isSilent(value: Long): Boolean = unpackFrame(value)[1] == 0

    fun packFrames(frames: List<Long>): ByteArray {
        val totalBits = frames.size * FRAME_BITS
        val out = ByteArray((totalBits + 7) / 8)
        var bitPos = 0
        for (f in frames) {
            for (b in FRAME_BITS - 1 downTo 0) {
                if (((f shr b) and 1L) == 1L) {
                    out[bitPos / 8] = (out[bitPos / 8].toInt() or (0x80 ushr (bitPos % 8))).toByte()
                }
                bitPos++
            }
        }
        return out
    }

    fun unpackFrames(data: ByteArray, offset: Int, count: Int): List<Long> {
        require((data.size - offset) * 8 >= count * FRAME_BITS) { "not enough data for frame count" }
        val frames = ArrayList<Long>(count)
        var bitPos = offset * 8
        repeat(count) {
            var v = 0L
            repeat(FRAME_BITS) {
                val bit = (data[bitPos / 8].toInt() shr (7 - bitPos % 8)) and 1
                v = (v shl 1) or bit.toLong()
                bitPos++
            }
            frames.add(v)
        }
        return frames
    }

    // -----------------------------------------------------------------------
    // LPC helpers
    // -----------------------------------------------------------------------

    private fun levinson(r: DoubleArray): DoubleArray {
        val a = DoubleArray(ORDER + 1); a[0] = 1.0
        val k = DoubleArray(ORDER)
        var err = r[0]
        for (i in 1..ORDER) {
            if (err <= 1e-12) break
            var acc = r[i]
            for (j in 1 until i) acc += a[j] * r[i - j]
            val ki = (-acc / err).coerceIn(-0.999, 0.999)
            k[i - 1] = ki
            val prev = a.copyOf()
            for (j in 1 until i) a[j] = prev[j] + ki * prev[i - j]
            a[i] = ki
            err *= 1.0 - ki * ki
        }
        return k
    }

    private fun kToA(k: DoubleArray): DoubleArray {
        val a = DoubleArray(ORDER + 1); a[0] = 1.0
        for (i in 1..ORDER) {
            val ki = k[i - 1]
            val prev = a.copyOf()
            for (j in 1 until i) a[j] = prev[j] + ki * prev[i - j]
            a[i] = ki
        }
        return a
    }

    private fun estimatePitch(frame: DoubleArray): Int {
        val mean = frame.average()
        val x = DoubleArray(frame.size) { frame[it] - mean }
        val scores = DoubleArray(MAX_LAG + 1)
        var bestLag = 0
        var bestR = 0.0
        for (lag in MIN_LAG..MAX_LAG) {
            var ab = 0.0; var aa = 0.0; var bb = 0.0
            for (n in lag until x.size) {
                ab += x[n] * x[n - lag]; aa += x[n] * x[n]; bb += x[n - lag] * x[n - lag]
            }
            val r = ab / (sqrt(aa * bb) + 1e-12)
            scores[lag] = r
            if (r > bestR) { bestR = r; bestLag = lag }
        }
        if (bestR < VOICED_THRESHOLD) return 0
        for (div in intArrayOf(4, 3, 2)) {
            val lag = (bestLag.toDouble() / div).roundToInt()
            if (lag >= MIN_LAG && scores[lag] >= 0.85 * bestR) return lag
        }
        return bestLag
    }

    // -----------------------------------------------------------------------
    // Encoder
    // -----------------------------------------------------------------------

    /** Encodes 8 kHz audio (-1..1) into 44-bit frames. */
    fun encode(pcm8k: DoubleArray): List<Long> {
        val nFrames = pcm8k.size / FRAME_SIZE
        val frames = ArrayList<Long>(nFrames)
        var prevSample = 0.0
        val zeroK = IntArray(ORDER) { quantizeK(0.0, it) }

        for (f in 0 until nFrames) {
            val frame = DoubleArray(FRAME_SIZE) { pcm8k[f * FRAME_SIZE + it] }
            val pe = DoubleArray(FRAME_SIZE)
            pe[0] = frame[0] - PRE_EMPHASIS * prevSample
            for (n in 1 until FRAME_SIZE) pe[n] = frame[n] - PRE_EMPHASIS * frame[n - 1]
            prevSample = frame[FRAME_SIZE - 1]

            var sq = 0.0
            for (s in frame) sq += s * s
            if (sqrt(sq / FRAME_SIZE) < SILENCE_RMS) {
                frames.add(packFrame(0, 0, zeroK))
                continue
            }

            val w = DoubleArray(FRAME_SIZE) { pe[it] * WINDOW[it] }
            val r = DoubleArray(ORDER + 1) { lag ->
                var acc = 0.0
                for (n in lag until FRAME_SIZE) acc += w[n] * w[n - lag]
                acc
            }
            r[0] *= 1.0001
            for (i in r.indices) r[i] *= LAG_WINDOW[i]
            val k = levinson(r)
            val kCodes = IntArray(ORDER) { quantizeK(k[it], it) }

            // Gain = RMS of the prediction residual with the quantized filter
            val a = kToA(DoubleArray(ORDER) { dequantizeK(kCodes[it], it) })
            var resSq = 0.0
            for (n in ORDER until FRAME_SIZE) {
                var e = pe[n]
                for (j in 1..ORDER) e += a[j] * pe[n - j]
                resSq += e * e
            }
            val gain = quantizeGain(sqrt(resSq / (FRAME_SIZE - ORDER)))

            val lag = estimatePitch(frame)
            val pitch = if (lag == 0) 0 else (lag - 19).coerceIn(1, 127)
            frames.add(packFrame(pitch, gain, kCodes))
        }
        return frames
    }

    // -----------------------------------------------------------------------
    // Decoder
    // -----------------------------------------------------------------------

    /** Decodes frames in order; null = lost frame (silence). Returns 8 kHz audio. */
    fun decode(frames: List<Long?>): FloatArray {
        val out = FloatArray(frames.size * FRAME_SIZE)
        val rng = Random(1234)
        var prevK = DoubleArray(ORDER)
        var prevGain = 0.0
        var pulsePos = 0
        val hist = DoubleArray(ORDER)       // last outputs of 1/A(z), newest first
        var deemph = 0.0
        val subframes = 4
        val subLen = FRAME_SIZE / subframes

        for ((fi, value) in frames.withIndex()) {
            val k: DoubleArray
            val gain: Double
            val lag: Int
            if (value == null) {
                k = prevK; gain = 0.0; lag = 0
            } else {
                val c = unpackFrame(value)
                k = DoubleArray(ORDER) { dequantizeK(c[2 + it], it) }
                gain = dequantizeGain(c[1])
                lag = if (c[0] == 0) 0 else c[0] + 19
            }

            for (s in 0 until subframes) {
                val wgt = (s + 1).toDouble() / subframes
                val ks = DoubleArray(ORDER) { prevK[it] * (1.0 - wgt) + k[it] * wgt }
                val gs = prevGain * (1.0 - wgt) + gain * wgt
                val a = kToA(ks)

                for (n in 0 until subLen) {
                    var exc: Double
                    if (lag > 0) {
                        exc = 0.0
                        pulsePos--
                        if (pulsePos <= 0) {
                            exc = sqrt(lag.toDouble())
                            pulsePos += lag
                        }
                        exc += 0.15 * rng.nextGaussian()
                    } else {
                        exc = rng.nextGaussian()
                    }
                    exc *= gs

                    var y = exc
                    for (j in 0 until ORDER) y -= a[j + 1] * hist[j]
                    for (j in ORDER - 1 downTo 1) hist[j] = hist[j - 1]
                    hist[0] = y
                    deemph = y + PRE_EMPHASIS * deemph
                    out[fi * FRAME_SIZE + s * subLen + n] = deemph.coerceIn(-1.0, 1.0).toFloat()
                }
            }
            prevK = k.copyOf()
            prevGain = gain
        }
        return out
    }

    // -----------------------------------------------------------------------
    // 16 kHz <-> 8 kHz resampling (31-tap windowed-sinc low-pass, 3.6 kHz)
    // -----------------------------------------------------------------------

    private val LPF: DoubleArray = run {
        val taps = 31
        val fc = 3600.0 / 16000.0
        val mid = taps / 2
        val h = DoubleArray(taps) { i ->
            val n = i - mid
            val sinc = if (n == 0) 2.0 * fc else sin(2.0 * PI * fc * n) / (PI * n)
            sinc * (0.54 - 0.46 * cos(2.0 * PI * i / (taps - 1)))
        }
        val sum = h.sum()
        DoubleArray(taps) { h[it] / sum }
    }

    fun downsample16kTo8k(pcm16k: ShortArray): DoubleArray {
        val mid = LPF.size / 2
        return DoubleArray(pcm16k.size / 2) { m ->
            var acc = 0.0
            for (j in LPF.indices) {
                val idx = 2 * m + mid - j
                if (idx in pcm16k.indices) acc += LPF[j] * pcm16k[idx] / 32768.0
            }
            acc
        }
    }

    /** 8 kHz float -> 16 kHz PCM, normalized so the loudest sample is at 90 %. */
    fun upsample8kTo16kNormalized(pcm8k: FloatArray): ShortArray {
        val mid = LPF.size / 2
        val up = DoubleArray(pcm8k.size * 2) { n ->
            var acc = 0.0
            for (j in LPF.indices) {
                val idx = n + mid - j
                if (idx >= 0 && idx < pcm8k.size * 2 && idx % 2 == 0) acc += LPF[j] * pcm8k[idx / 2]
            }
            2.0 * acc
        }
        var peak = 0.0
        for (v in up) peak = maxOf(peak, abs(v))
        val scale = if (peak > 1e-4) 0.9 / peak else 1.0
        return ShortArray(up.size) { (up[it] * scale * 32767.0).coerceIn(-32768.0, 32767.0).toInt().toShort() }
    }
}
