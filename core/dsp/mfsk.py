"""
17-tone IFK modem ("voice mode") — 4 bits per symbol, about 4x the speed of the BFSK modem.

Used for voice-message fragments. Pairing and text keep using the robust BFSK modem.
The Android app (dsp/MfskModem.kt) implements exactly the same on-air format:

  Tones      : f_k = 1500 + 100*k Hz, k = 0..16   (1500 .. 3100 Hz)
  Symbol     : 10 ms (160 samples at 16 kHz). Every tone has a whole number of
               cycles per symbol, so tones are orthogonal and phase-continuous.
  Sync       : 16 symbols, absolute tones = Welch-Costas array of order 16
               (3^i mod 17 for i = 1..16, minus 1), ending on tone 0.
  Data       : each frame byte -> 2 nibbles, high nibble first. Incremental frequency
               keying (IFK, as in DominoEX):
                   tone[n] = (tone[n-1] + 1 + nibble) mod 17
               The first data symbol uses the last sync tone (0) as tone[n-1].
               Consecutive tones always differ, so the receiver can ignore the
               previous tone's frequency, where the strongest room echo is.
  On air     : [40 ms pilot 1400 Hz] [sync] [data] [20 ms silence]

Receiver echo handling: it picks the strongest tone that is not the previous tone
(in simulated rooms with RT60 0.15-0.3 s this decodes every frame, where plain
16-FSK failed most frames). The frame head AA AA 3D 4E must follow the sync before
it locks.
"""
import logging
from typing import List, Optional

import numpy as np

logger = logging.getLogger("GhostTalk.MFSK")

MFSK_TONES = 17
MFSK_BASE_HZ = 1500.0
MFSK_SPACING_HZ = 100.0
MFSK_SYMBOL_RATE = 100
MFSK_PILOT_HZ = 1400.0

# Welch-Costas array of order 16: [3^i mod 17 for i = 1..16] - 1
COSTAS_16 = [2, 8, 9, 12, 4, 14, 10, 15, 13, 7, 6, 3, 11, 1, 5, 0]

_FRAME_HEAD = bytes([0xAA, 0xAA, 0x3D, 0x4E])
_HEAD_NIBBLES = np.array([n for b in _FRAME_HEAD for n in (b >> 4, b & 0x0F)])
_HEAD_BYTES = 17          # preamble(2) + sync(2) + header(13)
_TAIL_BYTES = 3           # crc(2) + trailer(1)
_MAX_PAYLOAD = 1024
_SYNC_THRESHOLD = 0.35    # mean share of the expected sync tone after echo cleanup
_MAX_HEAD_NIBBLE_ERRORS = 2


def tone_frequencies() -> np.ndarray:
    return MFSK_BASE_HZ + MFSK_SPACING_HZ * np.arange(MFSK_TONES)


def bytes_to_nibbles(data: bytes) -> List[int]:
    out: List[int] = []
    for b in data:
        out.append(b >> 4)
        out.append(b & 0x0F)
    return out


def nibbles_to_bytes(nibbles) -> bytes:
    s = [int(x) for x in nibbles]
    return bytes(((s[i] << 4) | s[i + 1]) for i in range(0, len(s) - 1, 2))


def nibbles_to_tones(nibbles: List[int], prev_tone: int = COSTAS_16[-1]) -> List[int]:
    tones = []
    for d in nibbles:
        prev_tone = (prev_tone + 1 + d) % MFSK_TONES
        tones.append(prev_tone)
    return tones


def decide_nibbles(energies: np.ndarray, prev_tone: int) -> List[int]:
    """IFK decisions: strongest tone except the previous one -> nibble."""
    out = []
    for row in energies:
        r = row.copy()
        r[prev_tone] = -1.0
        tone = int(np.argmax(r))
        out.append(min((tone - prev_tone - 1) % MFSK_TONES, 15))
        prev_tone = tone
    return out


class MfskModulator:
    def __init__(self, sample_rate: int = 16000, amplitude: float = 1.0) -> None:
        self.sample_rate = sample_rate
        self.samples_per_symbol = sample_rate // MFSK_SYMBOL_RATE
        self.amplitude = float(min(max(amplitude, 0.05), 1.0))

        sps = self.samples_per_symbol
        n = np.arange(sps)
        window = np.ones(sps)
        edge = max(2, int(sps * 0.1))
        taper = 0.5 * (1.0 - np.cos(np.pi * np.arange(edge) / edge))
        window[:edge] = taper
        window[-edge:] = taper[::-1]
        self._symbol_waves = [
            (np.sin(2.0 * np.pi * f * n / sample_rate) * window).astype(np.float32)
            for f in tone_frequencies()
        ]

    def modulate_frame(self, frame_bytes: bytes) -> np.ndarray:
        """Modulates one complete protocol frame (FrameEncoder output) into audio."""
        sr = self.sample_rate
        pilot_len = int(sr * 0.04)
        t = np.arange(pilot_len) / sr
        pilot = np.sin(2.0 * np.pi * MFSK_PILOT_HZ * t).astype(np.float32)
        fade = min(200, pilot_len)
        pilot[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)

        tones = COSTAS_16 + nibbles_to_tones(bytes_to_nibbles(frame_bytes))
        body = np.concatenate([self._symbol_waves[s] for s in tones])
        tail = np.zeros(int(sr * 0.02), dtype=np.float32)
        return (np.concatenate([pilot, body, tail]) * self.amplitude).astype(np.float32)


class MfskDemodulator:
    """
    Streaming receiver (same state machine as the BFSK receiver):
      SEARCH : find the Costas sync followed by the AA AA 3D 4E frame head
      LOCKED : read the header, wait for the whole frame, emit its bytes
    """

    def __init__(self, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate
        self.samples_per_symbol = sample_rate // MFSK_SYMBOL_RATE
        sps = self.samples_per_symbol
        n = np.arange(sps)[:, None]
        f = tone_frequencies()[None, :]
        self._cos = np.cos(2.0 * np.pi * f * n / sample_rate).astype(np.float32)  # (sps, 17)
        self._sin = np.sin(2.0 * np.pi * f * n / sample_rate).astype(np.float32)
        self._buf = np.zeros(0, dtype=np.float32)
        self._locked = False
        self._n_sync = len(COSTAS_16)
        self._search_len = (self._n_sync + len(_HEAD_NIBBLES) + 2) * sps
        # Index of the tone *before* each sync symbol (-1 = pilot, not a data tone)
        self._sync_prev = [-1] + COSTAS_16[:-1]

    def reset(self) -> None:
        self._buf = np.zeros(0, dtype=np.float32)
        self._locked = False

    def _energies(self, x: np.ndarray) -> np.ndarray:
        """Tone energies, shape (num_symbols, 17), for whole symbols of x."""
        sps = self.samples_per_symbol
        nsym = len(x) // sps
        if nsym == 0:
            return np.zeros((0, MFSK_TONES), dtype=np.float32)
        m = x[: nsym * sps].reshape(nsym, sps)
        i = m @ self._cos
        q = m @ self._sin
        return (i * i + q * q).astype(np.float64)

    def _decode_after_sync(self, energies: np.ndarray, count: int) -> List[int]:
        """Decodes `count` nibbles following the sync at the start of `energies`."""
        n = self._n_sync
        return decide_nibbles(energies[n : n + count], COSTAS_16[-1])

    def _find_frame_start(self, buf: np.ndarray) -> Optional[int]:
        sps = self.samples_per_symbol
        n_head = len(_HEAD_NIBBLES)
        need = self._n_sync + n_head
        candidates = []
        for sub in range(0, sps, max(1, sps // 8)):
            energies = self._energies(buf[sub:])
            nsym = len(energies)
            if nsym < need:
                continue
            last = nsym - need
            score = np.zeros(last + 1)
            for j, tone in enumerate(COSTAS_16):
                # Share of the expected tone, ignoring the previous sync tone's echo
                rows = energies[j : j + last + 1]
                total = rows.sum(axis=1)
                prev = self._sync_prev[j]
                if prev >= 0:
                    total = total - rows[:, prev]
                score += rows[:, tone] / (total + 1e-12)
            score /= self._n_sync
            for s in np.nonzero(score >= _SYNC_THRESHOLD)[0]:
                head = self._decode_after_sync(energies[s : s + need], n_head)
                if int(np.sum(np.array(head) != _HEAD_NIBBLES)) <= _MAX_HEAD_NIBBLE_ERRORS:
                    candidates.append((sub + int(s) * sps, float(score[s])))
                    break  # earliest valid hit for this timing offset
        if not candidates:
            return None
        earliest = min(c[0] for c in candidates)
        same_frame = [c for c in candidates if c[0] - earliest < sps]
        return max(same_frame, key=lambda c: c[1])[0]

    def feed(self, new_samples: np.ndarray) -> bytes:
        """Feeds microphone samples; returns the bytes of every complete frame received."""
        from core.protocol.message_types import MessageType

        if len(new_samples) > 0:
            self._buf = np.concatenate([self._buf, new_samples.astype(np.float32)])
        sps = self.samples_per_symbol
        out = bytearray()

        while True:
            buf = self._buf
            if not self._locked:
                if len(buf) < self._search_len:
                    break
                start = self._find_frame_start(buf)
                if start is None:
                    if len(buf) > self._search_len:
                        self._buf = buf[-self._search_len :]
                    break
                self._buf = buf[start:]
                self._locked = True
                logger.info("Voice-mode signal detected, receiving...")
                continue

            header_syms = self._n_sync + _HEAD_BYTES * 2
            if len(buf) < header_syms * sps:
                break
            head = nibbles_to_bytes(
                self._decode_after_sync(self._energies(buf[: header_syms * sps]), _HEAD_BYTES * 2)
            )
            version, msg_type = head[4], head[13]
            payload_len = int.from_bytes(head[15:17], "big")
            if (
                head[2:4] != _FRAME_HEAD[2:4]
                or version != 1
                or not MessageType.is_valid(msg_type)
                or payload_len > _MAX_PAYLOAD
            ):
                logger.info("Voice-mode frame header unreadable; searching again.")
                self._buf = buf[sps:]
                self._locked = False
                continue

            total = _HEAD_BYTES + payload_len + _TAIL_BYTES
            frame_syms = self._n_sync + total * 2
            if len(buf) < frame_syms * sps:
                break
            nibbles = self._decode_after_sync(self._energies(buf[: frame_syms * sps]), total * 2)
            out += nibbles_to_bytes(nibbles)
            self._buf = buf[frame_syms * sps :]
            self._locked = False

        return bytes(out)
