"""
Session Setup and Acoustic Pairing Screen

Every session starts from SAS-confirmed pairing or a remembered-device reconnect,
so every session is encrypted. There is deliberately no manual (unencrypted) join.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QProgressBar,
)
from services.communication_service import CommunicationService


class SessionScreen(QWidget):
    """Coordinates acoustic beacon discovery and session pairing."""

    session_ready = Signal()
    navigate_back = Signal()
    # Pairing callbacks fire on the audio thread; this signal hops to the GUI thread.
    _sas_received = Signal(str, str)
    _beacon_sent = Signal(int, int)
    _reconnect_status = Signal(str)

    def __init__(self, comm_service: CommunicationService, parent=None) -> None:
        super().__init__(parent)
        self._sas_received.connect(self._show_sas)
        self._beacon_sent.connect(self._show_beacon_progress)
        self._reconnect_status.connect(self._show_reconnect_status)
        self.comm_service = comm_service
        self.is_host = False
        self.current_session_id = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 25, 40, 25)
        layout.setSpacing(15)

        # Header
        self.lbl_title = QLabel("SESSION PAIRING")
        self.lbl_title.setStyleSheet("font-size: 22px; font-weight: bold; color: #ffffff;")
        layout.addWidget(self.lbl_title)

        self.lbl_status = QLabel("Initializing acoustic transceiver...")
        self.lbl_status.setStyleSheet("color: #00ffcc; font-size: 13px;")
        layout.addWidget(self.lbl_status)

        # Session ID Display Card
        session_card = QFrame()
        session_card.setProperty("class", "card")
        sc_layout = QVBoxLayout(session_card)
        sc_layout.setSpacing(6)

        lbl_id_prompt = QLabel("SESSION IDENTIFIER:")
        lbl_id_prompt.setStyleSheet("color: #7b8e9e; font-size: 11px; font-weight: bold;")
        self.lbl_session_code = QLabel("0000-0000")
        self.lbl_session_code.setStyleSheet("color: #ffffff; font-family: Consolas; font-size: 28px; font-weight: bold; letter-spacing: 2px;")

        sc_layout.addWidget(lbl_id_prompt)
        sc_layout.addWidget(self.lbl_session_code)
        layout.addWidget(session_card)

        # Acoustic Beacon Progress
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # Indeterminate pulse
        self.progress_bar.setFixedHeight(6)
        layout.addWidget(self.progress_bar)

        # SAS Pairing Code Confirmation Card
        self.sas_card = QFrame()
        self.sas_card.setProperty("class", "card")
        self.sas_card.setStyleSheet("background-color: #17222f; border: 1px solid #00e5bf;")
        sas_layout = QVBoxLayout(self.sas_card)

        lbl_sas_prompt = QLabel("VERIFY PAIRING CODE (SAS):")
        lbl_sas_prompt.setStyleSheet("color: #8fa5b8; font-size: 11px; font-weight: bold;")
        self.lbl_sas_code = QLabel("----")
        self.lbl_sas_code.setStyleSheet("color: #00ffcc; font-family: Consolas; font-size: 32px; font-weight: bold; letter-spacing: 4px;")
        self.lbl_sas_code.setAlignment(Qt.AlignCenter)

        self.btn_confirm_sas = QPushButton("CONFIRM SECURITY CODE & ENTER")
        self.btn_confirm_sas.setProperty("class", "primary")
        self.btn_confirm_sas.setFixedHeight(40)
        self.btn_confirm_sas.clicked.connect(self._confirm_pairing)

        sas_layout.addWidget(lbl_sas_prompt)
        sas_layout.addWidget(self.lbl_sas_code)
        sas_layout.addWidget(self.btn_confirm_sas)
        self.sas_card.setVisible(False)
        layout.addWidget(self.sas_card)

        # Back Button
        btn_back = QPushButton("CANCEL & RETURN")
        btn_back.clicked.connect(self._cancel)
        layout.addWidget(btn_back)

        layout.addStretch()

        # Wire pairing callbacks
        self.comm_service.pairing.on_pairing_code_generated = self._on_sas_generated
        self.comm_service.pairing.on_beacon_sent = lambda n, mx: self._beacon_sent.emit(n, mx)
        self.comm_service.on_session_started = self._on_session_started
        self.comm_service.reconnect.on_status = self._reconnect_status.emit
        self.comm_service.reconnect.on_failed = self._reconnect_status.emit

    def setup_as_reconnect(self, peer_id: int) -> None:
        self.is_host = False
        self.lbl_title.setText(f"CONNECTING TO DEVICE {peer_id:04X}")
        self.lbl_session_code.setText("CALLING...")
        self.sas_card.setVisible(False)
        self.progress_bar.setVisible(True)
        self.lbl_status.setText("On the other device press LISTEN & JOIN. No code check is needed.")
        if not self.comm_service.connect_known_device(peer_id):
            self.lbl_status.setText("This device is no longer remembered. Pair again with CREATE.")
            self.progress_bar.setVisible(False)

    def _show_reconnect_status(self, text: str) -> None:
        self.lbl_status.setText(text + "\nOn the other device press LISTEN & JOIN.")
        if "did not answer" in text or "not remembered" in text:
            self.lbl_status.setText(text)
            self.progress_bar.setVisible(False)

    def setup_as_host(self) -> None:
        self.is_host = True
        self.lbl_title.setText("HOST ACOUSTIC SESSION")
        self.sas_card.setVisible(False)
        self.progress_bar.setVisible(True)
        self.lbl_status.setText("Transmitting acoustic discovery beacon... Listening for peers.")
        # create_session() sends beacon #1 right away, which updates the status line
        self.current_session_id = self.comm_service.create_session()
        hex_id = f"{self.current_session_id:08X}"
        self.lbl_session_code.setText(f"{hex_id[:4]}-{hex_id[4:]}")

    def setup_as_client(self) -> None:
        self.is_host = False
        self.lbl_title.setText("JOIN ACOUSTIC SESSION")
        self.comm_service.join_session()
        self.lbl_session_code.setText("LISTENING...")
        self.lbl_status.setText(
            "Listening for a new pairing beacon, or for a remembered device pressing CONNECT..."
        )
        self.sas_card.setVisible(False)
        self.progress_bar.setVisible(True)

    def _on_sas_generated(self, sas_code: str, peer_fp: str) -> None:
        self._sas_received.emit(sas_code, peer_fp)

    def _show_beacon_progress(self, count: int, max_count: int) -> None:
        if self.sas_card.isVisible():
            return
        if count >= max_count:
            self.lbl_status.setText(
                "No reply heard from the other device. Check volume/distance and create the session again."
            )
            return
        self.lbl_status.setText(
            f"Beacon {count}/{max_count} sent. The other device should press LISTEN & JOIN.\n"
            "When it shows a 4-digit code it replies with beeps; this screen then shows the same code."
        )

    def _show_sas(self, sas_code: str, peer_fp: str) -> None:
        self.lbl_status.setText(f"Peer detected ({peer_fp})! Match this code with peer's screen:")
        self.lbl_sas_code.setText(sas_code)
        self.sas_card.setVisible(True)
        self.progress_bar.setVisible(False)

    def _confirm_pairing(self) -> None:
        self.comm_service.pairing.confirm_pairing()

    def _on_session_started(self, session_id: int) -> None:
        self.session_ready.emit()

    def _cancel(self) -> None:
        self.comm_service.leave_session()
        self.navigate_back.emit()
