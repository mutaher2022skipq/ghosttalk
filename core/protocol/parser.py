"""
Streaming Protocol Frame Parser
"""
from typing import Callable, List, Optional

from .frame import FrameDecoder
from .packet import Packet


class StreamParser:
    """
    Accumulates raw byte stream from demodulator and emits valid verified Packets.
    """

    def __init__(self, on_packet: Optional[Callable[[Packet], None]] = None) -> None:
        self._buffer = bytearray()
        self._on_packet = on_packet
        self.packets_decoded = 0
        self.crc_errors = 0
        self.bytes_processed = 0

    def feed(self, data: bytes) -> List[Packet]:
        """
        Feeds new demodulated bytes into the parser buffer and extracts any complete frames.
        """
        self._buffer.extend(data)
        self.bytes_processed += len(data)
        extracted: List[Packet] = []

        while len(self._buffer) > 0:
            packet, consumed = FrameDecoder.decode_single_frame(bytes(self._buffer))
            if packet is not None:
                self.packets_decoded += 1
                extracted.append(packet)
                if self._on_packet:
                    self._on_packet(packet)
                self._buffer = self._buffer[consumed:]
            elif consumed > 0:
                # Discard corrupted bytes or junk
                self.crc_errors += 1
                self._buffer = self._buffer[consumed:]
            else:
                # Need more bytes to complete frame
                break

        # Prevent unbounded buffer growth if garbage accumulates without sync word
        if len(self._buffer) > 4096:
            self._buffer = self._buffer[-1024:]

        return extracted

    def reset(self) -> None:
        """Clears internal buffer and state."""
        self._buffer.clear()
