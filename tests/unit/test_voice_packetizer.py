"""
Unit tests for VoicePacketizer round-trip using VoiceEncoder / IMA-ADPCM.
"""
import numpy as np
import pytest
from core.codec.voice_packetizer import VoicePacketizer
from core.codec.encoder import VoiceEncoder
from core.codec.decoder import VoiceDecoder


def test_adpcm_encode_decode_roundtrip():
    """ADPCM encode → decode should preserve signal shape."""
    t = np.linspace(0, 0.04, 320, endpoint=False)
    audio = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    encoded = VoiceEncoder.encode_adpcm(audio)
    assert isinstance(encoded, (bytes, bytearray))
    assert len(encoded) > 0
    decoded = VoiceDecoder.decode_adpcm(encoded)
    assert isinstance(decoded, np.ndarray)
    # decode_adpcm returns int16; normalise to float32 for comparison
    decoded_f = decoded.astype(np.float32) / 32768.0
    # Rough shape preservation: mean absolute error < 0.15
    min_len = min(len(audio), len(decoded_f))
    mae = float(np.mean(np.abs(audio[:min_len] - decoded_f[:min_len])))
    assert mae < 0.15


def test_packetizer_produces_packets():
    """VoicePacketizer.packetize() must return a non-empty list of Packet objects."""
    pkt = VoicePacketizer(frame_size=320)
    t = np.linspace(0, 0.04, 320, endpoint=False)
    audio = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    packets = pkt.packetize(audio, session_id=0xCAFE, sender_id=0x0001, start_seq=1)
    assert len(packets) >= 1
    for p in packets:
        assert len(p.payload) > 0


def test_packetizer_handles_silence():
    """Silence audio should still produce valid ADPCM packets."""
    pkt = VoicePacketizer(frame_size=320)
    silence = np.zeros(320, dtype=np.float32)
    packets = pkt.packetize(silence, session_id=0x0001, sender_id=0x0001, start_seq=1)
    assert len(packets) >= 1
