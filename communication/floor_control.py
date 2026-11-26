"""
Half-Duplex Push-to-Talk Floor Control
"""
import time
from enum import Enum
from typing import Callable, Optional


class FloorState(Enum):
    IDLE = "IDLE"
    REQUESTING = "REQUESTING"
    TRANSMITTING = "TRANSMITTING"  # TALK held: recording the voice message
    SENDING = "SENDING"            # TALK released: the message is being played on air
    RECEIVING = "RECEIVING"


class FloorControl:
    """
    Coordinates half-duplex floor access to prevent simultaneous acoustic collisions.
    """

    def __init__(self, max_talk_duration_sec: float = 15.0) -> None:
        self.state = FloorState.IDLE
        self.max_talk_duration_sec = max_talk_duration_sec
        self.talk_start_time: float = 0.0
        self.on_state_changed: Optional[Callable[[FloorState], None]] = None

    def request_floor(self) -> bool:
        """
        Attempts to acquire the transmission floor (TALK button pressed).
        """
        if self.state in (FloorState.TRANSMITTING, FloorState.SENDING, FloorState.RECEIVING):
            return False

        self.state = FloorState.TRANSMITTING
        self.talk_start_time = time.time()
        self._notify()
        return True

    def release_floor(self) -> None:
        """
        Releases the floor (TALK button released).
        """
        if self.state == FloorState.TRANSMITTING:
            self.state = FloorState.IDLE
            self._notify()

    def begin_sending(self) -> None:
        """Recording finished; the voice message is now being transmitted."""
        self.state = FloorState.SENDING
        self._notify()

    def finish_sending(self) -> None:
        if self.state == FloorState.SENDING:
            self.state = FloorState.IDLE
            self._notify()

    def grant_peer_floor(self) -> None:
        """
        Indicates that an incoming TALK_START packet was received from peer.
        """
        self.state = FloorState.RECEIVING
        self._notify()

    def release_peer_floor(self) -> None:
        """
        Indicates that peer released floor (TALK_END packet received).
        """
        if self.state == FloorState.RECEIVING:
            self.state = FloorState.IDLE
            self._notify()

    def check_timeout(self) -> bool:
        """Enforces maximum talk duration."""
        if self.state == FloorState.TRANSMITTING:
            if time.time() - self.talk_start_time > self.max_talk_duration_sec:
                self.release_floor()
                return True
        return False

    def _notify(self) -> None:
        if self.on_state_changed:
            self.on_state_changed(self.state)
