"""
Local Voice Activity Detection (VAD)
Uses energy envelope and Zero-Crossing Rate (ZCR) for speech detection without internet.
"""
import numpy as np


class VoiceActivityDetector:
    """
    Offline Voice Activity Detector (VAD).
    Differentiates active human speech from background acoustic silence/noise.
    """

    def __init__(
        self,
        energy_threshold: float = 0.015,
        zcr_threshold: float = 0.12,
        sample_rate: int = 16000,
    ) -> None:
        self.energy_threshold = energy_threshold
        self.zcr_threshold = zcr_threshold
        self.sample_rate = sample_rate

    def is_speech(self, samples: np.ndarray) -> bool:
        """Returns True if the audio buffer contains active speech."""
        if len(samples) < 32:
            return False

        # 1. Short-Time Energy (RMS)
        energy = float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)))
        if energy < self.energy_threshold:
            return False

        # 2. Zero-Crossing Rate (ZCR)
        # Human speech exhibits characteristic ZCR in voiced/unvoiced transitions
        signs = np.sign(samples)
        signs[signs == 0] = 1
        zcr = float(np.sum(np.abs(np.diff(signs))) / (2.0 * len(samples)))

        # Speech typical range: energy above noise floor, ZCR bounded
        return energy >= self.energy_threshold and zcr <= 0.45
