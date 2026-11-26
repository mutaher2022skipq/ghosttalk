"""
Optical Transmitter: Screen Flash and LED On-Off Keying (OOK)
"""
from typing import List
import numpy as np


class OpticalTransmitter:
    """
    Modulates digital bytes into timed optical pulses (screen flashing or flashlight LED).
    Uses Manchester or On-Off Keying (OOK).
    """

    def __init__(self, fps: int = 15) -> None:
        self.fps = fps
        self.symbol_duration_sec = 1.0 / fps

    def encode_ook(self, data: bytes) -> List[int]:
        """
        Encodes bytes into optical pulses (1 = Light ON, 0 = Light OFF).
        Includes 8-pulse optical preamble (10101010) and optical sync marker (1100).
        """
        pulses = [1, 0, 1, 0, 1, 0, 1, 0, 1, 1, 0, 0]  # Preamble + sync

        for b in data:
            for shift in range(7, -1, -1):
                bit = (b >> shift) & 1
                pulses.append(bit)

        # Trailer (all off)
        pulses.extend([0, 0, 0])
        return pulses

    def encode_manchester(self, data: bytes) -> List[int]:
        """
        Encodes bytes using Manchester encoding (1 -> 01, 0 -> 10).
        Guarantees DC balance and constant clock transitions.
        """
        ook_bits = []
        for b in data:
            for shift in range(7, -1, -1):
                bit = (b >> shift) & 1
                if bit == 1:
                    ook_bits.extend([0, 1])
                else:
                    ook_bits.extend([1, 0])
        return ook_bits
