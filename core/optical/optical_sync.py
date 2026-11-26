"""
Optical Frame Synchronization Detector
"""
from typing import List, Tuple

OPTICAL_PREAMBLE = [1, 0, 1, 0, 1, 0, 1, 0, 1, 1, 0, 0]


class OpticalSynchronizer:
    """Detects optical preamble and symbol alignment from brightness pulse stream."""

    @staticmethod
    def find_sync(pulses: List[int]) -> Tuple[bool, int]:
        """Searches for optical preamble pattern in pulses."""
        target_len = len(OPTICAL_PREAMBLE)
        if len(pulses) < target_len:
            return False, -1

        for i in range(len(pulses) - target_len + 1):
            if pulses[i : i + target_len] == OPTICAL_PREAMBLE:
                return True, i + target_len

        return False, -1
