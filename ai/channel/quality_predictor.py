"""
Channel Quality Predictor: Estimates Near-Term Channel Health
"""
from ai.feature_extraction import ChannelFeatures
from .channel_selector import AdaptiveChannelSelector


class ChannelQualityPredictor:
    """Estimates near-term communication quality from measured channel features."""

    def __init__(self) -> None:
        self.selector = AdaptiveChannelSelector()

    def predict_quality(self, features: ChannelFeatures) -> float:
        """Returns quality score [0.0, 1.0]."""
        return self.selector.compute_quality_score(features)
