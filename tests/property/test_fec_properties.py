"""
Property-based tests for Hamming(7,4) error correction and the block interleaver.
"""
from hypothesis import given, strategies as st

from core.error_correction.fec import BitInterleaver, Hamming74


def _flip_bit(data: bytearray, bit_index: int) -> None:
    data[bit_index // 8] ^= 0x80 >> (bit_index % 8)


@given(st.integers(min_value=0, max_value=15))
def test_nibble_round_trip(nibble):
    code = Hamming74.encode_nibble(nibble)
    assert 0 <= code < 128
    assert Hamming74.decode_codeword(code) == (nibble, False)


@given(st.integers(min_value=0, max_value=15), st.integers(min_value=0, max_value=6))
def test_every_single_bit_error_in_a_codeword_is_corrected(nibble, bit):
    code = Hamming74.encode_nibble(nibble) ^ (1 << bit)
    decoded, corrected = Hamming74.decode_codeword(code)
    assert decoded == nibble
    assert corrected is True


@given(st.binary(max_size=200))
def test_bytes_round_trip(data):
    encoded = Hamming74.encode_bytes(data)
    assert len(encoded) == 2 * len(data)
    assert Hamming74.decode_bytes(encoded) == (data, 0)


@given(st.binary(min_size=1, max_size=100), st.data())
def test_one_bit_error_per_codeword_is_fully_corrected(data, draw):
    encoded = bytearray(Hamming74.encode_bytes(data))
    flips = 0
    # Each byte of input gives two 7-bit codewords: bits 2..8 and 9..15 of the 16-bit word
    for i in range(len(data)):
        for first_bit in (2, 9):
            if draw.draw(st.booleans()):
                _flip_bit(encoded, i * 16 + first_bit + draw.draw(st.integers(0, 6)))
                flips += 1
    decoded, corrections = Hamming74.decode_bytes(bytes(encoded))
    assert decoded == data
    assert corrections == flips


@given(st.binary(max_size=200), st.integers(min_value=1, max_value=16))
def test_interleaver_round_trip(data, rows):
    interleaved = BitInterleaver.interleave(data, rows=rows)
    assert BitInterleaver.deinterleave(interleaved, len(data), rows=rows) == data


@given(st.binary(min_size=12, max_size=120), st.data())
def test_interleaver_plus_hamming_survives_a_burst_of_8_bits(data, draw):
    """
    A burst of up to 8 consecutive corrupted bits must be fully repaired. With 8 rows the
    interleaver spreads such a burst over bits that are at least 16 positions apart in the
    Hamming stream, so each codeword sees at most one error.
    """
    encoded = Hamming74.encode_bytes(data)
    tx = bytearray(BitInterleaver.interleave(encoded, rows=8))
    burst = draw.draw(st.integers(min_value=1, max_value=8))
    start = draw.draw(st.integers(min_value=0, max_value=len(encoded) * 8 - burst))
    for i in range(start, start + burst):
        _flip_bit(tx, i)
    rx = BitInterleaver.deinterleave(bytes(tx), len(encoded), rows=8)
    decoded, _ = Hamming74.decode_bytes(rx)
    assert decoded == data
