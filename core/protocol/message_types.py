"""
GhostTalk Protocol - Message Types and Flags
"""
from enum import IntEnum, IntFlag


class MessageType(IntEnum):
    """
    Standard message identifiers for physical-layer agnostic frames.
    """
    DISCOVERY = 0x01
    PAIR_REQUEST = 0x02
    PAIR_ACCEPT = 0x03
    SESSION_START = 0x04
    TEXT_MESSAGE = 0x05
    TALK_START = 0x06
    VOICE_DATA = 0x07
    TALK_END = 0x08
    ACK = 0x09
    NACK = 0x0A
    HEARTBEAT = 0x0B
    DISCONNECT = 0x0C
    ERROR = 0x0D
    RECONNECT_REQUEST = 0x0E   # remembered device: "it's me, start a session"
    RECONNECT_ACCEPT = 0x0F    # remembered device: "accepted"

    @classmethod
    def is_valid(cls, value: int) -> bool:
        return value in cls._value2member_map_


class PacketFlag(IntFlag):
    """
    Bitmask flags stored in the frame header.
    """
    NONE = 0x00
    ENCRYPTED = 0x01
    REQUIRES_ACK = 0x02
    COMPRESSED = 0x04
    IS_FRAGMENT = 0x08
    LAST_FRAGMENT = 0x10
