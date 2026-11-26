"""
Active Walkie-Talkie Push-to-Talk Communication Screen
"""
import numpy as np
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
from communication.floor_control import FloorState
from communication.voice_message import MAX_MESSAGE_SECONDS
from services.communication_service import CommunicationService
from ui.components.signal_meter import SignalMeter
from ui.components.status_card import StatusCard
from ui.components.talk_button import TalkButton

_STYLE_MUTED = "color: #7b8e9e; font-size: 12px; font-weight: bold;"
_STYLE_GREEN = "color: #00ff88; font-size: 12px; font-weight: bold;"
_STYLE_BLUE = "color: #00c8ff; font-size: 12px; font-weight: bold;"
_STYLE_AMBER = "color: #ffaa00; font-size: 12px; font-weight: bold;"


class CommunicationScreen(QWidget):
    """
    Push-to-Talk voice-message walkie-talkie:
    hold TALK to record (max 5 s), release to send; incoming messages play automatically.
    """

    navigate_text = Signal()
    navigate_disconnect = Signal()

    # Thread-safe bridges: session callbacks run on audio/timer threads
    _sig_floor = Signal(object)
    _sig_voice_progress = Signal(int, int)
    _sig_voice_done = Signal(float, int, int)

    def __init__(self, comm_service: CommunicationService, parent=None) -> None:
        super().__init__(parent)
        self.comm_service = comm_service
        self._send_eta_s = 0.0
        self._send_elapsed_s = 0.0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 20, 30, 20)
        layout.setSpacing(15)

        # Top Bar: Session Info & Disconnect
        top_bar = QHBoxLayout()
        self.lbl_session_info = QLabel("SESSION: 00000000 | PEER: --")
        self.lbl_session_info.setStyleSheet("color: #00ffcc; font-family: Consolas; font-size: 13px; font-weight: bold;")
        top_bar.addWidget(self.lbl_session_info)
        top_bar.addStretch()

        self.btn_text_mode = QPushButton("TEXT CHAT")
        self.btn_text_mode.clicked.connect(self._open_text_chat)
        top_bar.addWidget(self.btn_text_mode)
        self._unread = 0

        btn_disconnect = QPushButton("DISCONNECT")
        btn_disconnect.setProperty("class", "danger")
        btn_disconnect.clicked.connect(self._disconnect)
        top_bar.addWidget(btn_disconnect)

        layout.addLayout(top_bar)

        # Signal Meter Frame
        meter_frame = QFrame()
        meter_frame.setProperty("class", "card")
        meter_layout = QVBoxLayout(meter_frame)
        meter_layout.setContentsMargins(15, 8, 15, 8)

        lbl_meter = QLabel("ACOUSTIC CHANNEL SIGNAL QUALITY:")
        lbl_meter.setStyleSheet("color: #7b8e9e; font-size: 11px; font-weight: bold;")
        self.signal_meter = SignalMeter()

        meter_layout.addWidget(lbl_meter)
        meter_layout.addWidget(self.signal_meter)
        layout.addWidget(meter_frame)

        # Incoming text banner: texts that arrive while this screen is open
        self.incoming_card = QFrame()
        self.incoming_card.setStyleSheet(
            "background-color: #1d2a1f; border: 1px solid #00ff88; border-radius: 6px;"
        )
        inc_layout = QVBoxLayout(self.incoming_card)
        inc_layout.setContentsMargins(12, 8, 12, 8)
        self.lbl_incoming_title = QLabel("NEW TEXT MESSAGE")
        self.lbl_incoming_title.setStyleSheet("color: #00ff88; font-size: 11px; font-weight: bold; border: none;")
        self.lbl_incoming_text = QLabel("")
        self.lbl_incoming_text.setWordWrap(True)
        self.lbl_incoming_text.setTextFormat(Qt.PlainText)   # text from the air is untrusted
        self.lbl_incoming_text.setStyleSheet("color: #ffffff; font-size: 14px; border: none;")
        inc_layout.addWidget(self.lbl_incoming_title)
        inc_layout.addWidget(self.lbl_incoming_text)
        self.incoming_card.setVisible(False)
        layout.addWidget(self.incoming_card)

        # Large Push-to-Talk Button Center
        layout.addStretch()
        self.talk_button = TalkButton()
        self.talk_button.ptt_pressed.connect(self._on_ptt_pressed)
        self.talk_button.ptt_released.connect(self._on_ptt_released)
        layout.addWidget(self.talk_button, alignment=Qt.AlignCenter)

        self.lbl_floor_status = QLabel()
        self.lbl_floor_status.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.lbl_floor_status)

        self.lbl_voice_info = QLabel("")
        self.lbl_voice_info.setAlignment(Qt.AlignCenter)
        self.lbl_voice_info.setStyleSheet("color: #8fa5b8; font-size: 11px;")
        layout.addWidget(self.lbl_voice_info)
        layout.addStretch()

        # Telemetry & Transmission Statistics Grid
        stats_frame = QFrame()
        stats_frame.setProperty("class", "card")
        grid = QGridLayout(stats_frame)
        grid.setSpacing(10)

        self.card_sent = StatusCard("TX PACKETS", "0")
        self.card_recv = StatusCard("RX PACKETS", "0")
        self.card_crc = StatusCard("CRC ERRORS", "0")
        self.card_loss = StatusCard("PACKET LOSS", "0%")

        grid.addWidget(self.card_sent, 0, 0)
        grid.addWidget(self.card_recv, 0, 1)
        grid.addWidget(self.card_crc, 0, 2)
        grid.addWidget(self.card_loss, 0, 3)

        layout.addWidget(stats_frame)

        self._sig_floor.connect(self._on_floor_state_changed)
        self._sig_voice_progress.connect(self._on_voice_progress)
        self._sig_voice_done.connect(self._on_voice_done)
        self._show_floor(FloorState.IDLE)

        # UI Update Timer (10 Hz)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_telemetry)
        self.timer.start(100)

    def refresh_session_ui(self) -> None:
        session = self.comm_service.active_session
        if session:
            hex_id = f"{session.session_id:08X}"
            cipher = "AES-256-GCM" if session.cipher else "UNENCRYPTED"
            self.lbl_session_info.setText(f"SESSION: {hex_id[:4]}-{hex_id[4:]} | CIPHER: {cipher}")
            session.floor_control.on_state_changed = self._sig_floor.emit
            session.on_voice_progress = self._sig_voice_progress.emit
            session.on_voice_message = self._on_voice_message_thread
            self._show_floor(session.floor_control.state)
            self.lbl_voice_info.setText("")
            self.incoming_card.setVisible(False)
            self._unread = 0
            self.btn_text_mode.setText("TEXT CHAT")

    # ------------------------------------------------------------------
    # Incoming text (called on the GUI thread by MainWindow)
    # ------------------------------------------------------------------

    def show_incoming_text(self, text: str, sender_id: int) -> None:
        """Shows a received text on the push-to-talk screen and counts it as unread."""
        self.lbl_incoming_title.setText(f"NEW TEXT MESSAGE FROM NODE {sender_id:04X}")
        self.lbl_incoming_text.setText(text)
        self.incoming_card.setVisible(True)
        if self.isVisible():
            self._unread += 1
            self.btn_text_mode.setText(f"TEXT CHAT ({self._unread} NEW)")

    def _open_text_chat(self) -> None:
        self._unread = 0
        self.btn_text_mode.setText("TEXT CHAT")
        self.navigate_text.emit()

    # ------------------------------------------------------------------
    # Push-to-talk
    # ------------------------------------------------------------------

    def _on_ptt_pressed(self) -> None:
        session = self.comm_service.active_session
        if session and session.start_talk():
            self.comm_service.start_voice_recording()
            self.lbl_voice_info.setText("Speak now…")
        else:
            self.talk_button.set_floor_state(session.floor_control.state if session else FloorState.IDLE)

    def _on_ptt_released(self) -> None:
        session = self.comm_service.active_session
        pcm = self.comm_service.stop_voice_recording()
        if not session:
            return
        seconds = len(pcm) / float(self.comm_service.settings.sample_rate)
        duration = session.send_voice_message(pcm, self.comm_service.settings.sample_rate)
        if duration > 0:
            self._send_eta_s = duration
            self._send_elapsed_s = 0.0
            self.lbl_voice_info.setText(
                f"Sending {seconds:.1f}s voice message — about {duration:.0f}s on air. "
                "Keep the devices close and quiet."
            )
        else:
            self.lbl_voice_info.setText("Nothing sent (recording too short or silent). Hold TALK while speaking.")
        self.talk_button.set_floor_state(session.floor_control.state)

    # ------------------------------------------------------------------
    # Incoming voice (callbacks arrive on background threads)
    # ------------------------------------------------------------------

    def _on_voice_message_thread(self, pcm8k: np.ndarray, received: int, total: int) -> None:
        self.comm_service.play_voice_message(pcm8k)
        self._sig_voice_done.emit(len(pcm8k) / 8000.0, received, total)

    def _on_voice_progress(self, received: int, total: int) -> None:
        self.lbl_voice_info.setText(f"Receiving voice message… {received}/{total} parts")

    def _on_voice_done(self, seconds: float, received: int, total: int) -> None:
        if received == total:
            self.lbl_voice_info.setText(f"Playing {seconds:.1f}s voice message.")
        else:
            self.lbl_voice_info.setText(
                f"Playing {seconds:.1f}s voice message ({total - received} of {total} parts lost — "
                "move the devices closer)."
            )

    def _show_floor(self, state: FloorState) -> None:
        self.talk_button.set_floor_state(state)
        if state == FloorState.TRANSMITTING:
            self.lbl_floor_status.setText("RECORDING — RELEASE TALK TO SEND")
            self.lbl_floor_status.setStyleSheet(_STYLE_GREEN)
        elif state == FloorState.SENDING:
            self.lbl_floor_status.setText("SENDING VOICE MESSAGE…")
            self.lbl_floor_status.setStyleSheet(_STYLE_BLUE)
        elif state == FloorState.RECEIVING:
            self.lbl_floor_status.setText("RECEIVING VOICE MESSAGE FROM PEER")
            self.lbl_floor_status.setStyleSheet(_STYLE_AMBER)
        else:
            self.lbl_floor_status.setText(
                f"READY — HOLD TALK TO RECORD (MAX {MAX_MESSAGE_SECONDS:.0f}s)"
            )
            self.lbl_floor_status.setStyleSheet(_STYLE_MUTED)

    def _on_floor_state_changed(self, state: FloorState) -> None:
        self._show_floor(state)
        if state == FloorState.IDLE and self.lbl_voice_info.text().startswith("Sending"):
            self.lbl_voice_info.setText("Voice message sent.")

    def _update_telemetry(self) -> None:
        snap = self.comm_service.diagnostics.get_snapshot()
        self.signal_meter.set_level(snap.rms_amplitude * 4.0, snap.snr_db)

        session = self.comm_service.active_session
        if session:
            if session.floor_control.state == FloorState.TRANSMITTING:
                rec = self.comm_service.recorded_seconds
                if rec >= MAX_MESSAGE_SECONDS - 0.05:
                    self.lbl_voice_info.setText(f"Maximum {MAX_MESSAGE_SECONDS:.0f}s reached — release TALK to send.")
                else:
                    self.lbl_voice_info.setText(f"Recording… {rec:.1f}s / {MAX_MESSAGE_SECONDS:.0f}s")

            self.card_sent.set_value(str(session.stats.packets_sent))
            self.card_recv.set_value(str(session.stats.packets_received))
            self.card_crc.set_value(str(session.stats.crc_errors), color="#ff5555" if session.stats.crc_errors > 0 else "#00ffcc")

            total = session.stats.packets_received + session.stats.packet_loss_count
            loss_pct = (session.stats.packet_loss_count / max(1, total)) * 100.0
            self.card_loss.set_value(f"{loss_pct:.1f}%")

    def _disconnect(self) -> None:
        self.comm_service.leave_session()
        self.navigate_disconnect.emit()
