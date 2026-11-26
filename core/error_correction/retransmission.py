"""
Bounded Retransmission Queue (Selective Repeat / Stop-and-Wait ARQ)
"""
import time
from dataclasses import dataclass
from typing import Dict, List, Optional
from core.protocol.packet import Packet


@dataclass
class PendingPacket:
    packet: Packet
    sent_time: float
    retry_count: int = 0


class RetransmissionQueue:
    """Manages unacknowledged packets and triggers bounded retransmissions."""

    def __init__(self, timeout_sec: float = 2.0, max_retries: int = 3) -> None:
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        self._pending: Dict[int, PendingPacket] = {}

    def add(self, packet: Packet) -> None:
        """Enqueues packet waiting for ACK."""
        self._pending[packet.seq_num] = PendingPacket(packet=packet, sent_time=time.time())

    def acknowledge(self, seq_num: int) -> bool:
        """Removes packet once ACK is received."""
        if seq_num in self._pending:
            del self._pending[seq_num]
            return True
        return False

    def get_expired_packets(self) -> List[Packet]:
        """Returns packets that have timed out and need retransmission."""
        now = time.time()
        to_retry: List[Packet] = []
        to_drop: List[int] = []

        for seq, item in self._pending.items():
            if now - item.sent_time >= self.timeout_sec:
                if item.retry_count < self.max_retries:
                    item.retry_count += 1
                    item.sent_time = now
                    to_retry.append(item.packet)
                else:
                    to_drop.append(seq)

        for seq in to_drop:
            del self._pending[seq]

        return to_retry
