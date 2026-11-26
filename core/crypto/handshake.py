"""
Ephemeral Key Exchange and Short Authentication String (SAS) Verification
"""
import hashlib
from typing import Optional, Tuple

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import x25519

from .keys import DIRECTIONAL_OKM_LEN, directional_cipher, hkdf_sha256
from .session_cipher import SessionCipher

CONTEXT_LABEL = b"GhostTalk-v2-ECDH:"
HKDF_SALT = b"GhostTalk-Acoustic-Session-Salt"
PAIRING_KEY_LEN = 32


class KeyExchange:
    """
    X25519 ephemeral Diffie-Hellman handshake (protocol v2, same as Android CryptoEngine.kt).

      shared  = X25519(my_private, peer_public)
      context = "GhostTalk-v2-ECDH:" || pub_host || pub_client
      okm     = HKDF-SHA256(shared, salt="GhostTalk-Acoustic-Session-Salt", info=context, 104 bytes)
                [0:72]   directional session keys (see keys.py), host = initiator
                [72:104] long-term pairing key, saved for "remembered devices"
      SAS     = SHA-256(shared || context)[0:4] as uint32 mod 10000
    """

    def __init__(self) -> None:
        self._private_key = x25519.X25519PrivateKey.generate()
        self._public_key = self._private_key.public_key()
        self.pairing_key: Optional[bytes] = None

    @property
    def public_bytes(self) -> bytes:
        return self._public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )

    def derive_session(self, peer_public_bytes: bytes, is_initiator: bool) -> Tuple[SessionCipher, str]:
        """
        Computes the shared secret, the session cipher and the 4-digit SAS code.
        Also sets self.pairing_key (only saved once the user confirms the SAS).
        """
        peer_public_key = x25519.X25519PublicKey.from_public_bytes(peer_public_bytes)
        shared_secret = self._private_key.exchange(peer_public_key)

        if is_initiator:
            context = CONTEXT_LABEL + self.public_bytes + peer_public_bytes
        else:
            context = CONTEXT_LABEL + peer_public_bytes + self.public_bytes

        okm = hkdf_sha256(shared_secret, HKDF_SALT, context, DIRECTIONAL_OKM_LEN + PAIRING_KEY_LEN)
        cipher = directional_cipher(okm, is_initiator)
        self.pairing_key = okm[DIRECTIONAL_OKM_LEN:]

        sas_hash = hashlib.sha256(shared_secret + context).digest()
        sas_code = f"{int.from_bytes(sas_hash[:4], 'big') % 10000:04d}"
        return cipher, sas_code
