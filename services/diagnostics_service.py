"""
Diagnostics Service: Collects Real Physical Metrics and Acoustic Telemetry
"""
from dataclasses import dataclass
from typing import Tuple
import numpy as np

from core.dsp.signal_analysis import SignalAnalyzer


@dataclass
class DiagnosticSnapshot:
    sample_rate: int
    buffer_size: int
    rms_amplitude: float
    peak_amplitude: float
    snr_db: float
    peak_frequency_hz: float
    is_clipping: bool
    packets_sent: int
    packets_received: int
    crc_errors: int
    packet_loss_count: int


class DiagnosticsService:
    """
    Maintains moving physical signal measurements without fabricated data.
    """

    def __init__(self, sample_rate: int = 16000, buffer_size: int = 1024) -> None:
        self.sample_rate = sample_rate
        self.buffer_size = buffer_size
        self._last_samples = np.array([], dtype=np.float32)

        self.packets_sent = 0
        self.packets_received = 0
        self.crc_errors = 0
        self.packet_loss_count = 0

    def feed_samples(self, samples: np.ndarray) -> None:
        self._last_samples = samples.copy()

    def get_snapshot(self) -> DiagnosticSnapshot:
        """Returns physical measurement snapshot."""
        samples = self._last_samples
        if len(samples) > 0:
            rms = SignalAnalyzer.calculate_rms(samples)
            peak = float(np.max(np.abs(samples)))
            clipping = SignalAnalyzer.detect_clipping(samples)
            snr = SignalAnalyzer.estimate_snr(samples, (1400.0, 2400.0), self.sample_rate)
            peak_freq = SignalAnalyzer.find_peak_frequency(samples, self.sample_rate)
        else:
            rms = 0.0
            peak = 0.0
            clipping = False
            snr = 0.0
            peak_freq = 0.0

        return DiagnosticSnapshot(
            sample_rate=self.sample_rate,
            buffer_size=self.buffer_size,
            rms_amplitude=rms,
            peak_amplitude=peak,
            snr_db=snr,
            peak_frequency_hz=peak_freq,
            is_clipping=clipping,
            packets_sent=self.packets_sent,
            packets_received=self.packets_received,
            crc_errors=self.crc_errors,
            packet_loss_count=self.packet_loss_count,
        )
