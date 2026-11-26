"""
Real-Time Acoustic Telemetry & Diagnostics Screen
"""
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from services.communication_service import CommunicationService
from ui.components.signal_meter import SignalMeter
from ui.components.status_card import StatusCard


class DiagnosticsScreen(QWidget):
    """Real-time physical signal measurement telemetry."""

    navigate_back = Signal()

    def __init__(self, comm_service: CommunicationService, parent=None) -> None:
        super().__init__(parent)
        self.comm_service = comm_service

        layout = QVBoxLayout(self)
        layout.setContentsMargins(35, 20, 35, 20)
        layout.setSpacing(15)

        # Header
        top_bar = QHBoxLayout()
        lbl_title = QLabel("PHYSICAL ACOUSTIC TELEMETRY")
        lbl_title.setStyleSheet("font-size: 20px; font-weight: bold; color: #ffffff;")
        top_bar.addWidget(lbl_title)
        top_bar.addStretch()

        btn_back = QPushButton("RETURN TO DASHBOARD")
        btn_back.clicked.connect(self.navigate_back.emit)
        top_bar.addWidget(btn_back)
        layout.addLayout(top_bar)

        lbl_sub = QLabel("Live un-simulated measurements from sound hardware & DSP engine.")
        lbl_sub.setStyleSheet("color: #7b8e9e; font-size: 12px;")
        layout.addWidget(lbl_sub)

        # Signal VU Meter Card
        vu_card = QFrame()
        vu_card.setProperty("class", "card")
        vu_layout = QVBoxLayout(vu_card)
        lbl_vu = QLabel("AUDIO INPUT SPECTRUM ENVELOPE:")
        lbl_vu.setStyleSheet("color: #7b8e9e; font-size: 11px; font-weight: bold;")
        self.meter = SignalMeter()
        vu_layout.addWidget(lbl_vu)
        vu_layout.addWidget(self.meter)
        layout.addWidget(vu_card)

        # Telemetry Metrics Grid
        grid_frame = QFrame()
        grid_frame.setProperty("class", "card")
        grid = QGridLayout(grid_frame)
        grid.setSpacing(10)

        self.c_sr = StatusCard("SAMPLE RATE", f"{self.comm_service.settings.sample_rate} Hz")
        self.c_buf = StatusCard("BUFFER SIZE", f"{self.comm_service.audio_manager.buffer_size} samples")
        self.c_rms = StatusCard("RMS LEVEL", "0.000")
        self.c_peak = StatusCard("PEAK LEVEL", "0.000")
        self.c_snr = StatusCard("ESTIMATED SNR", "0.0 dB")
        self.c_freq = StatusCard("DOMINANT FREQ", "0 Hz")
        self.c_clip = StatusCard("CLIPPING", "CLEAN")
        self.c_crc = StatusCard("CRC FAILURES", "0")

        grid.addWidget(self.c_sr, 0, 0)
        grid.addWidget(self.c_buf, 0, 1)
        grid.addWidget(self.c_rms, 0, 2)
        grid.addWidget(self.c_peak, 0, 3)
        grid.addWidget(self.c_snr, 1, 0)
        grid.addWidget(self.c_freq, 1, 1)
        grid.addWidget(self.c_clip, 1, 2)
        grid.addWidget(self.c_crc, 1, 3)

        layout.addWidget(grid_frame)

        # Refresh Timer (100 ms)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._refresh)
        self.timer.start(100)

        layout.addStretch()

    def _refresh(self) -> None:
        snap = self.comm_service.diagnostics.get_snapshot()
        self.meter.set_level(snap.rms_amplitude * 4.0, snap.snr_db)

        self.c_rms.set_value(f"{snap.rms_amplitude:.4f}")
        self.c_peak.set_value(f"{snap.peak_amplitude:.4f}")
        self.c_snr.set_value(f"{snap.snr_db:+.1f} dB", color="#00ff88" if snap.snr_db > 10 else "#ffaa00")
        self.c_freq.set_value(f"{int(snap.peak_frequency_hz)} Hz")

        if snap.is_clipping:
            self.c_clip.set_value("SATURATED", color="#ff4444")
        else:
            self.c_clip.set_value("CLEAN", color="#00ffcc")

        self.c_crc.set_value(str(snap.crc_errors), color="#ff4444" if snap.crc_errors > 0 else "#00ffcc")
