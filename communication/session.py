"""
Active Communication Session Manager
"""
import logging
import threading
from collections import OrderedDict
from typing import Callable, List, Optional
import numpy as np

from core.codec import lpc_voice
from core.codec.speech_codec import IMA_ADPCM
from core.crypto.session_cipher import SessionCipher
from core.protocol.message_types import MessageType, PacketFlag
from core.protocol.packet import Packet
from core.channel.base import PhysicalChannel
from .floor_control import FloorControl, FloorState
from .voice_message import (
    MAX_MESSAGE_SECONDS,
    VoiceReassembler,
    split_into_payloads,
    trim_silence,
)

logger = logging.getLogger("GhostTalk.Session")

MIN_VOICE_SECONDS = 0.3  # shorter recordings are treated as an accidental tap
# Frame payload limit is 512 bytes; AES-GCM adds a 16-byte tag.
MAX_TEXT_BYTES = 512 - 16
# Text has no ACK yet, so each text frame is played this many times back to back.
# The receiver keeps the first copy that decrypts and drops the rest as duplicates.
# Must match TEXT_COPIES in the Android CommunicationSession.kt.
TEXT_COPIES = 2
# How many recently accepted (sender, seq) pairs are remembered for duplicate dropping.
_RECENT_RX_LIMIT = 64


class SessionStats:
    def __init__(self) -> None:
        self.packets_sent = 0
        self.packets_received = 0
        self.crc_errors = 0
        self.packet_loss_count = 0
        self.last_seq_received = 0


class CommunicationSession:
    """
    Manages an active two-way offline communication session between paired devices.

    Push-to-talk works as a voice-message walkie-talkie:
      TALK pressed  -> start_talk(): floor = TRANSMITTING, the app records the microphone
      TALK released -> send_voice_message(pcm): GT-LPC8 encode, split into encrypted
                       fragments, transmit them in voice mode (MFSK); floor = SENDING
      receiver      -> reassembles the fragments and calls on_voice_message(pcm8k, ...)
    """

    def __init__(
        self,
        session_id: int,
        local_sender_id: int,
        channel: PhysicalChannel,
        cipher: Optional[SessionCipher] = None,
    ) -> None:
        self.session_id = session_id
        self.local_sender_id = local_sender_id
        self.channel = channel
        self.cipher = cipher

        self.floor_control = FloorControl()
        self.stats = SessionStats()
        self._next_seq = 1
        self._next_voice_id = 0
        # (sender_id, seq_num) of packets already accepted, oldest first
        self._recent_rx: "OrderedDict[tuple, None]" = OrderedDict()

        # Callbacks for UI
        self.on_text_received: Optional[Callable[[str, int], None]] = None  # (text, sender_id)
        self.on_voice_received: Optional[Callable[[np.ndarray], None]] = None  # legacy ADPCM frames
        self.on_peer_floor_changed: Optional[Callable[[FloorState], None]] = None
        # (received_fragments, total_fragments)
        self.on_voice_progress: Optional[Callable[[int, int], None]] = None
        # (pcm at 8 kHz float32, received_fragments, total_fragments)
        self.on_voice_message: Optional[Callable[[np.ndarray, int, int], None]] = None

        self._reassembler = VoiceReassembler(self._on_voice_progress, self._on_voice_complete)

        # Wire channel packet callback
        self.channel.set_packet_callback(self.handle_incoming_packet)

    # ------------------------------------------------------------------
    # Sending
    # ------------------------------------------------------------------

    def _take_seq(self) -> int:
        seq = self._next_seq
        self._next_seq = (self._next_seq + 1) & 0xFFFF or 1
        return seq

    def _make_packet(self, msg_type: MessageType, payload: bytes, flags: PacketFlag) -> Packet:
        seq = self._take_seq()
        if self.cipher:
            payload = self.cipher.encrypt(payload, seq_num=seq)
            flags |= PacketFlag.ENCRYPTED
        return Packet(
            session_id=self.session_id,
            sender_id=self.local_sender_id,
            seq_num=seq,
            msg_type=msg_type,
            flags=flags,
            payload=payload,
        )

    def send_text_message(self, text: str) -> bool:
        """Encodes, optionally encrypts, and transmits a text message."""
        data = text.encode("utf-8")
        if len(data) > MAX_TEXT_BYTES:
            logger.warning(f"Text message too long ({len(data)} bytes, max {MAX_TEXT_BYTES}); not sent.")
            return False
        pkt = self._make_packet(MessageType.TEXT_MESSAGE, data, PacketFlag.NONE)
        self.stats.packets_sent += 1
        logger.info(f"Sending text message ({len(data)} bytes, seq {pkt.seq_num}, {TEXT_COPIES} copies).")
        # Same ciphertext and nonce each time: a retransmission, not a nonce reuse.
        if hasattr(self.channel, "transmit_copies"):
            return self.channel.transmit_copies(pkt, TEXT_COPIES)
        return self.channel.transmit(pkt)

    def start_talk(self) -> bool:
        """TALK pressed: takes the floor. The caller records the microphone until release."""
        return self.floor_control.request_floor()

    def cancel_talk(self) -> None:
        """TALK released without a usable recording."""
        self.floor_control.release_floor()

    def build_voice_packets(self, pcm: np.ndarray, sample_rate: int) -> List[Packet]:
        """Encodes a recording into encrypted VOICE_DATA fragment packets."""
        max_len = int(MAX_MESSAGE_SECONDS * sample_rate)
        frames = lpc_voice.encode(lpc_voice.to_8k(np.asarray(pcm)[:max_len], sample_rate))
        frames = trim_silence(frames)
        if not frames:
            return []
        voice_id = self._next_voice_id
        self._next_voice_id = (self._next_voice_id + 1) & 0xFF
        payloads = split_into_payloads(frames, voice_id)
        packets = []
        for i, payload in enumerate(payloads):
            flags = PacketFlag.COMPRESSED | PacketFlag.IS_FRAGMENT
            if i == len(payloads) - 1:
                flags |= PacketFlag.LAST_FRAGMENT
            packets.append(self._make_packet(MessageType.VOICE_DATA, payload, flags))
        return packets

    def send_voice_message(self, pcm: np.ndarray, sample_rate: int) -> float:
        """
        TALK released: encodes the recording and transmits it in voice mode.
        Returns the on-air duration in seconds (0 if nothing was sent).
        """
        if self.floor_control.state != FloorState.TRANSMITTING:
            return 0.0
        if len(pcm) < MIN_VOICE_SECONDS * sample_rate:
            self.floor_control.release_floor()
            return 0.0
        packets = self.build_voice_packets(pcm, sample_rate)
        if not packets or not hasattr(self.channel, "transmit_burst"):
            logger.info("Voice message was silent; nothing sent.")
            self.floor_control.release_floor()
            return 0.0

        self.floor_control.begin_sending()
        duration = self.channel.transmit_burst(packets)
        if duration <= 0:
            self.floor_control.finish_sending()
            return 0.0
        self.stats.packets_sent += len(packets)
        logger.info(f"Sending voice message: {len(packets)} fragments, {duration:.1f}s on air.")
        timer = threading.Timer(duration + 0.2, self.floor_control.finish_sending)
        timer.daemon = True
        timer.start()
        return duration

    # Kept for API compatibility with older callers
    def stop_talk(self) -> None:
        self.cancel_talk()

    # ------------------------------------------------------------------
    # Receiving
    # ------------------------------------------------------------------

    def _on_voice_progress(self, received: int, total: int) -> None:
        if self.floor_control.state != FloorState.RECEIVING:
            self.floor_control.grant_peer_floor()
            if self.on_peer_floor_changed:
                self.on_peer_floor_changed(FloorState.RECEIVING)
        if self.on_voice_progress:
            self.on_voice_progress(received, total)

    def _on_voice_complete(self, frames, received: int, total: int) -> None:
        self.floor_control.release_peer_floor()
        if self.on_peer_floor_changed:
            self.on_peer_floor_changed(FloorState.IDLE)
        try:
            pcm8k = lpc_voice.decode(frames)
        except Exception as e:
            logger.error(f"Voice decode failed: {e}")
            return
        logger.info(
            f"Voice message received: {len(pcm8k) / lpc_voice.SAMPLE_RATE:.1f}s, "
            f"{received}/{total} fragments."
        )
        if self.on_voice_message:
            self.on_voice_message(pcm8k, received, total)

    def handle_incoming_packet(self, packet: Packet) -> None:
        """Dispatches verified incoming packets from physical channel."""
        if packet.session_id != self.session_id:
            logger.warning(f"Ignored packet for mismatched session {packet.session_id:08X}")
            return

        # Text frames are sent more than once; keep the first copy only.
        rx_key = (packet.sender_id, packet.seq_num)
        if rx_key in self._recent_rx:
            logger.debug(f"Dropped duplicate copy of packet {packet.seq_num}.")
            return

        self.stats.packets_received += 1

        # Track sequence gap
        if self.stats.last_seq_received > 0:
            gap = packet.seq_num - (self.stats.last_seq_received + 1)
            if gap > 0:
                self.stats.packet_loss_count += gap
        self.stats.last_seq_received = packet.seq_num

        # In an encrypted session every packet must be encrypted. The session ID is
        # sent over the air, so anyone nearby could otherwise inject plaintext messages.
        if self.cipher is not None and not packet.is_encrypted:
            logger.warning(f"Dropped unencrypted packet {packet.seq_num} in an encrypted session.")
            return

        # Decrypt payload if encrypted
        payload = packet.payload
        if packet.is_encrypted:
            if not self.cipher:
                logger.error("Encrypted packet received but no session cipher active!")
                return
            try:
                payload = self.cipher.decrypt(payload, seq_num=packet.seq_num)
            except Exception as e:
                logger.error(f"Failed to decrypt packet {packet.seq_num}: {e}")
                self.stats.crc_errors += 1
                return

        # Remember only authenticated packets, so a forged frame cannot block the real one.
        self._recent_rx[rx_key] = None
        while len(self._recent_rx) > _RECENT_RX_LIMIT:
            self._recent_rx.popitem(last=False)

        # Process by message type
        if packet.msg_type == MessageType.TEXT_MESSAGE:
            text = payload.decode("utf-8", errors="replace")
            logger.info(f"Received text message ({len(text)} characters).")
            if self.on_text_received:
                self.on_text_received(text, packet.sender_id)

        elif packet.msg_type == MessageType.TALK_START:
            logger.info("Peer started talking.")
            self.floor_control.grant_peer_floor()
            if self.on_peer_floor_changed:
                self.on_peer_floor_changed(FloorState.RECEIVING)

        elif packet.msg_type == MessageType.VOICE_DATA:
            if packet.flags & PacketFlag.IS_FRAGMENT:
                try:
                    self._reassembler.add(packet.sender_id, payload)
                except ValueError as e:
                    logger.warning(f"Bad voice fragment: {e}")
            else:
                pcm = IMA_ADPCM.decode(payload)
                if self.on_voice_received:
                    self.on_voice_received(pcm)

        elif packet.msg_type == MessageType.TALK_END:
            logger.info("Peer ended talking.")
            self.floor_control.release_peer_floor()
            if self.on_peer_floor_changed:
                self.on_peer_floor_changed(FloorState.IDLE)

    def close(self) -> None:
        self._reassembler.cancel_all()
