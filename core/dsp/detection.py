"""
Acoustic Pilot Tone and Energy Detection
"""
import numpy as np


class ToneDetector:
    """Detects presence of specific pilot or carrier tone frequencies."""

    @staticmethod
    def goertzel(samples: np.ndarray, target_freq: float, sample_rate: int) -> float:
        """Goertzel algorithm to compute tone magnitude efficiently."""
        n = len(samples)
        if n == 0:
            return 0.0

        k = int(0.5 + (n * target_freq / sample_rate))
        omega = (2.0 * np.pi * k) / n
        coeff = 2.0 * np.cos(omega)

        q1 = 0.0
        q2 = 0.0
        for sample in samples:
            q0 = coeff * q1 - q2 + sample
            q2 = q1
            q1 = q0

        power = q1 * q1 + q2 * q2 - q1 * q2 * coeff
        return float(np.sqrt(max(0.0, power)) / n)
