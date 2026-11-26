"""
Tactical Audio Signal VU Meter Widget
"""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QLinearGradient
from PySide6.QtWidgets import QWidget


class SignalMeter(QWidget):
    """
    Renders an animated multi-segment acoustic signal level and SNR meter.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(24)
        self.setMinimumWidth(120)
        self._level: float = 0.0  # [0.0, 1.0]
        self._snr: float = 0.0    # dB

    def set_level(self, level: float, snr: float = 0.0) -> None:
        self._level = min(max(level, 0.0), 1.0)
        self._snr = snr
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        segments = 20
        spacing = 3
        seg_w = (w - (segments - 1) * spacing) / segments

        active_segs = int(self._level * segments)

        for i in range(segments):
            x = i * (seg_w + spacing)
            rect = QRectF(x, 2, seg_w, h - 4)

            # Color gradient: Cyan -> Emerald -> Amber -> Red
            ratio = i / segments
            if ratio < 0.6:
                active_color = QColor(0, 229, 191)  # Cyan
            elif ratio < 0.8:
                active_color = QColor(0, 255, 136)  # Green
            elif ratio < 0.9:
                active_color = QColor(255, 170, 0)  # Amber
            else:
                active_color = QColor(255, 75, 75)   # Red

            if i < active_segs:
                painter.fillRect(rect, active_color)
            else:
                painter.fillRect(rect, QColor(25, 35, 45, 120))
