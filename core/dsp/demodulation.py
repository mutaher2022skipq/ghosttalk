"""
Acoustic Digital Demodulator: Non-Coherent Quadrature Correlators with Symbol Timing Recovery
"""
import logging
import numpy as np
from typing import Callable, List, Optional, Tuple

from .filters import BandpassFilter

logger = logging.getLogger("GhostTalk.Demodulator")
from .synchronization import BARKER_13, BARKER_13_BITS, SyncDetector


class AcousticDemodulator:
    """
    Demodulates acoustic audio signals back into digital bitstreams and byte packets.
    Uses quadrature correlators for phase-invariant tone detection.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        freq_mark: float = 1800.0,
        freq_space: float = 2200.0,
        freq_pilot: float = 1400.0,
        symbol_rate: int = 100,
    ) -> None:
        self.sample_rate = sample_rate
        self.freq_mark = freq_mark
        self.freq_space = freq_space
        self.freq_pilot = freq_pilot
        self.symbol_rate = symbol_rate
        self.samples_per_symbol = int(sample_rate / symbol_rate)

        # Precompute quadrature basis functions for mark, space, and pilot
        t = np.arange(self.samples_per_symbol) / self.sample_rate
        self._cos_mark = np.cos(2.0 * np.pi * self.freq_mark * t).astype(np.float32)
        self._sin_mark = np.sin(2.0 * np.pi * self.freq_mark * t).astype(np.float32)
        self._cos_space = np.cos(2.0 * np.pi * self.freq_space * t).astype(np.float32)
        self._sin_space = np.sin(2.0 * np.pi * self.freq_space * t).astype(np.float32)

        # Pre-filter: bandpass around our transmission band (1200 Hz - 2600 Hz)
        self.bandpass = BandpassFilter(
            lowcut=min(self.freq_pilot, self.freq_mark, self.freq_space) - 200.0,
            highcut=max(self.freq_pilot, self.freq_mark, self.freq_space) + 200.0,
            sample_rate=sample_rate,
            order=4,
        )

        self.sync_detector = SyncDetector(threshold=0.65)
        self._audio_buffer = np.array([], dtype=np.float32)
        self._locked = False

    def _correlate_tone(self, chunk: np.ndarray, cos_ref: np.ndarray, sin_ref: np.ndarray) -> float:
        """Computes quadrature power at a given reference frequency."""
        if len(chunk) < len(cos_ref):
            return 0.0
        I = np.dot(chunk, cos_ref)
        Q = np.dot(chunk, sin_ref)
        return float(I * I + Q * Q)

    def demodulate_symbol_bfsk(self, chunk: np.ndarray) -> Tuple[int, float]:
        """
        Demodulates one symbol window of audio.
        Returns: (bit, soft_metric)
        soft_metric is positive for mark (1) and negative for space (0).
        """
        if len(chunk) < self.samples_per_symbol:
            return 0, 0.0

        p_mark = self._correlate_tone(chunk, self._cos_mark, self._sin_mark)
        p_space = self._correlate_tone(chunk, self._cos_space, self._sin_space)

        total_power = p_mark + p_space + 1e-9
        soft_metric = (p_mark - p_space) / total_power
        bit = 1 if p_mark >= p_space else 0
        return bit, float(soft_metric)

    def demodulate_signal(self, audio: np.ndarray) -> Tuple[bytes, float]:
        """
        Demodulates a complete audio signal containing pilot, sync sequence, and payload.
        Returns: (extracted_bytes, average_snr)
        """
        if len(audio) < self.samples_per_symbol * (len(BARKER_13_BITS) + 8):
            return b"", 0.0

        filtered = self.bandpass.filter(audio)

        # Step 1: Scan for timing alignment using soft metrics across candidate offsets
        sps = self.samples_per_symbol
        num_symbols = len(filtered) // sps

        # Compute soft symbol metrics for every symbol slot
        soft_symbols = np.zeros(num_symbols, dtype=np.float32)
        for i in range(num_symbols):
            chunk = filtered[i * sps : (i + 1) * sps]
            _, metric = self.demodulate_symbol_bfsk(chunk)
            soft_symbols[i] = metric

        # Correlate with Barker 13
        detected, sync_end_idx, peak_corr = self.sync_detector.correlate_symbols(soft_symbols)

        # Prefer the earliest Barker hit that is followed by the AA AA 3D 4E frame head,
        # the same rule the live receiver uses. The strongest Barker peak alone can fall
        # inside the payload when the payload bits happen to resemble Barker-13.
        frame_start = self._find_frame_start(filtered)
        if frame_start is not None:
            detected = True
            offset = frame_start + len(BARKER_13) * sps
        elif not detected:
            # Fallback: test fine sample offsets (quarter-symbol search)
            best_corr = 0.0
            best_offset = 0
            best_sync_end = -1
            for sub_offset in range(0, sps, max(1, sps // 4)):
                sub_filtered = filtered[sub_offset:]
                sub_syms = len(sub_filtered) // sps
                sub_metrics = np.zeros(sub_syms, dtype=np.float32)
                for i in range(sub_syms):
                    chunk = sub_filtered[i * sps : (i + 1) * sps]
                    _, metric = self.demodulate_symbol_bfsk(chunk)
                    sub_metrics[i] = metric
                d, end_idx, c = self.sync_detector.correlate_symbols(sub_metrics)
                if c > best_corr:
                    best_corr = c
                    best_offset = sub_offset
                    best_sync_end = end_idx

            if best_corr >= 0.55 and best_sync_end > 0:
                detected = True
                offset = best_offset + best_sync_end * sps
            else:
                return b"", float(peak_corr)
        else:
            offset = sync_end_idx * sps

        # Step 2: Demodulate payload bits starting immediately after Barker sync
        payload_audio = filtered[offset:]
        num_payload_symbols = len(payload_audio) // sps
        bits: List[int] = []

        for i in range(num_payload_symbols):
            chunk = payload_audio[i * sps : (i + 1) * sps]
            bit, _ = self.demodulate_symbol_bfsk(chunk)
            bits.append(bit)

        # Convert bits to bytes
        num_bytes = len(bits) // 8
        out = bytearray()
        for i in range(num_bytes):
            byte = 0
            for shift in range(8):
                byte = (byte << 1) | bits[i * 8 + shift]
            out.append(byte)

        return bytes(out), float(peak_corr)

    # ------------------------------------------------------------------
    # Streaming (live microphone) demodulation
    # ------------------------------------------------------------------
    #
    # Every transmitted frame looks like this on air:
    #   [pilot tone] [Barker-13] [AA AA 3D 4E] [13-byte header] [payload] [CRC16] [7E]
    #
    # The streaming receiver is a small state machine:
    #   SEARCH : look for Barker-13 immediately followed by the AA AA 3D 4E frame head
    #            (checking the frame head rejects false Barker hits in noise).
    #   LOCKED : buffer is trimmed so it starts exactly at the Barker code. Wait until
    #            the header arrives, read payload_len, then wait for the whole frame,
    #            emit exactly that frame and drop it from the buffer.
    #
    # The previous implementation emitted bytes as soon as ~2 bytes followed the sync
    # code and capped the buffer at 3 s, so frames longer than that (e.g. the 52-byte
    # pairing frame, ~4.3 s on air) could never be received.

    _FRAME_HEAD = bytes([0xAA, 0xAA, 0x3D, 0x4E])
    _HEAD_BYTES = 17          # preamble(2) + sync(2) + header(13)
    _TAIL_BYTES = 3           # crc(2) + trailer(1)
    _MAX_PAYLOAD = 1024
    _MAX_HEAD_BIT_ERRORS = 3  # tolerated bit errors in the 32-bit frame head

    def reset_stream(self) -> None:
        """Clears the live-stream buffer (call when we start transmitting)."""
        self._audio_buffer = np.array([], dtype=np.float32)
        self._locked = False

    def _symbol_metrics(self, filtered: np.ndarray) -> np.ndarray:
        """Soft BFSK metric for every whole symbol in `filtered` (>=0 means bit 1)."""
        sps = self.samples_per_symbol
        n = len(filtered) // sps
        if n == 0:
            return np.zeros(0, dtype=np.float32)
        m = filtered[: n * sps].reshape(n, sps)
        im, qm = m @ self._cos_mark, m @ self._sin_mark
        is_, qs = m @ self._cos_space, m @ self._sin_space
        p_mark = im * im + qm * qm
        p_space = is_ * is_ + qs * qs
        return ((p_mark - p_space) / (p_mark + p_space + 1e-9)).astype(np.float32)

    @staticmethod
    def _metrics_to_bytes(metrics: np.ndarray) -> bytes:
        bits = (metrics >= 0).astype(np.uint8)
        usable = (len(bits) // 8) * 8
        return np.packbits(bits[:usable]).tobytes()  # MSB first, same as modulator

    def _find_frame_start(self, filtered: np.ndarray) -> Optional[int]:
        """
        Returns the sample index where a valid Barker + frame head begins, or None.
        Searches four sub-symbol timing offsets and keeps the best-aligned candidate.
        """
        sps = self.samples_per_symbol
        n_barker = len(BARKER_13)
        head_syms = len(self._FRAME_HEAD) * 8
        ref_norm = float(np.linalg.norm(BARKER_13))
        threshold = 0.60

        candidates = []  # (sample_index, correlation)
        for sub in range(0, sps, max(1, sps // 4)):
            metrics = self._symbol_metrics(filtered[sub:])
            if len(metrics) < n_barker + head_syms:
                continue
            corr = np.correlate(metrics, BARKER_13, mode="valid")
            sq = np.concatenate([[0.0], np.cumsum(metrics.astype(np.float64) ** 2)])
            win_norm = np.sqrt(sq[n_barker:] - sq[:-n_barker])
            norm_corr = corr / (ref_norm * np.maximum(win_norm, 1e-6))

            last_start = len(metrics) - n_barker - head_syms
            for s in np.nonzero(norm_corr[: last_start + 1] >= threshold)[0]:
                head = self._metrics_to_bytes(metrics[s + n_barker : s + n_barker + head_syms])
                errors = sum(bin(a ^ b).count("1") for a, b in zip(head, self._FRAME_HEAD))
                if errors <= self._MAX_HEAD_BIT_ERRORS:
                    candidates.append((sub + int(s) * sps, float(norm_corr[s])))
                    break  # earliest valid hit for this timing offset

        if not candidates:
            return None
        earliest = min(c[0] for c in candidates)
        # Among hits for the same frame (within one symbol), prefer the best alignment
        same_frame = [c for c in candidates if c[0] - earliest < sps]
        return max(same_frame, key=lambda c: c[1])[0]

    def feed_streaming_samples(self, new_samples: np.ndarray) -> bytes:
        """
        Streaming demodulator for continuous microphone input.
        Returns the raw bytes of every *complete* frame received (may be empty).
        """
        from core.protocol.message_types import MessageType

        if len(new_samples) > 0:
            self._audio_buffer = np.concatenate([self._audio_buffer, new_samples.astype(np.float32)])
        if not hasattr(self, "_locked"):
            self._locked = False

        sps = self.samples_per_symbol
        n_barker = len(BARKER_13)
        search_len = (n_barker + len(self._FRAME_HEAD) * 8 + 2) * sps
        out = bytearray()

        while True:
            buf = self._audio_buffer
            if not self._locked:
                if len(buf) < search_len:
                    break
                start = self._find_frame_start(self.bandpass.filter(buf))
                if start is None:
                    # Keep only a tail long enough to hold a frame start that is still arriving
                    if len(buf) > search_len:
                        self._audio_buffer = buf[-search_len:]
                    break
                self._audio_buffer = buf[start:]
                self._locked = True
                logger.info("Acoustic signal detected: frame start found, receiving...")
                continue

            # LOCKED: buffer begins exactly at the Barker code
            header_samples = (n_barker + self._HEAD_BYTES * 8) * sps
            if len(buf) < header_samples:
                break
            metrics = self._symbol_metrics(self.bandpass.filter(buf))
            head = self._metrics_to_bytes(metrics[n_barker : n_barker + self._HEAD_BYTES * 8])
            version, msg_type = head[4], head[13]
            payload_len = int.from_bytes(head[15:17], "big")
            if (
                head[2:4] != self._FRAME_HEAD[2:4]
                or version != 1
                or not MessageType.is_valid(msg_type)
                or payload_len > self._MAX_PAYLOAD
            ):
                # False lock: skip past it and search again
                logger.info("Frame header unreadable (signal too weak/noisy); searching again.")
                self._audio_buffer = buf[sps:]
                self._locked = False
                continue

            total_bytes = self._HEAD_BYTES + payload_len + self._TAIL_BYTES
            frame_samples = (n_barker + total_bytes * 8) * sps
            if len(buf) < frame_samples:
                break  # wait for the rest of the frame

            out += self._metrics_to_bytes(metrics[n_barker : n_barker + total_bytes * 8])
            self._audio_buffer = buf[frame_samples:]
            self._locked = False

        return bytes(out)
