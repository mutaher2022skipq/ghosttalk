"""
Authenticated Symmetric Session Cipher with Replay Protection
"""
import os
import struct
from typing import Optional, Set
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class CryptoError(Exception):
    """Exception raised on cryptographic verification failure."""
    pass


class SessionCipher:
    """
    AES-256-GCM with nonce = salt (4 bytes) || seq_num (8 bytes big-endian).

    Sending and receiving use separate keys: key/salt protect what we send,
    recv_key/recv_salt protect what the peer sends. Pairing and reconnection always
    supply both, so each direction has its own key and a (key, nonce) pair is never
    used by both devices. If recv_* is omitted, one key is used both ways (tests only).
    Received packets go through a sliding replay-protection window.
    """

    def __init__(
        self,
        key: bytes,
        salt: bytes = b"",
        recv_key: Optional[bytes] = None,
        recv_salt: Optional[bytes] = None,
    ) -> None:
        if len(key) != 32 or (recv_key is not None and len(recv_key) != 32):
            raise ValueError("AES-256 key must be exactly 32 bytes.")
        self._send_aes = AESGCM(key)
        self._send_salt = salt if len(salt) == 4 else os.urandom(4)
        if recv_key is None:
            self._recv_aes = self._send_aes
            self._recv_salt = self._send_salt
        else:
            self._recv_aes = AESGCM(recv_key)
            self._recv_salt = recv_salt if recv_salt is not None and len(recv_salt) == 4 else self._send_salt
        self._send_seq = 0
        self._seen_seqs: Set[int] = set()
        self._max_seen_seq = -1
        self._replay_window = 128

    @staticmethod
    def _make_nonce(salt: bytes, seq: int) -> bytes:
        """12-byte GCM nonce: 4-byte salt || 8-byte big-endian sequence number."""
        return salt + struct.pack(">Q", seq)

    def encrypt(self, plaintext: bytes, seq_num: Optional[int] = None, associated_data: bytes = b"") -> bytes:
        """Encrypts with the send key. Returns ciphertext with the 16-byte tag appended."""
        if seq_num is None:
            seq_num = self._send_seq
            self._send_seq += 1
        return self._send_aes.encrypt(self._make_nonce(self._send_salt, seq_num), plaintext, associated_data)

    def decrypt(self, ciphertext: bytes, seq_num: int, associated_data: bytes = b"") -> bytes:
        """
        Decrypts with the receive key, verifying the tag and replay window.
        Raises CryptoError on tampering or replay.
        """
        if seq_num in self._seen_seqs:
            raise CryptoError(f"Replay detected: sequence number {seq_num} already processed.")
        if seq_num < self._max_seen_seq - self._replay_window:
            raise CryptoError(f"Replay rejected: sequence number {seq_num} is outside acceptable window.")

        try:
            plaintext = self._recv_aes.decrypt(
                self._make_nonce(self._recv_salt, seq_num), ciphertext, associated_data
            )
        except Exception as e:
            raise CryptoError(f"Decryption authentication failed: {e}") from e

        self._seen_seqs.add(seq_num)
        if seq_num > self._max_seen_seq:
            self._max_seen_seq = seq_num
        cutoff = self._max_seen_seq - self._replay_window
        self._seen_seqs = {s for s in self._seen_seqs if s >= cutoff}
        return plaintext
