"""
Main Window and Navigation Controller
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from app.config import APP_NAME, APP_VERSION
from services.communication_service import CommunicationService
from ui.screens.splash_screen import SplashScreen
from ui.screens.home_screen import HomeScreen
from ui.screens.session_screen import SessionScreen
from ui.screens.communication_screen import CommunicationScreen
from ui.screens.text_screen import TextScreen
from ui.screens.settings_screen import SettingsScreen
from ui.screens.diagnostics_screen import DiagnosticsScreen
from ui.styles.theme import DARK_THEME_QSS


class MainWindow(QMainWindow):
    """Primary application frame hosting all screens."""

    def __init__(self, comm_service: CommunicationService) -> None:
        super().__init__()
        self.comm_service = comm_service
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION} — Physical Acoustic Communication")
        self.resize(780, 680)
        self.setMinimumSize(640, 560)
        self.setStyleSheet(DARK_THEME_QSS)

        central_widget = QWidget(self)
        central_widget.setObjectName("centralWidget")
        self.setCentralWidget(central_widget)

        root_layout = QVBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.stack = QStackedWidget()
        root_layout.addWidget(self.stack)

        # Initialize Screens
        self.screen_splash = SplashScreen()
        self.screen_home = HomeScreen(comm_service)
        self.screen_session = SessionScreen(comm_service)
        self.screen_comm = CommunicationScreen(comm_service)
        self.screen_text = TextScreen(comm_service)
        self.screen_settings = SettingsScreen(comm_service)
        self.screen_diag = DiagnosticsScreen(comm_service)

        self.stack.addWidget(self.screen_splash)       # 0
        self.stack.addWidget(self.screen_home)         # 1
        self.stack.addWidget(self.screen_session)      # 2
        self.stack.addWidget(self.screen_comm)         # 3
        self.stack.addWidget(self.screen_text)         # 4
        self.stack.addWidget(self.screen_settings)     # 5
        self.stack.addWidget(self.screen_diag)         # 6

        # Wire Screen Transitions
        self.screen_splash.navigate_next.connect(lambda: self.stack.setCurrentIndex(1))

        self.screen_home.navigate_create.connect(self._on_nav_create)
        self.screen_home.navigate_join.connect(self._on_nav_join)
        self.screen_home.navigate_settings.connect(lambda: self.stack.setCurrentIndex(5))
        self.screen_home.navigate_diagnostics.connect(lambda: self.stack.setCurrentIndex(6))
        self.screen_home.navigate_connect.connect(self._on_nav_connect)

        self.screen_session.navigate_back.connect(lambda: self.stack.setCurrentIndex(1))
        self.screen_session.session_ready.connect(self._on_session_ready)

        self.screen_comm.navigate_text.connect(self._on_nav_text)
        self.screen_comm.navigate_disconnect.connect(lambda: self.stack.setCurrentIndex(1))

        self.screen_text.navigate_back.connect(lambda: self.stack.setCurrentIndex(3))
        # Texts received while the push-to-talk screen is open are shown there too
        self.screen_text.message_arrived.connect(self.screen_comm.show_incoming_text)

        self.screen_settings.navigate_back.connect(lambda: self.stack.setCurrentIndex(1))
        self.screen_diag.navigate_back.connect(lambda: self.stack.setCurrentIndex(1))

    def _on_nav_create(self) -> None:
        self.screen_session.setup_as_host()
        self.stack.setCurrentIndex(2)

    def _on_nav_connect(self, peer_id: int) -> None:
        self.screen_session.setup_as_reconnect(peer_id)
        self.stack.setCurrentIndex(2)

    def _on_nav_join(self) -> None:
        self.screen_session.setup_as_client()
        self.stack.setCurrentIndex(2)

    def _on_session_ready(self) -> None:
        self.screen_comm.refresh_session_ui()
        self.screen_text.refresh_session_hooks()
        self.stack.setCurrentIndex(3)

    def _on_nav_text(self) -> None:
        self.screen_text.refresh_session_hooks()
        self.stack.setCurrentIndex(4)

    def closeEvent(self, event) -> None:
        self.comm_service.leave_session()
        event.accept()
