"""
Unit Tests for CRC-16 and CRC-32 Integrity Verification
"""
from core.error_correction.crc import crc16_ccitt, verify_crc16, crc32_ieee, verify_crc32


def test_crc16_calculation():
    data = b"GHOSTTALK-PROTOCOL-2026"
    crc = crc16_ccitt(data)
    assert isinstance(crc, int)
    assert 0 <= crc <= 0xFFFF
    assert verify_crc16(data, crc) is True


def test_crc16_corruption_detection():
    data = b"CRITICAL_COMMAND_DISCOVERY"
    crc = crc16_ccitt(data)

    # Single bit corruption
    corrupted = bytearray(data)
    corrupted[3] ^= 0x01
    assert verify_crc16(bytes(corrupted), crc) is False


def test_crc32_calculation():
    data = b"AUDIO_BUFFER_TEST_PAYLOAD"
    crc = crc32_ieee(data)
    assert verify_crc32(data, crc) is True
