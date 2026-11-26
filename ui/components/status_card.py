"""
Reusable Status Parameter Display Card
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout


class StatusCard(QFrame):
    """
    Compact status card showing a metric label and large value.
    """

    def __init__(self, label: str, value: str = "--", parent=None) -> None:
        super().__init__(parent)
        self.setProperty("class", "card")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        self.lbl_title = QLabel(label.upper())
        self.lbl_title.setStyleSheet("color: #7b8e9e; font-size: 11px; font-weight: bold; letter-spacing: 0.5px;")

        self.lbl_value = QLabel(value)
        self.lbl_value.setStyleSheet("color: #00ffcc; font-size: 16px; font-weight: bold; font-family: Consolas, monospace;")

        layout.addWidget(self.lbl_title)
        layout.addWidget(self.lbl_value)

    def set_value(self, val: str, color: str = "#00ffcc") -> None:
        self.lbl_value.setText(val)
        self.lbl_value.setStyleSheet(f"color: {color}; font-size: 16px; font-weight: bold; font-family: Consolas, monospace;")
