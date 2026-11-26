"""
Physical-Layer Frame Serialization and Verification
"""
import struct
from typing import Optional, Tuple

from core.error_correction.crc import crc16_ccitt, verify_crc16
from .message_types import MessageType, PacketFlag
from .packet import Packet

PREAMBLE_BYTES = b"\xAA\xAA"
SYNC_WORD = b"\x3D\x4E"
FRAME_TRAILER = b"\x7E"

HEADER_FORMAT = ">B I H H B B H"  # version, session_id, sender_id, seq_num, msg_type, flags, payload_len
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)  # 13 bytes
CRC_SIZE = 2
MAX_PAYLOAD_SIZE = 512  # docs/PROTOCOL.md: payload is 0 to 512 bytes
MIN_FRAME_SIZE = len(PREAMBLE_BYTES) + len(SYNC_WORD) + HEADER_SIZE + CRC_SIZE + len(FRAME_TRAILER)


class FrameError(Exception):
    """Base exception for framing failures."""
    pass


class FrameEncoder:
    """
    Serializes a Packet into a robust physical frame with preamble, sync word, and CRC.
    """

    @staticmethod
    def encode(packet: Packet) -> bytes:
        """
        Packs a Packet into a frame:
        [PREAMBLE (2B)] [SYNC_WORD (2B)] [HEADER (13B)] [PAYLOAD (NB)] [CRC16 (2B)] [TRAILER (1B)]
        """
        payload_len = len(packet.payload)
        if payload_len > MAX_PAYLOAD_SIZE:
            raise FrameError(f"Payload of {payload_len} bytes exceeds the {MAX_PAYLOAD_SIZE}-byte limit.")
        header = struct.pack(
            HEADER_FORMAT,
            packet.protocol_version & 0xFF,
            packet.session_id & 0xFFFFFFFF,
            packet.sender_id & 0xFFFF,
            packet.seq_num & 0xFFFF,
            int(packet.msg_type) & 0xFF,
            int(packet.flags) & 0xFF,
            payload_len & 0xFFFF,
        )

        body = header + packet.payload
        crc = crc16_ccitt(body)
        crc_bytes = struct.pack(">H", crc)

        frame = PREAMBLE_BYTES + SYNC_WORD + body + crc_bytes + FRAME_TRAILER
        return frame


class FrameDecoder:
    """
    Decodes and verifies raw byte streams into Packet objects.
    """

    @staticmethod
    def decode_single_frame(data: bytes) -> Tuple[Optional[Packet], int]:
        """
        Attempts to locate and decode one valid frame from data.
        Returns: (packet_or_none, bytes_consumed)
        """
        sync_idx = data.find(SYNC_WORD)
        if sync_idx == -1:
            # Drop everything except the last byte in case SYNC_WORD is cut in half
            return None, max(0, len(data) - 1)

        start_idx = sync_idx + len(SYNC_WORD)
        remaining = len(data) - start_idx

        if remaining < HEADER_SIZE + CRC_SIZE + len(FRAME_TRAILER):
            # Incomplete frame, wait for more data
            return None, sync_idx

        # Unpack header
        header_bytes = data[start_idx : start_idx + HEADER_SIZE]
        (
            version,
            session_id,
            sender_id,
            seq_num,
            msg_type_val,
            flags_val,
            payload_len,
        ) = struct.unpack(HEADER_FORMAT, header_bytes)

        if not MessageType.is_valid(msg_type_val):
            # Corrupted message type, skip past this sync word
            return None, sync_idx + 1

        if payload_len > MAX_PAYLOAD_SIZE:
            # A false sync word or corrupted length. Skip it instead of waiting for
            # up to 64 KB of data that would flush real frames out of the parser buffer.
            return None, sync_idx + 1

        total_frame_len = HEADER_SIZE + payload_len + CRC_SIZE + len(FRAME_TRAILER)
        if remaining < total_frame_len:
            # Need more bytes for the full payload
            return None, sync_idx

        payload_start = start_idx + HEADER_SIZE
        payload_end = payload_start + payload_len
        payload = data[payload_start:payload_end]

        crc_start = payload_end
        crc_end = crc_start + CRC_SIZE
        (expected_crc,) = struct.unpack(">H", data[crc_start:crc_end])

        trailer = data[crc_end : crc_end + len(FRAME_TRAILER)]
        if trailer != FRAME_TRAILER:
            # Missing frame trailer, corrupt
            return None, sync_idx + 1

        # CRC verification
        body = data[start_idx : payload_end]
        if not verify_crc16(body, expected_crc):
            # CRC mismatch
            return None, sync_idx + 1

        packet = Packet(
            protocol_version=version,
            session_id=session_id,
            sender_id=sender_id,
            seq_num=seq_num,
            msg_type=MessageType(msg_type_val),
            flags=PacketFlag(flags_val),
            payload=payload,
        )

        consumed = crc_end + len(FRAME_TRAILER)
        return packet, consumed
