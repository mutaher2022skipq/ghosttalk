"""
Tests for the 16-tone MFSK voice-mode modem.
"""
import numpy as np

from core.dsp.demodulation import AcousticDemodulator
from core.dsp.mfsk import (
    COSTAS_16,
    MFSK_TONES,
    MfskDemodulator,
    MfskModulator,
    bytes_to_nibbles,
    nibbles_to_bytes,
    nibbles_to_tones,
)
from core.dsp.modulation import AcousticModulator
from core.protocol.frame import FrameEncoder
from core.protocol.message_types import MessageType, PacketFlag
from core.protocol.packet import Packet
from core.protocol.parser import StreamParser


def _packet(seq: int, payload: bytes) -> Packet:
    return Packet(
        session_id=0xA1B2C3D4,
        sender_id=0x1234,
        seq_num=seq,
        msg_type=MessageType.VOICE_DATA,
        flags=PacketFlag.COMPRESSED | PacketFlag.IS_FRAGMENT,
        payload=payload,
    )


def _stream(demod, audio, chunk=1024):
    out = bytearray()
    for i in range(0, len(audio), chunk):
        out += demod.feed(audio[i : i + chunk])
    return bytes(out)


def _add_noise(audio, snr_db, rng):
    p = np.mean(audio[audio != 0] ** 2)
    noise = rng.normal(0, np.sqrt(p / 10 ** (snr_db / 10)), len(audio))
    return (audio + noise).astype(np.float32)


def test_costas_is_permutation():
    assert sorted(COSTAS_16) == list(range(16))


def test_nibble_byte_roundtrip():
    data = bytes(range(256))
    assert nibbles_to_bytes(bytes_to_nibbles(data)) == data


def test_ifk_never_repeats_a_tone():
    nibbles = bytes_to_nibbles(bytes(range(256)) * 2)
    tones = [COSTAS_16[-1]] + nibbles_to_tones(nibbles)
    assert all(a != b for a, b in zip(tones, tones[1:]))
    assert all(0 <= t < MFSK_TONES for t in tones)


def test_mfsk_streaming_loopback_with_noise_and_offset():
    rng = np.random.default_rng(7)
    payload = bytes(rng.integers(0, 256, 140, dtype=np.uint8))
    frame = FrameEncoder.encode(_packet(5, payload))
    audio = MfskModulator().modulate_frame(frame) * 0.3
    # Random lead-in of silence (not a whole number of symbols) and 15 dB noise
    audio = np.concatenate([np.zeros(1237, dtype=np.float32), audio, np.zeros(4000, dtype=np.float32)])
    audio = _add_noise(audio, 15.0, rng)

    packets = StreamParser().feed(_stream(MfskDemodulator(), audio))
    assert len(packets) == 1
    assert packets[0].payload == payload
    assert packets[0].seq_num == 5


def test_mfsk_burst_of_three_frames():
    rng = np.random.default_rng(3)
    mod = MfskModulator()
    payloads = [bytes(rng.integers(0, 256, n, dtype=np.uint8)) for n in (143, 143, 60)]
    gap = np.zeros(480, dtype=np.float32)
    audio = np.concatenate(
        [np.concatenate([mod.modulate_frame(FrameEncoder.encode(_packet(i + 1, p))), gap]) for i, p in enumerate(payloads)]
    )
    audio = _add_noise(audio * 0.5, 20.0, rng)

    packets = StreamParser().feed(_stream(MfskDemodulator(), audio, chunk=700))
    assert [p.payload for p in packets] == payloads


def test_mfsk_is_four_times_faster_than_bfsk():
    frame = FrameEncoder.encode(_packet(1, b"x" * 100))
    mfsk = len(MfskModulator().modulate_frame(frame))
    bfsk = len(AcousticModulator().modulate_bytes_bfsk(frame))
    assert bfsk / mfsk > 3.5


def test_receivers_do_not_cross_decode():
    frame = FrameEncoder.encode(_packet(9, b"cross-talk check" * 4))
    mfsk_audio = MfskModulator().modulate_frame(frame)
    bfsk_audio = AcousticModulator().modulate_bytes_bfsk(frame)

    bfsk_rx = AcousticDemodulator()
    out = bytearray()
    for i in range(0, len(mfsk_audio), 1024):
        out += bfsk_rx.feed_streaming_samples(mfsk_audio[i : i + 1024])
    assert StreamParser().feed(bytes(out)) == []

    assert StreamParser().feed(_stream(MfskDemodulator(), bfsk_audio)) == []
