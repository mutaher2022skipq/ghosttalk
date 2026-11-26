"""
Unit Tests for Hamming(7,4) Forward Error Correction and Interleaver
"""
from core.error_correction.fec import Hamming74, BitInterleaver


def test_hamming_single_bit_error_correction():
    original_nibble = 0x0B  # 1011 in binary
    codeword = Hamming74.encode_nibble(original_nibble)

    # Decode without errors
    decoded, corrected = Hamming74.decode_codeword(codeword)
    assert decoded == original_nibble
    assert corrected is False

    # Inject error at bit 3
    corrupted_codeword = codeword ^ (1 << 3)
    decoded_fix, corrected_fix = Hamming74.decode_codeword(corrupted_codeword)
    assert decoded_fix == original_nibble
    assert corrected_fix is True


def test_hamming_bytes_encoding_and_correction():
    data = b"VOICE"
    encoded = Hamming74.encode_bytes(data)
    assert len(encoded) == len(data) * 2

    # Inject 1 bit error into first codeword
    corrupted = bytearray(encoded)
    corrupted[0] ^= 0x04

    decoded, corrections = Hamming74.decode_bytes(bytes(corrupted))
    assert decoded == data
    assert corrections == 1


def test_bit_interleaver_roundtrip():
    data = b"INTERLEAVE_TEST_BUFFER_12345678"
    interleaved = BitInterleaver.interleave(data, rows=8)
    deinterleaved = BitInterleaver.deinterleave(interleaved, len(data), rows=8)
    assert deinterleaved == data


def test_interleaver_partial_byte_regression():
    """rows*cols not a multiple of 8: the last partial byte must be left-aligned."""
    data = b"\x00\x10"
    interleaved = BitInterleaver.interleave(data, rows=3)
    assert len(interleaved) == 3  # 18 padded bits -> 3 bytes
    assert BitInterleaver.deinterleave(interleaved, len(data), rows=3) == data
