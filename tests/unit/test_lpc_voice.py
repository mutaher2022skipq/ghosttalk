"""
Tests for the GT-LPC8 voice codec.
"""
import numpy as np
from scipy.signal import lfilter

from core.codec import lpc_voice as lv


def _synthetic_vowel(seconds=1.0, f0=125.0, sr=8000):
    """Pulse train through two formant resonators: a crude but speech-like vowel."""
    n = int(seconds * sr)
    exc = np.zeros(n)
    exc[:: int(sr / f0)] = 1.0
    y = exc
    for f, bw in ((700.0, 130.0), (1220.0, 70.0)):
        r = np.exp(-np.pi * bw / sr)
        y = lfilter([1.0], [1.0, -2 * r * np.cos(2 * np.pi * f / sr), r * r], y)
    return 0.3 * y / np.max(np.abs(y))


def test_quantizer_round_trip_and_range():
    for i in range(lv.ORDER):
        levels = (1 << lv.K_BITS[i]) - 1
        assert lv.quantize_k(-1.0, i) == 0
        assert lv.quantize_k(1.0, i) == levels
        for code in range(levels + 1):
            k = lv.dequantize_k(code, i)
            assert abs(k) <= lv.K_MAX[i] + 1e-9
            assert lv.quantize_k(k, i) == code
    assert lv.quantize_gain(0.0) == 0
    for code in range(1, 32):
        assert lv.quantize_gain(lv.dequantize_gain(code)) == code


def test_frame_packing_round_trip():
    rng = np.random.default_rng(1)
    frames = [int(x) for x in rng.integers(0, 1 << lv.FRAME_BITS, 25, dtype=np.int64)]
    packed = lv.pack_frames(frames)
    assert len(packed) == (25 * 44 + 7) // 8  # 138 bytes = 1100 bit/s
    assert lv.unpack_frames(packed, 25) == frames
    pitch, gain, k = lv.unpack_frame(lv.pack_frame(77, 19, [5, 6, 7, 8, 9, 3, 2, 1]))
    assert (pitch, gain, k) == (77, 19, [5, 6, 7, 8, 9, 3, 2, 1])


def test_encode_voiced_signal_detects_pitch_and_level():
    x = _synthetic_vowel(1.0, f0=125.0)
    frames = lv.encode(x)
    assert len(frames) == 25
    lags = [lv.unpack_frame(f)[0] + 19 for f in frames[2:] if lv.unpack_frame(f)[0] > 0]
    assert len(lags) >= 20                      # mostly voiced
    assert abs(np.median(lags) - 64) <= 2       # 8000 / 125 Hz = 64 samples

    y = lv.decode(frames)
    assert len(y) == len(x)
    assert np.all(np.isfinite(y))
    rms_in = np.sqrt(np.mean(x[1000:] ** 2))
    rms_out = np.sqrt(np.mean(y[1000:] ** 2))
    assert 0.25 < rms_out / rms_in < 4.0


def test_decoded_spectrum_keeps_formant():
    x = _synthetic_vowel(1.0)
    y = lv.decode(lv.encode(x))
    spec = np.abs(np.fft.rfft(y[800:] * np.hanning(len(y) - 800)))
    freqs = np.fft.rfftfreq(len(y) - 800, 1 / 8000)
    low = spec[(freqs > 400) & (freqs < 1000)].mean()
    high = spec[(freqs > 2500) & (freqs < 3500)].mean()
    assert low > 3 * high  # energy stays in the first formant region


def test_silence_and_lost_frames():
    frames = lv.encode(np.zeros(8000))
    assert all(lv.frame_is_silent(f) for f in frames)
    y = lv.decode([None, None, frames[0]])
    assert len(y) == 3 * lv.FRAME_SIZE
    assert np.max(np.abs(y)) == 0.0


def test_resampling_lengths():
    pcm16 = np.zeros(16000, dtype=np.float32)
    assert len(lv.to_8k(pcm16, 16000)) == 8000
    assert len(lv.from_8k(np.zeros(8000), 16000)) == 16000
    assert len(lv.to_8k(np.zeros(44100), 44100)) == 8000
