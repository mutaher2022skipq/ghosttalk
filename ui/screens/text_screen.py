"""
Mode A: Acoustic Text Communication Screen
"""
import html as html_lib
from datetime import datetime
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from services.communication_service import CommunicationService


class TextScreen(QWidget):
    """Acoustic text messaging interface."""

    navigate_back = Signal()
    # Re-emitted on the GUI thread for every received text, so other screens can show it
    message_arrived = Signal(str, int)
    # Incoming messages arrive on the audio thread; this signal hops to the GUI thread.
    _message_received = Signal(str, int)

    def __init__(self, comm_service: CommunicationService, parent=None) -> None:
        super().__init__(parent)
        self.comm_service = comm_service
        self._message_received.connect(self._show_received_message)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 20, 30, 20)
        layout.setSpacing(12)

        # Header
        top_bar = QHBoxLayout()
        lbl_title = QLabel("ACOUSTIC TEXT MESSAGING")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #ffffff;")
        top_bar.addWidget(lbl_title)
        top_bar.addStretch()

        btn_voice = QPushButton("SWITCH TO VOICE PTT")
        btn_voice.clicked.connect(self.navigate_back.emit)
        top_bar.addWidget(btn_voice)

        layout.addLayout(top_bar)

        # Message History
        self.txt_history = QTextEdit()
        self.txt_history.setReadOnly(True)
        self.txt_history.setStyleSheet(
            "background-color: #0d141b; border: 1px solid #1f2c3a; color: #e0e6ed; font-family: 'Segoe UI', sans-serif; font-size: 13px;"
        )
        layout.addWidget(self.txt_history)

        # Transmission Progress Bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(4)
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        # Input & Send Row
        input_frame = QFrame()
        input_frame.setProperty("class", "card")
        in_layout = QHBoxLayout(input_frame)
        in_layout.setContentsMargins(8, 6, 8, 6)

        self.txt_input = QLineEdit()
        self.txt_input.setPlaceholderText("Enter message to transmit over acoustic modem...")
        self.txt_input.returnPressed.connect(self._send_message)

        btn_send = QPushButton("TRANSMIT")
        btn_send.setProperty("class", "primary")
        btn_send.setFixedWidth(120)
        btn_send.clicked.connect(self._send_message)

        in_layout.addWidget(self.txt_input)
        in_layout.addWidget(btn_send)
        layout.addWidget(input_frame)

    def refresh_session_hooks(self) -> None:
        session = self.comm_service.active_session
        if session:
            session.on_text_received = self._on_message_received

    def _send_message(self) -> None:
        text = self.txt_input.text().strip()
        if not text:
            return

        session = self.comm_service.active_session
        if not session:
            self._append_log("System", "No active session to transmit message.", is_system=True)
            return

        if not session.send_text_message(text):
            self._append_log(
                "System",
                "Message not sent. It is too long (limit about 495 bytes) or the audio output failed.",
                is_system=True,
            )
            return

        now = datetime.now().strftime("%H:%M:%S")
        self._append_log("You", text, time_str=now, is_local=True)
        self.txt_input.clear()

    def _on_message_received(self, text: str, sender_id: int) -> None:
        self._message_received.emit(text, sender_id)

    def _show_received_message(self, text: str, sender_id: int) -> None:
        now = datetime.now().strftime("%H:%M:%S")
        self._append_log(f"Node {sender_id:04X}", text, time_str=now, is_local=False)
        self.message_arrived.emit(text, sender_id)

    @staticmethod
    def _air_seconds(text: str) -> int:
        """Rough on-air time: frame overhead + 16-byte tag, 100 bit/s, sent twice."""
        from communication.session import TEXT_COPIES
        frame_bytes = 4 + 13 + len(text.encode("utf-8")) + 16 + 3
        return round(TEXT_COPIES * (frame_bytes * 8 / 100.0 + 0.5))

    def _append_log(self, sender: str, msg: str, time_str: str = "", is_local: bool = False, is_system: bool = False) -> None:
        # Text from the other device is untrusted: escape it so it cannot inject rich text
        msg = html_lib.escape(msg)
        sender = html_lib.escape(sender)
        if is_system:
            html = f"<div style='color: #7b8e9e; margin: 4px 0;'><i>[SYS] {msg}</i></div>"
        elif is_local:
            # There is no ACK yet, so the sender cannot know it arrived.
            html = f"<div style='margin: 6px 0; color: #00ffcc;'><b>[{time_str}] {sender}:</b> <span style='color: #ffffff;'>{msg}</span> <span style='color: #7b8e9e; font-size: 10px;'>SENT (on air ~{self._air_seconds(msg)}s)</span></div>"
        else:
            html = f"<div style='margin: 6px 0; color: #ffaa00;'><b>[{time_str}] {sender}:</b> <span style='color: #ffffff;'>{msg}</span> <span style='color: #00ff88; font-size: 10px;'>✓ CRC-VERIFIED</span></div>"

        self.txt_history.append(html)
