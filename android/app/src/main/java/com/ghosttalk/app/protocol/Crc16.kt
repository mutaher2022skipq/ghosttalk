package com.ghosttalk.app.protocol

/**
 * CRC-16-CCITT implementation.
 * Polynomial 0x1021, initial value 0xFFFF — identical to Python's crc16_ccitt().
 * This MUST produce the same result as the Python desktop app for frame interoperability.
 */
object Crc16 {

    private val TABLE: IntArray = IntArray(256).also { table ->
        for (i in 0..255) {
            var curr = i shl 8
            for (j in 0..7) {
                curr = if (curr and 0x8000 != 0) {
                    ((curr shl 1) xor 0x1021) and 0xFFFF
                } else {
                    (curr shl 1) and 0xFFFF
                }
            }
            table[i] = curr
        }
    }

    /**
     * Computes CRC-16-CCITT over [data].
     * @return 16-bit CRC as Int (0..65535)
     */
    fun compute(data: ByteArray, offset: Int = 0, length: Int = data.size - offset): Int {
        var crc = 0xFFFF
        for (i in offset until offset + length) {
            val b = data[i].toInt() and 0xFF
            crc = ((crc shl 8) and 0xFF00) xor TABLE[((crc shr 8) xor b) and 0xFF]
        }
        return crc and 0xFFFF
    }

    fun verify(data: ByteArray, offset: Int, length: Int, expectedCrc: Int): Boolean =
        compute(data, offset, length) == (expectedCrc and 0xFFFF)
}
