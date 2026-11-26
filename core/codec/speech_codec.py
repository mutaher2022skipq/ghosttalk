"""
GhostTalk Voice Codec Architecture: Sub-band Speech Compression and LPC Vocoder
"""
import struct
import numpy as np
from typing import List, Optional, Tuple


class LPCVocoder:
    """
    Linear Predictive Coding (LPC-10) Speech Vocoder.
    Compresses 8000 Hz mono speech down to 7 bytes per 20ms frame (~2.8 kbps).
    Parametrizes human vocal tract into:
    - Pitch period (voiced) or random noise excitation (unvoiced)
    - Energy / gain
    - 6 to 10 reflection coefficients for synthesis filter
    """

    FRAME_SIZE = 160  # 20 ms at 8000 Hz
    ORDER = 8         # 8 LPC prediction coefficients

    @classmethod
    def analyze_frame(cls, frame: np.ndarray) -> bytes:
        """
        Analyzes 160 samples (float32 [-1, 1]) and encodes into 7 bytes.
        """
        if len(frame) < cls.FRAME_SIZE:
            frame = np.pad(frame, (0, cls.FRAME_SIZE - len(frame)))
        else:
            frame = frame[: cls.FRAME_SIZE]

        # 1. Energy
        rms = float(np.sqrt(np.mean(frame ** 2)))
        gain_byte = min(255, int(rms * 1000))

        if gain_byte < 5:
            # Silence frame (1 byte flag + 6 zeros)
            return bytes([0] * 7)

        # 2. Autocorrelation for pitch and LPC
        # Hammed window
        windowed = frame * np.hamming(len(frame))
        r = np.correlate(windowed, windowed, mode="full")[len(windowed) - 1 :]
        r0 = r[0] if r[0] > 1e-6 else 1e-6

        # Voicing and Pitch estimation (search lag 20 to 80 -> 100 Hz to 400 Hz)
        pitch_search = r[20:80]
        max_idx = int(np.argmax(pitch_search)) + 20
        max_val = r[max_idx]

        voiced = bool(max_val > 0.3 * r0)
        pitch_byte = max_idx if voiced else 0

        # 3. Levinson-Durbin recursion for LPC coefficients
        a = np.zeros(cls.ORDER + 1, dtype=np.float64)
        k = np.zeros(cls.ORDER, dtype=np.float64)
        a[0] = 1.0
        e = r0

        for i in range(1, cls.ORDER + 1):
            s = np.dot(a[:i], r[i:0:-1])
            if abs(e) < 1e-12:
                break
            ki = -s / e
            if abs(ki) >= 1.0:
                ki = 0.99 if ki > 0 else -0.99
            k[i - 1] = ki
            a_prev = a[:i].copy()
            a[1:i] = a_prev[1:i] + ki * a_prev[i - 1 : 0 : -1]
            a[i] = ki
            e *= (1.0 - ki * ki)

        # Quantize 5 reflection coefficients into 5 bytes (values [-1, 1] -> [0, 255])
        k_bytes = [min(255, max(0, int((ki + 1.0) * 127.5))) for ki in k[:5]]
        while len(k_bytes) < 5:
            k_bytes.append(128)

        # Total 7 bytes: [gain_byte, pitch_byte, k0, k1, k2, k3, k4]
        return bytes([gain_byte, pitch_byte] + k_bytes)

    @classmethod
    def synthesize_frame(cls, encoded: bytes) -> np.ndarray:
        """
        Synthesizes 160 audio samples (float32 [-1, 1]) from 7 encoded bytes.
        """
        if len(encoded) < 7:
            return np.zeros(cls.FRAME_SIZE, dtype=np.float32)

        gain = encoded[0] / 1000.0
        pitch = encoded[1]

        if gain < 0.005:
            return np.zeros(cls.FRAME_SIZE, dtype=np.float32)

        # Reconstruct reflection coefficients
        k = [(b / 127.5) - 1.0 for b in encoded[2:7]]

        # Convert reflection coefficients back to LPC filter polynomial 'a'
        a = [1.0]
        for ki in k:
            a_prev = list(a)
            a = [1.0] + [a_prev[i] + ki * a_prev[len(a_prev) - i] for i in range(1, len(a_prev))] + [ki]

        # Excitation signal
        if pitch > 0:
            # Voiced: impulse train with period 'pitch'
            excitation = np.zeros(cls.FRAME_SIZE, dtype=np.float64)
            for p in range(0, cls.FRAME_SIZE, max(15, pitch)):
                excitation[p] = 1.0
        else:
            # Unvoiced: white noise
            excitation = np.random.uniform(-1.0, 1.0, cls.FRAME_SIZE)

        # Scale excitation
        excitation *= gain

        # All-pole synthesis filter (LPC recursion: y[n] = x[n] - sum(a[k]*y[n-k]))
        synth = np.zeros(cls.FRAME_SIZE, dtype=np.float32)
        order = min(len(a) - 1, 5)
        for n in range(cls.FRAME_SIZE):
            val = excitation[n]
            for k_idx in range(1, order + 1):
                if n - k_idx >= 0:
                    val -= a[k_idx] * synth[n - k_idx]
            synth[n] = np.clip(val, -1.0, 1.0)

        return synth


class IMA_ADPCM:
    """
    Standard IMA-ADPCM 4-bit per sample codec.
    Compresses 16-bit linear PCM audio 4:1 with minimal CPU latency.
    """

    INDEX_TABLE = [
        -1, -1, -1, -1, 2, 4, 6, 8,
        -1, -1, -1, -1, 2, 4, 6, 8,
    ]

    STEP_SIZE_TABLE = [
        7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31,
        34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143,
        157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544,
        598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878,
        2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894,
        6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818,
        18500, 20350, 22385, 24623, 27086, 29794, 32767,
    ]

    @classmethod
    def encode(cls, pcm_samples: np.ndarray) -> bytes:
        """
        Compresses int16 PCM samples to 4-bit ADPCM nibbles (2 samples per byte).
        """
        if pcm_samples.dtype != np.int16:
            pcm_samples = (np.clip(pcm_samples, -1.0, 1.0) * 32767).astype(np.int16)

        valprev = 0
        index = 0
        out = bytearray()
        high_nibble = None

        for sample in pcm_samples:
            step = cls.STEP_SIZE_TABLE[index]
            diff = int(sample) - valprev
            sign = 0
            if diff < 0:
                sign = 8
                diff = -diff

            delta = 0
            vpdiff = step >> 3
            if diff >= step:
                delta |= 4
                diff -= step
                vpdiff += step
            step >>= 1
            if diff >= step:
                delta |= 2
                diff -= step
                vpdiff += step
            step >>= 1
            if diff >= step:
                delta |= 1
                vpdiff += step

            if sign:
                valprev -= vpdiff
            else:
                valprev += vpdiff

            valprev = max(-32768, min(32767, valprev))
            delta |= sign

            index += cls.INDEX_TABLE[delta & 7]
            index = max(0, min(88, index))

            if high_nibble is None:
                high_nibble = delta
            else:
                out.append((high_nibble << 4) | (delta & 0x0F))
                high_nibble = None

        if high_nibble is not None:
            out.append(high_nibble << 4)

        return bytes(out)

    @classmethod
    def decode(cls, adpcm_bytes: bytes) -> np.ndarray:
        """
        Decodes 4-bit ADPCM bytes to int16 PCM samples.
        """
        samples: List[int] = []
        valprev = 0
        index = 0

        for b in adpcm_bytes:
            for delta in [(b >> 4) & 0x0F, b & 0x0F]:
                step = cls.STEP_SIZE_TABLE[index]
                sign = delta & 8
                code = delta & 7

                vpdiff = step >> 3
                if code & 4:
                    vpdiff += step
                if code & 2:
                    vpdiff += step >> 1
                if code & 1:
                    vpdiff += step >> 2

                if sign:
                    valprev -= vpdiff
                else:
                    valprev += vpdiff

                valprev = max(-32768, min(32767, valprev))
                index += cls.INDEX_TABLE[code]
                index = max(0, min(88, index))
                samples.append(valprev)

        return np.array(samples, dtype=np.int16)
