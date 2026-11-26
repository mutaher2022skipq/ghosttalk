"""
Speech Audio Encoder
"""
import numpy as np
from .speech_codec import IMA_ADPCM, LPCVocoder


class VoiceEncoder:
    """Encodes raw PCM speech into compressed bitstreams."""

    @staticmethod
    def encode_adpcm(samples: np.ndarray) -> bytes:
        return IMA_ADPCM.encode(samples)

    @staticmethod
    def encode_lpc(samples: np.ndarray) -> bytes:
        return LPCVocoder.analyze_frame(samples)
