package com.ghosttalk.app.audio

/**
 * IMA-ADPCM 4-bit speech codec — Kotlin port of Python's IMA_ADPCM class.
 * Must produce identical bytes to the Python implementation for voice interoperability.
 *
 * Encodes Int16 PCM → 4-bit nibbles (2 samples/byte) = 4:1 compression.
 */
object ImaAdpcm {

    private val INDEX_TABLE = intArrayOf(
        -1, -1, -1, -1, 2, 4, 6, 8,
        -1, -1, -1, -1, 2, 4, 6, 8
    )

    private val STEP_TABLE = intArrayOf(
        7, 8, 9, 10, 11, 12, 13, 14, 16, 17,
        19, 21, 23, 25, 28, 31, 34, 37, 41, 45,
        50, 55, 60, 66, 73, 80, 88, 97, 107, 118,
        130, 143, 157, 173, 190, 209, 230, 253, 279, 307,
        337, 371, 408, 449, 494, 544, 598, 658, 724, 796,
        876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878,
        2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428,
        4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442,
        11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385,
        24623, 27086, 29794, 32767
    )

    /**
     * Encodes Int16 PCM samples to IMA-ADPCM bytes.
     * [samples] should be Int16 values in range [-32768, 32767].
     */
    fun encode(samples: ShortArray): ByteArray {
        var valprev = 0
        var index   = 0
        val out     = mutableListOf<Byte>()
        var highNibble: Int? = null

        for (sample in samples) {
            val step = STEP_TABLE[index]
            var diff  = sample.toInt() - valprev
            var sign  = 0
            if (diff < 0) { sign = 8; diff = -diff }

            var delta = 0
            var vpdiff = step shr 3
            if (diff >= step)       { delta = delta or 4; diff -= step; vpdiff += step }
            val step2 = step shr 1
            if (diff >= step2)      { delta = delta or 2; diff -= step2; vpdiff += step2 }
            val step4 = step shr 2
            if (diff >= step4)      { delta = delta or 1; vpdiff += step4 }

            if (sign != 0) valprev -= vpdiff else valprev += vpdiff
            valprev = valprev.coerceIn(-32768, 32767)
            delta = delta or sign

            index = (index + INDEX_TABLE[delta and 7]).coerceIn(0, 88)

            if (highNibble == null) {
                highNibble = delta
            } else {
                out.add(((highNibble shl 4) or (delta and 0x0F)).toByte())
                highNibble = null
            }
        }

        if (highNibble != null) {
            out.add((highNibble shl 4).toByte())
        }

        return out.toByteArray()
    }

    /**
     * Decodes IMA-ADPCM bytes back to Int16 PCM samples.
     */
    fun decode(adpcmBytes: ByteArray): ShortArray {
        var valprev = 0
        var index   = 0
        val samples = mutableListOf<Short>()

        for (b in adpcmBytes) {
            val byteVal = b.toInt() and 0xFF
            for (nibble in listOf((byteVal shr 4) and 0x0F, byteVal and 0x0F)) {
                val step = STEP_TABLE[index]
                val sign = nibble and 8
                val code = nibble and 7

                var vpdiff = step shr 3
                if (code and 4 != 0) vpdiff += step
                if (code and 2 != 0) vpdiff += step shr 1
                if (code and 1 != 0) vpdiff += step shr 2

                if (sign != 0) valprev -= vpdiff else valprev += vpdiff
                valprev = valprev.coerceIn(-32768, 32767)
                index = (index + INDEX_TABLE[code]).coerceIn(0, 88)
                samples.add(valprev.toShort())
            }
        }

        return samples.toShortArray()
    }

    /** Convert Float32 PCM [-1,1] to Int16 before encoding */
    fun encodeFloat(floatSamples: FloatArray): ByteArray {
        val shorts = ShortArray(floatSamples.size) {
            (floatSamples[it].coerceIn(-1f, 1f) * 32767).toInt().toShort()
        }
        return encode(shorts)
    }

    /** Decode and return Float32 PCM [-1,1] */
    fun decodeToFloat(adpcmBytes: ByteArray): FloatArray {
        val shorts = decode(adpcmBytes)
        return FloatArray(shorts.size) { shorts[it].toFloat() / 32768f }
    }
}
