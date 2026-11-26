"""
Hardware Audio & Acoustic Modulation Settings Screen
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
import numpy as np

from services.communication_service import CommunicationService
from storage.settings import SettingsStorage


class SettingsScreen(QWidget):
    """Hardware device and acoustic DSP configuration."""

    navigate_back = Signal()

    def __init__(self, comm_service: CommunicationService, parent=None) -> None:
        super().__init__(parent)
        self.comm_service = comm_service

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 25, 40, 25)
        layout.setSpacing(15)

        # Header
        lbl_head = QLabel("HARDWARE & MODULATION CONFIGURATION")
        lbl_head.setStyleSheet("font-size: 20px; font-weight: bold; color: #ffffff;")
        layout.addWidget(lbl_head)

        form_frame = QFrame()
        form_frame.setProperty("class", "card")
        form = QFormLayout(form_frame)
        form.setSpacing(12)

        # Audio Input Devices
        self.combo_input = QComboBox()
        self._populate_inputs()
        form.addRow("Microphone Device:", self.combo_input)

        # Audio Output Devices
        self.combo_output = QComboBox()
        self._populate_outputs()
        form.addRow("Speaker Output Device:", self.combo_output)

        # Sample Rate
        self.combo_sr = QComboBox()
        for sr in ["8000", "16000", "22050", "44100", "48000"]:
            self.combo_sr.addItem(f"{sr} Hz", int(sr))
        idx = self.combo_sr.findData(self.comm_service.settings.sample_rate)
        if idx != -1:
            self.combo_sr.setCurrentIndex(idx)
        form.addRow("Audio Sample Rate:", self.combo_sr)

        # Symbol Rate (Baud)
        self.combo_baud = QComboBox()
        for baud in [50, 100, 150, 200]:
            self.combo_baud.addItem(f"{baud} baud ({1000//baud}ms/sym)", baud)
        b_idx = self.combo_baud.findData(self.comm_service.settings.symbol_rate)
        if b_idx != -1:
            self.combo_baud.setCurrentIndex(b_idx)
        form.addRow("Modulation Symbol Rate:", self.combo_baud)

        # Frequencies
        self.spin_mark = QSpinBox()
        self.spin_mark.setRange(500, 8000)
        self.spin_mark.setValue(int(self.comm_service.settings.freq_mark))
        self.spin_mark.setSuffix(" Hz")
        form.addRow("Mark Frequency (Bit 1):", self.spin_mark)

        self.spin_space = QSpinBox()
        self.spin_space.setRange(500, 8000)
        self.spin_space.setValue(int(self.comm_service.settings.freq_space))
        self.spin_space.setSuffix(" Hz")
        form.addRow("Space Frequency (Bit 0):", self.spin_space)

        # Volume Limit
        self.spin_vol = QDoubleSpinBox()
        self.spin_vol.setRange(0.1, 1.0)
        self.spin_vol.setSingleStep(0.05)
        self.spin_vol.setValue(self.comm_service.settings.volume_limit)
        form.addRow("Safe Output Volume Limit:", self.spin_vol)

        layout.addWidget(form_frame)

        # Hardware Test Buttons
        test_row = QHBoxLayout()
        btn_test_spk = QPushButton("TEST SPEAKER OUTPUT")
        btn_test_spk.clicked.connect(self._test_speaker)
        test_row.addWidget(btn_test_spk)

        btn_save = QPushButton("SAVE CONFIGURATION")
        btn_save.setProperty("class", "primary")
        btn_save.clicked.connect(self._save_settings)
        test_row.addWidget(btn_save)

        btn_back = QPushButton("RETURN")
        btn_back.clicked.connect(self.navigate_back.emit)
        test_row.addWidget(btn_back)

        layout.addLayout(test_row)
        layout.addStretch()

    def _populate_inputs(self) -> None:
        self.combo_input.clear()
        devices = self.comm_service.audio_manager.get_available_input_devices()
        for dev in devices:
            self.combo_input.addItem(dev.name, dev.device_id)

    def _populate_outputs(self) -> None:
        self.combo_output.clear()
        devices = self.comm_service.audio_manager.get_available_output_devices()
        for dev in devices:
            self.combo_output.addItem(dev.name, dev.device_id)

    def _test_speaker(self) -> None:
        # Generates a pleasant 100ms test chime (1000 Hz tone)
        sr = self.comm_service.settings.sample_rate
        t = np.linspace(0, 0.15, int(sr * 0.15), False)
        chime = (np.sin(2 * np.pi * 1200 * t) * 0.4).astype(np.float32)
        # Apply smooth fade out
        fade = np.linspace(1, 0, len(chime))
        chime *= fade
        self.comm_service.audio_manager.play_sound(chime)

    def _save_settings(self) -> None:
        s = self.comm_service.settings
        s.sample_rate = self.combo_sr.currentData()
        s.symbol_rate = self.combo_baud.currentData()
        s.freq_mark = float(self.spin_mark.value())
        s.freq_space = float(self.spin_space.value())
        s.volume_limit = float(self.spin_vol.value())
        s.input_device_id = self.combo_input.currentData()
        s.output_device_id = self.combo_output.currentData()

        SettingsStorage.save(s)
        self.comm_service.audio_manager.set_volume_limit(s.volume_limit)
        QMessageBox.information(self, "Settings Saved", "Acoustic hardware parameters updated successfully.")
