"""
Acoustic Physical Channel Implementation
"""
import logging
import threading
from typing import Optional
import numpy as np

from core.audio.audio_manager import AudioManager
from core.dsp.demodulation import AcousticDemodulator
from core.dsp.modulation import AcousticModulator
from core.dsp.mfsk import MfskDemodulator, MfskModulator
from core.protocol.frame import FrameEncoder
from core.protocol.packet import Packet
from core.protocol.parser import StreamParser
from .base import PhysicalChannel

logger = logging.getLogger("GhostTalk.AcousticChannel")


class AcousticChannel(PhysicalChannel):
    """
    Physical acoustic channel modulating and transmitting over device speaker,
    and receiving/demodulating through device microphone.
    """

    def __init__(
        self,
        audio_manager: AudioManager,
        sample_rate: int = 16000,
        symbol_rate: int = 100,
        freq_mark: float = 1800.0,
        freq_space: float = 2200.0,
    ) -> None:
        super().__init__("Acoustic")
        self.audio_manager = audio_manager
        self.sample_rate = sample_rate
        self.symbol_rate = symbol_rate

        # Modulators produce full-scale audio; the playback stage applies the user's
        # volume limit once. (Previously the limit was applied twice: 0.8 x 0.8 = 0.64.)
        self.modulator = AcousticModulator(
            sample_rate=sample_rate,
            freq_mark=freq_mark,
            freq_space=freq_space,
            symbol_rate=symbol_rate,
            amplitude=1.0,
        )
        # 16-tone "voice mode" modem for voice-message fragments
        self.mfsk_modulator = MfskModulator(sample_rate=sample_rate, amplitude=1.0)
        self.mfsk_demodulator = MfskDemodulator(sample_rate=sample_rate)
        self.demodulator = AcousticDemodulator(
            sample_rate=sample_rate,
            freq_mark=freq_mark,
            freq_space=freq_space,
            symbol_rate=symbol_rate,
        )
        self.parser = StreamParser(on_packet=self._on_packet_extracted)

        # Re-entrant: transmit() may be called from inside the receive callback
        # (e.g. the client answering a PAIR_REQUEST), which already holds this lock.
        self._lock = threading.RLock()
        self.is_transmitting = False
        self.last_rx_voice_mode = False   # modem of the most recently received packet
        self._lvl_chunks = []
        self._lvl_count = 0

        # Hook audio capture
        self.audio_manager.capture.add_callback(self._on_audio_samples)

    def _on_packet_extracted(self, packet: Packet) -> None:
        logger.info(f"Packet received over acoustic channel: {packet.summary()}")
        self._emit_packet(packet)

    def _log_mic_level(self, samples: np.ndarray) -> None:
        """
        Every ~2 s logs what the microphone hears, so pairing problems can be diagnosed:
          - rms ~0.0000            -> mic blocked/muted (Windows privacy setting, wrong device)
          - tone% stays low        -> mic does not hear the other device's beeps
          - tone% high, no frames  -> beeps heard but distorted (noise suppression, distance)
        """
        self._lvl_chunks.append(samples)
        self._lvl_count += len(samples)
        if self._lvl_count < self.sample_rate * 2:
            return
        audio = np.concatenate(self._lvl_chunks)
        self._lvl_chunks, self._lvl_count = [], 0

        rms = float(np.sqrt(np.mean(audio ** 2)))
        peak = float(np.max(np.abs(audio)))
        spectrum = np.abs(np.fft.rfft(audio)) ** 2
        freqs = np.fft.rfftfreq(len(audio), 1.0 / self.sample_rate)
        band = (freqs >= 1600) & (freqs <= 2400)          # mark 1800 Hz / space 2200 Hz
        tone_pct = 100.0 * float(spectrum[band].sum() / (spectrum.sum() + 1e-12))
        state = "own TX, ignored" if self.is_transmitting else "listening"
        logger.info(f"Mic level [{state}]: rms={rms:.4f} peak={peak:.3f} tone-band={tone_pct:.0f}%")

    def _on_audio_samples(self, samples: np.ndarray) -> None:
        if not self.is_listening:
            return

        try:
            self._log_mic_level(samples)
        except Exception:
            pass

        # Do not listen to own transmission to prevent local acoustic feedback
        if self.is_transmitting:
            return

        with self._lock:
            # Both receivers listen all the time: BFSK (pairing, text) and MFSK (voice)
            for voice_mode, demod_fn in (
                (False, self.demodulator.feed_streaming_samples),
                (True, self.mfsk_demodulator.feed),
            ):
                try:
                    raw_bytes = demod_fn(samples)
                    if len(raw_bytes) > 0:
                        # Packet handlers run inside parser.feed and can read this
                        self.last_rx_voice_mode = voice_mode
                        errors_before = self.parser.crc_errors
                        packets = self.parser.feed(raw_bytes)
                        if not packets and self.parser.crc_errors > errors_before:
                            logger.warning(
                                "Received a full frame but it was corrupted (CRC failed). "
                                "Move the devices closer or raise the sender's volume."
                            )
                except Exception as e:
                    logger.error(f"Error in acoustic receiver pipeline: {e}")

    def start_listening(self) -> bool:
        with self._lock:
            self.parser.reset()
            self.is_listening = True
            return self.audio_manager.start_listening()

    def stop_listening(self) -> None:
        with self._lock:
            self.is_listening = False
            self.audio_manager.stop_listening()

    def transmit(self, packet: Packet, blocking: bool = False) -> bool:
        """
        Encodes packet into a frame, modulates into acoustic audio waveform,
        and plays through the speaker.
        """
        audio = np.zeros(0, dtype=np.float32)
        try:
            self.is_transmitting = True
            # Half-duplex: any partially received frame is lost while we talk
            with self._lock:
                self.demodulator.reset_stream()
                self.mfsk_demodulator.reset()
            frame_bytes = FrameEncoder.encode(packet)
            audio = self.modulator.modulate_bytes_bfsk(frame_bytes)

            logger.info(f"Acoustic transmitting {len(frame_bytes)} bytes ({len(audio)} samples, {len(audio)/self.sample_rate:.2f}s)...")
            self.audio_manager.play_sound(audio, blocking=blocking)
            return True
        except Exception as e:
            logger.error(f"Transmission failed: {e}")
            return False
        finally:
            if blocking:
                self.is_transmitting = False
            else:
                # Schedule clearing is_transmitting after audio duration
                duration = len(audio) / self.sample_rate
                timer = threading.Timer(duration + 0.05, self._clear_tx_flag)
                timer.daemon = True
                timer.start()

    def build_copies_audio(self, packet: Packet, copies: int) -> np.ndarray:
        """BFSK audio of the same frame played `copies` times, 0.3 s of silence between."""
        one = self.modulator.modulate_bytes_bfsk(FrameEncoder.encode(packet))
        gap = np.zeros(int(self.sample_rate * 0.3), dtype=np.float32)
        parts = []
        for i in range(max(1, copies)):
            if i:
                parts.append(gap)
            parts.append(one)
        return np.concatenate(parts).astype(np.float32)

    def transmit_copies(self, packet: Packet, copies: int) -> bool:
        """
        Plays the same frame several times as one continuous sound. Text has no ACK,
        so a repeat gives the receiver a second chance if one copy is corrupted.
        """
        try:
            audio = self.build_copies_audio(packet, copies)
            duration = len(audio) / self.sample_rate
            self.is_transmitting = True
            with self._lock:
                self.demodulator.reset_stream()
                self.mfsk_demodulator.reset()
            logger.info(f"Acoustic transmitting {copies} copies of a frame ({duration:.2f}s on air)...")
            self.audio_manager.play_sound(audio, blocking=False)
            timer = threading.Timer(duration + 0.05, self._clear_tx_flag)
            timer.daemon = True
            timer.start()
            return True
        except Exception as e:
            logger.error(f"Transmission failed: {e}")
            self.is_transmitting = False
            return False

    def build_burst_audio(self, packets) -> np.ndarray:
        """MFSK audio for several packets played back to back (each with its own sync)."""
        gap = np.zeros(int(self.sample_rate * 0.03), dtype=np.float32)
        parts = []
        for pkt in packets:
            parts.append(self.mfsk_modulator.modulate_frame(FrameEncoder.encode(pkt)))
            parts.append(gap)
        return np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)

    def transmit_burst(self, packets) -> float:
        """
        Transmits several packets in voice mode (16-tone MFSK) as one continuous sound.
        Returns the on-air duration in seconds (0 on failure). Non-blocking.
        """
        try:
            audio = self.build_burst_audio(packets)
            if len(audio) == 0:
                return 0.0
            duration = len(audio) / self.sample_rate
            self.is_transmitting = True
            with self._lock:
                self.demodulator.reset_stream()
                self.mfsk_demodulator.reset()
            logger.info(f"Voice-mode transmitting {len(packets)} fragments ({duration:.1f}s on air)...")
            self.audio_manager.play_sound(audio, blocking=False)
            timer = threading.Timer(duration + 0.15, self._clear_tx_flag)
            timer.daemon = True
            timer.start()
            return duration
        except Exception as e:
            logger.error(f"Voice transmission failed: {e}")
            self.is_transmitting = False
            return 0.0

    def _clear_tx_flag(self) -> None:
        with self._lock:
            self.demodulator.reset_stream()
            self.mfsk_demodulator.reset()
        self.is_transmitting = False
