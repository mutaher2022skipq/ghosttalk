"""
Remembered-device reconnect: two managers talking through a simulated channel.
"""
import os
import threading

import communication.reconnect as rc
from communication.reconnect import ReconnectManager
from core.channel.base import PhysicalChannel
from storage.known_devices import KnownDeviceStore

A_ID, B_ID = 0xAAAA, 0xBBBB


class _Link(PhysicalChannel):
    """Delivers transmitted packets to the other side; can drop packets."""

    def __init__(self):
        super().__init__("Link")
        self.peer = None
        self.sent = []
        self.drop_next = 0

    def start_listening(self):
        return True

    def stop_listening(self):
        pass

    def _deliver(self, packet, voice):
        self.sent.append((packet.msg_type.name, voice))
        if self.drop_next > 0:
            self.drop_next -= 1
            return
        self.peer.handle_packet(packet, voice)

    def transmit(self, packet, blocking=False):
        self._deliver(packet, False)
        return True

    def transmit_burst(self, packets):
        for p in packets:
            self._deliver(p, True)
        return 0.5


def _setup(tmp_path, key_a=None, key_b=None):
    key = os.urandom(32)
    store_a = KnownDeviceStore(str(tmp_path / "a.json"))
    store_b = KnownDeviceStore(str(tmp_path / "b.json"))
    store_a.remember(B_ID, key_a or key)
    store_b.remember(A_ID, key_b or key)
    link_a, link_b = _Link(), _Link()
    mgr_a = ReconnectManager(lambda: A_ID, store_a, link_a)
    mgr_b = ReconnectManager(lambda: B_ID, store_b, link_b)
    link_a.peer, link_b.peer = mgr_b, mgr_a
    results = {}
    mgr_a.on_connected = lambda sid, c, peer: results.update(a=(sid, c, peer))
    mgr_b.on_connected = lambda sid, c, peer: results.update(b=(sid, c, peer))
    return mgr_a, mgr_b, link_a, link_b, results


def test_reconnect_succeeds_and_keys_work(tmp_path):
    mgr_a, mgr_b, link_a, _, res = _setup(tmp_path)
    mgr_b.listen()
    assert mgr_a.connect(B_ID)
    sid_a, cipher_a, peer_a = res["a"]
    sid_b, cipher_b, peer_b = res["b"]
    assert sid_a == sid_b and peer_a == B_ID and peer_b == A_ID
    # First attempt goes out in fast voice mode, and the reply comes back the same way
    assert link_a.sent[0] == ("RECONNECT_REQUEST", True)
    # Directional session keys work both ways
    assert cipher_b.decrypt(cipher_a.encrypt(b"hi B", seq_num=1), seq_num=1) == b"hi B"
    assert cipher_a.decrypt(cipher_b.encrypt(b"hi A", seq_num=1), seq_num=1) == b"hi A"
    assert mgr_a.calling is None


def test_every_session_gets_fresh_keys(tmp_path):
    mgr_a, mgr_b, _, _, res = _setup(tmp_path)
    mgr_b.listen(); mgr_a.connect(B_ID)
    first = res["a"][1].encrypt(b"x", seq_num=1)
    mgr_b.listen(); mgr_a.connect(B_ID)
    second = res["a"][1].encrypt(b"x", seq_num=1)
    assert first != second


def test_wrong_pairing_key_is_rejected(tmp_path):
    mgr_a, mgr_b, _, _, res = _setup(tmp_path, key_a=os.urandom(32), key_b=os.urandom(32))
    mgr_b.listen()
    mgr_a.connect(B_ID)
    assert "a" not in res and "b" not in res
    mgr_a.reset()


def test_responder_not_listening_ignores_request(tmp_path):
    mgr_a, _, _, _, res = _setup(tmp_path)
    mgr_a.connect(B_ID)              # B never pressed LISTEN & JOIN
    assert res == {}
    mgr_a.reset()


def test_lost_accept_is_recovered_by_retry(tmp_path, monkeypatch):
    monkeypatch.setattr(rc, "WAIT_AFTER_VOICE_MODE_S", 0.05)
    monkeypatch.setattr(rc, "WAIT_AFTER_TEXT_MODE_S", 0.05)
    mgr_a, mgr_b, _, link_b, res = _setup(tmp_path)
    done = threading.Event()
    mgr_a.on_connected = lambda sid, c, peer: (res.update(a=(sid, c, peer)), done.set())
    link_b.drop_next = 1             # B's first ACCEPT never reaches A
    mgr_b.listen()
    mgr_a.connect(B_ID)
    assert done.wait(2.0)
    # B answered the repeated request with the same accept: same session, keys agree
    assert res["a"][0] == res["b"][0]
    assert res["b"][1].decrypt(res["a"][1].encrypt(b"ok", seq_num=1), seq_num=1) == b"ok"


def test_gives_up_after_max_attempts(tmp_path, monkeypatch):
    monkeypatch.setattr(rc, "WAIT_AFTER_VOICE_MODE_S", 0.01)
    monkeypatch.setattr(rc, "WAIT_AFTER_TEXT_MODE_S", 0.01)
    mgr_a, _, link_a, _, _ = _setup(tmp_path)
    failed = threading.Event()
    mgr_a.on_failed = lambda msg: failed.set()
    mgr_a.connect(B_ID)
    assert failed.wait(2.0)
    modes = [voice for name, voice in link_a.sent]
    assert len(modes) == rc.MAX_ATTEMPTS
    assert modes[:4] == [True, False, True, False]   # alternates voice and text mode
