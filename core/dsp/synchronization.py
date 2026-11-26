"""
Acoustic Synchronization and Barker Code Frame Detection
"""
import numpy as np
from typing import List, Optional, Tuple


# Standard 13-bit Barker sequence (+1, +1, +1, +1, +1, -1, -1, +1, +1, -1, +1, -1, +1)
BARKER_13 = np.array([1, 1, 1, 1, 1, -1, -1, 1, 1, -1, 1, -1, 1], dtype=np.float32)
BARKER_13_BITS = [1, 1, 1, 1, 1, 0, 0, 1, 1, 0, 1, 0, 1]


class SyncDetector:
    """
    Detects Barker synchronization sequence in demodulated soft symbol stream
    or correlates against incoming audio energy.
    """

    def __init__(self, threshold: float = 0.75) -> None:
        self.threshold = threshold  # Normalized correlation threshold (0.0 to 1.0)
        self.reference = BARKER_13
        self.ref_norm = np.linalg.norm(self.reference)

    def correlate_symbols(self, soft_symbols: np.ndarray) -> Tuple[bool, int, float]:
        """
        Correlates a stream of soft symbols (e.g. +1 for mark, -1 for space) against BARKER_13.
        Returns: (detected, index_of_sync_end, peak_correlation)
        """
        if len(soft_symbols) < len(self.reference):
            return False, -1, 0.0

        correlations = np.correlate(soft_symbols, self.reference, mode="valid")
        # Normalize
        peak_idx = int(np.argmax(correlations))
        peak_val = correlations[peak_idx]

        window = soft_symbols[peak_idx : peak_idx + len(self.reference)]
        w_norm = np.linalg.norm(window)
        norm_val = peak_val / (self.ref_norm * max(w_norm, 1e-6))

        if norm_val >= self.threshold:
            sync_end = peak_idx + len(self.reference)
            return True, sync_end, float(norm_val)

        return False, -1, float(norm_val)
