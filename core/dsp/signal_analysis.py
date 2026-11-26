"""
Signal Analysis and Diagnostics Utilities
"""
import numpy as np
from typing import Tuple


class SignalAnalyzer:
    """
    Computes real physical signal measurements on audio buffers without mock data.
    """

    @staticmethod
    def calculate_rms(samples: np.ndarray) -> float:
        """Computes Root Mean Square (RMS) amplitude [0.0, 1.0]."""
        if len(samples) == 0:
            return 0.0
        return float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)))

    @staticmethod
    def detect_clipping(samples: np.ndarray, threshold: float = 0.98) -> bool:
        """Returns True if signal exhibits saturation or clipping."""
        if len(samples) == 0:
            return False
        return bool(np.max(np.abs(samples)) >= threshold)

    @staticmethod
    def estimate_snr(samples: np.ndarray, signal_band: Tuple[float, float], sample_rate: int) -> float:
        """
        Estimates in-band Signal-to-Noise Ratio (SNR) in dB using Welch / FFT power spectral density.
        """
        if len(samples) < 64:
            return 0.0

        # Compute FFT power spectrum
        window = np.hanning(len(samples))
        windowed = samples * window
        fft_vals = np.abs(np.fft.rfft(windowed)) ** 2
        freqs = np.fft.rfftfreq(len(samples), 1.0 / sample_rate)

        low, high = signal_band
        in_band_mask = (freqs >= low) & (freqs <= high)
        out_band_mask = ~in_band_mask & (freqs >= 100) & (freqs <= (sample_rate / 2 - 100))

        in_band_power = np.sum(fft_vals[in_band_mask])
        noise_power = np.sum(fft_vals[out_band_mask])

        if noise_power <= 1e-12:
            return 40.0  # Cap at +40 dB for very clean signal

        snr = 10.0 * np.log10(max(1e-12, in_band_power / noise_power))
        return float(np.clip(snr, -20.0, 45.0))

    @staticmethod
    def find_peak_frequency(samples: np.ndarray, sample_rate: int) -> float:
        """Finds dominant frequency in current buffer."""
        if len(samples) < 32:
            return 0.0
        window = np.hanning(len(samples))
        fft_vals = np.abs(np.fft.rfft(samples * window))
        freqs = np.fft.rfftfreq(len(samples), 1.0 / sample_rate)
        peak_idx = np.argmax(fft_vals)
        return float(freqs[peak_idx])
