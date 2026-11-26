"""
GhostTalk Dark Tactical Console QSS Theme
"""

DARK_THEME_QSS = """
QMainWindow, QWidget#centralWidget {
    background-color: #0b0f14;
    color: #e0e6ed;
    font-family: 'Segoe UI', 'Helvetica Neue', 'Arial', sans-serif;
}

QWidget {
    background-color: transparent;
    color: #c5d1de;
}

QFrame.card {
    background-color: #121921;
    border: 1px solid #1e2936;
    border-radius: 8px;
    padding: 12px;
}

QFrame.card:hover {
    border: 1px solid #00c8b3;
}

QLabel {
    color: #c5d1de;
    font-size: 13px;
}

QLabel.title {
    color: #ffffff;
    font-size: 20px;
    font-weight: bold;
    letter-spacing: 1px;
}

QLabel.subtitle {
    color: #7b8e9e;
    font-size: 12px;
}

QLabel.mono {
    font-family: 'Consolas', 'Courier New', monospace;
    color: #00ffcc;
    font-size: 14px;
}

QPushButton {
    background-color: #16212d;
    color: #e0e6ed;
    border: 1px solid #2a3b4c;
    border-radius: 6px;
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #1c2b3a;
    border: 1px solid #00e5bf;
    color: #ffffff;
}

QPushButton:pressed {
    background-color: #0d1721;
}

QPushButton.primary {
    background-color: #00b396;
    color: #0b0f14;
    font-weight: bold;
    border: none;
}

QPushButton.primary:hover {
    background-color: #00e5bf;
}

QPushButton.danger {
    background-color: #3b171c;
    border: 1px solid #6e2730;
    color: #ff6b7d;
}

QPushButton.danger:hover {
    background-color: #5c1e26;
    color: #ffffff;
}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #0e151c;
    color: #e0e6ed;
    border: 1px solid #253342;
    border-radius: 5px;
    padding: 6px 10px;
    font-size: 13px;
}

QLineEdit:focus, QComboBox:focus {
    border: 1px solid #00e5bf;
}

QProgressBar {
    background-color: #121921;
    border: 1px solid #253342;
    border-radius: 4px;
    text-align: center;
    color: #ffffff;
    font-size: 11px;
}

QProgressBar::chunk {
    background-color: #00b396;
    border-radius: 3px;
}

QTextEdit {
    background-color: #0e151c;
    border: 1px solid #253342;
    border-radius: 6px;
    color: #e0e6ed;
    padding: 8px;
    font-family: 'Segoe UI', sans-serif;
}

QScrollBar:vertical {
    background: #0b0f14;
    width: 8px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #253342;
    border-radius: 4px;
    min-height: 20px;
}

QScrollBar::handle:vertical:hover {
    background: #00e5bf;
}
"""
