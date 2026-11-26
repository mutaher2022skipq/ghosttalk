"""
Regression tests: text is sent as several identical copies and delivered once.

Before this fix a text frame was played once with no ACK, so one corrupted bit lost
the message, while pairing (which repeats its beacon) still worked.
"""
import os

from communication.session import TEXT_COPIES, CommunicationSession
from core.channel.base import PhysicalChannel
from core.crypto.keys import DIRECTIONAL_OKM_LEN, directional_cipher
from core.dsp.demodulation import AcousticDemodulator
from core.dsp.modulation import AcousticModulator
from core.protocol.frame import FrameEncoder
from core.protocol.message_types import MessageType
from core.protocol.packet import Packet
from core.protocol.parser import StreamParser


class _CopiesChannel(PhysicalChannel):
    """Records what the session asks to send, including the number of copies."""

    def __init__(self) -> None:
        super().__init__("copies")
        self.sent = []

    def start_listening(self) -> bool:
        return True

    def stop_listening(self) -> None:
        pass

    def transmit(self, packet: Packet, blocking: bool = False) -> bool:
        self.sent.append(packet)
        return True

    def transmit_copies(self, packet: Packet, copies: int) -> bool:
        self.sent.extend([packet] * copies)
        return True


def _pair():
    okm = os.urandom(DIRECTIONAL_OKM_LEN)
    a = CommunicationSession(0x5A305AC2, 0x000A, _CopiesChannel(), directional_cipher(okm, True))
    b = CommunicationSession(0x5A305AC2, 0x000B, _CopiesChannel(), directional_cipher(okm, False))
    return a, b


def test_text_is_sent_as_several_copies():
    a, _ = _pair()
    assert a.send_text_message("hello")
    assert TEXT_COPIES >= 2
    assert len(a.channel.sent) == TEXT_COPIES


def test_duplicate_copies_are_delivered_once_without_errors():
    a, b = _pair()
    received = []
    b.on_text_received = lambda text, sender: received.append((text, sender))

    a.send_text_message("hello from the laptop")
    for pkt in a.channel.sent:
        b.handle_incoming_packet(pkt)

    assert received == [("hello from the laptop", 0x000A)]
    assert b.stats.crc_errors == 0
    assert b.stats.packets_received == 1


def test_second_copy_is_used_when_the_first_is_corrupted():
    a, b = _pair()
    received = []
    b.on_text_received = lambda text, sender: received.append(text)

    a.send_text_message("second chance")
    first, second = a.channel.sent[0], a.channel.sent[1]
    bad = bytearray(first.payload)
    bad[0] ^= 0x01
    forged = Packet(
        session_id=first.session_id, sender_id=first.sender_id, seq_num=first.seq_num,
        msg_type=first.msg_type, flags=first.flags, payload=bytes(bad),
    )

    b.handle_incoming_packet(forged)   # fails authentication, must not block the real copy
    b.handle_incoming_packet(second)

    assert received == ["second chance"]


def test_back_to_back_copies_decode_as_separate_frames():
    pkt = Packet(
        session_id=0x5A305AC2, sender_id=0x000A, seq_num=3,
        msg_type=MessageType.TEXT_MESSAGE, payload=b"copy",
    )
    import numpy as np

    mod = AcousticModulator(sample_rate=16000, symbol_rate=100)
    one = mod.modulate_bytes_bfsk(FrameEncoder.encode(pkt))
    gap = np.zeros(int(16000 * 0.3), dtype=np.float32)
    audio = np.concatenate([one, gap, one, gap])

    demod = AcousticDemodulator(sample_rate=16000, symbol_rate=100)
    raw = b""
    for i in range(0, len(audio), 1024):
        raw += demod.feed_streaming_samples(audio[i:i + 1024])
    packets = StreamParser().feed(raw)

    assert [p.payload for p in packets] == [b"copy", b"copy"]
