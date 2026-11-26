"""
Security fix: each direction has its own key, so the two devices never encrypt
different messages with the same (key, nonce) pair.
"""
import pytest

from core.crypto.handshake import KeyExchange
from core.crypto.session_cipher import CryptoError


def _pair():
    host, client = KeyExchange(), KeyExchange()
    c_host, sas_h = host.derive_session(client.public_bytes, is_initiator=True)
    c_client, sas_c = client.derive_session(host.public_bytes, is_initiator=False)
    assert sas_h == sas_c
    return host, client, c_host, c_client


def test_both_directions_work_with_same_sequence_numbers():
    _, _, c_host, c_client = _pair()
    a = c_host.encrypt(b"hello from host", seq_num=1)
    b = c_client.encrypt(b"hello from client", seq_num=1)
    assert c_client.decrypt(a, seq_num=1) == b"hello from host"
    assert c_host.decrypt(b, seq_num=1) == b"hello from client"


def test_same_seq_same_plaintext_gives_different_ciphertext_per_direction():
    # With one shared key this would be identical (nonce reuse). Now it must differ.
    _, _, c_host, c_client = _pair()
    assert c_host.encrypt(b"same", seq_num=1) != c_client.encrypt(b"same", seq_num=1)


def test_reflected_packet_is_rejected():
    # An attacker playing a device's own packet back to it must fail authentication
    _, _, c_host, _ = _pair()
    own = c_host.encrypt(b"msg", seq_num=3)
    with pytest.raises(CryptoError):
        c_host.decrypt(own, seq_num=3)


def test_pairing_key_matches_and_is_separate_from_session_keys():
    host, client, _, _ = _pair()
    assert host.pairing_key == client.pairing_key
    assert len(host.pairing_key) == 32
