"""
Tactical Push-to-Talk (PTT) Button Component
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QRadialGradient
from PySide6.QtWidgets import QPushButton

from communication.floor_control import FloorState


class TalkButton(QPushButton):
    """
    Large circular walkie-talkie button.
    Emits pressed/released signals for Push-to-Talk half-duplex control.
    """

    ptt_pressed = Signal()
    ptt_released = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(160, 160)
        self.setCursor(Qt.PointingHandCursor)
        self._floor_state = FloorState.IDLE

        self.pressed.connect(self._on_press)
        self.released.connect(self._on_release)

    def set_floor_state(self, state: FloorState) -> None:
        self._floor_state = state
        self.update()

    def _on_press(self) -> None:
        if self._floor_state == FloorState.IDLE:
            self._floor_state = FloorState.TRANSMITTING
            self.ptt_pressed.emit()
            self.update()

    def _on_release(self) -> None:
        if self._floor_state == FloorState.TRANSMITTING:
            self._floor_state = FloorState.IDLE
            self.ptt_released.emit()
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        center_x = w / 2.0
        center_y = h / 2.0
        radius = min(w, h) / 2.0 - 6.0

        # Determine colors based on state
        if self._floor_state == FloorState.TRANSMITTING:
            outer_ring = QColor(0, 255, 170, 180)
            inner_color = QColor(0, 180, 120)
            text_str = "RECORDING"
            subtext_str = "RELEASE TO SEND"
        elif self._floor_state == FloorState.SENDING:
            outer_ring = QColor(0, 200, 255, 180)
            inner_color = QColor(0, 100, 150)
            text_str = "SENDING..."
            subtext_str = "PLEASE WAIT"
        elif self._floor_state == FloorState.RECEIVING:
            outer_ring = QColor(255, 170, 0, 180)
            inner_color = QColor(160, 100, 0)
            text_str = "RECEIVING..."
            subtext_str = "FLOOR BUSY"
        else:
            outer_ring = QColor(0, 229, 191, 100)
            inner_color = QColor(20, 30, 42)
            text_str = "PUSH TO TALK"
            subtext_str = "HOLD TO SPEAK"

        # Outer glowing ring
        painter.setPen(Qt.NoPen)
        grad = QRadialGradient(center_x, center_y, radius + 5)
        grad.setColorAt(0.8, outer_ring)
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(grad)
        painter.drawEllipse(center_x - radius - 5, center_y - radius - 5, (radius + 5) * 2, (radius + 5) * 2)

        # Main button circle
        painter.setPen(Qt.NoPen)
        painter.setBrush(inner_color)
        painter.drawEllipse(center_x - radius, center_y - radius, radius * 2, radius * 2)

        # Inner border
        painter.setPen(outer_ring)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(center_x - radius + 4, center_y - radius + 4, (radius - 4) * 2, (radius - 4) * 2)

        # Typography
        painter.setPen(QColor(255, 255, 255))
        font_main = QFont("Segoe UI", 11, QFont.Bold)
        painter.setFont(font_main)
        painter.drawText(self.rect().adjusted(0, -10, 0, -10), Qt.AlignCenter, text_str)

        font_sub = QFont("Segoe UI", 8)
        painter.setFont(font_sub)
        painter.setPen(QColor(180, 200, 220))
        painter.drawText(self.rect().adjusted(0, 24, 0, 24), Qt.AlignCenter, subtext_str)
