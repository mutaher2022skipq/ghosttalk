"""
GhostTalk Master Configuration System
"""
import json
import os
from dataclasses import asdict, dataclass, field
from typing import Optional

from .audio_config import AudioConfig
from .optical_config import OpticalConfig
from .ai_config import AIConfig
from .security_config import SecurityConfig


@dataclass
class MasterSettings:
    audio: AudioConfig = field(default_factory=AudioConfig)
    optical: OpticalConfig = field(default_factory=OpticalConfig)
    ai: AIConfig = field(default_factory=AIConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    node_name: str = "GhostTalk-Node"
    private_key_hex: str = ""

    DEFAULT_PATH = os.path.join(os.path.expanduser("~"), ".ghosttalk_master_config.json")

    @classmethod
    def load(cls, path: str = DEFAULT_PATH) -> "MasterSettings":
        if not os.path.exists(path):
            return cls()
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return cls(
                    audio=AudioConfig(**data.get("audio", {})),
                    optical=OpticalConfig(**data.get("optical", {})),
                    ai=AIConfig(**data.get("ai", {})),
                    security=SecurityConfig(**data.get("security", {})),
                    node_name=data.get("node_name", "GhostTalk-Node"),
                    private_key_hex=data.get("private_key_hex", ""),
                )
        except Exception:
            return cls()

    def save(self, path: str = DEFAULT_PATH) -> None:
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, indent=2)
        except Exception:
            pass
