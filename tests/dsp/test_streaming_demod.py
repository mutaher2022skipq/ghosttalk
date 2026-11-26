"""
Streaming demodulator tests: feed audio in microphone-sized chunks, the way the
live capture callback does, and check that complete frames come out intact.
"""
import numpy as np

from core.dsp.demodulation import AcousticDemodulator
from core.dsp.modulation import AcousticModulator
from core.protocol.frame import FrameEncoder
from core.protocol.message_types import MessageType
from core.protocol.packet import Packet
from core.protocol.parser import StreamParser


def _frame_audio(packet: Packet) -> np.ndarray:
    mod = AcousticModulator(sample_rate=16000, symbol_rate=100, amplitude=0.5)
    return mod.modulate_bytes_bfsk(FrameEncoder.encode(packet))


def _stream(audio: np.ndarray, chunk: int = 1024):
    demod = AcousticDemodulator(sample_rate=16000, symbol_rate=100)
    received = []
    parser = StreamParser(on_packet=received.append)
    for i in range(0, len(audio), chunk):
        raw = demod.feed_streaming_samples(audio[i : i + chunk])
        if raw:
            parser.feed(raw)
    return received


def _pair_request(session_id=0x1A2B3C4D, payload=bytes(range(32))):
    return Packet(
        session_id=session_id, sender_id=0xBEEF, seq_num=1,
        msg_type=MessageType.PAIR_REQUEST, payload=payload,
    )


def test_pairing_frame_longer_than_3s_is_received():
    rng = np.random.default_rng(1)
    pkt = _pair_request()
    audio = np.concatenate([
        rng.normal(0, 0.01, 16000).astype(np.float32),   # 1 s of room noise first
        _frame_audio(pkt),
        rng.normal(0, 0.01, 8000).astype(np.float32),
    ])
    audio += rng.normal(0, 0.02, len(audio)).astype(np.float32)
    received = _stream(audio)
    assert len(received) == 1
    assert received[0].payload == pkt.payload
    assert received[0].session_id == pkt.session_id


def test_two_frames_back_to_back_with_odd_offset():
    rng = np.random.default_rng(2)
    a = _pair_request(payload=b"A" * 32)
    b = Packet(session_id=0x1A2B3C4D, sender_id=0x1234, seq_num=2,
               msg_type=MessageType.TEXT_MESSAGE, payload=b"hello from laptop")
    audio = np.concatenate([
        np.zeros(1237, dtype=np.float32),                # not symbol aligned
        _frame_audio(a),
        rng.normal(0, 0.01, 5000).astype(np.float32),
        _frame_audio(b),
    ])
    received = _stream(audio, chunk=1600)               # Android-sized chunks
    assert [p.payload for p in received] == [a.payload, b.payload]


def test_noise_only_produces_nothing():
    rng = np.random.default_rng(3)
    noise = rng.normal(0, 0.1, 16000 * 10).astype(np.float32)
    assert _stream(noise) == []
