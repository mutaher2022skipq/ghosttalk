"""
Local Application Settings and Persistent Configuration
"""
import json
import logging
import os
from dataclasses import asdict, dataclass, fields
from typing import Optional

logger = logging.getLogger("GhostTalk.Settings")


@dataclass
class AppSettings:
    sample_rate: int = 16000
    symbol_rate: int = 100
    freq_mark: float = 1800.0
    freq_space: float = 2200.0
    volume_limit: float = 0.8
    input_device_id: Optional[int] = None
    output_device_id: Optional[int] = None
    private_key_hex: str = ""
    enable_encryption: bool = True


class SettingsStorage:
    """Loads and persists settings in a local JSON file."""

    DEFAULT_PATH = os.path.join(os.path.expanduser("~"), ".ghosttalk_settings.json")

    @classmethod
    def load(cls, path: str = DEFAULT_PATH) -> AppSettings:
        if not os.path.exists(path):
            return AppSettings()
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Keep only known fields. An unknown key (file from another version) used to
            # raise TypeError, which reset the settings and generated a new device identity.
            known = {fld.name for fld in fields(AppSettings)}
            return AppSettings(**{k: v for k, v in data.items() if k in known})
        except Exception as e:
            logger.warning(f"Could not read settings file {path}: {e}. Using defaults.")
            return AppSettings()

    @classmethod
    def save(cls, settings: AppSettings, path: str = DEFAULT_PATH) -> None:
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(asdict(settings), f, indent=2)
            os.replace(tmp, path)
        except Exception as e:
            logger.warning(f"Could not save settings to {path}: {e}")
