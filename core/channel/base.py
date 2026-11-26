"""
Physical Channel Abstraction Layer
"""
from abc import ABC, abstractmethod
from typing import Callable, Optional
from core.protocol.packet import Packet

PacketCallback = Callable[[Packet], None]


class PhysicalChannel(ABC):
    """
    Abstract physical transmission medium (Acoustic, Optical, etc.).
    """

    def __init__(self, name: str) -> None:
        self.name = name
        self.is_listening = False
        self._packet_callback: Optional[PacketCallback] = None

    def set_packet_callback(self, callback: PacketCallback) -> None:
        self._packet_callback = callback

    def _emit_packet(self, packet: Packet) -> None:
        if self._packet_callback:
            self._packet_callback(packet)

    @abstractmethod
    def start_listening(self) -> bool:
        pass

    @abstractmethod
    def stop_listening(self) -> None:
        pass

    @abstractmethod
    def transmit(self, packet: Packet, blocking: bool = False) -> bool:
        pass
