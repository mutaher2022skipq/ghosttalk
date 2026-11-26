"""
Unit tests for Voice Activity Detector.
"""
import numpy as np
import pytest
from core.codec.vad import VoiceActivityDetector


def test_silence_is_not_speech():
    vad = VoiceActivityDetector(sample_rate=8000)
    silence = np.zeros(160, dtype=np.float32)
    assert vad.is_speech(silence) is False


def test_loud_tone_is_speech():
    vad = VoiceActivityDetector(energy_threshold=0.01, sample_rate=8000)
    t = np.linspace(0, 0.02, 160, endpoint=False)
    # 440 Hz tone at amplitude 0.5 — clearly above energy threshold
    tone = (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    assert vad.is_speech(tone) is True


def test_vad_rejects_very_short_frame():
    vad = VoiceActivityDetector(sample_rate=8000)
    tiny = np.zeros(10, dtype=np.float32)
    # Too short to process — should return False, not raise
    assert vad.is_speech(tiny) is False
