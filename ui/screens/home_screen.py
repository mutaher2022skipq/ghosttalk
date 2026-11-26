"""
Main Home Dashboard Screen
"""
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
    QMessageBox,
)
from app.config import APP_NAME, APP_VERSION
from services.communication_service import CommunicationService


class HomeScreen(QWidget):
    """Primary navigation hub."""

    navigate_create = Signal()
    navigate_join = Signal()
    navigate_settings = Signal()
    navigate_diagnostics = Signal()
    navigate_connect = Signal(int)   # peer_id of a remembered device

    def __init__(self, comm_service: CommunicationService, parent=None) -> None:
        super().__init__(parent)
        self.comm_service = comm_service

        # The dashboard is taller than the minimum window height. Inside a scroll area
        # every card keeps its natural height instead of being squeezed until the
        # buttons overlap; the page scrolls when the window is short.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        content = QWidget()
        scroll.setWidget(content)

        layout = QVBoxLayout(content)
        layout.setContentsMargins(40, 30, 40, 30)
        layout.setSpacing(20)

        # Header
        lbl_head = QLabel("COMMUNICATION CONSOLE")
        lbl_head.setStyleSheet("font-size: 24px; font-weight: bold; color: #ffffff; letter-spacing: 1px;")
        layout.addWidget(lbl_head)

        lbl_desc = QLabel("Zero-network communication over sound: speaker to microphone.")
        lbl_desc.setStyleSheet("color: #7b8e9e; font-size: 13px;")
        layout.addWidget(lbl_desc)

        # Device identity card
        id_card = QFrame()
        id_card.setProperty("class", "card")
        id_layout = QHBoxLayout(id_card)
        id_layout.setContentsMargins(15, 10, 15, 10)

        lbl_id_title = QLabel("LOCAL NODE FINGERPRINT:")
        lbl_id_title.setStyleSheet("color: #7b8e9e; font-size: 12px; font-weight: bold;")
        lbl_fp = QLabel(self.comm_service.identity.fingerprint)
        lbl_fp.setStyleSheet("color: #00ffcc; font-family: Consolas; font-size: 14px; font-weight: bold;")

        id_layout.addWidget(lbl_id_title)
        id_layout.addWidget(lbl_fp)
        id_layout.addStretch()

        layout.addWidget(id_card)

        # Main action buttons
        actions_frame = QFrame()
        actions_frame.setProperty("class", "card")
        act_layout = QVBoxLayout(actions_frame)
        act_layout.setSpacing(12)

        lbl_ops = QLabel("SESSION OPERATIONS")
        lbl_ops.setStyleSheet("color: #00e5bf; font-weight: bold; font-size: 13px;")
        act_layout.addWidget(lbl_ops)

        btn_create = QPushButton("CREATE ACOUSTIC SESSION (HOST)")
        btn_create.setProperty("class", "primary")
        btn_create.setFixedHeight(45)
        btn_create.setCursor(Qt.PointingHandCursor)
        btn_create.clicked.connect(self.navigate_create.emit)
        act_layout.addWidget(btn_create)

        btn_join = QPushButton("LISTEN & JOIN ACOUSTIC SESSION")
        btn_join.setFixedHeight(45)
        btn_join.setCursor(Qt.PointingHandCursor)
        btn_join.clicked.connect(self.navigate_join.emit)
        act_layout.addWidget(btn_join)

        layout.addWidget(actions_frame)

        # Remembered devices (paired before: reconnect without comparing codes)
        self.known_frame = QFrame()
        self.known_frame.setProperty("class", "card")
        self.known_layout = QVBoxLayout(self.known_frame)
        self.known_layout.setSpacing(8)
        layout.addWidget(self.known_frame)
        self.refresh_known_devices()

        # Channel Modes
        modes_frame = QFrame()
        modes_frame.setProperty("class", "card")
        m_layout = QHBoxLayout(modes_frame)
        m_layout.setSpacing(15)

        # Mode A: Acoustic (Active)
        # Style only the frame itself (by object name); an unscoped rule would also
        # give every child QLabel its own border and padding.
        mode_ac = QFrame()
        mode_ac.setObjectName("modeAcoustic")
        mode_ac.setStyleSheet(
            "QFrame#modeAcoustic { background-color: #16242f; border: 1px solid #00b396; "
            "border-radius: 6px; padding: 10px; }"
        )
        ac_vbox = QVBoxLayout(mode_ac)
        lbl_ac_title = QLabel("ACOUSTIC MODE [ACTIVE]")
        lbl_ac_title.setStyleSheet("color: #00ffcc; font-weight: bold;")
        lbl_ac_desc = QLabel("BFSK modem for text, 17-tone modem for voice messages")
        lbl_ac_desc.setStyleSheet("color: #8fa5b8; font-size: 11px;")
        lbl_ac_desc.setWordWrap(True)
        ac_vbox.addWidget(lbl_ac_title)
        ac_vbox.addWidget(lbl_ac_desc)
        m_layout.addWidget(mode_ac)

        # Mode B: Optical (Coming Soon)
        mode_opt = QFrame()
        mode_opt.setObjectName("modeOptical")
        mode_opt.setStyleSheet(
            "QFrame#modeOptical { background-color: #121820; border: 1px dashed #2f3e50; "
            "border-radius: 6px; padding: 10px; }"
        )
        opt_vbox = QVBoxLayout(mode_opt)
        lbl_opt_title = QLabel("OPTICAL MODE [COMING SOON]")
        lbl_opt_title.setStyleSheet("color: #5d7083; font-weight: bold;")
        lbl_opt_desc = QLabel("Screen/LED Modulator & Camera Frame Demodulation")
        lbl_opt_desc.setStyleSheet("color: #4a5a6a; font-size: 11px;")
        lbl_opt_desc.setWordWrap(True)
        opt_vbox.addWidget(lbl_opt_title)
        opt_vbox.addWidget(lbl_opt_desc)
        m_layout.addWidget(mode_opt)

        layout.addWidget(modes_frame)

        # Bottom Tools
        tools_layout = QHBoxLayout()
        tools_layout.setSpacing(10)

        btn_settings = QPushButton("HARDWARE SETTINGS")
        btn_settings.clicked.connect(self.navigate_settings.emit)
        tools_layout.addWidget(btn_settings)

        btn_diag = QPushButton("SIGNAL DIAGNOSTICS")
        btn_diag.clicked.connect(self.navigate_diagnostics.emit)
        tools_layout.addWidget(btn_diag)

        btn_about = QPushButton("ABOUT")
        btn_about.clicked.connect(self._show_about)
        tools_layout.addWidget(btn_about)

        layout.addLayout(tools_layout)
        layout.addStretch()

    # ------------------------------------------------------------------
    # Remembered devices
    # ------------------------------------------------------------------

    def showEvent(self, event) -> None:
        self.refresh_known_devices()
        super().showEvent(event)

    def refresh_known_devices(self) -> None:
        while self.known_layout.count():
            item = self.known_layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

        title = QLabel("REMEMBERED DEVICES")
        title.setStyleSheet("color: #00e5bf; font-weight: bold; font-size: 13px;")
        self.known_layout.addWidget(title)

        devices = self.comm_service.known_devices.all()
        if not devices:
            hint = QLabel("None yet. Pair once with CREATE + LISTEN & JOIN and confirm the code; "
                          "the device then appears here for quick reconnects.")
            hint.setWordWrap(True)
            hint.setStyleSheet("color: #7b8e9e; font-size: 11px;")
            self.known_layout.addWidget(hint)
            return

        hint = QLabel("CONNECT here, and press LISTEN & JOIN on the other device. No code check needed.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #7b8e9e; font-size: 11px;")
        self.known_layout.addWidget(hint)

        for dev in devices:
            row = QHBoxLayout()
            when = datetime.fromtimestamp(dev.last_connected or dev.paired_at).strftime("%d %b %H:%M")
            lbl = QLabel(f"{dev.label}   \u00b7   last used {when}")
            lbl.setStyleSheet("color: #e0e6ed; font-family: Consolas; font-size: 13px;")
            row.addWidget(lbl)
            row.addStretch()

            btn_connect = QPushButton("CONNECT")
            btn_connect.setProperty("class", "primary")
            btn_connect.setCursor(Qt.PointingHandCursor)
            btn_connect.setMinimumHeight(34)
            btn_connect.clicked.connect(lambda _=False, pid=dev.peer_id: self.navigate_connect.emit(pid))
            row.addWidget(btn_connect)

            btn_forget = QPushButton("FORGET")
            btn_forget.setProperty("class", "danger")
            btn_forget.setMinimumHeight(34)
            btn_forget.clicked.connect(lambda _=False, pid=dev.peer_id: self._forget(pid))
            row.addWidget(btn_forget)
            self.known_layout.addLayout(row)

    @staticmethod
    def _clear_layout(lay) -> None:
        while lay.count():
            item = lay.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()

    def _forget(self, peer_id: int) -> None:
        answer = QMessageBox.question(
            self, "Forget device",
            f"Forget device {peer_id:04X}?\n\nYou will need to pair again (and compare codes) "
            "to talk to it. Also press FORGET on the other device.",
        )
        if answer == QMessageBox.Yes:
            self.comm_service.forget_device(peer_id)
            self.refresh_known_devices()

    def _show_about(self) -> None:
        QMessageBox.information(
            self,
            f"About {APP_NAME}",
            f"<b>{APP_NAME} v{APP_VERSION}</b><br><br>"
            "An experimental offline voice and data communication system using physical acoustic signals.<br><br>"
            "\u2022 Zero dependency on Wi-Fi, Bluetooth, Cellular, or Internet.<br>"
            "\u2022 Digital Continuous-Phase FSK acoustic modulation.<br>"
            "\u2022 X25519 & AES-256-GCM authenticated encryption.<br>"
            "\u2022 Half-duplex Push-to-Talk speech compression.<br><br>"
            "Designed and built for air-gapped emergency, tactical, and exploratory communication.",
        )
