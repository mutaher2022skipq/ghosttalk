package com.ghosttalk.app.protocol

/**
 * GhostTalk protocol message type identifiers.
 * Must stay byte-for-byte identical to Python's MessageType enum.
 */
enum class MessageType(val id: Int) {
    DISCOVERY(0x01),
    PAIR_REQUEST(0x02),
    PAIR_ACCEPT(0x03),
    SESSION_START(0x04),
    TEXT_MESSAGE(0x05),
    TALK_START(0x06),
    VOICE_DATA(0x07),
    TALK_END(0x08),
    ACK(0x09),
    NACK(0x0A),
    HEARTBEAT(0x0B),
    DISCONNECT(0x0C),
    ERROR(0x0D),
    RECONNECT_REQUEST(0x0E),   // remembered device: "it's me, start a session"
    RECONNECT_ACCEPT(0x0F);    // remembered device: "accepted"

    companion object {
        fun fromId(id: Int): MessageType? = values().find { it.id == id }
        fun isValid(id: Int): Boolean = values().any { it.id == id }
    }
}

/**
 * Packet flag bitmask — matches Python PacketFlag IntFlag.
 */
object PacketFlags {
    const val NONE: Int          = 0x00
    const val ENCRYPTED: Int     = 0x01
    const val REQUIRES_ACK: Int  = 0x02
    const val COMPRESSED: Int    = 0x04
    const val IS_FRAGMENT: Int   = 0x08
    const val LAST_FRAGMENT: Int = 0x10
}
