"""
Core Component Interfaces and Abstract Contracts
"""
from abc import ABC, abstractmethod
from typing import Callable, Optional
import numpy as np


class IAudioCapture(ABC):
    @abstractmethod
    def start(self) -> bool:
        pass

    @abstractmethod
    def stop(self) -> None:
        pass

    @abstractmethod
    def add_callback(self, callback: Callable[[np.ndarray], None]) -> None:
        pass


class IAudioPlayback(ABC):
    @abstractmethod
    def play_samples(self, samples: np.ndarray, blocking: bool = False) -> None:
        pass

    @abstractmethod
    def stop(self) -> None:
        pass


class IModulator(ABC):
    @abstractmethod
    def modulate(self, data: bytes) -> np.ndarray:
        pass


class IDemodulator(ABC):
    @abstractmethod
    def demodulate(self, samples: np.ndarray) -> bytes:
        pass
