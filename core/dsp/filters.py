"""
Digital Signal Processing: Bandpass Filtering and AGC
"""
import numpy as np
from scipy.signal import butter, sosfilt


class BandpassFilter:
    """
    Second-order sections (SOS) Butterworth bandpass filter.
    """

    def __init__(self, lowcut: float, highcut: float, sample_rate: int, order: int = 4) -> None:
        self.sample_rate = sample_rate
        self.lowcut = lowcut
        self.highcut = highcut
        self.order = order

        nyq = 0.5 * sample_rate
        low = max(0.01, min(lowcut / nyq, 0.98))
        high = max(low + 0.01, min(highcut / nyq, 0.99))
        self.sos = butter(order, [low, high], btype="bandpass", output="sos")

    def filter(self, samples: np.ndarray) -> np.ndarray:
        """Applies SOS filtering to audio samples."""
        if len(samples) == 0:
            return samples
        return sosfilt(self.sos, samples).astype(np.float32)


class AutomaticGainControl:
    """
    Normalizes audio levels to prevent clipping and boost weak acoustic signals.
    """

    def __init__(self, target_level: float = 0.5, max_gain: float = 20.0, alpha: float = 0.05) -> None:
        self.target_level = target_level
        self.max_gain = max_gain
        self.alpha = alpha
        self.gain = 1.0

    def process(self, samples: np.ndarray) -> np.ndarray:
        """Adjusts gain dynamically based on moving envelope."""
        if len(samples) == 0:
            return samples
        peak = np.max(np.abs(samples))
        if peak > 1e-4:
            desired_gain = min(self.target_level / peak, self.max_gain)
            self.gain = (1.0 - self.alpha) * self.gain + self.alpha * desired_gain
        else:
            self.gain = min(self.gain * 1.01, self.max_gain)

        normalized = samples * self.gain
        return np.clip(normalized, -1.0, 1.0).astype(np.float32)
