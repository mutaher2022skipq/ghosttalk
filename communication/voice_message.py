"""
Push-to-talk voice messages: split a GT-LPC8 frame list into fragments and
reassemble them on the receiver. Same format as Android (VoiceMessage.kt).

Plaintext payload of every VOICE_DATA fragment (encrypted when a cipher is active):
  [0] codec id        (0x01 = GT-LPC8)
  [1] message id      (0..255, increments per message)
  [2] fragment index  (0-based)
  [3] fragment count
  [4] frame count in this fragment (1..25)
  [5:] packed 44-bit codec frames

Packet flags: COMPRESSED | IS_FRAGMENT (| LAST_FRAGMENT on the last one) | ENCRYPTED.
A lost fragment becomes silence; the rest of the message still plays.
"""
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from core.codec import lpc_voice

CODEC_ID = 0x01
FRAMES_PER_FRAGMENT = 25          # 1.0 s of speech per fragment
MAX_MESSAGE_SECONDS = 5.0
REASSEMBLY_TIMEOUT_S = 8.0        # finish a message if no fragment arrives for this long


def split_into_payloads(frames: List[int], message_id: int) -> List[bytes]:
    chunks = [frames[i : i + FRAMES_PER_FRAGMENT] for i in range(0, len(frames), FRAMES_PER_FRAGMENT)]
    count = len(chunks)
    payloads = []
    for idx, chunk in enumerate(chunks):
        header = bytes([CODEC_ID, message_id & 0xFF, idx, count, len(chunk)])
        payloads.append(header + lpc_voice.pack_frames(chunk))
    return payloads


def parse_payload(payload: bytes) -> Tuple[int, int, int, List[int]]:
    """Returns (message_id, index, count, frames). Raises ValueError if malformed."""
    if len(payload) < 5 or payload[0] != CODEC_ID:
        raise ValueError("not a GT-LPC8 voice fragment")
    msg_id, idx, count, n = payload[1], payload[2], payload[3], payload[4]
    if count == 0 or idx >= count or n == 0 or n > FRAMES_PER_FRAGMENT:
        raise ValueError("bad fragment header")
    return msg_id, idx, count, lpc_voice.unpack_frames(payload[5:], n)


def trim_silence(frames: List[int]) -> List[int]:
    start, end = 0, len(frames)
    while start < end and lpc_voice.frame_is_silent(frames[start]):
        start += 1
    while end > start and lpc_voice.frame_is_silent(frames[end - 1]):
        end -= 1
    return frames[start:end]


@dataclass
class _Pending:
    count: int
    fragments: Dict[int, List[int]] = field(default_factory=dict)
    timer: Optional[threading.Timer] = None


class VoiceReassembler:
    """
    Collects fragments per (sender, message id). Calls:
      on_progress(received, total)            for every new fragment
      on_complete(frames, received, total)    once, when all arrived or after a timeout
    `frames` has None for frames of missing fragments.
    """

    def __init__(
        self,
        on_progress: Callable[[int, int], None],
        on_complete: Callable[[List[Optional[int]], int, int], None],
        timeout_s: float = REASSEMBLY_TIMEOUT_S,
    ) -> None:
        self._on_progress = on_progress
        self._on_complete = on_complete
        self._timeout = timeout_s
        self._lock = threading.Lock()
        self._pending: Dict[Tuple[int, int], _Pending] = {}
        self._done: Dict[Tuple[int, int], float] = {}

    def add(self, sender_id: int, payload: bytes) -> None:
        msg_id, idx, count, frames = parse_payload(payload)
        key = (sender_id, msg_id)
        with self._lock:
            now = time.monotonic()
            # Ignore late fragments of a message that already played
            self._done = {k: t for k, t in self._done.items() if now - t < 60.0}
            if key in self._done:
                return
            pending = self._pending.get(key)
            if pending is None or pending.count != count:
                if pending and pending.timer:
                    pending.timer.cancel()
                pending = _Pending(count=count)
                self._pending[key] = pending
            if idx in pending.fragments:
                return
            pending.fragments[idx] = frames
            received = len(pending.fragments)
            if pending.timer:
                pending.timer.cancel()
            finished = received == count
            if not finished:
                pending.timer = threading.Timer(self._timeout, self._finish, args=(key,))
                pending.timer.daemon = True
                pending.timer.start()
        self._on_progress(received, count)
        if finished:
            self._finish(key)

    def _finish(self, key: Tuple[int, int]) -> None:
        with self._lock:
            pending = self._pending.pop(key, None)
            if pending is None:
                return
            if pending.timer:
                pending.timer.cancel()
            self._done[key] = time.monotonic()
        frames: List[Optional[int]] = []
        for idx in range(pending.count):
            part = pending.fragments.get(idx)
            frames.extend(part if part is not None else [None] * FRAMES_PER_FRAGMENT)
        # Drop trailing lost frames: the last fragment is usually shorter than 25 frames
        while frames and frames[-1] is None:
            frames.pop()
        self._on_complete(frames, len(pending.fragments), pending.count)

    def cancel_all(self) -> None:
        with self._lock:
            for p in self._pending.values():
                if p.timer:
                    p.timer.cancel()
            self._pending.clear()
