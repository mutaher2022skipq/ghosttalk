"""
Protocol Handshake Frame Definitions
"""
from dataclasses import dataclass
from .message_types import MessageType
from .packet import Packet


@dataclass
class HandshakePayload:
    public_key: bytes
    sas_confirmation: str = ""

    def serialize(self) -> bytes:
        return self.public_key + self.sas_confirmation.encode("utf-8")

    @classmethod
    def deserialize(cls, data: bytes) -> "HandshakePayload":
        pk = data[:32]
        sas = data[32:].decode("utf-8", errors="replace")
        return cls(public_key=pk, sas_confirmation=sas)
