"""
Unit Tests for Cryptographic Identity, Handshake, and Authenticated Session Cipher
"""
import pytest
from core.crypto.identity import DeviceIdentity
from core.crypto.session_cipher import SessionCipher, CryptoError
from core.crypto.handshake import KeyExchange


def test_device_identity_generation():
    ident = DeviceIdentity()
    assert len(ident.public_bytes) == 32
    assert len(ident.private_bytes) == 32
    assert len(ident.fingerprint) == 9  # e.g. "ABCD-1234"


def test_authenticated_encryption_and_replay_protection():
    key = b"01234567890123456789012345678901"  # 32 bytes
    salt = b"SALT"
    alice_cipher = SessionCipher(key=key, salt=salt)
    bob_cipher = SessionCipher(key=key, salt=salt)

    plaintext = b"SECRET TACTICAL MESSAGE"
    seq_num = 1
    ciphertext = alice_cipher.encrypt(plaintext, seq_num=seq_num)

    # Bob decrypts successfully
    decrypted = bob_cipher.decrypt(ciphertext, seq_num=seq_num)
    assert decrypted == plaintext

    # Replay attack: Bob rejects the same sequence number
    with pytest.raises(CryptoError, match="Replay detected"):
        bob_cipher.decrypt(ciphertext, seq_num=seq_num)

    # Tampering attack: Bob rejects corrupted ciphertext
    tampered = bytearray(ciphertext)
    tampered[5] ^= 0xFF
    with pytest.raises(CryptoError, match="Decryption authentication failed"):
        bob_cipher.decrypt(bytes(tampered), seq_num=2)


def test_ecdh_key_exchange_and_sas():
    alice_ke = KeyExchange()
    bob_ke = KeyExchange()

    alice_cipher, alice_sas = alice_ke.derive_session(bob_ke.public_bytes, is_initiator=True)
    bob_cipher, bob_sas = bob_ke.derive_session(alice_ke.public_bytes, is_initiator=False)

    # SAS pairing codes must match exactly on both screens
    assert alice_sas == bob_sas
    assert len(alice_sas) == 4

    # Both derived ciphers can communicate
    msg = b"HANDSHAKE VERIFIED"
    enc = alice_cipher.encrypt(msg, seq_num=10)
    dec = bob_cipher.decrypt(enc, seq_num=10)
    assert dec == msg
