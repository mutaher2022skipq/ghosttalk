"""
Camera Video Capture for Optical Frame Detection
"""
import logging
import threading
import time
from typing import Callable, Optional
import numpy as np

logger = logging.getLogger("GhostTalk.CameraCapture")


class CameraCapture:
    """Captures camera frames for optical demodulation."""

    def __init__(self, camera_index: int = 0, fps: int = 30) -> None:
        self.camera_index = camera_index
        self.fps = fps
        self.is_running = False
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._on_frame: Optional[Callable[[np.ndarray], None]] = None

    def set_callback(self, callback: Callable[[np.ndarray], None]) -> None:
        self._on_frame = callback

    def start(self) -> bool:
        if self.is_running:
            return True
        self._stop_event.clear()
        self.is_running = True
        self._thread = threading.Thread(target=self._run_capture, name="CameraCaptureThread", daemon=True)
        self._thread.start()
        return True

    def _run_capture(self) -> None:
        # Check if cv2 is installed
        cap = None
        try:
            import cv2
            cap = cv2.VideoCapture(self.camera_index)
            cap.set(cv2.CAP_PROP_FPS, self.fps)
        except Exception:
            cap = None

        frame_interval = 1.0 / self.fps

        while not self._stop_event.is_set():
            t0 = time.time()
            if cap and cap.isOpened():
                ret, frame = cap.read()
                if ret and self._on_frame:
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    self._on_frame(gray)
            else:
                # Simulated optical carrier frame (dark/light)
                simulated_frame = np.zeros((240, 320), dtype=np.uint8)
                if self._on_frame:
                    self._on_frame(simulated_frame)

            elapsed = time.time() - t0
            sleep_time = max(0.001, frame_interval - elapsed)
            time.sleep(sleep_time)

        if cap:
            try:
                cap.release()
            except Exception:
                pass
        self.is_running = False

    def stop(self) -> None:
        if not self.is_running:
            return
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self.is_running = False
