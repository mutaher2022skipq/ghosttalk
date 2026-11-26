package com.ghosttalk.app.protocol

/**
 * Higher-level protocol data unit, independent of physical modulation.
 * Mirrors Python's Packet dataclass exactly.
 */
data class Packet(
    val sessionId: Long,       // uint32 as Long
    val senderId: Int,         // uint16
    val seqNum: Int,           // uint16
    val msgType: MessageType,
    val payload: ByteArray = byteArrayOf(),
    val flags: Int = PacketFlags.NONE,
    val protocolVersion: Int = 1
) {
    val isEncrypted: Boolean get() = (flags and PacketFlags.ENCRYPTED) != 0
    val requiresAck: Boolean get() = (flags and PacketFlags.REQUIRES_ACK) != 0
    val isCompressed: Boolean get() = (flags and PacketFlags.COMPRESSED) != 0

    fun summary(): String =
        "Packet(type=${msgType.name}, seq=$seqNum, " +
        "session=${sessionId.toString(16).uppercase()}, sender=${senderId.toString(16).uppercase()}, " +
        "len=${payload.size}, flags=$flags)"

    override fun equals(other: Any?): Boolean {
        if (this === other) return true
        if (other !is Packet) return false
        return sessionId == other.sessionId && senderId == other.senderId &&
               seqNum == other.seqNum && msgType == other.msgType &&
               payload.contentEquals(other.payload) && flags == other.flags
    }

    override fun hashCode(): Int {
        var result = sessionId.hashCode()
        result = 31 * result + senderId
        result = 31 * result + seqNum
        result = 31 * result + msgType.hashCode()
        result = 31 * result + payload.contentHashCode()
        return result
    }
}
