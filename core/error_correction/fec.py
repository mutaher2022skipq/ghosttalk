"""
Forward Error Correction: Hamming(7,4) Code and Interleaver
"""
from typing import List, Tuple


class Hamming74:
    """
    Hamming(7,4) encoder and decoder with single-bit error correction.
    Encodes 4 data bits into a 7-bit codeword (d1, d2, d3, d4 -> p1, p2, d1, p3, d2, d3, d4).
    """

    @staticmethod
    def encode_nibble(data: int) -> int:
        """
        Encode 4 bits (lower 4 bits of data) into a 7-bit Hamming codeword.
        Bit positions:
        Bit 1 (0x40): p1
        Bit 2 (0x20): p2
        Bit 3 (0x10): d1
        Bit 4 (0x08): p3
        Bit 5 (0x04): d2
        Bit 6 (0x02): d3
        Bit 7 (0x01): d4
        """
        d1 = (data >> 3) & 1
        d2 = (data >> 2) & 1
        d3 = (data >> 1) & 1
        d4 = data & 1

        p1 = d1 ^ d2 ^ d4
        p2 = d1 ^ d3 ^ d4
        p3 = d2 ^ d3 ^ d4

        codeword = (p1 << 6) | (p2 << 5) | (d1 << 4) | (p3 << 3) | (d2 << 2) | (d3 << 1) | d4
        return codeword

    @staticmethod
    def decode_codeword(code: int) -> Tuple[int, bool]:
        """
        Decode a 7-bit codeword, correcting any single-bit error.
        Returns: (4-bit data, was_error_corrected)
        """
        code &= 0x7F
        p1 = (code >> 6) & 1
        p2 = (code >> 5) & 1
        d1 = (code >> 4) & 1
        p3 = (code >> 3) & 1
        d2 = (code >> 2) & 1
        d3 = (code >> 1) & 1
        d4 = code & 1

        # Calculate syndrome bits
        s1 = p1 ^ d1 ^ d2 ^ d4
        s2 = p2 ^ d1 ^ d3 ^ d4
        s3 = p3 ^ d2 ^ d3 ^ d4
        syndrome = (s3 << 2) | (s2 << 1) | s1

        corrected = False
        if syndrome != 0:
            # Error detected at bit position 'syndrome' (1-indexed from MSB)
            # In 7-bit codeword, bit pos k corresponds to bit shift (7 - k)
            if 1 <= syndrome <= 7:
                code ^= (1 << (7 - syndrome))
                corrected = True
                # Re-extract data bits
                d1 = (code >> 4) & 1
                d2 = (code >> 2) & 1
                d3 = (code >> 1) & 1
                d4 = code & 1

        nibble = (d1 << 3) | (d2 << 2) | (d3 << 1) | d4
        return nibble, corrected

    @classmethod
    def encode_bytes(cls, data: bytes) -> bytes:
        """
        Encodes bytes using Hamming(7,4). Each byte expands to two 7-bit codewords
        packed into 2 bytes (14 bits, padded to 16 bits).
        """
        output = bytearray()
        for b in data:
            high_nibble = (b >> 4) & 0x0F
            low_nibble = b & 0x0F
            c1 = cls.encode_nibble(high_nibble)
            c2 = cls.encode_nibble(low_nibble)
            # Pack c1 (7 bits) and c2 (7 bits) into 14 bits (2 bytes)
            word = (c1 << 7) | c2
            output.append((word >> 8) & 0xFF)
            output.append(word & 0xFF)
        return bytes(output)

    @classmethod
    def decode_bytes(cls, data: bytes) -> Tuple[bytes, int]:
        """
        Decodes bytes encoded with encode_bytes.
        Returns: (decoded_bytes, corrected_bit_count)
        """
        if len(data) % 2 != 0:
            data = data[:-1]
        output = bytearray()
        total_corrected = 0
        for i in range(0, len(data), 2):
            word = (data[i] << 8) | data[i + 1]
            c1 = (word >> 7) & 0x7F
            c2 = word & 0x7F
            n1, cor1 = cls.decode_codeword(c1)
            n2, cor2 = cls.decode_codeword(c2)
            if cor1:
                total_corrected += 1
            if cor2:
                total_corrected += 1
            output.append((n1 << 4) | n2)
        return bytes(output), total_corrected


class BitInterleaver:
    """
    Block bit-interleaver to spread localized acoustic noise bursts across symbols.
    """

    @staticmethod
    def interleave(data: bytes, rows: int = 8) -> bytes:
        """
        Transposes data in rows x cols matrix.
        """
        if not data:
            return b""
        bits = []
        for b in data:
            for shift in range(7, -1, -1):
                bits.append((b >> shift) & 1)

        total_bits = len(bits)
        cols = (total_bits + rows - 1) // rows
        padded_len = rows * cols
        bits.extend([0] * (padded_len - total_bits))

        interleaved = [0] * padded_len
        for r in range(rows):
            for c in range(cols):
                interleaved[c * rows + r] = bits[r * cols + c]

        # Pad to a whole number of bytes so the last byte is left-aligned (MSB first),
        # the layout deinterleave() reads. Without this, a partial last byte shifted
        # its bits into the low positions and data was lost when rows*cols % 8 != 0.
        interleaved.extend([0] * (-padded_len % 8))

        # Convert back to bytes
        out = bytearray()
        for i in range(0, len(interleaved), 8):
            byte = 0
            for bit in interleaved[i:i+8]:
                byte = (byte << 1) | bit
            out.append(byte)
        return bytes(out)

    @staticmethod
    def deinterleave(data: bytes, original_len: int, rows: int = 8) -> bytes:
        """
        Reverses block interleaving.
        """
        if not data or original_len == 0:
            return b""
        bits = []
        for b in data:
            for shift in range(7, -1, -1):
                bits.append((b >> shift) & 1)

        total_original_bits = original_len * 8
        cols = (total_original_bits + rows - 1) // rows
        padded_len = rows * cols

        deinterleaved = [0] * padded_len
        for c in range(cols):
            for r in range(rows):
                if c * rows + r < len(bits):
                    deinterleaved[r * cols + c] = bits[c * rows + r]

        out = bytearray()
        for i in range(0, total_original_bits, 8):
            byte = 0
            for bit in deinterleaved[i:i+8]:
                byte = (byte << 1) | bit
            out.append(byte)
        return bytes(out)
