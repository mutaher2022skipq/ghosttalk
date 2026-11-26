"""
GT-LPC8: low-bitrate LPC voice codec for acoustic voice messages (1100 bit/s).

The Android app (audio/VoiceCodec.kt) implements the same bitstream, so a message
recorded on either device plays on the other. Only the bit layout and the
quantizer tables must match; the analysis details may differ.

  Audio   : 8000 Hz mono, frame = 320 samples (40 ms) -> 25 frames/s
  Frame   : 44 bits, packed MSB-first back to back (last byte zero-padded)
              pitch  7 bits  0 = unvoiced, else lag = 19 + code   (20..146 samples)
              gain   5 bits  0 = silence,  else residual RMS = 10^((2*code - 64) / 20)
              k1..k8 6,5,5,4,4,3,3,2 bits  reflection coefficients, arcsine-quantized:
                     A = asin(K_MAX[i]); L = 2^bits - 1
                     k = sin(-A + code * 2A / L)
  Model   : synthesis filter 1/A(z), A(z) = 1 + sum(a_i z^-i), from k via step-up
            recursion; pre-emphasis 0.9 (encoder) / de-emphasis 0.9 (decoder).
"""
import math
from typing import List, Optional, Sequence

import numpy as np

SAMPLE_RATE = 8000
FRAME_SIZE = 320
ORDER = 8
FRAME_BITS = 44
FRAMES_PER_SECOND = SAMPLE_RATE // FRAME_SIZE  # 25

PITCH_BITS = 7
GAIN_BITS = 5
K_BITS = [6, 5, 5, 4, 4, 3, 3, 2]
K_MAX = [0.99, 0.97, 0.95, 0.90, 0.90, 0.85, 0.80, 0.70]
MIN_LAG = 20
MAX_LAG = 146
PRE_EMPHASIS = 0.9

_SILENCE_RMS = 0.002      # frames quieter than this are sent as silence
_VOICED_THRESHOLD = 0.5   # normalized autocorrelation needed to call a frame voiced


# ---------------------------------------------------------------------------
# Quantizers (must match VoiceCodec.kt)
# ---------------------------------------------------------------------------

def quantize_k(k: float, i: int) -> int:
    a = math.asin(K_MAX[i])
    levels = (1 << K_BITS[i]) - 1
    x = math.asin(min(max(k, -K_MAX[i]), K_MAX[i]))
    code = int(round((x + a) / (2.0 * a) * levels))
    return min(max(code, 0), levels)


def dequantize_k(code: int, i: int) -> float:
    a = math.asin(K_MAX[i])
    levels = (1 << K_BITS[i]) - 1
    return math.sin(-a + code * 2.0 * a / levels)


def quantize_gain(rms: float) -> int:
    if rms <= 0.0:
        return 0
    db = 20.0 * math.log10(rms)
    return min(max(int(round((db + 64.0) / 2.0)), 1), 31)


def dequantize_gain(code: int) -> float:
    return 0.0 if code == 0 else 10.0 ** ((2.0 * code - 64.0) / 20.0)


# ---------------------------------------------------------------------------
# Frame bit packing
# ---------------------------------------------------------------------------

def pack_frame(pitch: int, gain: int, k_codes: Sequence[int]) -> int:
    value = (pitch & 0x7F) << 5 | (gain & 0x1F)
    for code, bits in zip(k_codes, K_BITS):
        value = (value << bits) | (code & ((1 << bits) - 1))
    return value


def unpack_frame(value: int):
    k_codes = []
    for bits in reversed(K_BITS):
        k_codes.append(value & ((1 << bits) - 1))
        value >>= bits
    k_codes.reverse()
    gain = value & 0x1F
    pitch = (value >> 5) & 0x7F
    return pitch, gain, k_codes


def pack_frames(frames: Sequence[int]) -> bytes:
    acc = 0
    for f in frames:
        acc = (acc << FRAME_BITS) | f
    total_bits = len(frames) * FRAME_BITS
    num_bytes = (total_bits + 7) // 8
    acc <<= num_bytes * 8 - total_bits
    return acc.to_bytes(num_bytes, "big") if num_bytes else b""


def unpack_frames(data: bytes, count: int) -> List[int]:
    total_bits = count * FRAME_BITS
    if len(data) * 8 < total_bits:
        raise ValueError("not enough data for frame count")
    acc = int.from_bytes(data, "big") >> (len(data) * 8 - total_bits)
    mask = (1 << FRAME_BITS) - 1
    return [(acc >> (FRAME_BITS * (count - 1 - i))) & mask for i in range(count)]


# ---------------------------------------------------------------------------
# LPC helpers
# ---------------------------------------------------------------------------

def _levinson(r: np.ndarray) -> np.ndarray:
    """Reflection coefficients for A(z) = 1 + sum a_i z^-i."""
    a = np.zeros(ORDER + 1)
    a[0] = 1.0
    k = np.zeros(ORDER)
    err = r[0]
    for i in range(1, ORDER + 1):
        if err <= 1e-12:
            break
        acc = r[i] + np.dot(a[1:i], r[i - 1 : 0 : -1])
        ki = -acc / err
        ki = min(max(ki, -0.999), 0.999)
        k[i - 1] = ki
        prev = a.copy()
        for j in range(1, i):
            a[j] = prev[j] + ki * prev[i - j]
        a[i] = ki
        err *= 1.0 - ki * ki
    return k


def k_to_a(k: Sequence[float]) -> np.ndarray:
    """Step-up recursion: reflection coefficients -> [1, a1..aN]."""
    a = np.zeros(ORDER + 1)
    a[0] = 1.0
    for i in range(1, ORDER + 1):
        ki = k[i - 1]
        prev = a.copy()
        for j in range(1, i):
            a[j] = prev[j] + ki * prev[i - j]
        a[i] = ki
    return a


_WINDOW = np.hamming(FRAME_SIZE)
_LAG_WINDOW = np.exp(-0.5 * (2.0 * np.pi * 60.0 * np.arange(ORDER + 1) / SAMPLE_RATE) ** 2)


def _estimate_pitch(x: np.ndarray) -> int:
    """Returns the pitch lag in samples, or 0 for unvoiced."""
    x = x - np.mean(x)
    best_lag, best_r = 0, 0.0
    scores = {}
    for lag in range(MIN_LAG, MAX_LAG + 1):
        a, b = x[lag:], x[:-lag]
        denom = math.sqrt(float(np.dot(a, a)) * float(np.dot(b, b))) + 1e-12
        r = float(np.dot(a, b)) / denom
        scores[lag] = r
        if r > best_r:
            best_lag, best_r = lag, r
    if best_r < _VOICED_THRESHOLD:
        return 0
    # Avoid pitch doubling: prefer the shortest lag that is almost as good
    for div in (4, 3, 2):
        lag = int(round(best_lag / div))
        if lag >= MIN_LAG and scores.get(lag, 0.0) >= 0.85 * best_r:
            return lag
    return best_lag


# ---------------------------------------------------------------------------
# Encoder / decoder
# ---------------------------------------------------------------------------

def encode(pcm8k: np.ndarray) -> List[int]:
    """Encodes 8 kHz float audio [-1, 1] into a list of 44-bit frames."""
    x = np.asarray(pcm8k, dtype=np.float64)
    n_frames = len(x) // FRAME_SIZE
    frames: List[int] = []
    prev_sample = 0.0
    for f in range(n_frames):
        frame = x[f * FRAME_SIZE : (f + 1) * FRAME_SIZE]
        pe = np.empty(FRAME_SIZE)
        pe[0] = frame[0] - PRE_EMPHASIS * prev_sample
        pe[1:] = frame[1:] - PRE_EMPHASIS * frame[:-1]
        prev_sample = frame[-1]

        if float(np.sqrt(np.mean(frame ** 2))) < _SILENCE_RMS:
            frames.append(pack_frame(0, 0, [quantize_k(0.0, i) for i in range(ORDER)]))
            continue

        w = pe * _WINDOW
        r = np.array([np.dot(w[: FRAME_SIZE - i], w[i:]) for i in range(ORDER + 1)])
        r[0] *= 1.0001
        r *= _LAG_WINDOW
        k = _levinson(r)
        k_codes = [quantize_k(float(k[i]), i) for i in range(ORDER)]

        # Gain = RMS of the prediction residual using the quantized filter
        a = k_to_a([dequantize_k(c, i) for i, c in enumerate(k_codes)])
        residual = np.convolve(pe, a)[:FRAME_SIZE]
        gain = quantize_gain(float(np.sqrt(np.mean(residual[ORDER:] ** 2))))

        lag = _estimate_pitch(frame)
        pitch = 0 if lag == 0 else min(max(lag - 19, 1), 127)
        frames.append(pack_frame(pitch, gain, k_codes))
    return frames


class Decoder:
    """Stateful synthesizer; feed frames in order. None = lost frame (silence)."""

    SUBFRAMES = 4

    def __init__(self, seed: int = 1234) -> None:
        self._prev_k = np.zeros(ORDER)
        self._prev_gain = 0.0
        self._pulse_pos = 0
        self._hist = np.zeros(ORDER)   # last outputs of 1/A(z), newest first
        self._deemph = 0.0
        self._rng = np.random.default_rng(seed)

    def decode_frame(self, value: Optional[int]) -> np.ndarray:
        if value is None:
            pitch, gain_code, k = 0, 0, self._prev_k
        else:
            pitch, gain_code, k_codes = unpack_frame(value)
            k = np.array([dequantize_k(c, i) for i, c in enumerate(k_codes)])
        gain = dequantize_gain(gain_code)
        lag = 0 if pitch == 0 else pitch + 19

        out = np.zeros(FRAME_SIZE)
        sub_len = FRAME_SIZE // self.SUBFRAMES
        for s in range(self.SUBFRAMES):
            w = (s + 1) / self.SUBFRAMES
            ks = self._prev_k * (1.0 - w) + k * w
            gs = self._prev_gain * (1.0 - w) + gain * w
            a = k_to_a(ks)

            exc = np.zeros(sub_len)
            if lag > 0:
                amp = math.sqrt(lag)
                for n in range(sub_len):
                    self._pulse_pos -= 1
                    if self._pulse_pos <= 0:
                        exc[n] = amp
                        self._pulse_pos += lag
                exc += 0.15 * self._rng.standard_normal(sub_len)
            else:
                exc = self._rng.standard_normal(sub_len)
            exc *= gs

            hist = self._hist
            for n in range(sub_len):
                y = exc[n] - float(np.dot(a[1:], hist))
                hist[1:] = hist[:-1]
                hist[0] = y
                self._deemph = y + PRE_EMPHASIS * self._deemph
                out[s * sub_len + n] = self._deemph

        self._prev_k = np.array(k, dtype=np.float64)
        self._prev_gain = gain
        return np.clip(out, -1.0, 1.0)


def decode(frames: Sequence[Optional[int]]) -> np.ndarray:
    dec = Decoder()
    if not frames:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate([dec.decode_frame(f) for f in frames]).astype(np.float32)


def frame_is_silent(value: int) -> bool:
    return unpack_frame(value)[1] == 0


# ---------------------------------------------------------------------------
# Resampling helpers
# ---------------------------------------------------------------------------

def to_8k(pcm: np.ndarray, sample_rate: int) -> np.ndarray:
    from scipy.signal import resample_poly
    x = np.asarray(pcm, dtype=np.float64)
    if sample_rate == SAMPLE_RATE:
        return x
    g = math.gcd(SAMPLE_RATE, sample_rate)
    return resample_poly(x, SAMPLE_RATE // g, sample_rate // g)


def from_8k(pcm8k: np.ndarray, sample_rate: int) -> np.ndarray:
    from scipy.signal import resample_poly
    x = np.asarray(pcm8k, dtype=np.float64)
    if sample_rate == SAMPLE_RATE:
        return x.astype(np.float32)
    g = math.gcd(SAMPLE_RATE, sample_rate)
    return resample_poly(x, sample_rate // g, SAMPLE_RATE // g).astype(np.float32)
