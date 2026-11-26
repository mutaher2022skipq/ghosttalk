"""
Offline AI: Feature Vector Extraction for Acoustic & Optical Channels
Feature Vector: X = [SNR, BER, packet_loss, latency, jitter, stability]
"""
import numpy as np
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class ChannelFeatures:
    snr_db: float
    ber: float                # Bit error rate [0.0, 1.0]
    packet_loss_ratio: float  # [0.0, 1.0]
    latency_ms: float
    jitter_ms: float
    stability: float          # Moving variance metric [0.0, 1.0] (1.0 = completely stable)

    def to_vector(self) -> np.ndarray:
        return np.array([
            self.snr_db,
            self.ber,
            self.packet_loss_ratio,
            self.latency_ms,
            self.jitter_ms,
            self.stability,
        ], dtype=np.float32)


class FeatureExtractor:
    """Extracts moving channel metrics from physical telemetry history."""

    def __init__(self, window_size: int = 10) -> None:
        self.window_size = window_size
        self._snr_history: List[float] = []
        self._latency_history: List[float] = []

    def update_measurements(self, snr: float, latency: float) -> None:
        self._snr_history.append(snr)
        self._latency_history.append(latency)
        if len(self._snr_history) > self.window_size:
            self._snr_history.pop(0)
        if len(self._latency_history) > self.window_size:
            self._latency_history.pop(0)

    def extract(self, ber: float, plr: float) -> ChannelFeatures:
        snr = float(np.mean(self._snr_history)) if self._snr_history else 20.0
        latency = float(np.mean(self._latency_history)) if self._latency_history else 100.0

        # Jitter: standard deviation of latency
        jitter = float(np.std(self._latency_history)) if len(self._latency_history) > 1 else 5.0

        # Stability: 1.0 minus normalized SNR variance
        snr_std = float(np.std(self._snr_history)) if len(self._snr_history) > 1 else 0.0
        stability = float(np.clip(1.0 - (snr_std / 15.0), 0.0, 1.0))

        return ChannelFeatures(
            snr_db=snr,
            ber=min(max(ber, 0.0), 1.0),
            packet_loss_ratio=min(max(plr, 0.0), 1.0),
            latency_ms=latency,
            jitter_ms=jitter,
            stability=stability,
        )
