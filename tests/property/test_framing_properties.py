"""
Property-based tests for packet framing, the stream parser and CRC-16.
"""
import pytest
from hypothesis import given, settings, strategies as st

from core.error_correction.crc import crc16_ccitt, crc32_ieee, verify_crc16, verify_crc32
from core.protocol.frame import (
    MAX_PAYLOAD_SIZE,
    PREAMBLE_BYTES,
    SYNC_WORD,
    FrameDecoder,
    FrameEncoder,
    FrameError,
)
from core.protocol.message_types import MessageType
from core.protocol.packet import Packet
from core.protocol.parser import StreamParser

from .strategies import packets


def _same(a: Packet, b: Packet) -> bool:
    return (
        a.session_id == b.session_id
        and a.sender_id == b.sender_id
        and a.seq_num == b.seq_num
        and a.msg_type == b.msg_type
        and a.payload == b.payload
        and int(a.flags) == int(b.flags)
    )


# ---------------------------------------------------------------------------
# Frame round trip
# ---------------------------------------------------------------------------

@given(packets)
def test_decode_of_encode_returns_the_same_packet(pkt):
    frame = FrameEncoder.encode(pkt)
    decoded, consumed = FrameDecoder.decode_single_frame(frame)
    assert decoded is not None
    assert consumed == len(frame)
    assert _same(decoded, pkt)


@given(st.binary(min_size=MAX_PAYLOAD_SIZE + 1, max_size=MAX_PAYLOAD_SIZE + 600))
def test_encoder_rejects_oversized_payloads(payload):
    pkt = Packet(session_id=1, sender_id=2, seq_num=3, msg_type=MessageType.TEXT_MESSAGE, payload=payload)
    with pytest.raises(FrameError):
        FrameEncoder.encode(pkt)


@given(packets, st.integers(min_value=0, max_value=15), st.integers(min_value=0, max_value=7))
def test_preamble_damage_does_not_matter(pkt, index, bit):
    """The preamble is only a bit-clock aid. It is not covered by the CRC."""
    frame = bytearray(FrameEncoder.encode(pkt))
    frame[index % len(PREAMBLE_BYTES)] ^= 1 << bit
    decoded, _ = FrameDecoder.decode_single_frame(bytes(frame))
    assert decoded is not None and _same(decoded, pkt)


# ---------------------------------------------------------------------------
# Corruption
# ---------------------------------------------------------------------------

@given(packets, st.data())
def test_any_single_bit_flip_after_the_preamble_is_rejected(pkt, data):
    frame = bytearray(FrameEncoder.encode(pkt))
    pos = data.draw(st.integers(min_value=len(PREAMBLE_BYTES), max_value=len(frame) - 1))
    bit = data.draw(st.integers(min_value=0, max_value=7))
    frame[pos] ^= 1 << bit
    decoded, _ = FrameDecoder.decode_single_frame(bytes(frame))
    assert decoded is None


@given(packets, st.data())
def test_burst_errors_up_to_16_bits_are_rejected(pkt, data):
    frame = bytearray(FrameEncoder.encode(pkt))
    body_bits = (len(frame) - len(PREAMBLE_BYTES)) * 8
    burst = data.draw(st.integers(min_value=1, max_value=16))
    start = data.draw(st.integers(min_value=0, max_value=max(0, body_bits - burst)))
    for i in range(start, min(start + burst, body_bits)):
        frame[len(PREAMBLE_BYTES) + i // 8] ^= 0x80 >> (i % 8)
    decoded, _ = FrameDecoder.decode_single_frame(bytes(frame))
    # A burst can only be accepted if it left the frame byte-identical, which a flip never does.
    assert decoded is None


# ---------------------------------------------------------------------------
# Stream parser: junk, chunking, several frames
# ---------------------------------------------------------------------------

def _junk() -> st.SearchStrategy:
    return st.binary(max_size=40).filter(lambda b: SYNC_WORD not in b and not b.endswith(SYNC_WORD[:1]))


@settings(max_examples=60)
@given(st.lists(packets, min_size=1, max_size=4), st.lists(_junk(), min_size=5, max_size=5), st.data())
def test_stream_parser_recovers_all_frames_from_arbitrary_chunking(pkts, junk, data):
    stream = junk[0]
    for i, p in enumerate(pkts):
        stream += FrameEncoder.encode(p) + junk[i + 1]

    # Cut the stream at random points
    cuts = sorted(set(data.draw(st.lists(st.integers(0, len(stream)), max_size=8))))
    chunks = [stream[a:b] for a, b in zip([0] + cuts, cuts + [len(stream)])]

    parser = StreamParser()
    received = []
    for chunk in chunks:
        received.extend(parser.feed(chunk))

    assert len(received) == len(pkts)
    assert all(_same(a, b) for a, b in zip(received, pkts))


@given(packets, st.integers(min_value=513, max_value=0xFFFF))
def test_false_sync_with_huge_length_does_not_swallow_next_frame(pkt, bogus_len):
    """
    Regression: a corrupted length field used to make the parser wait for up to 64 KB,
    and the buffer trim at 4096 bytes then threw away the real frame behind it.
    """
    bogus = bytearray(FrameEncoder.encode(Packet(1, 2, 3, MessageType.DISCOVERY, b"")))
    # Overwrite the payload length (last 2 header bytes: offset 4 + 11) with a huge value
    bogus[15] = (bogus_len >> 8) & 0xFF
    bogus[16] = bogus_len & 0xFF
    parser = StreamParser()
    out = parser.feed(bytes(bogus) + FrameEncoder.encode(pkt))
    assert len(out) == 1 and _same(out[0], pkt)


@given(st.binary(max_size=3000))
def test_parser_never_raises_on_random_bytes(noise):
    parser = StreamParser()
    parser.feed(noise)  # must not raise
    assert len(parser._buffer) <= 4096


# ---------------------------------------------------------------------------
# CRC
# ---------------------------------------------------------------------------

@given(st.binary(max_size=600))
def test_crc16_verifies_its_own_output(data):
    assert verify_crc16(data, crc16_ccitt(data))
    assert 0 <= crc16_ccitt(data) <= 0xFFFF


@given(st.binary(min_size=1, max_size=300), st.data())
def test_crc16_detects_every_single_bit_flip(data, draw):
    buf = bytearray(data)
    pos = draw.draw(st.integers(0, len(buf) - 1))
    bit = draw.draw(st.integers(0, 7))
    expected = crc16_ccitt(data)
    buf[pos] ^= 1 << bit
    assert not verify_crc16(bytes(buf), expected)


@given(st.binary(max_size=200), st.binary(max_size=200))
def test_crc16_can_be_computed_in_pieces(a, b):
    assert crc16_ccitt(a + b) == crc16_ccitt(b, initial_value=crc16_ccitt(a))


@given(st.binary(min_size=1, max_size=300), st.data())
def test_crc32_detects_every_single_bit_flip(data, draw):
    buf = bytearray(data)
    pos = draw.draw(st.integers(0, len(buf) - 1))
    expected = crc32_ieee(data)
    buf[pos] ^= 1 << draw.draw(st.integers(0, 7))
    assert not verify_crc32(bytes(buf), expected)
