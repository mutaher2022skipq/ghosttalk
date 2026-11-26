"""
GhostTalk App Package
"""
from .application import GhostTalkApp
from .bootstrap import setup_logging

__all__ = ["GhostTalkApp", "setup_logging"]
