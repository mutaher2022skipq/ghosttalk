"""
GhostTalk Optical Channel Configuration
"""
from dataclasses import dataclass


@dataclass
class OpticalConfig:
    camera_index: int = 0
    target_fps: int = 30
    roi_size: int = 120  # Region of interest box in pixels
    brightness_threshold: float = 0.5
    symbol_rate_fps: int = 15  # Light flashes per second
    modulation: str = "OOK"    # On-Off Keying or Manchester
    enable_flash_led: bool = False
