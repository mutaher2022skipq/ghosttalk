"""
High-Resolution Monotonic Clock and Timing Utilities
"""
import time
from typing import Callable


class Clock:
    """Monotonic high-resolution timing clock."""

    @staticmethod
    def now() -> float:
        """Returns current monotonic time in seconds."""
        return time.monotonic()

    @staticmethod
    def now_ms() -> float:
        """Returns current monotonic time in milliseconds."""
        return time.monotonic() * 1000.0

    @staticmethod
    def wall_time() -> float:
        """Returns standard epoch timestamp."""
        return time.time()

    @staticmethod
    def measure_duration(func: Callable, *args, **kwargs) -> tuple:
        """Measures execution duration of func in milliseconds."""
        t0 = time.perf_counter()
        result = func(*args, **kwargs)
        duration_ms = (time.perf_counter() - t0) * 1000.0
        return result, duration_ms
