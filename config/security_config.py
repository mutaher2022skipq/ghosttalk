"""
GhostTalk Security and Cryptographic Configuration
"""
from dataclasses import dataclass


@dataclass
class SecurityConfig:
    enable_encryption: bool = True
    cipher: str = "AES-256-GCM"
    key_exchange: str = "X25519"
    kdf: str = "HKDF-SHA256"
    replay_window_size: int = 128
    sas_code_digits: int = 4
    session_timeout_seconds: int = 3600
