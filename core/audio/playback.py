"""
Hardware Audio Playback with Windows Native and Sounddevice Support
"""
import io
import logging
import sys
import threading
from abc import ABC, abstractmethod
from typing import List, Optional
import numpy as np
from scipy.io import wavfile

logger = logging.getLogger("GhostTalk.AudioPlayback")


class BaseAudioPlayback(ABC):
    """Abstract interface for audio playback."""

    def __init__(self, sample_rate: int = 16000, volume_limit: float = 0.8) -> None:
        self.sample_rate = sample_rate
        self.volume_limit = min(max(volume_limit, 0.05), 1.0)
        self.is_playing = False

    @abstractmethod
    def play_samples(self, samples: np.ndarray, blocking: bool = False) -> None:
        pass

    @abstractmethod
    def stop(self) -> None:
        pass


class WinsoundAudioPlayback(BaseAudioPlayback):
    """
    Windows native memory WAV playback using winsound.PlaySound.
    Non-blocking and zero external dependencies.
    """

    def __init__(self, sample_rate: int = 16000, volume_limit: float = 0.8) -> None:
        super().__init__(sample_rate, volume_limit)
        self._thread: Optional[threading.Thread] = None

    def play_samples(self, samples: np.ndarray, blocking: bool = False) -> None:
        if len(samples) == 0:
            return

        import winsound

        # Scale by volume limit and convert to int16 PCM
        scaled = np.clip(samples * self.volume_limit, -1.0, 1.0)
        pcm16 = (scaled * 32767).astype(np.int16)

        # Write to in-memory WAV container
        buf = io.BytesIO()
        wavfile.write(buf, self.sample_rate, pcm16)
        wav_data = buf.getvalue()

        def _play():
            self.is_playing = True
            try:
                winsound.PlaySound(wav_data, winsound.SND_MEMORY)
            except Exception as e:
                logger.error(f"Error during winsound playback: {e}")
            finally:
                self.is_playing = False

        if blocking:
            _play()
        else:
            self._thread = threading.Thread(target=_play, name="WinsoundPlaybackThread", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        try:
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass
        self.is_playing = False


class SoundDeviceAudioPlayback(BaseAudioPlayback):
    """
    PortAudio playback using python sounddevice library.
    """

    def __init__(self, sample_rate: int = 16000, volume_limit: float = 0.8, device_id: Optional[int] = None) -> None:
        super().__init__(sample_rate, volume_limit)
        self.device_id = device_id

    def play_samples(self, samples: np.ndarray, blocking: bool = False) -> None:
        if len(samples) == 0:
            return
        try:
            import sounddevice as sd
            scaled = np.clip(samples * self.volume_limit, -1.0, 1.0).astype(np.float32)
            self.is_playing = True
            sd.play(scaled, samplerate=self.sample_rate, device=self.device_id, blocking=blocking)
            if blocking:
                self.is_playing = False
        except Exception as e:
            logger.error(f"Error during sounddevice playback: {e}")
            self.is_playing = False

    def stop(self) -> None:
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass
        self.is_playing = False


class SimulatedAudioPlayback(BaseAudioPlayback):
    """
    Test harness playback: accumulates played samples into a list for inspection.
    """

    def __init__(self, sample_rate: int = 16000, volume_limit: float = 0.8) -> None:
        super().__init__(sample_rate, volume_limit)
        self.recorded_history: List[np.ndarray] = []

    def play_samples(self, samples: np.ndarray, blocking: bool = False) -> None:
        self.recorded_history.append(samples.copy())

    def stop(self) -> None:
        pass


def create_audio_playback(sample_rate: int = 16000, volume_limit: float = 0.8, device_id: Optional[int] = None) -> BaseAudioPlayback:
    """Factory selecting the best available playback engine."""
    try:
        import sounddevice
        return SoundDeviceAudioPlayback(sample_rate, volume_limit, device_id)
    except Exception:
        pass

    if sys.platform == "win32":
        return WinsoundAudioPlayback(sample_rate, volume_limit)

    return SimulatedAudioPlayback(sample_rate, volume_limit)
