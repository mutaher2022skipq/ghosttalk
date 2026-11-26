"""
Optical Frame Decoder: Reconstructs Packets from Optical Pulses
"""
from typing import List, Optional
from core.protocol.frame import FrameDecoder
from core.protocol.packet import Packet
from .optical_sync import OpticalSynchronizer


class OpticalFrameDecoder:
    """Decodes optical light pulses into reconstructed Protocol Packets."""

    @classmethod
    def decode_pulses(cls, pulses: List[int]) -> Optional[Packet]:
        found, start_idx = OpticalSynchronizer.find_sync(pulses)
        if not found:
            return None

        payload_bits = pulses[start_idx:]
        num_bytes = len(payload_bits) // 8
        if num_bytes < 16:  # Minimum frame length
            return None

        raw = bytearray()
        for i in range(num_bytes):
            byte_val = 0
            for shift in range(8):
                byte_val = (byte_val << 1) | payload_bits[i * 8 + shift]
            raw.append(byte_val)

        packet, _ = FrameDecoder.decode_single_frame(bytes(raw))
        return packet
