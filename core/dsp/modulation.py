"""
Acoustic Digital Modulator: Continuous-Phase FSK with Pulse Shaping
"""
import numpy as np
from typing import List, Optional, Tuple, Union

from .synchronization import BARKER_13_BITS


class AcousticModulator:
    """
    Modulates digital byte frames into acoustic audio waveforms using CPFSK (Continuous-Phase FSK)
    or 4-FSK with smooth Hann/raised-cosine windowing.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        freq_mark: float = 1800.0,
        freq_space: float = 2200.0,
        freq_pilot: float = 1400.0,
        symbol_rate: int = 100,  # Symbols per second (baud)
        amplitude: float = 0.5,   # Safe volume level [0.0, 1.0]
    ) -> None:
        self.sample_rate = sample_rate
        self.freq_mark = freq_mark
        self.freq_space = freq_space
        self.freq_pilot = freq_pilot
        self.symbol_rate = symbol_rate
        self.samples_per_symbol = int(sample_rate / symbol_rate)
        # Full scale is allowed; the playback stage applies the user's volume limit.
        self.amplitude = min(max(amplitude, 0.05), 1.0)

        # 4-FSK frequencies: 2 bits per symbol
        self.mfsk_freqs = [1400.0, 1700.0, 2000.0, 2300.0]

    def _generate_tone(self, freq: float, num_samples: int, start_phase: float = 0.0) -> Tuple[np.ndarray, float]:
        """Generates continuous sine wave and returns (samples, end_phase)."""
        t = np.arange(num_samples) / self.sample_rate
        phase = start_phase + 2.0 * np.pi * freq * t
        tone = np.sin(phase)
        end_phase = float((start_phase + 2.0 * np.pi * freq * (num_samples / self.sample_rate)) % (2.0 * np.pi))
        return tone, end_phase

    def modulate_bytes_bfsk(self, data: bytes, include_preamble: bool = True) -> np.ndarray:
        """
        Modulates a sequence of bytes using Binary FSK with continuous phase and preamble.
        Bit 1 -> freq_mark, Bit 0 -> freq_space.
        """
        bits: List[int] = []

        if include_preamble:
            # 1. Pilot tone (lead-in for AGC and timing lock) - 40ms
            pilot_samples = int(self.sample_rate * 0.04)
            pilot_wave, current_phase = self._generate_tone(self.freq_pilot, pilot_samples, 0.0)
            # Apply fade in
            fade_in = np.linspace(0, 1, min(len(pilot_wave), 200))
            pilot_wave[: len(fade_in)] *= fade_in
            waveforms = [pilot_wave]

            # 2. Add 13-bit Barker synchronization code
            bits.extend(BARKER_13_BITS)
        else:
            current_phase = 0.0
            waveforms = []

        # Convert payload bytes to bits (MSB first)
        for byte in data:
            for shift in range(7, -1, -1):
                bits.append((byte >> shift) & 1)

        # Generate Continuous-Phase FSK for each bit
        # Pulse window (raised cosine taper at edges to avoid clicks)
        t_sym = np.arange(self.samples_per_symbol) / self.sample_rate
        pulse_window = np.ones(self.samples_per_symbol, dtype=np.float32)
        edge_len = max(2, int(self.samples_per_symbol * 0.1))
        taper = 0.5 * (1.0 - np.cos(np.pi * np.arange(edge_len) / edge_len))
        pulse_window[:edge_len] = taper
        pulse_window[-edge_len:] = taper[::-1]

        for bit in bits:
            freq = self.freq_mark if bit == 1 else self.freq_space
            phase = current_phase + 2.0 * np.pi * freq * t_sym
            symbol_wave = np.sin(phase) * pulse_window
            current_phase = float((current_phase + 2.0 * np.pi * freq * (self.samples_per_symbol / self.sample_rate)) % (2.0 * np.pi))
            waveforms.append(symbol_wave)

        if include_preamble:
            # Trailing silence (20ms) to allow channel reverberation to settle
            silence_samples = int(self.sample_rate * 0.02)
            waveforms.append(np.zeros(silence_samples, dtype=np.float32))

        audio = np.concatenate(waveforms) * self.amplitude
        return audio.astype(np.float32)

    def modulate_bytes_4fsk(self, data: bytes, include_preamble: bool = True) -> np.ndarray:
        """
        Modulates bytes into 4-FSK symbols (2 bits per symbol).
        Doubles the effective data throughput.
        """
        symbols: List[int] = []

        if include_preamble:
            pilot_samples = int(self.sample_rate * 0.04)
            pilot_wave, current_phase = self._generate_tone(self.freq_pilot, pilot_samples, 0.0)
            waveforms = [pilot_wave]
            # Convert Barker bits to 2-bit symbols
            barker = BARKER_13_BITS + [0]  # pad to even
            for i in range(0, len(barker), 2):
                sym = (barker[i] << 1) | barker[i + 1]
                symbols.append(sym)
        else:
            current_phase = 0.0
            waveforms = []

        for b in data:
            symbols.append((b >> 6) & 0x03)
            symbols.append((b >> 4) & 0x03)
            symbols.append((b >> 2) & 0x03)
            symbols.append(b & 0x03)

        t_sym = np.arange(self.samples_per_symbol) / self.sample_rate
        for sym in symbols:
            freq = self.mfsk_freqs[sym]
            phase = current_phase + 2.0 * np.pi * freq * t_sym
            waveforms.append(np.sin(phase))
            current_phase = float((current_phase + 2.0 * np.pi * freq * (self.samples_per_symbol / self.sample_rate)) % (2.0 * np.pi))

        audio = np.concatenate(waveforms) * self.amplitude
        return audio.astype(np.float32)
