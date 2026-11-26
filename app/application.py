"""
GhostTalk Desktop Application Life-Cycle
"""
import sys
import logging
from PySide6.QtWidgets import QApplication
from services.communication_service import CommunicationService
from ui.main_window import MainWindow

logger = logging.getLogger("GhostTalk.Application")


class GhostTalkApp:
    """Manages Qt Application runtime and top-level services."""

    def __init__(self, argv=None) -> None:
        self.argv = argv or sys.argv
        self.qt_app = QApplication(self.argv)
        self.qt_app.setApplicationName("GhostTalk")

        self.comm_service = CommunicationService()
        self.main_window = MainWindow(self.comm_service)

    def run(self) -> int:
        self.main_window.show()
        return self.qt_app.exec()
