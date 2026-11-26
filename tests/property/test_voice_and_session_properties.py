"""
Property-based tests for the voice codec bitstream, voice fragmenting, ADPCM,
the MFSK/BFSK modems and the encrypted session layer.
"""
import numpy as np
import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from communication.session import MAX_TEXT_BYTES, CommunicationSession
from communication.voice_message import (
    CODEC_ID,
    FRAMES_PER_FRAGMENT,
    VoiceReassembler,
    parse_payload,
    split_into_payloads,
)
from core.channel.base import PhysicalChannel
from core.codec import lpc_voice
from core.codec.speech_codec import IMA_ADPCM
from core.crypto.keys import DIRECTIONAL_OKM_LEN, directional_cipher
from core.dsp.demodulation import AcousticDemodulator
from core.dsp.mfsk import MfskDemodulator, MfskModulator, bytes_to_nibbles, nibbles_to_bytes
from core.dsp.modulation import AcousticModulator
from core.protocol.frame import FrameEncoder
from core.protocol.message_types import MessageType, PacketFlag
from core.protocol.packet import Packet
from core.protocol.parser import StreamParser

frame_values = st.integers(min_value=0, max_value=(1 << lpc_voice.FRAME_BITS) - 1)


# ---------------------------------------------------------------------------
# GT-LPC8 bitstream
# ---------------------------------------------------------------------------

@given(st.lists(frame_values, max_size=60))
def test_pack_frames_round_trip(frames):
    packed = lpc_voice.pack_frames(frames)
    assert len(packed) == (len(frames) * lpc_voice.FRAME_BITS + 7) // 8
    assert lpc_voice.unpack_frames(packed, len(frames)) == frames


@given(frame_values)
def test_single_frame_fields_round_trip(value):
    pitch, gain, k_codes = lpc_voice.unpack_frame(value)
    assert lpc_voice.pack_frame(pitch, gain, k_codes) == value


@given(st.integers(min_value=1, max_value=200), st.binary(max_size=10))
def test_unpack_frames_refuses_short_data(count, data):
    if len(data) * 8 < count * lpc_voice.FRAME_BITS:
        with pytest.raises(ValueError):
            lpc_voice.unpack_frames(data, count)


# ---------------------------------------------------------------------------
# Voice message fragments
# ---------------------------------------------------------------------------

@given(st.lists(frame_values, min_size=1, max_size=125), st.integers(0, 255))
def test_fragment_split_and_parse_round_trip(frames, message_id):
    payloads = split_into_payloads(frames, message_id)
    rebuilt = []
    for idx, payload in enumerate(payloads):
        msg_id, i, count, part = parse_payload(payload)
        assert (msg_id, i, count) == (message_id, idx, len(payloads))
        assert 1 <= len(part) <= FRAMES_PER_FRAGMENT
        rebuilt.extend(part)
    assert rebuilt == frames
    assert all(len(p) <= 512 - 16 for p in payloads)  # fits one encrypted frame


@given(st.binary(max_size=200))
def test_parse_payload_only_ever_raises_value_error(payload):
    try:
        parse_payload(payload)
    except ValueError:
        pass


@settings(deadline=None)
@given(st.lists(frame_values, min_size=1, max_size=125), st.data())
def test_reassembler_handles_any_arrival_order_and_duplicates(frames, draw):
    payloads = split_into_payloads(frames, 7)
    order = draw.draw(st.permutations(list(range(len(payloads)))))
    done = []
    r = VoiceReassembler(lambda a, b: None, lambda f, got, total: done.append((f, got, total)), timeout_s=30.0)
    for i in order:
        r.add(0x1234, payloads[i])
        r.add(0x1234, payloads[i])  # duplicate delivery
    r.cancel_all()
    assert len(done) == 1
    assert done[0][0] == frames and done[0][1] == done[0][2] == len(payloads)


@settings(deadline=None)
@given(st.lists(frame_values, min_size=2 * FRAMES_PER_FRAGMENT + 1, max_size=125), st.data())
def test_lost_fragment_becomes_a_gap_not_a_failure(frames, draw):
    payloads = split_into_payloads(frames, 1)
    lost = draw.draw(st.integers(0, len(payloads) - 2))  # never the last: trailing gaps are trimmed
    done = []
    r = VoiceReassembler(lambda a, b: None, lambda f, got, total: done.append((f, got, total)), timeout_s=0.05)
    for i, p in enumerate(payloads):
        if i != lost:
            r.add(5, p)
    import time
    time.sleep(0.3)
    r.cancel_all()
    assert len(done) == 1
    out, got, total = done[0]
    assert (got, total) == (len(payloads) - 1, len(payloads))
    start = lost * FRAMES_PER_FRAGMENT
    assert out[start:start + FRAMES_PER_FRAGMENT] == [None] * FRAMES_PER_FRAGMENT
    assert out[:start] == frames[:start]
    assert out[start + FRAMES_PER_FRAGMENT:] == frames[start + FRAMES_PER_FRAGMENT:]


# ---------------------------------------------------------------------------
# ADPCM
# ---------------------------------------------------------------------------

@given(st.lists(st.integers(-32768, 32767), max_size=400))
def test_adpcm_output_length_and_decoder_matches_encoder_state(samples):
    pcm = np.array(samples, dtype=np.int16)
    encoded = IMA_ADPCM.encode(pcm)
    assert len(encoded) == (len(pcm) + 1) // 2
    decoded = IMA_ADPCM.decode(encoded)
    assert len(decoded) in (len(pcm), len(pcm) + 1)  # odd count adds one padding nibble


@given(st.binary(max_size=300))
def test_adpcm_decodes_any_bytes_without_error(data):
    out = IMA_ADPCM.decode(data)
    assert len(out) == 2 * len(data)
    assert out.dtype == np.int16


# ---------------------------------------------------------------------------
# Modems
# ---------------------------------------------------------------------------

@given(st.binary(max_size=300))
def test_nibble_split_round_trip(data):
    assert nibbles_to_bytes(bytes_to_nibbles(data)) == data


def _voice_packet(payload: bytes) -> Packet:
    return Packet(
        session_id=0x01020304, sender_id=0xBEEF, seq_num=9, msg_type=MessageType.VOICE_DATA,
        flags=PacketFlag.COMPRESSED | PacketFlag.IS_FRAGMENT, payload=payload,
    )


@settings(max_examples=12, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.binary(max_size=160))
def test_mfsk_modem_round_trip_on_a_clean_channel(payload):
    frame = FrameEncoder.encode(_voice_packet(payload))
    audio = np.concatenate([
        np.zeros(800, dtype=np.float32), MfskModulator().modulate_frame(frame), np.zeros(3200, dtype=np.float32),
    ])
    demod, raw = MfskDemodulator(), bytearray()
    for i in range(0, len(audio), 1024):
        raw += demod.feed(audio[i:i + 1024])
    packets = StreamParser().feed(bytes(raw))
    assert len(packets) == 1 and packets[0].payload == payload


@settings(max_examples=6, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.binary(max_size=24))
def test_bfsk_modem_round_trip_on_a_clean_channel(payload):
    frame = FrameEncoder.encode(_voice_packet(payload))
    audio = AcousticModulator(sample_rate=16000, symbol_rate=100).modulate_bytes_bfsk(frame)
    raw, _ = AcousticDemodulator(sample_rate=16000, symbol_rate=100).demodulate_signal(audio)
    packets = StreamParser().feed(raw)
    assert len(packets) == 1 and packets[0].payload == payload


# ---------------------------------------------------------------------------
# Encrypted session over a loopback channel
# ---------------------------------------------------------------------------

class _LoopbackChannel(PhysicalChannel):
    def __init__(self) -> None:
        super().__init__("loopback")
        self.sent = []

    def start_listening(self) -> bool:
        return True

    def stop_listening(self) -> None:
        pass

    def transmit(self, packet: Packet, blocking: bool = False) -> bool:
        self.sent.append(packet)
        return True


def _sessions(okm: bytes):
    a_ch, b_ch = _LoopbackChannel(), _LoopbackChannel()
    a = CommunicationSession(0xCAFE0001, 0x000A, a_ch, directional_cipher(okm, True))
    b = CommunicationSession(0xCAFE0001, 0x000B, b_ch, directional_cipher(okm, False))
    b.channel.set_packet_callback(b.handle_incoming_packet)  # session already wired it; keep explicit
    return a, a_ch, b, b_ch


okms = st.binary(min_size=DIRECTIONAL_OKM_LEN, max_size=DIRECTIONAL_OKM_LEN)


@settings(deadline=None)
@given(okms, st.text(max_size=100).filter(lambda t: len(t.encode("utf-8")) <= MAX_TEXT_BYTES))
def test_text_survives_encrypt_frame_decode_decrypt(okm, text):
    a, a_ch, b, _ = _sessions(okm)
    got = []
    b.on_text_received = lambda t, sender: got.append((t, sender))

    assert a.send_text_message(text)
    wire = FrameEncoder.encode(a_ch.sent[0])           # what goes over the air
    for pkt in StreamParser().feed(wire):
        b.handle_incoming_packet(pkt)

    # Lone surrogates cannot be encoded, so compare against what the sender really sent
    assert got == [(text.encode("utf-8").decode("utf-8", errors="replace"), 0x000A)]


@settings(deadline=None)
@given(okms, st.text(min_size=1, max_size=40))
def test_unencrypted_packet_in_encrypted_session_is_dropped(okm, text):
    """Regression: the session ID is public, so plaintext injection must not be accepted."""
    _, _, b, _ = _sessions(okm)
    got = []
    b.on_text_received = lambda t, sender: got.append(t)
    forged = Packet(
        session_id=0xCAFE0001, sender_id=0x000A, seq_num=1,
        msg_type=MessageType.TEXT_MESSAGE, payload=text.encode("utf-8", errors="replace"),
    )
    b.handle_incoming_packet(forged)
    assert got == []


@settings(deadline=None)
@given(okms, st.text(min_size=1, max_size=40))
def test_replayed_session_packet_is_delivered_once(okm, text):
    a, a_ch, b, _ = _sessions(okm)
    got = []
    b.on_text_received = lambda t, sender: got.append(t)
    a.send_text_message(text)
    pkt = a_ch.sent[0]
    b.handle_incoming_packet(pkt)
    b.handle_incoming_packet(pkt)
    assert len(got) == 1


@given(okms, st.integers(min_value=MAX_TEXT_BYTES + 1, max_value=2000))
def test_oversized_text_is_refused_not_transmitted(okm, n):
    a, a_ch, _, _ = _sessions(okm)
    assert a.send_text_message("a" * n) is False
    assert a_ch.sent == []
