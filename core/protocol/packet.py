"""
GhostTalk Protocol - Packet Data Structures
"""
from dataclasses import dataclass, field
from typing import Optional

from .message_types import MessageType, PacketFlag


@dataclass
class Packet:
    """
    Higher-level protocol data unit independent of physical modulation.
    """
    session_id: int
    sender_id: int
    seq_num: int
    msg_type: MessageType
    payload: bytes = b""
    flags: PacketFlag = PacketFlag.NONE
    protocol_version: int = 1

    @property
    def is_encrypted(self) -> bool:
        return bool(self.flags & PacketFlag.ENCRYPTED)

    @property
    def requires_ack(self) -> bool:
        return bool(self.flags & PacketFlag.REQUIRES_ACK)

    @property
    def is_compressed(self) -> bool:
        return bool(self.flags & PacketFlag.COMPRESSED)

    @property
    def payload_length(self) -> int:
        return len(self.payload)

    def summary(self) -> str:
        return (
            f"Packet(type={self.msg_type.name}, seq={self.seq_num}, "
            f"session={self.session_id:08X}, sender={self.sender_id:04X}, "
            f"len={len(self.payload)}, flags={self.flags.value})"
        )
