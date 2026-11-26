"""
Speech Audio Decoder
"""
import numpy as np
from .speech_codec import IMA_ADPCM, LPCVocoder


class VoiceDecoder:
    """Decodes compressed voice frames back into PCM audio samples."""

    @staticmethod
    def decode_adpcm(adpcm_bytes: bytes) -> np.ndarray:
        return IMA_ADPCM.decode(adpcm_bytes)

    @staticmethod
    def decode_lpc(lpc_bytes: bytes) -> np.ndarray:
        return LPCVocoder.synthesize_frame(lpc_bytes)
