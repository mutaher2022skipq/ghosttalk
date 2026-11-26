package com.ghosttalk.app.protocol

import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Physical-layer frame encoder and decoder.
 *
 * Frame layout (matches Python frame.py exactly):
 *   [AA AA]  preamble (2 bytes)
 *   [3D 4E]  sync word (2 bytes)
 *   [1B]     protocol version
 *   [4B BE]  session_id (uint32)
 *   [2B BE]  sender_id  (uint16)
 *   [2B BE]  seq_num    (uint16)
 *   [1B]     msg_type
 *   [1B]     flags
 *   [2B BE]  payload_len (uint16)
 *   [N B]    payload
 *   [2B BE]  CRC-16-CCITT over (header + payload)
 *   [7E]     trailer
 */
object FrameCodec {

    val PREAMBLE  = byteArrayOf(0xAA.toByte(), 0xAA.toByte())
    val SYNC_WORD = byteArrayOf(0x3D.toByte(), 0x4E.toByte())
    val TRAILER   = byteArrayOf(0x7E.toByte())

    private const val HEADER_SIZE = 13   // version(1) + session(4) + sender(2) + seq(2) + type(1) + flags(1) + len(2)
    private const val CRC_SIZE    = 2
    private const val TRAILER_SIZE = 1

    // Minimum frame: preamble + sync + header + crc + trailer (no payload)
    val MIN_FRAME_SIZE = PREAMBLE.size + SYNC_WORD.size + HEADER_SIZE + CRC_SIZE + TRAILER_SIZE

    // -----------------------------------------------------------------------
    // Encoder
    // -----------------------------------------------------------------------

    /**
     * Serialises a [Packet] into a complete binary frame ready for modulation.
     */
    fun encode(packet: Packet): ByteArray {
        val payloadLen = packet.payload.size
        val buf = ByteBuffer.allocate(MIN_FRAME_SIZE + payloadLen).order(ByteOrder.BIG_ENDIAN)

        buf.put(PREAMBLE)
        buf.put(SYNC_WORD)

        // Header (13 bytes)
        buf.put(packet.protocolVersion.toByte())
        buf.putInt(packet.sessionId.toInt())          // uint32 stored as signed int, same bits
        buf.putShort(packet.senderId.toShort())
        buf.putShort(packet.seqNum.toShort())
        buf.put(packet.msgType.id.toByte())
        buf.put(packet.flags.toByte())
        buf.putShort(payloadLen.toShort())

        buf.put(packet.payload)

        // CRC over header + payload (from start of header = after preamble + sync)
        val headerStart = PREAMBLE.size + SYNC_WORD.size
        val bodyLen = HEADER_SIZE + payloadLen
        val raw = buf.array()
        val crc = Crc16.compute(raw, headerStart, bodyLen)
        buf.putShort(crc.toShort())

        buf.put(TRAILER)
        return buf.array()
    }

    // -----------------------------------------------------------------------
    // Decoder
    // -----------------------------------------------------------------------

    data class DecodeResult(val packet: Packet?, val consumed: Int)

    /**
     * Attempts to find and decode one valid frame from [data] starting at [offset].
     * Returns how many bytes were consumed (advance the buffer by this amount).
     */
    fun decodeOne(data: ByteArray, offset: Int = 0): DecodeResult {
        // Find sync word
        val syncIdx = indexOfSyncWord(data, offset) ?: run {
            // No sync word found — consume everything except last byte
            return DecodeResult(null, maxOf(0, data.size - offset - 1))
        }

        val headerStart = syncIdx + SYNC_WORD.size
        val remaining = data.size - headerStart

        if (remaining < HEADER_SIZE + CRC_SIZE + TRAILER_SIZE) {
            // Need more data
            return DecodeResult(null, syncIdx - offset)
        }

        val hBuf = ByteBuffer.wrap(data, headerStart, HEADER_SIZE).order(ByteOrder.BIG_ENDIAN)
        val version    = hBuf.get().toInt() and 0xFF
        val sessionId  = hBuf.int.toLong() and 0xFFFFFFFFL
        val senderId   = hBuf.short.toInt() and 0xFFFF
        val seqNum     = hBuf.short.toInt() and 0xFFFF
        val msgTypeId  = hBuf.get().toInt() and 0xFF
        val flags      = hBuf.get().toInt() and 0xFF
        val payloadLen = hBuf.short.toInt() and 0xFFFF

        if (!MessageType.isValid(msgTypeId)) {
            return DecodeResult(null, syncIdx - offset + 1)
        }

        val totalFrameLen = HEADER_SIZE + payloadLen + CRC_SIZE + TRAILER_SIZE
        if (remaining < totalFrameLen) {
            return DecodeResult(null, syncIdx - offset)
        }

        val payloadStart = headerStart + HEADER_SIZE
        val payload = data.copyOfRange(payloadStart, payloadStart + payloadLen)

        val crcStart = payloadStart + payloadLen
        val expectedCrc = ((data[crcStart].toInt() and 0xFF) shl 8) or (data[crcStart + 1].toInt() and 0xFF)

        val trailerPos = crcStart + CRC_SIZE
        if (data[trailerPos] != TRAILER[0]) {
            return DecodeResult(null, syncIdx - offset + 1)
        }

        // Verify CRC over (header + payload)
        if (!Crc16.verify(data, headerStart, HEADER_SIZE + payloadLen, expectedCrc)) {
            return DecodeResult(null, syncIdx - offset + 1)
        }

        val packet = Packet(
            protocolVersion = version,
            sessionId = sessionId,
            senderId = senderId,
            seqNum = seqNum,
            msgType = MessageType.fromId(msgTypeId)!!,
            flags = flags,
            payload = payload
        )

        val consumed = (trailerPos + TRAILER_SIZE) - offset
        return DecodeResult(packet, consumed)
    }

    private fun indexOfSyncWord(data: ByteArray, fromIndex: Int): Int? {
        for (i in fromIndex until data.size - 1) {
            if (data[i] == SYNC_WORD[0] && data[i + 1] == SYNC_WORD[1]) return i
        }
        return null
    }
}
