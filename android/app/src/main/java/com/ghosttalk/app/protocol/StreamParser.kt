package com.ghosttalk.app.protocol

/**
 * Accumulates raw bytes from the demodulator and extracts complete, verified Packets.
 * Mirrors Python's StreamParser exactly.
 */
class StreamParser(private val onPacket: ((Packet) -> Unit)? = null) {

    private val buffer = mutableListOf<Byte>()
    var packetsDecoded = 0; private set
    var crcErrors = 0;      private set
    var bytesProcessed = 0; private set

    fun feed(data: ByteArray): List<Packet> {
        buffer.addAll(data.toList())
        bytesProcessed += data.size
        val extracted = mutableListOf<Packet>()

        while (buffer.isNotEmpty()) {
            val arr = buffer.toByteArray()
            val result = FrameCodec.decodeOne(arr, 0)

            if (result.packet != null) {
                packetsDecoded++
                extracted.add(result.packet)
                onPacket?.invoke(result.packet)
                repeat(result.consumed) { buffer.removeAt(0) }
            } else if (result.consumed > 0) {
                crcErrors++
                repeat(result.consumed) { buffer.removeAt(0) }
            } else {
                // Waiting for more bytes
                break
            }
        }

        // Prevent unbounded growth
        if (buffer.size > 4096) {
            val keep = buffer.takeLast(1024)
            buffer.clear()
            buffer.addAll(keep)
        }

        return extracted
    }

    fun reset() {
        buffer.clear()
    }
}
