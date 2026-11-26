"""
DSP Unit Tests: Continuous-Phase Modulation and Quadrature Demodulation
"""
import numpy as np
from core.dsp.modulation import AcousticModulator
from core.dsp.demodulation import AcousticDemodulator
from core.dsp.filters import BandpassFilter, AutomaticGainControl
from core.dsp.signal_analysis import SignalAnalyzer


def test_bandpass_filter():
    bp = BandpassFilter(lowcut=1000.0, highcut=2500.0, sample_rate=16000)
    # Low frequency tone outside passband (200 Hz)
    t = np.arange(1600) / 16000.0
    low_tone = np.sin(2 * np.pi * 200 * t).astype(np.float32)
    filtered = bp.filter(low_tone)
    # Power should be significantly attenuated
    assert np.mean(filtered ** 2) < 0.1 * np.mean(low_tone ** 2)


def test_signal_analyzer():
    samples = np.ones(1000, dtype=np.float32) * 0.5
    rms = SignalAnalyzer.calculate_rms(samples)
    assert abs(rms - 0.5) < 1e-4

    peak_freq = SignalAnalyzer.find_peak_frequency(
        np.sin(2 * np.pi * 1500 * (np.arange(1600) / 16000.0)).astype(np.float32), 16000
    )
    assert abs(peak_freq - 1500.0) < 50.0


def test_acoustic_modem_loopback():
    mod = AcousticModulator(sample_rate=16000, symbol_rate=100)
    demod = AcousticDemodulator(sample_rate=16000, symbol_rate=100)

    test_payload = b"GHOSTTALK-DSP-TEST"
    audio = mod.modulate_bytes_bfsk(test_payload)

    decoded, conf = demod.demodulate_signal(audio)
    assert decoded == test_payload
    assert conf >= 0.70
