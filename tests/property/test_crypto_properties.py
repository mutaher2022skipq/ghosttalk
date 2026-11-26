"""
Property-based tests for encryption, key exchange and the replay window.
"""
import pytest
from hypothesis import HealthCheck, assume, given, settings, strategies as st

from communication.reconnect import session_cipher as reconnect_cipher
from core.crypto.handshake import KeyExchange
from core.crypto.keys import DIRECTIONAL_OKM_LEN, directional_cipher
from core.crypto.replay_protection import ReplayProtectionWindow
from core.crypto.session_cipher import CryptoError, SessionCipher

from .strategies import keys32, salts4, u16, u32

seqs = st.integers(min_value=0, max_value=0xFFFF)
plaintexts = st.binary(max_size=512)


def _pair(okm: bytes):
    return directional_cipher(okm, True), directional_cipher(okm, False)


okms = st.binary(min_size=DIRECTIONAL_OKM_LEN, max_size=DIRECTIONAL_OKM_LEN)


@given(keys32, salts4, plaintexts, seqs, st.binary(max_size=32))
def test_decrypt_of_encrypt_is_identity(key, salt, plaintext, seq, aad):
    tx = SessionCipher(key, salt)
    rx = SessionCipher(key, salt)
    ct = tx.encrypt(plaintext, seq_num=seq, associated_data=aad)
    assert len(ct) == len(plaintext) + 16
    assert rx.decrypt(ct, seq_num=seq, associated_data=aad) == plaintext


@given(okms, plaintexts, seqs)
def test_both_directions_round_trip_and_use_different_keys(okm, plaintext, seq):
    # HKDF output never has equal halves; random bytes (e.g. all zeros) can.
    assume(okm[0:36] != okm[36:72])
    initiator, responder = _pair(okm)
    ct_i = initiator.encrypt(plaintext, seq_num=seq)
    ct_r = responder.encrypt(plaintext, seq_num=seq)
    assert responder.decrypt(ct_i, seq_num=seq) == plaintext
    assert initiator.decrypt(ct_r, seq_num=seq) == plaintext
    # Same plaintext and sequence number must never give the same ciphertext in both directions
    assert ct_i != ct_r


@given(okms, plaintexts, seqs)
def test_a_device_cannot_decrypt_its_own_transmissions(okm, plaintext, seq):
    assume(okm[0:36] != okm[36:72])
    initiator, _ = _pair(okm)
    ct = initiator.encrypt(plaintext, seq_num=seq)
    with pytest.raises(CryptoError):
        initiator.decrypt(ct, seq_num=seq)


@given(keys32, salts4, plaintexts, seqs, st.data())
def test_any_bit_flip_in_ciphertext_or_tag_is_detected(key, salt, plaintext, seq, draw):
    tx, rx = SessionCipher(key, salt), SessionCipher(key, salt)
    ct = bytearray(tx.encrypt(plaintext, seq_num=seq))
    ct[draw.draw(st.integers(0, len(ct) - 1))] ^= 1 << draw.draw(st.integers(0, 7))
    with pytest.raises(CryptoError):
        rx.decrypt(bytes(ct), seq_num=seq)


@given(keys32, salts4, plaintexts, seqs, st.binary(min_size=1, max_size=16))
def test_wrong_associated_data_is_detected(key, salt, plaintext, seq, aad):
    tx, rx = SessionCipher(key, salt), SessionCipher(key, salt)
    ct = tx.encrypt(plaintext, seq_num=seq, associated_data=aad)
    with pytest.raises(CryptoError):
        rx.decrypt(ct, seq_num=seq)


@given(keys32, salts4, plaintexts, seqs)
def test_wrong_sequence_number_is_detected(key, salt, plaintext, seq):
    tx, rx = SessionCipher(key, salt), SessionCipher(key, salt)
    ct = tx.encrypt(plaintext, seq_num=seq)
    with pytest.raises(CryptoError):
        rx.decrypt(ct, seq_num=(seq + 1) & 0xFFFF)


@given(keys32, salts4, plaintexts, seqs)
def test_replayed_packet_is_rejected(key, salt, plaintext, seq):
    tx, rx = SessionCipher(key, salt), SessionCipher(key, salt)
    ct = tx.encrypt(plaintext, seq_num=seq)
    assert rx.decrypt(ct, seq_num=seq) == plaintext
    with pytest.raises(CryptoError):
        rx.decrypt(ct, seq_num=seq)


@given(keys32, salts4, st.permutations(list(range(1, 60))))
def test_packets_arriving_out_of_order_inside_the_window_are_accepted(key, salt, order):
    tx, rx = SessionCipher(key, salt), SessionCipher(key, salt)
    cts = {s: tx.encrypt(bytes([s]), seq_num=s) for s in order}
    for s in order:
        assert rx.decrypt(cts[s], seq_num=s) == bytes([s])


@given(st.lists(st.integers(min_value=0, max_value=1000), max_size=200))
def test_replay_window_accepts_each_sequence_number_at_most_once(sequence):
    window = ReplayProtectionWindow(window_size=128)
    accepted = [s for s in sequence if window.check_and_update(s)]
    assert len(accepted) == len(set(accepted))


@given(st.binary(max_size=31) | st.binary(min_size=33, max_size=64))
def test_wrong_key_length_is_refused(key):
    with pytest.raises(ValueError):
        SessionCipher(key, b"salt")


# ---------------------------------------------------------------------------
# Key exchange and reconnect key derivation
# ---------------------------------------------------------------------------

@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(plaintexts, seqs)
def test_key_exchange_gives_both_sides_the_same_code_and_working_ciphers(plaintext, seq):
    host, client = KeyExchange(), KeyExchange()
    host_cipher, host_sas = host.derive_session(client.public_bytes, is_initiator=True)
    client_cipher, client_sas = client.derive_session(host.public_bytes, is_initiator=False)

    assert host_sas == client_sas
    assert len(host_sas) == 4 and host_sas.isdigit()
    assert host.pairing_key == client.pairing_key and len(host.pairing_key) == 32
    assert client_cipher.decrypt(host_cipher.encrypt(plaintext, seq_num=seq), seq_num=seq) == plaintext
    assert host_cipher.decrypt(client_cipher.encrypt(plaintext, seq_num=seq), seq_num=seq) == plaintext


@settings(max_examples=40, deadline=None)
@given(keys32, u32, u16, u16, st.binary(min_size=6, max_size=6), st.binary(min_size=6, max_size=6), plaintexts, seqs)
def test_reconnect_ciphers_interoperate(pk, sid, a, b, n_i, n_r, plaintext, seq):
    initiator = reconnect_cipher(pk, sid, a, b, n_i, n_r, True)
    responder = reconnect_cipher(pk, sid, a, b, n_i, n_r, False)
    assert responder.decrypt(initiator.encrypt(plaintext, seq_num=seq), seq_num=seq) == plaintext
    assert initiator.decrypt(responder.encrypt(plaintext, seq_num=seq), seq_num=seq) == plaintext
