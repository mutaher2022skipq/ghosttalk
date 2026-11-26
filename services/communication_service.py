"""
Unified Communication Service
"""
import logging
import os
import random
import threading
from typing import Callable, List, Optional
import numpy as np

from core.codec import lpc_voice
from communication.voice_message import MAX_MESSAGE_SECONDS

from app.config import DEFAULT_SAMPLE_RATE, DEFAULT_SYMBOL_RATE, DEFAULT_FREQ_MARK, DEFAULT_FREQ_SPACE
from core.audio.audio_manager import AudioManager
from core.channel.acoustic_channel import AcousticChannel
from core.crypto.identity import DeviceIdentity
from core.crypto.session_cipher import SessionCipher
from communication.pairing import PairingManager
from communication.reconnect import ReconnectManager
from communication.session import CommunicationSession
from storage.known_devices import KnownDeviceStore
from communication.floor_control import FloorState
from .diagnostics_service import DiagnosticsService
from storage.settings import AppSettings, SettingsStorage

logger = logging.getLogger("GhostTalk.CommunicationService")


class CommunicationService:
    """
    Coordinates hardware audio, acoustic modem channels, cryptographic handshakes,
    and active walkie-talkie sessions.
    """

    def __init__(self, settings: Optional[AppSettings] = None) -> None:
        self.settings = settings or SettingsStorage.load()

        # Initialize Device Identity
        if self.settings.private_key_hex:
            try:
                priv = bytes.fromhex(self.settings.private_key_hex)
                self.identity = DeviceIdentity.from_bytes(priv)
            except Exception:
                self.identity = DeviceIdentity()
        else:
            self.identity = DeviceIdentity()
            self.settings.private_key_hex = self.identity.private_bytes.hex()
            SettingsStorage.save(self.settings)

        # Initialize Audio Manager & Acoustic Channel
        self.audio_manager = AudioManager(
            sample_rate=self.settings.sample_rate,
            volume_limit=self.settings.volume_limit,
            input_device_id=self.settings.input_device_id,
            output_device_id=self.settings.output_device_id,
        )

        self.acoustic_channel = AcousticChannel(
            audio_manager=self.audio_manager,
            sample_rate=self.settings.sample_rate,
            symbol_rate=self.settings.symbol_rate,
            freq_mark=self.settings.freq_mark,
            freq_space=self.settings.freq_space,
        )

        # Diagnostics
        self.diagnostics = DiagnosticsService(
            sample_rate=self.settings.sample_rate,
            buffer_size=self.audio_manager.buffer_size,
        )
        self.audio_manager.capture.add_callback(self.diagnostics.feed_samples)

        # Pairing
        self.pairing = PairingManager(identity=self.identity, channel=self.acoustic_channel)
        self.pairing.on_pairing_completed = self._on_paired

        # Remembered devices: reconnect without comparing codes again
        self.known_devices = KnownDeviceStore()
        self.reconnect = ReconnectManager(
            local_id=lambda: self.local_sender_id,
            store=self.known_devices,
            channel=self.acoustic_channel,
        )
        self.reconnect.on_connected = self._on_reconnected

        # Active Session
        self.active_session: Optional[CommunicationSession] = None

        # Hook Channel packet receiver
        self.acoustic_channel.set_packet_callback(self._on_incoming_packet)

        # UI Event Callbacks
        self.on_session_started: Optional[Callable[[int], None]] = None
        self.on_session_ended: Optional[Callable[[], None]] = None

        # Push-to-talk recording buffer (filled from the capture thread)
        self._rec_lock = threading.Lock()
        self._recording = False
        self._rec_chunks: List[np.ndarray] = []
        self._rec_samples = 0
        self.audio_manager.capture.add_callback(self._on_capture_for_recording)

    # ------------------------------------------------------------------
    # Push-to-talk recording / voice playback
    # ------------------------------------------------------------------

    @property
    def max_recording_samples(self) -> int:
        return int(MAX_MESSAGE_SECONDS * self.settings.sample_rate)

    def _on_capture_for_recording(self, samples: np.ndarray) -> None:
        with self._rec_lock:
            if not self._recording or self._rec_samples >= self.max_recording_samples:
                return
            chunk = samples[: self.max_recording_samples - self._rec_samples].copy()
            self._rec_chunks.append(chunk)
            self._rec_samples += len(chunk)

    def start_voice_recording(self) -> None:
        with self._rec_lock:
            self._rec_chunks = []
            self._rec_samples = 0
            self._recording = True

    def stop_voice_recording(self) -> np.ndarray:
        with self._rec_lock:
            self._recording = False
            chunks, self._rec_chunks = self._rec_chunks, []
            self._rec_samples = 0
        return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)

    @property
    def recorded_seconds(self) -> float:
        with self._rec_lock:
            return self._rec_samples / float(self.settings.sample_rate)

    def play_voice_message(self, pcm8k: np.ndarray) -> None:
        """Plays a decoded voice message (8 kHz) through the speaker, normalized."""
        pcm = lpc_voice.from_8k(pcm8k, self.settings.sample_rate)
        peak = float(np.max(np.abs(pcm))) if len(pcm) else 0.0
        if peak > 1e-4:
            pcm = pcm * (0.9 / peak)
        self.audio_manager.play_sound(pcm.astype(np.float32), blocking=False)

    def _on_incoming_packet(self, packet):
        # Forward to pairing manager if handshake packet
        from core.protocol.message_types import MessageType
        if packet.msg_type in (MessageType.PAIR_REQUEST, MessageType.PAIR_ACCEPT):
            self.pairing.handle_packet(packet)
        elif packet.msg_type in (MessageType.RECONNECT_REQUEST, MessageType.RECONNECT_ACCEPT):
            self.reconnect.handle_packet(packet, self.acoustic_channel.last_rx_voice_mode)
        elif self.active_session and packet.session_id == self.active_session.session_id:
            self.active_session.handle_incoming_packet(packet)

    @property
    def local_sender_id(self) -> int:
        return int(self.identity.fingerprint.replace("-", "")[:4], 16)

    def _on_paired(self, session_id: int, cipher: SessionCipher) -> None:
        logger.info(f"Pairing complete! Activating session {session_id:08X}")
        # The user has confirmed the SAS code: remember this device for next time
        pk = self.pairing.key_exchange.pairing_key if self.pairing.key_exchange else None
        if pk and self.pairing.peer_sender_id:
            self.known_devices.remember(self.pairing.peer_sender_id, pk)
            logger.info(f"Device {self.pairing.peer_sender_id:04X} remembered for quick reconnect.")
        self._start_session(session_id, cipher)

    def _on_reconnected(self, session_id: int, cipher: SessionCipher, peer_id: int) -> None:
        logger.info(f"Reconnected to remembered device {peer_id:04X}; session {session_id:08X}")
        self._start_session(session_id, cipher)

    def _start_session(self, session_id: int, cipher: SessionCipher) -> None:
        if self.active_session and self.active_session.session_id == session_id:
            return
        if self.active_session:
            self.active_session.close()
        self.active_session = CommunicationSession(
            session_id=session_id,
            local_sender_id=self.local_sender_id,
            channel=self.acoustic_channel,
            cipher=cipher,
        )
        # CommunicationSession hooks the channel directly; route through the service
        # again so late pairing packets (repeated beacons) still get answered.
        self.acoustic_channel.set_packet_callback(self._on_incoming_packet)
        if self.on_session_started:
            self.on_session_started(session_id)

    def create_session(self) -> int:
        """User hosts a new session: generates 32-bit ID and starts listening."""
        session_id = random.randint(0x10000000, 0xEFFFFFFF)
        self.reconnect.reset()
        self.acoustic_channel.start_listening()
        self.pairing.start_host_pairing(session_id)
        return session_id

    def join_session(self) -> None:
        """User joins: listens for a new pairing beacon OR a remembered device calling."""
        self.pairing.start_client_pairing()
        self.reconnect.listen()
        self.acoustic_channel.start_listening()

    def connect_known_device(self, peer_id: int) -> bool:
        """Calls a remembered device (the other device must press LISTEN & JOIN)."""
        self.pairing.reset()
        self.acoustic_channel.start_listening()
        return self.reconnect.connect(peer_id)

    def forget_device(self, peer_id: int) -> None:
        self.known_devices.forget(peer_id)

    def leave_session(self) -> None:
        """Disconnects active session."""
        self.stop_voice_recording()
        if self.active_session:
            self.active_session.close()
            self.active_session = None
        self.pairing.reset()
        self.reconnect.reset()
        self.acoustic_channel.stop_listening()
        if self.on_session_ended:
            self.on_session_ended()
