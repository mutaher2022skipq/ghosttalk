"""
GhostTalk Audio Configuration
"""
from dataclasses import dataclass
from typing import Optional


@dataclass
class AudioConfig:
    sample_rate: int = 16000
    buffer_size: int = 1024
    channels: int = 1
    bits_per_sample: int = 16
    symbol_rate: int = 100  # Baud
    freq_mark: float = 1800.0
    freq_space: float = 2200.0
    freq_pilot: float = 1400.0
    volume_limit: float = 0.75  # Safe output volume limit [0.0, 1.0]
    input_device_id: Optional[int] = None
    output_device_id: Optional[int] = None
