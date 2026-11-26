"""
GhostTalk Offline AI Configuration
"""
from dataclasses import dataclass, field
from typing import Dict


@dataclass
class AIConfig:
    enabled: bool = True
    model_type: str = "random_forest"  # "rule_based", "logistic_regression", "random_forest"
    prediction_horizon_sec: float = 3.0  # Time horizon T for failure prediction
    failure_loss_threshold: float = 0.15 # 15% packet loss constitutes channel failure
    enable_voice_enhancement: bool = True
    enable_vad: bool = True
    vad_energy_threshold: float = 0.015
    vad_zcr_threshold: float = 0.1
    # Normalized weights for baseline score: Q = w1*SNR + w2*(1-BER) + w3*(1-PLR) + w4*stability - w5*latency
    channel_weights: Dict[str, float] = field(default_factory=lambda: {
        "snr": 0.25,
        "ber": 0.25,
        "plr": 0.25,
        "stability": 0.15,
        "latency": 0.10,
    })
