"""
Message History Storage — persists transmitted and received messages to a local JSON file.
No network, no cloud — file I/O only.
"""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import List, Optional


HISTORY_FILE = os.path.join(
    os.path.dirname(__file__), "..", "data", "message_history.json"
)


@dataclass
class HistoryEntry:
    """One transmitted or received message record."""
    timestamp: float          # Unix epoch seconds
    direction: str            # "TX" (sent) or "RX" (received)
    session_id: str           # Hex session identifier
    peer_id: str              # Peer device fingerprint (hex)
    msg_type: str             # "TEXT", "VOICE", "DISCOVERY", etc.
    payload_preview: str      # First 120 chars of decoded content (never raw key material)
    success: bool             # True if delivered / received without error
    snr_db: Optional[float] = None
    per: Optional[float] = None


class MessageHistory:
    """
    Thread-safe local message history.
    Persists to a JSON file in the data/ directory.
    Keeps at most `max_entries` entries (oldest dropped first).
    """

    def __init__(self, path: str = HISTORY_FILE, max_entries: int = 500) -> None:
        self._path = path
        self._max = max_entries
        self._lock = threading.Lock()
        self._entries: List[HistoryEntry] = []
        self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def record(
        self,
        direction: str,
        session_id: str,
        peer_id: str,
        msg_type: str,
        payload_preview: str,
        success: bool = True,
        snr_db: Optional[float] = None,
        per: Optional[float] = None,
    ) -> None:
        """Append one entry and persist to disk."""
        entry = HistoryEntry(
            timestamp=time.time(),
            direction=direction,
            session_id=session_id,
            peer_id=peer_id,
            msg_type=msg_type,
            payload_preview=payload_preview[:120],
            success=success,
            snr_db=snr_db,
            per=per,
        )
        with self._lock:
            self._entries.append(entry)
            if len(self._entries) > self._max:
                self._entries = self._entries[-self._max :]
            self._save_locked()

    def recent(self, n: int = 50) -> List[HistoryEntry]:
        """Return the most recent *n* entries, newest last."""
        with self._lock:
            return list(self._entries[-n:])

    def clear(self) -> None:
        """Erase all history from memory and disk."""
        with self._lock:
            self._entries = []
            self._save_locked()

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load(self) -> None:
        try:
            if os.path.exists(self._path):
                with open(self._path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                self._entries = [HistoryEntry(**r) for r in raw]
        except Exception:
            # Corrupt file — start fresh
            self._entries = []

    def _save_locked(self) -> None:
        """Must be called while holding self._lock."""
        try:
            os.makedirs(os.path.dirname(self._path), exist_ok=True)
            tmp = self._path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump([asdict(e) for e in self._entries], fh, indent=2)
            os.replace(tmp, self._path)
        except Exception:
            pass  # Non-fatal — history is in-memory at minimum
