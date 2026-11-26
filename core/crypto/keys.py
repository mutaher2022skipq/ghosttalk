"""
Key derivation helpers shared by pairing and reconnection.

Directional keys (protocol v2): every session derives TWO keys, one per direction,
so the two devices never encrypt with the same (key, nonce) pair even though both
number their packets from 1. Layout of the 72-byte HKDF output:

    [ 0:32] key  initiator -> responder     [32:36] nonce salt initiator -> responder
    [36:68] key  responder -> initiator     [68:72] nonce salt responder -> initiator

The initiator is the HOST for pairing, and the device that pressed CONNECT for
reconnection. The Android app (crypto/CryptoEngine.kt) uses the same layout.
"""
import hashlib
import hmac

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .session_cipher import SessionCipher

DIRECTIONAL_OKM_LEN = 72


def hkdf_sha256(ikm: bytes, salt: bytes, info: bytes, length: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(ikm)


def hmac_sha256(key: bytes, data: bytes) -> bytes:
    return hmac.new(key, data, hashlib.sha256).digest()


def directional_cipher(okm: bytes, is_initiator: bool) -> SessionCipher:
    """Builds a cipher that encrypts with our send key and decrypts with the peer's."""
    if len(okm) < DIRECTIONAL_OKM_LEN:
        raise ValueError("need 72 bytes of key material")
    i2r_key, i2r_salt = okm[0:32], okm[32:36]
    r2i_key, r2i_salt = okm[36:68], okm[68:72]
    if is_initiator:
        return SessionCipher(key=i2r_key, salt=i2r_salt, recv_key=r2i_key, recv_salt=r2i_salt)
    return SessionCipher(key=r2i_key, salt=r2i_salt, recv_key=i2r_key, recv_salt=i2r_salt)
