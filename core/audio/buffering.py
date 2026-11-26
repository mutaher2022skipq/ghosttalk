"""
Lock-Free Audio Ring Buffer
"""
import numpy as np
import threading


class AudioRingBuffer:
    """Thread-safe circular ring buffer for streaming audio samples."""

    def __init__(self, capacity: int = 65536) -> None:
        self.capacity = capacity
        self.buffer = np.zeros(capacity, dtype=np.float32)
        self.write_pos = 0
        self.read_pos = 0
        self.size = 0
        self._lock = threading.Lock()

    def write(self, samples: np.ndarray) -> None:
        if len(samples) == 0:
            return
        with self._lock:
            n = len(samples)
            if n >= self.capacity:
                samples = samples[-self.capacity:]
                n = len(samples)

            end1 = min(n, self.capacity - self.write_pos)
            self.buffer[self.write_pos : self.write_pos + end1] = samples[:end1]

            if n > end1:
                end2 = n - end1
                self.buffer[:end2] = samples[end1:]
                self.write_pos = end2
            else:
                self.write_pos = (self.write_pos + n) % self.capacity

            self.size = min(self.capacity, self.size + n)

    def read(self, num_samples: int) -> np.ndarray:
        with self._lock:
            to_read = min(num_samples, self.size)
            if to_read == 0:
                return np.array([], dtype=np.float32)

            end1 = min(to_read, self.capacity - self.read_pos)
            out = np.zeros(to_read, dtype=np.float32)
            out[:end1] = self.buffer[self.read_pos : self.read_pos + end1]

            if to_read > end1:
                end2 = to_read - end1
                out[end1:] = self.buffer[:end2]
                self.read_pos = end2
            else:
                self.read_pos = (self.read_pos + to_read) % self.capacity

            self.size -= to_read
            return out

    def peek(self, num_samples: int) -> np.ndarray:
        with self._lock:
            to_read = min(num_samples, self.size)
            if to_read == 0:
                return np.array([], dtype=np.float32)
            end1 = min(to_read, self.capacity - self.read_pos)
            out = np.zeros(to_read, dtype=np.float32)
            out[:end1] = self.buffer[self.read_pos : self.read_pos + end1]
            if to_read > end1:
                end2 = to_read - end1
                out[end1:] = self.buffer[:end2]
            return out
