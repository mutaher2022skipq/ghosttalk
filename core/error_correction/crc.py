"""
CRC Verification Algorithms for Frame Integrity
"""
import zlib
from typing import Union


# Precomputed CRC-16-CCITT table (Polynomial 0x1021)
_CRC16_TABLE = []
for i in range(256):
    curr = i << 8
    for _ in range(8):
        if curr & 0x8000:
            curr = ((curr << 1) ^ 0x1021) & 0xFFFF
        else:
            curr = (curr << 1) & 0xFFFF
    _CRC16_TABLE.append(curr)


def crc16_ccitt(data: Union[bytes, bytearray], initial_value: int = 0xFFFF) -> int:
    """
    Computes standard CRC-16-CCITT across raw bytes.
    Initial value: 0xFFFF, Polynomial: 0x1021, No output XOR.
    """
    crc = initial_value
    for byte in data:
        crc = ((crc << 8) & 0xFF00) ^ _CRC16_TABLE[((crc >> 8) ^ byte) & 0xFF]
    return crc & 0xFFFF


def verify_crc16(data: Union[bytes, bytearray], expected_crc: int) -> bool:
    """
    Validates data against an expected 16-bit CRC checksum.
    """
    return crc16_ccitt(data) == (expected_crc & 0xFFFF)


def crc32_ieee(data: Union[bytes, bytearray]) -> int:
    """
    Computes standard CRC-32 IEEE 802.3 checksum.
    """
    return zlib.crc32(data) & 0xFFFFFFFF


def verify_crc32(data: Union[bytes, bytearray], expected_crc: int) -> bool:
    """
    Validates data against an expected 32-bit CRC checksum.
    """
    return crc32_ieee(data) == (expected_crc & 0xFFFFFFFF)
