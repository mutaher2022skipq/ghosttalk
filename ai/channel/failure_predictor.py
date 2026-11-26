"""
Channel Failure Predictor: Estimates P(channel failure within T | X)
Trained on real channel data with deterministic rule-based fallback.
"""
import os
from typing import Optional
import numpy as np
from ai.feature_extraction import ChannelFeatures


class ChannelFailurePredictor:
    """
    Estimates the probability P(channel failure within horizon T | X).
    Uses a local scikit-learn model with automatic deterministic rule-based fallback.
    """

    def __init__(self, model_path: Optional[str] = None, horizon_sec: float = 3.0) -> None:
        self.horizon_sec = horizon_sec
        self.model = None

        if model_path and os.path.exists(model_path):
            try:
                import pickle
                with open(model_path, "rb") as f:
                    self.model = pickle.load(f)
            except Exception:
                self.model = None

    def predict_failure_probability(self, features: ChannelFeatures) -> float:
        """
        Estimates failure probability in [0.0, 1.0].
        A score > 0.5 indicates channel failure is imminent within T seconds.
        """
        # 1. Try ML model inference if present
        if self.model is not None:
            try:
                x = features.to_vector().reshape(1, -1)
                proba = self.model.predict_proba(x)[0][1]
                return float(proba)
            except Exception:
                pass

        # 2. Deterministic Rule-Based Fallback
        # Channel fails if PLR is high, SNR is collapsed, or BER is unacceptable
        failure_score = 0.0

        if features.packet_loss_ratio >= 0.15:
            failure_score += 0.50
        elif features.packet_loss_ratio >= 0.08:
            failure_score += 0.25

        if features.snr_db < 6.0:
            failure_score += 0.35
        elif features.snr_db < 10.0:
            failure_score += 0.15

        if features.ber >= 0.05:
            failure_score += 0.25

        if features.stability < 0.40:
            failure_score += 0.15

        return float(min(1.0, max(0.0, failure_score)))
