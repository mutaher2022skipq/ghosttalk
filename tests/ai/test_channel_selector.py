"""
Unit tests for AI AdaptiveChannelSelector and ChannelFeatures.
"""
import pytest
from ai.feature_extraction import ChannelFeatures
from ai.channel.channel_selector import AdaptiveChannelSelector


def _make_features(snr: float, ber: float, plr: float, latency: float, stability: float) -> ChannelFeatures:
    return ChannelFeatures(
        snr_db=snr,
        ber=ber,
        packet_loss_ratio=plr,
        latency_ms=latency,
        jitter_ms=5.0,
        stability=stability,
    )


def test_good_channel_scores_above_half():
    sel = AdaptiveChannelSelector()
    features = _make_features(snr=30.0, ber=0.01, plr=0.01, latency=50.0, stability=0.95)
    score = sel.compute_quality_score(features)
    assert score > 0.5


def test_bad_channel_scores_below_half():
    sel = AdaptiveChannelSelector()
    features = _make_features(snr=2.0, ber=0.4, plr=0.5, latency=450.0, stability=0.1)
    score = sel.compute_quality_score(features)
    assert score < 0.5


def test_selector_picks_acoustic_when_optical_not_provided():
    sel = AdaptiveChannelSelector()
    good_acoustic = _make_features(snr=25.0, ber=0.02, plr=0.02, latency=80.0, stability=0.9)
    result = sel.select_best_channel(good_acoustic, optical_features=None)
    assert result == "Acoustic"


def test_selector_picks_acoustic_over_bad_optical():
    sel = AdaptiveChannelSelector()
    good = _make_features(snr=25.0, ber=0.02, plr=0.02, latency=80.0, stability=0.9)
    bad = _make_features(snr=3.0, ber=0.4, plr=0.5, latency=400.0, stability=0.1)
    result = sel.select_best_channel(good, optical_features=bad)
    assert result == "Acoustic"


def test_features_to_vector_length():
    f = _make_features(snr=20.0, ber=0.05, plr=0.05, latency=100.0, stability=0.8)
    vec = f.to_vector()
    assert len(vec) == 6
