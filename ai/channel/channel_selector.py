"""
Adaptive Channel Selector: Multi-Channel Comparative Scoring and Selection
Baseline Formula:
Q = w1*SNR_norm + w2*(1 - BER) + w3*(1 - PLR) + w4*stability + w5*latency_norm
"""
from typing import Dict, Optional
from ai.feature_extraction import ChannelFeatures


class AdaptiveChannelSelector:
    """
    Compares candidate physical channels (Acoustic vs Optical) and selects the best medium.
    """

    def __init__(self, weights: Optional[Dict[str, float]] = None) -> None:
        self.weights = weights or {
            "snr": 0.25,
            "ber": 0.25,
            "plr": 0.25,
            "stability": 0.15,
            "latency": 0.10,
        }

    def compute_quality_score(self, features: ChannelFeatures) -> float:
        """
        Computes normalized quality score Q in [0.0, 1.0].
        Higher is better.
        """
        # Normalize SNR from [-10 dB, 35 dB] to [0.0, 1.0]
        snr_norm = min(max((features.snr_db + 10.0) / 45.0, 0.0), 1.0)

        # 1 - BER
        ber_score = 1.0 - features.ber

        # 1 - PLR
        plr_score = 1.0 - features.packet_loss_ratio

        # Stability
        stability_score = features.stability

        # Latency normalized: 0ms -> 1.0, 500ms -> 0.0
        lat_norm = min(max(1.0 - (features.latency_ms / 500.0), 0.0), 1.0)

        q = (
            self.weights["snr"] * snr_norm
            + self.weights["ber"] * ber_score
            + self.weights["plr"] * plr_score
            + self.weights["stability"] * stability_score
            + self.weights["latency"] * lat_norm
        )
        return float(min(max(q, 0.0), 1.0))

    def select_best_channel(self, acoustic_features: ChannelFeatures, optical_features: Optional[ChannelFeatures] = None) -> str:
        """
        Returns 'Acoustic' or 'Optical' based on comparative quality scores.
        """
        q_acoustic = self.compute_quality_score(acoustic_features)
        if optical_features is None:
            return "Acoustic"

        q_optical = self.compute_quality_score(optical_features)

        # Hysteresis: only switch if candidate is at least 15% better to avoid flapping
        if q_optical > q_acoustic + 0.15:
            return "Optical"
        return "Acoustic"
