"""
Acoustic Device Discovery and Secure Pairing Coordinator
"""
import logging
import threading
from typing import Callable, Optional

from core.crypto.handshake import KeyExchange
from core.crypto.identity import DeviceIdentity
from core.crypto.session_cipher import SessionCipher
from core.protocol.message_types import MessageType
from core.protocol.packet import Packet
from core.channel.base import PhysicalChannel

logger = logging.getLogger("GhostTalk.Pairing")

# A pairing frame is ~4.4 s on air and the reply is another ~4.4 s, so the host
# waits long enough for a full reply before it repeats the beacon.
BEACON_INTERVAL_S = 11.0
MAX_BEACONS = 12  # ~2 minutes of discovery


class PairingManager:
    """
    Coordinates acoustic discovery beacons and X25519 authenticated key exchange.

    Flow (same on desktop and Android):
      HOST   : sends PAIR_REQUEST(pubkey) every BEACON_INTERVAL_S until a PAIR_ACCEPT arrives
      CLIENT : on PAIR_REQUEST -> derives keys, replies PAIR_ACCEPT(pubkey), shows SAS
      HOST   : on PAIR_ACCEPT  -> derives keys, stops beacon, shows SAS
      BOTH   : users compare the 4-digit SAS and press "Confirm" to enter the session
    """

    def __init__(self, identity: DeviceIdentity, channel: PhysicalChannel) -> None:
        self.identity = identity
        self.channel = channel
        self.key_exchange: Optional[KeyExchange] = None
        self.session_cipher: Optional[SessionCipher] = None
        self.sas_code: str = ""
        self.is_initiator: bool = False
        self.peer_public_key: Optional[bytes] = None
        self.peer_fingerprint: str = ""
        self.peer_sender_id: int = 0
        self.session_id: int = 0

        self._beacon_packet: Optional[Packet] = None
        self._beacon_timer: Optional[threading.Timer] = None
        self._beacons_sent = 0
        self._reply_packet: Optional[Packet] = None

        self.on_pairing_code_generated: Optional[Callable[[str, str], None]] = None  # (sas_code, peer_fp)
        self.on_pairing_completed: Optional[Callable[[int, SessionCipher], None]] = None
        self.on_beacon_sent: Optional[Callable[[int, int], None]] = None  # (count, max)

    @property
    def _local_sender_id(self) -> int:
        return int(self.identity.fingerprint.replace("-", "")[:4], 16)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def reset(self) -> None:
        """Stops any beacon and forgets pairing state (call when leaving a session)."""
        self._stop_beacon()
        self.key_exchange = None
        self.session_cipher = None
        self.sas_code = ""
        self.is_initiator = False
        self.peer_public_key = None
        self.peer_fingerprint = ""
        self.session_id = 0
        self._reply_packet = None

    def start_host_pairing(self, session_id: int) -> None:
        """User A hosts: repeatedly broadcasts PAIR_REQUEST over the acoustic channel."""
        self.reset()
        self.is_initiator = True
        self.session_id = session_id
        self.key_exchange = KeyExchange()

        self._beacon_packet = Packet(
            session_id=self.session_id,
            sender_id=self._local_sender_id,
            seq_num=1,
            msg_type=MessageType.PAIR_REQUEST,
            payload=self.key_exchange.public_bytes,
        )
        self._beacons_sent = 0
        self._send_beacon()

    def start_client_pairing(self) -> None:
        """User B joins: just waits for a PAIR_REQUEST."""
        self.reset()
        self.is_initiator = False

    def _send_beacon(self) -> None:
        if self._beacon_packet is None or self.session_cipher is not None:
            return
        if self._beacons_sent >= MAX_BEACONS:
            logger.warning("No peer answered the discovery beacon; giving up.")
            return
        self._beacons_sent += 1
        logger.info(
            f"Broadcasting PAIR_REQUEST #{self._beacons_sent} (session {self.session_id:08X})..."
        )
        self.channel.transmit(self._beacon_packet)
        if self.on_beacon_sent:
            self.on_beacon_sent(self._beacons_sent, MAX_BEACONS)
        self._beacon_timer = threading.Timer(BEACON_INTERVAL_S, self._send_beacon)
        self._beacon_timer.daemon = True
        self._beacon_timer.start()

    def _stop_beacon(self) -> None:
        if self._beacon_timer is not None:
            self._beacon_timer.cancel()
            self._beacon_timer = None
        self._beacon_packet = None

    # ------------------------------------------------------------------
    # Incoming packets
    # ------------------------------------------------------------------

    def handle_packet(self, packet: Packet) -> None:
        """Processes incoming pairing packets."""
        if packet.msg_type == MessageType.PAIR_REQUEST:
            self._handle_pair_request(packet)
        elif packet.msg_type == MessageType.PAIR_ACCEPT:
            self._handle_pair_accept(packet)

    def _handle_pair_request(self, packet: Packet) -> None:
        if self.is_initiator:
            # We are hosting ourselves; another host's beacon is not for us.
            logger.info("Ignoring PAIR_REQUEST while hosting (both devices pressed Create?).")
            return

        # Repeated beacon from the same host: resend the same answer, keep the same SAS.
        if (
            self._reply_packet is not None
            and packet.session_id == self.session_id
            and packet.payload == self.peer_public_key
        ):
            logger.info("Repeated PAIR_REQUEST; re-sending PAIR_ACCEPT.")
            self.channel.transmit(self._reply_packet)
            return

        logger.info(f"Received PAIR_REQUEST beacon from {packet.sender_id:04X}.")
        self.session_id = packet.session_id
        self.peer_public_key = packet.payload
        self.peer_fingerprint = f"{packet.sender_id:04X}"
        self.peer_sender_id = packet.sender_id

        self.key_exchange = KeyExchange()
        self.session_cipher, self.sas_code = self.key_exchange.derive_session(
            self.peer_public_key, is_initiator=False
        )

        self._reply_packet = Packet(
            session_id=self.session_id,
            sender_id=self._local_sender_id,
            seq_num=2,
            msg_type=MessageType.PAIR_ACCEPT,
            payload=self.key_exchange.public_bytes,
        )
        self.channel.transmit(self._reply_packet)

        if self.on_pairing_code_generated:
            self.on_pairing_code_generated(self.sas_code, self.peer_fingerprint)

    def _handle_pair_accept(self, packet: Packet) -> None:
        if not self.is_initiator or self.key_exchange is None:
            return
        if packet.session_id != self.session_id:
            return
        if self.session_cipher is not None:
            return  # already paired; duplicate accept

        logger.info(f"Received PAIR_ACCEPT from {packet.sender_id:04X}.")
        self._stop_beacon()
        self.peer_public_key = packet.payload
        self.peer_fingerprint = f"{packet.sender_id:04X}"
        self.peer_sender_id = packet.sender_id

        self.session_cipher, self.sas_code = self.key_exchange.derive_session(
            self.peer_public_key, is_initiator=True
        )

        if self.on_pairing_code_generated:
            self.on_pairing_code_generated(self.sas_code, self.peer_fingerprint)

    def confirm_pairing(self) -> None:
        """
        Called when user presses 'Confirm Code'. Finishes handshake and activates cipher.
        """
        if self.session_cipher and self.on_pairing_completed:
            self.on_pairing_completed(self.session_id, self.session_cipher)
