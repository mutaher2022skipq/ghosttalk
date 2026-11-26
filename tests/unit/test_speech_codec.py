"""
Unit Tests for Voice and Speech Codecs (LPC and IMA-ADPCM)
"""
import numpy as np
from core.codec.speech_codec import LPCVocoder, IMA_ADPCM


def test_ima_adpcm_compression():
    # Generate 1000 synthetic audio samples (sine wave)
    t = np.linspace(0, 0.1, 1000)
    samples = (np.sin(2 * np.pi * 500 * t) * 20000).astype(np.int16)

    # 4:1 compression: 1000 samples -> 500 bytes
    encoded = IMA_ADPCM.encode(samples)
    assert len(encoded) == 500

    # Reconstruction
    decoded = IMA_ADPCM.decode(encoded)
    assert len(decoded) == len(samples)

    # Correlation between original and decoded should be high (> 0.95)
    correlation = np.corrcoef(samples.astype(float), decoded.astype(float))[0, 1]
    assert correlation > 0.95


def test_lpc_vocoder_frame():
    # 160 samples (20 ms at 8000 Hz)
    t = np.linspace(0, 0.02, 160)
    frame = (np.sin(2 * np.pi * 300 * t) * 0.5).astype(np.float32)

    # Compress into 7 bytes
    encoded_bytes = LPCVocoder.analyze_frame(frame)
    assert len(encoded_bytes) == 7

    # Synthesize back into 160 samples
    synth = LPCVocoder.synthesize_frame(encoded_bytes)
    assert len(synth) == 160
    assert not np.isnan(synth).any()
