"""
Device Identity and Keypair Management
"""
import hashlib
import os
from typing import Optional, Tuple
from cryptography.hazmat.primitives.asymmetric import x25519
from cryptography.hazmat.primitives import serialization


class DeviceIdentity:
    """
    Manages local cryptographic identity and public fingerprints.
    """

    def __init__(self, private_key: Optional[x25519.X25519PrivateKey] = None) -> None:
        if private_key is None:
            self._private_key = x25519.X25519PrivateKey.generate()
        else:
            self._private_key = private_key
        self._public_key = self._private_key.public_key()

    @property
    def public_bytes(self) -> bytes:
        """Returns 32-byte raw public key."""
        return self._public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )

    @property
    def private_bytes(self) -> bytes:
        """Returns 32-byte raw private key."""
        return self._private_key.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption(),
        )

    @property
    def fingerprint(self) -> str:
        """
        Returns a concise 8-character hex fingerprint for UI identification.
        """
        digest = hashlib.sha256(self.public_bytes).hexdigest().upper()
        return f"{digest[:4]}-{digest[4:8]}"

    @classmethod
    def from_bytes(cls, private_bytes: bytes) -> "DeviceIdentity":
        """Loads an identity from 32 raw private key bytes."""
        priv = x25519.X25519PrivateKey.from_private_bytes(private_bytes)
        return cls(priv)
