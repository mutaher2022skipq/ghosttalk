"""
Central Audio Manager: Coordinates Capture, Playback, and Hardware Controls
"""
import logging
from typing import Callable, List, Optional
import numpy as np

from .capture import BaseAudioCapture, create_audio_capture
from .playback import BaseAudioPlayback, create_audio_playback
from .devices import DeviceEnumerator, AudioDeviceInfo

logger = logging.getLogger("GhostTalk.AudioManager")


class AudioManager:
    """
    Central coordinator for physical audio input and output streams.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        buffer_size: int = 1024,
        volume_limit: float = 0.8,
        input_device_id: Optional[int] = None,
        output_device_id: Optional[int] = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.buffer_size = buffer_size
        self.volume_limit = volume_limit
        self.input_device_id = input_device_id
        self.output_device_id = output_device_id

        self.capture: BaseAudioCapture = create_audio_capture(sample_rate, buffer_size, input_device_id)
        self.playback: BaseAudioPlayback = create_audio_playback(sample_rate, volume_limit, output_device_id)

        self._meter_callbacks: List[Callable[[float, float], None]] = []
        self.capture.add_callback(self._on_audio_samples)

    def add_meter_callback(self, callback: Callable[[float, float], None]) -> None:
        """Callback receiving (rms_level, peak_level) on each recorded buffer."""
        self._meter_callbacks.append(callback)

    def _on_audio_samples(self, samples: np.ndarray) -> None:
        if len(samples) == 0:
            return
        rms = float(np.sqrt(np.mean(samples ** 2)))
        peak = float(np.max(np.abs(samples)))
        for cb in self._meter_callbacks:
            try:
                cb(rms, peak)
            except Exception:
                pass

    def start_listening(self) -> bool:
        """Starts continuous microphone capture."""
        return self.capture.start()

    def stop_listening(self) -> None:
        """Stops microphone capture."""
        self.capture.stop()

    def play_sound(self, samples: np.ndarray, blocking: bool = False) -> None:
        """Plays audio samples through the speaker."""
        self.playback.play_samples(samples, blocking=blocking)

    def stop_sound(self) -> None:
        """Stops active speaker playback."""
        self.playback.stop()

    def set_volume_limit(self, limit: float) -> None:
        self.volume_limit = min(max(limit, 0.05), 1.0)
        self.playback.volume_limit = self.volume_limit

    @staticmethod
    def get_available_input_devices() -> List[AudioDeviceInfo]:
        return DeviceEnumerator.get_input_devices()

    @staticmethod
    def get_available_output_devices() -> List[AudioDeviceInfo]:
        return DeviceEnumerator.get_output_devices()
