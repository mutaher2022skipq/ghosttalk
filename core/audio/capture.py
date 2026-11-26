"""
Hardware Audio Capture with Windows Native WinMM and Sounddevice Support
"""
import ctypes
import logging
import sys
import threading
import time
from abc import ABC, abstractmethod
from typing import Callable, List, Optional
import numpy as np

logger = logging.getLogger("GhostTalk.AudioCapture")

AudioCallback = Callable[[np.ndarray], None]


class BaseAudioCapture(ABC):
    """Abstract interface for audio recording."""

    def __init__(self, sample_rate: int = 16000, buffer_size: int = 1024) -> None:
        self.sample_rate = sample_rate
        self.buffer_size = buffer_size
        self.is_running = False
        self._callbacks: List[AudioCallback] = []

    def add_callback(self, callback: AudioCallback) -> None:
        self._callbacks.append(callback)

    def remove_callback(self, callback: AudioCallback) -> None:
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def _notify(self, samples: np.ndarray) -> None:
        for cb in self._callbacks:
            try:
                cb(samples)
            except Exception as e:
                logger.error(f"Error in audio capture callback: {e}")

    @abstractmethod
    def start(self) -> bool:
        pass

    @abstractmethod
    def stop(self) -> None:
        pass


class WinMMAudioCapture(BaseAudioCapture):
    """
    Windows native low-latency microphone capture using winmm.waveIn APIs.
    Zero external C library dependencies.
    """

    def __init__(self, sample_rate: int = 16000, buffer_size: int = 1024, device_id: int = -1) -> None:
        super().__init__(sample_rate, buffer_size)
        self.device_id = device_id
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._h_wavein = ctypes.c_void_p()

    def start(self) -> bool:
        if self.is_running:
            return True

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_capture, name="WinMMAudioCaptureThread", daemon=True)
        self._thread.start()
        self.is_running = True
        return True

    def _run_capture(self) -> None:
        winmm = ctypes.windll.winmm

        class WAVEFORMATEX(ctypes.Structure):
            _fields_ = [
                ("wFormatTag", ctypes.c_ushort),
                ("nChannels", ctypes.c_ushort),
                ("nSamplesPerSec", ctypes.c_ulong),
                ("nAvgBytesPerSec", ctypes.c_ulong),
                ("nBlockAlign", ctypes.c_ushort),
                ("wBitsPerSample", ctypes.c_ushort),
                ("cbSize", ctypes.c_ushort),
            ]

        class WAVEHDR(ctypes.Structure):
            pass

        WAVEHDR._fields_ = [
            # Must be a raw pointer. A c_char_p field makes ctypes copy the (all-zero)
            # buffer as a string, so Windows recorded into the wrong memory and the app
            # only ever saw silence.
            ("lpData", ctypes.c_void_p),
            ("dwBufferLength", ctypes.c_ulong),
            ("dwBytesRecorded", ctypes.c_ulong),
            ("dwUser", ctypes.c_ulonglong),
            ("dwFlags", ctypes.c_ulong),
            ("dwLoops", ctypes.c_ulong),
            ("lpNext", ctypes.POINTER(WAVEHDR)),
            ("reserved", ctypes.c_ulonglong),
        ]

        wfx = WAVEFORMATEX(1, 1, self.sample_rate, self.sample_rate * 2, 2, 16, 0)
        h_wavein = ctypes.c_void_p()

        res = winmm.waveInOpen(ctypes.byref(h_wavein), self.device_id, ctypes.byref(wfx), 0, 0, 0)
        if res != 0:
            logger.error(f"waveInOpen failed with error code: {res}")
            self.is_running = False
            return

        self._h_wavein = h_wavein
        buf_bytes = self.buffer_size * 2

        # Create two buffers for double buffering
        buffers = [ctypes.create_string_buffer(buf_bytes) for _ in range(2)]
        headers = [
            WAVEHDR(ctypes.addressof(b), buf_bytes, 0, 0, 0, 0, None, 0)
            for b in buffers
        ]

        for hdr in headers:
            winmm.waveInPrepareHeader(h_wavein, ctypes.byref(hdr), ctypes.sizeof(hdr))
            winmm.waveInAddBuffer(h_wavein, ctypes.byref(hdr), ctypes.sizeof(hdr))

        winmm.waveInStart(h_wavein)
        logger.info(f"Microphone opened via WinMM (device {self.device_id}) at {self.sample_rate} Hz")

        # Polling loop
        curr_buf = 0
        WHDR_DONE = 0x00000001

        while not self._stop_event.is_set():
            hdr = headers[curr_buf]
            if hdr.dwFlags & WHDR_DONE:
                # Buffer has recorded samples
                raw_bytes = bytes(buffers[curr_buf])
                samples_int16 = np.frombuffer(raw_bytes, dtype=np.int16)
                samples_float = (samples_int16.astype(np.float32) / 32768.0)
                self._notify(samples_float)

                # Reset and re-queue buffer
                hdr.dwFlags &= ~WHDR_DONE
                winmm.waveInAddBuffer(h_wavein, ctypes.byref(hdr), ctypes.sizeof(hdr))
                curr_buf = 1 - curr_buf
            else:
                time.sleep(0.005)

        # Cleanup
        winmm.waveInStop(h_wavein)
        winmm.waveInReset(h_wavein)
        for hdr in headers:
            winmm.waveInUnprepareHeader(h_wavein, ctypes.byref(hdr), ctypes.sizeof(hdr))
        winmm.waveInClose(h_wavein)
        self.is_running = False

    def stop(self) -> None:
        if not self.is_running:
            return
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self.is_running = False


class SoundDeviceAudioCapture(BaseAudioCapture):
    """
    PortAudio-based capture using python sounddevice library.
    """

    def __init__(self, sample_rate: int = 16000, buffer_size: int = 1024, device_id: Optional[int] = None) -> None:
        super().__init__(sample_rate, buffer_size)
        self.device_id = device_id
        self._stream = None

    def start(self) -> bool:
        try:
            import sounddevice as sd

            def _callback(indata, frames, time_info, status):
                if status:
                    logger.warning(f"Audio input status: {status}")
                samples = indata[:, 0].copy()
                self._notify(samples)

            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                blocksize=self.buffer_size,
                device=self.device_id,
                channels=1,
                dtype="float32",
                callback=_callback,
            )
            self._stream.start()
            self.is_running = True
            try:
                dev = sd.query_devices(self._stream.device, "input")
                logger.info(f"Microphone opened: '{dev['name']}' at {self.sample_rate} Hz")
            except Exception:
                logger.info(f"Microphone opened at {self.sample_rate} Hz")
            return True
        except Exception as e:
            logger.error(f"Failed to start sounddevice capture: {e}")
            return False

    def stop(self) -> None:
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self.is_running = False


class SimulatedAudioCapture(BaseAudioCapture):
    """
    Test harness capture: feeds synthetic audio samples into callbacks.
    """

    def start(self) -> bool:
        self.is_running = True
        return True

    def stop(self) -> None:
        self.is_running = False

    def inject_samples(self, samples: np.ndarray) -> None:
        """Injects synthetic audio samples directly."""
        self._notify(samples)


def create_audio_capture(sample_rate: int = 16000, buffer_size: int = 1024, device_id: Optional[int] = None) -> BaseAudioCapture:
    """Factory selecting the best available capture engine."""
    # Check sounddevice first if installed
    try:
        import sounddevice
        return SoundDeviceAudioCapture(sample_rate, buffer_size, device_id)
    except Exception:
        pass

    if sys.platform == "win32":
        dev = -1 if device_id is None else device_id
        return WinMMAudioCapture(sample_rate, buffer_size, dev)

    return SimulatedAudioCapture(sample_rate, buffer_size)
