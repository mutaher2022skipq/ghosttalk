"""
Protocol Session Identification and State
"""
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class SessionStatus(Enum):
    DISCONNECTED = "DISCONNECTED"
    DISCOVERING = "DISCOVERING"
    PAIRING = "PAIRING"
    ACTIVE = "ACTIVE"
    HANDOVER = "HANDOVER"
    TERMINATED = "TERMINATED"


@dataclass
class ProtocolSession:
    session_id: int
    local_sender_id: int
    peer_sender_id: Optional[int] = None
    status: SessionStatus = SessionStatus.DISCONNECTED
    created_at: float = 0.0
    active_channel: str = "Acoustic"
