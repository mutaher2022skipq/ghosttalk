"""
Generic Deterministic Finite State Machine
"""
from typing import Callable, Dict, Generic, Optional, Set, TypeVar

StateT = TypeVar("StateT")
EventT = TypeVar("EventT")


class StateMachine(Generic[StateT, EventT]):
    """Generic state machine with validation and transition listeners."""

    def __init__(self, initial_state: StateT) -> None:
        self.current_state = initial_state
        self._transitions: Dict[StateT, Dict[EventT, StateT]] = {}
        self._listeners: Dict[StateT, Set[Callable[[StateT, StateT], None]]] = {}

    def add_transition(self, from_state: StateT, event: EventT, to_state: StateT) -> None:
        if from_state not in self._transitions:
            self._transitions[from_state] = {}
        self._transitions[from_state][event] = to_state

    def trigger(self, event: EventT) -> bool:
        """Executes a valid transition or returns False."""
        valid_events = self._transitions.get(self.current_state, {})
        if event in valid_events:
            prev = self.current_state
            self.current_state = valid_events[event]
            for cb in self._listeners.get(self.current_state, set()):
                cb(prev, self.current_state)
            return True
        return False

    def on_enter(self, state: StateT, callback: Callable[[StateT, StateT], None]) -> None:
        if state not in self._listeners:
            self._listeners[state] = set()
        self._listeners[state].add(callback)
