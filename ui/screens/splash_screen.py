"""
Splash Screen: "Welcome to GhostTalk" and the "Resurrection of the Walkie-Talkie" title.
"""
from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QVBoxLayout,
    QWidget,
)
from app.config import APP_NAME, APP_TAGLINE, APP_VERSION

# Sound-wave bars drawn with text, animated by shifting the pattern
_WAVE = "▁▂▃▅▆▇▆▅▃▂▁▂▃▅▇▅▃▂▁"


class SplashScreen(QWidget):
    """Welcome view shown at launch."""

    navigate_next = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("splashRoot")
        self.setStyleSheet(
            "#splashRoot { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, "
            "stop:0 #071018, stop:0.55 #0b1620, stop:1 #050a0f); }"
        )

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setContentsMargins(40, 30, 40, 30)
        layout.setSpacing(14)

        # Welcome banner at the very top
        welcome = QLabel("Welcome to GhostTalk")
        welcome.setAlignment(Qt.AlignCenter)
        welcome.setStyleSheet(
            "color: #00ffcc; font-size: 20px; font-weight: bold; letter-spacing: 2px;"
            "padding: 10px 24px; border: 1px solid #00b396; border-radius: 18px;"
            "background-color: rgba(0, 229, 191, 0.08);"
        )
        layout.addWidget(welcome, alignment=Qt.AlignCenter)

        layout.addSpacerItem(QSpacerItem(20, 30, QSizePolicy.Minimum, QSizePolicy.Expanding))

        # App title
        lbl_title = QLabel(APP_NAME.upper())
        lbl_title.setAlignment(Qt.AlignCenter)
        lbl_title.setStyleSheet("font-size: 46px; font-weight: bold; color: #ffffff; letter-spacing: 8px;")
        layout.addWidget(lbl_title)

        # Animated sound wave
        self.lbl_wave = QLabel(_WAVE)
        self.lbl_wave.setAlignment(Qt.AlignCenter)
        self.lbl_wave.setStyleSheet("color: #00e5bf; font-size: 26px; letter-spacing: 3px;")
        layout.addWidget(self.lbl_wave)

        # Headline card: "Resurrection of the Walkie-Talkie"
        card = QFrame()
        card.setStyleSheet(
            "QFrame { background-color: rgba(10, 30, 40, 0.85); border: 2px solid #00e5bf;"
            " border-radius: 14px; }"
        )
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(30, 18, 30, 18)
        card_layout.setSpacing(4)

        self.lbl_headline = QLabel("RESURRECTION OF THE\nWALKIE-TALKIE")
        self.lbl_headline.setAlignment(Qt.AlignCenter)
        self.lbl_headline.setStyleSheet(
            "color: #ffcc66; font-size: 26px; font-weight: bold; letter-spacing: 3px; border: none;"
        )
        card_layout.addWidget(self.lbl_headline)

        lbl_tagline = QLabel(APP_TAGLINE)
        lbl_tagline.setAlignment(Qt.AlignCenter)
        lbl_tagline.setStyleSheet("font-size: 14px; color: #8ba2b5; letter-spacing: 1px; border: none;")
        card_layout.addWidget(lbl_tagline)
        layout.addWidget(card, alignment=Qt.AlignCenter)

        lbl_sub = QLabel("Encrypted text and voice messages, carried by sound alone.\n"
                         "No Wi-Fi  ·  No cellular  ·  No Bluetooth  ·  No internet")
        lbl_sub.setAlignment(Qt.AlignCenter)
        lbl_sub.setStyleSheet("color: #6f8698; font-size: 12px;")
        layout.addWidget(lbl_sub)

        layout.addSpacerItem(QSpacerItem(20, 30, QSizePolicy.Minimum, QSizePolicy.Expanding))

        btn_enter = QPushButton("INITIALIZE SYSTEM")
        btn_enter.setProperty("class", "primary")
        btn_enter.setFixedSize(240, 48)
        btn_enter.setCursor(Qt.PointingHandCursor)
        btn_enter.clicked.connect(self.navigate_next.emit)
        layout.addWidget(btn_enter, alignment=Qt.AlignCenter)

        lbl_ver = QLabel(f"v{APP_VERSION}  |  100% AIR-GAPPED")
        lbl_ver.setAlignment(Qt.AlignCenter)
        lbl_ver.setStyleSheet("color: #4f6374; font-size: 11px; font-family: Consolas;")
        layout.addWidget(lbl_ver)

        # Fade the headline in, and keep the wave moving
        self._fx = QGraphicsOpacityEffect(card)
        card.setGraphicsEffect(self._fx)
        self._fade = QPropertyAnimation(self._fx, b"opacity", self)
        self._fade.setDuration(1600)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.OutCubic)

        self._wave_shift = 0
        self._wave_timer = QTimer(self)
        self._wave_timer.timeout.connect(self._step_wave)

    def showEvent(self, event) -> None:
        self._fade.start()
        self._wave_timer.start(120)
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self._wave_timer.stop()
        super().hideEvent(event)

    def _step_wave(self) -> None:
        self._wave_shift = (self._wave_shift + 1) % len(_WAVE)
        self.lbl_wave.setText(_WAVE[self._wave_shift:] + _WAVE[: self._wave_shift])
