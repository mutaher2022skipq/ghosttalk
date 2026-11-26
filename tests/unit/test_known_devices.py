"""
Remembered-device store: persistence and key protection.
"""
import json
import os
import sys

from storage.known_devices import KnownDeviceStore


def test_remember_reload_forget(tmp_path):
    path = str(tmp_path / "known.json")
    key = os.urandom(32)
    store = KnownDeviceStore(path)
    store.remember(0x3F2A, key)
    assert store.get(0x3F2A).pairing_key == key

    reloaded = KnownDeviceStore(path)
    assert reloaded.get(0x3F2A).pairing_key == key
    assert [d.peer_id for d in reloaded.all()] == [0x3F2A]

    reloaded.forget(0x3F2A)
    assert KnownDeviceStore(path).get(0x3F2A) is None


def test_key_is_not_stored_in_plain_text_on_windows(tmp_path):
    path = str(tmp_path / "known.json")
    key = bytes(range(32))
    KnownDeviceStore(path).remember(0x1234, key)
    rec = json.load(open(path, encoding="utf-8"))["devices"][0]
    if sys.platform == "win32":
        assert rec["protection"] == "dpapi"
        assert key.hex() not in json.dumps(rec)


def test_corrupt_file_is_ignored(tmp_path):
    path = tmp_path / "known.json"
    path.write_text("not json", encoding="utf-8")
    assert KnownDeviceStore(str(path)).all() == []
