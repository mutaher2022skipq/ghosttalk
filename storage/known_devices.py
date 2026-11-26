"""
Remembered ("known") devices: peers paired once with a verified SAS code.

Each record holds the peer's 16-bit device ID and the 32-byte long-term pairing key
from that pairing. The key is what lets the two devices reconnect later without
comparing codes again, so it is stored protected:
  - Windows: encrypted with DPAPI (CryptProtectData), bound to this Windows user account
  - other OS: stored with owner-only file permissions
The file is ~/.ghosttalk_known_devices.json. Nothing here ever leaves the machine.
"""
import base64
import ctypes
import json
import os
import sys
import threading
import time
from dataclasses import dataclass
from typing import Dict, List, Optional

DEFAULT_PATH = os.path.join(os.path.expanduser("~"), ".ghosttalk_known_devices.json")
_DPAPI_ENTROPY = b"GhostTalk-known-devices-v1"


@dataclass
class KnownDevice:
    peer_id: int
    pairing_key: bytes
    paired_at: float
    last_connected: float = 0.0
    name: str = ""

    @property
    def label(self) -> str:
        return self.name or f"Device {self.peer_id:04X}"


# ---------------------------------------------------------------------------
# Windows DPAPI
# ---------------------------------------------------------------------------

class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes):
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _dpapi(data: bytes, protect: bool) -> bytes:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_blob, _keep1 = _blob(data)
    ent_blob, _keep2 = _blob(_DPAPI_ENTROPY)
    out_blob = _Blob()
    flags = 0x1  # CRYPTPROTECT_UI_FORBIDDEN
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(in_blob), None, ctypes.byref(ent_blob), None, None, flags, ctypes.byref(out_blob))
    if not ok:
        raise OSError("DPAPI call failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _protect(key: bytes) -> Dict[str, str]:
    if sys.platform == "win32":
        try:
            return {"protection": "dpapi", "key": base64.b64encode(_dpapi(key, True)).decode()}
        except Exception:
            pass
    return {"protection": "none", "key": base64.b64encode(key).decode()}


def _unprotect(rec: Dict) -> bytes:
    raw = base64.b64decode(rec["key"])
    if rec.get("protection") == "dpapi":
        return _dpapi(raw, False)
    return raw


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------

class KnownDeviceStore:
    def __init__(self, path: str = DEFAULT_PATH) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._devices: Dict[int, KnownDevice] = {}
        self._load()

    def _load(self) -> None:
        if not os.path.exists(self._path):
            return
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for rec in data.get("devices", []):
                try:
                    dev = KnownDevice(
                        peer_id=int(rec["peer_id"]),
                        pairing_key=_unprotect(rec),
                        paired_at=float(rec.get("paired_at", 0.0)),
                        last_connected=float(rec.get("last_connected", 0.0)),
                        name=str(rec.get("name", "")),
                    )
                    if len(dev.pairing_key) == 32:
                        self._devices[dev.peer_id] = dev
                except Exception:
                    continue  # unreadable record (e.g. other Windows user) -> skip it
        except Exception:
            self._devices = {}

    def _save_locked(self) -> None:
        records = []
        for d in self._devices.values():
            rec = {
                "peer_id": d.peer_id,
                "paired_at": d.paired_at,
                "last_connected": d.last_connected,
                "name": d.name,
            }
            rec.update(_protect(d.pairing_key))
            records.append(rec)
        tmp = self._path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "devices": records}, f, indent=2)
            if sys.platform != "win32":
                os.chmod(tmp, 0o600)
            os.replace(tmp, self._path)
        except Exception:
            pass

    def remember(self, peer_id: int, pairing_key: bytes) -> KnownDevice:
        with self._lock:
            old = self._devices.get(peer_id)
            dev = KnownDevice(
                peer_id=peer_id,
                pairing_key=pairing_key,
                paired_at=time.time(),
                last_connected=time.time(),
                name=old.name if old else "",
            )
            self._devices[peer_id] = dev
            self._save_locked()
            return dev

    def get(self, peer_id: int) -> Optional[KnownDevice]:
        with self._lock:
            return self._devices.get(peer_id)

    def all(self) -> List[KnownDevice]:
        with self._lock:
            return sorted(self._devices.values(), key=lambda d: -max(d.last_connected, d.paired_at))

    def touch(self, peer_id: int) -> None:
        with self._lock:
            dev = self._devices.get(peer_id)
            if dev:
                dev.last_connected = time.time()
                self._save_locked()

    def forget(self, peer_id: int) -> None:
        with self._lock:
            if self._devices.pop(peer_id, None) is not None:
                self._save_locked()
