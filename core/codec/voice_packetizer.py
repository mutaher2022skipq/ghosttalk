"""
Voice Packetizer: Segments and Reassembles Compressed Speech Streams
"""
import numpy as np
from typing import List
from .encoder import VoiceEncoder
from .decoder import VoiceDecoder
from core.protocol.packet import Packet
from core.protocol.message_types import MessageType, PacketFlag


class VoicePacketizer:
    """Slices continuous speech audio into individual voice frames for transmission."""

    def __init__(self, frame_size: int = 320) -> None:
        self.frame_size = frame_size  # 20ms at 16kHz or 40ms at 8kHz

    def packetize(
        self,
        audio_samples: np.ndarray,
        session_id: int,
        sender_id: int,
        start_seq: int,
    ) -> List[Packet]:
        packets: List[Packet] = []
        n = len(audio_samples)
        seq = start_seq

        for i in range(0, n, self.frame_size):
            chunk = audio_samples[i : i + self.frame_size]
            encoded = VoiceEncoder.encode_adpcm(chunk)

            pkt = Packet(
                session_id=session_id,
                sender_id=sender_id,
                seq_num=seq,
                msg_type=MessageType.VOICE_DATA,
                flags=PacketFlag.COMPRESSED,
                payload=encoded,
            )
            packets.append(pkt)
            seq += 1

        return packets
