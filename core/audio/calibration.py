"""
Acoustic Noise Floor and Microphone Sensitivity Calibration
"""
import numpy as np


class AcousticCalibrator:
    """Measures ambient noise floor and calibrates detection thresholds."""

    def __init__(self, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate
        self.ambient_noise_rms = 0.005
        self.calibrated = False

    def calibrate(self, silence_samples: np.ndarray) -> float:
        """Estimates baseline room noise level from recorded silence samples."""
        if len(silence_samples) < 1000:
            return self.ambient_noise_rms
        self.ambient_noise_rms = float(np.sqrt(np.mean(silence_samples.astype(np.float64) ** 2)))
        self.calibrated = True
        return self.ambient_noise_rms

    def get_adaptive_threshold(self, snr_margin_db: float = 6.0) -> float:
        """Computes energy threshold needed to detect a signal above ambient room noise."""
        multiplier = 10.0 ** (snr_margin_db / 20.0)
        return float(self.ambient_noise_rms * multiplier)
