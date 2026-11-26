"""
Optical Receiver: Region of Interest (ROI) Luminance Measurement
"""
import numpy as np


class BrightnessDetector:
    """Measures light intensity and detects optical symbol transitions."""

    def __init__(self, adaptive_alpha: float = 0.1) -> None:
        self.baseline_brightness = 0.5
        self.alpha = adaptive_alpha

    def measure_frame_brightness(self, frame_grayscale: np.ndarray, roi: tuple = None) -> float:
        """
        Calculates normalized average brightness [0.0, 1.0] in the region of interest.
        """
        if frame_grayscale is None or frame_grayscale.size == 0:
            return 0.0

        if roi is not None:
            x, y, w, h = roi
            roi_patch = frame_grayscale[y : y + h, x : x + w]
            val = float(np.mean(roi_patch)) / 255.0
        else:
            val = float(np.mean(frame_grayscale)) / 255.0

        # Update baseline
        self.baseline_brightness = (1.0 - self.alpha) * self.baseline_brightness + self.alpha * val
        return val

    def decide_bit(self, brightness: float, threshold_offset: float = 0.0) -> int:
        """Thresholds brightness against moving baseline."""
        threshold = self.baseline_brightness + threshold_offset
        return 1 if brightness > threshold else 0
