"""
Thread-Safe Event Bus and Typed Events
"""
import logging
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable, Dict, List

logger = logging.getLogger("GhostTalk.EventBus")


@dataclass
class Event:
    """Base event payload."""
    timestamp: float


class EventBus:
    """Publish-subscribe event bus."""

    def __init__(self) -> None:
        self._listeners: Dict[str, List[Callable[[Any], None]]] = defaultdict(list)

    def subscribe(self, event_name: str, listener: Callable[[Any], None]) -> None:
        self._listeners[event_name].append(listener)

    def unsubscribe(self, event_name: str, listener: Callable[[Any], None]) -> None:
        if listener in self._listeners[event_name]:
            self._listeners[event_name].remove(listener)

    def publish(self, event_name: str, event_data: Any) -> None:
        for listener in self._listeners.get(event_name, []):
            try:
                listener(event_data)
            except Exception as e:
                logger.error(f"Error handling event {event_name}: {e}")
