"""
Optical Physical Channel Architecture (Screen/Flashlight to Camera)
"""
import logging
from .base import PhysicalChannel
from core.protocol.packet import Packet

logger = logging.getLogger("GhostTalk.OpticalChannel")


class OpticalChannel(PhysicalChannel):
    """
    Experimental Optical Communication Channel (Planned Extension).
    Designed to modulate light via screen flashes/LED and decode via camera frames.
    """

    def __init__(self) -> None:
        super().__init__("Optical")
        self.is_hardware_available = False

    def start_listening(self) -> bool:
        logger.warning("Optical channel listening is experimental and requires camera hardware.")
        self.is_listening = True
        return True

    def stop_listening(self) -> None:
        self.is_listening = False

    def transmit(self, packet: Packet, blocking: bool = False) -> bool:
        logger.warning("Optical transmission requires screen canvas or flashlight LED access.")
        return False
