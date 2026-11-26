"""
Reconnect to a remembered device without comparing codes again.
Same protocol on Android (communication/ReconnectManager.kt).

After a first pairing with a verified SAS code, both devices keep a 32-byte pairing
key PK (see core/crypto/handshake.py). Reconnecting is two small messages:

  initiator I (pressed CONNECT)              responder R (pressed LISTEN & JOIN)
  RECONNECT_REQUEST  session=sid, sender=I
     payload = R_id(2) || nI(6) || tagI(8)   ---->
                                             checks tagI with PK  (proves I knows PK)
                                       <---- RECONNECT_ACCEPT  session=sid, sender=R
                                             payload = nR(6) || tagR(8)
  checks tagR with PK (proves R knows PK)

  tagI = HMAC-SHA256(PK, "GT-RQ" || sid(4) || I(2) || R(2) || nI)[0:8]
  tagR = HMAC-SHA256(PK, "GT-AC" || sid(4) || I(2) || R(2) || nI || nR)[0:8]
  keys = HKDF-SHA256(PK, salt="GhostTalk-Reconnect-Salt",
                     info="GT-RK" || sid || I || R || nI || nR, 72 bytes)
         -> directional keys, I = initiator (see core/crypto/keys.py)

Both random nonces feed the session keys, so every session gets new keys even
with the same PK, and a recorded old exchange cannot be replayed into a session.

Retries alternate voice mode (fast, ~0.6 s on air) and text mode (robust, ~3 s).
The responder answers in the same mode it heard the request in.
"""
import hmac
import logging
import os
import random
import struct
import threading
from typing import Callable, Dict, Optional, Tuple

from core.crypto.keys import DIRECTIONAL_OKM_LEN, directional_cipher, hkdf_sha256, hmac_sha256
from core.crypto.session_cipher import SessionCipher
from core.protocol.message_types import MessageType
from core.protocol.packet import Packet
from storage.known_devices import KnownDeviceStore

logger = logging.getLogger("GhostTalk.Reconnect")

NONCE_LEN = 6
TAG_LEN = 8
REQUEST_LEN = 2 + NONCE_LEN + TAG_LEN   # 16
ACCEPT_LEN = NONCE_LEN + TAG_LEN        # 14
RECONNECT_SALT = b"GhostTalk-Reconnect-Salt"
MAX_ATTEMPTS = 8
WAIT_AFTER_VOICE_MODE_S = 4.0   # request + reply in voice mode take ~1.5 s
WAIT_AFTER_TEXT_MODE_S = 9.0    # request + reply in text mode take ~6 s


def _ids(sid: int, initiator: int, responder: int) -> bytes:
    return struct.pack(">IHH", sid & 0xFFFFFFFF, initiator & 0xFFFF, responder & 0xFFFF)


def request_tag(pk: bytes, sid: int, initiator: int, responder: int, n_i: bytes) -> bytes:
    return hmac_sha256(pk, b"GT-RQ" + _ids(sid, initiator, responder) + n_i)[:TAG_LEN]


def accept_tag(pk: bytes, sid: int, initiator: int, responder: int, n_i: bytes, n_r: bytes) -> bytes:
    return hmac_sha256(pk, b"GT-AC" + _ids(sid, initiator, responder) + n_i + n_r)[:TAG_LEN]


def session_cipher(pk: bytes, sid: int, initiator: int, responder: int,
                   n_i: bytes, n_r: bytes, is_initiator: bool) -> SessionCipher:
    info = b"GT-RK" + _ids(sid, initiator, responder) + n_i + n_r
    return directional_cipher(hkdf_sha256(pk, RECONNECT_SALT, info, DIRECTIONAL_OKM_LEN), is_initiator)


class ReconnectManager:
    """
    Callbacks:
      on_status(text)                                   progress for the UI
      on_connected(session_id, cipher, peer_id)         session keys ready
      on_failed(text)                                   initiator gave up
    """

    def __init__(self, local_id: Callable[[], int], store: KnownDeviceStore, channel) -> None:
        self._local_id = local_id
        self._store = store
        self._channel = channel
        self._lock = threading.RLock()

        self.on_status: Optional[Callable[[str], None]] = None
        self.on_connected: Optional[Callable[[int, SessionCipher, int], None]] = None
        self.on_failed: Optional[Callable[[str], None]] = None

        # Initiator state
        self._target: Optional[int] = None
        self._sid = 0
        self._n_i = b""
        self._request: Optional[Packet] = None
        self._attempt = 0
        self._timer: Optional[threading.Timer] = None
        # Responder state
        self._listening = False
        self._answered: Dict[Tuple[int, bytes], Packet] = {}

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def reset(self) -> None:
        with self._lock:
            self._cancel_timer()
            self._target = None
            self._request = None
            self._listening = False
            self._answered.clear()

    def listen(self) -> None:
        """Responder: accept reconnect requests from remembered devices."""
        with self._lock:
            self._cancel_timer()
            self._target = None
            self._listening = True

    def connect(self, peer_id: int) -> bool:
        """Initiator: start calling a remembered device. Returns False if unknown."""
        dev = self._store.get(peer_id)
        if dev is None:
            return False
        with self._lock:
            self.reset()
            self._target = peer_id
            self._sid = random.randint(0x10000000, 0xEFFFFFFF)
            self._n_i = os.urandom(NONCE_LEN)
            me = self._local_id()
            payload = (
                struct.pack(">H", peer_id)
                + self._n_i
                + request_tag(dev.pairing_key, self._sid, me, peer_id, self._n_i)
            )
            self._request = Packet(
                session_id=self._sid, sender_id=me, seq_num=1,
                msg_type=MessageType.RECONNECT_REQUEST, payload=payload,
            )
            self._attempt = 0
        self._send_attempt()
        return True

    @property
    def calling(self) -> Optional[int]:
        return self._target

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _send(self, packet: Packet, voice_mode: bool) -> None:
        if voice_mode and hasattr(self._channel, "transmit_burst"):
            self._channel.transmit_burst([packet])
        else:
            self._channel.transmit(packet)

    def _send_attempt(self) -> None:
        with self._lock:
            if self._request is None:
                return
            if self._attempt >= MAX_ATTEMPTS:
                peer = self._target
                self._request = None
                self._target = None
                msg = (f"Device {peer:04X} did not answer. On that device press LISTEN & JOIN, "
                       "keep the devices close, then try again.")
                logger.warning(msg)
                if self.on_failed:
                    self.on_failed(msg)
                return
            self._attempt += 1
            voice_mode = self._attempt % 2 == 1   # odd attempts: fast voice mode
            wait = WAIT_AFTER_VOICE_MODE_S if voice_mode else WAIT_AFTER_TEXT_MODE_S
            request, attempt, target = self._request, self._attempt, self._target
            self._timer = threading.Timer(wait, self._send_attempt)
            self._timer.daemon = True
            self._timer.start()
        mode = "voice mode" if voice_mode else "text mode"
        logger.info(f"RECONNECT_REQUEST #{attempt} to {target:04X} ({mode}).")
        if self.on_status:
            self.on_status(f"Calling device {target:04X}… attempt {attempt}/{MAX_ATTEMPTS} ({mode})")
        self._send(request, voice_mode)

    # ------------------------------------------------------------------
    # Incoming packets
    # ------------------------------------------------------------------

    def handle_packet(self, packet: Packet, voice_mode: bool = False) -> None:
        if packet.msg_type == MessageType.RECONNECT_REQUEST:
            self._handle_request(packet, voice_mode)
        elif packet.msg_type == MessageType.RECONNECT_ACCEPT:
            self._handle_accept(packet)

    def _handle_request(self, packet: Packet, voice_mode: bool) -> None:
        if len(packet.payload) != REQUEST_LEN:
            return
        me = self._local_id()
        (target,) = struct.unpack(">H", packet.payload[:2])
        n_i = packet.payload[2 : 2 + NONCE_LEN]
        tag = packet.payload[2 + NONCE_LEN :]
        if target != me:
            return
        key = (packet.session_id, n_i)
        with self._lock:
            repeat = self._answered.get(key)
            if repeat is not None:
                logger.info("Repeated RECONNECT_REQUEST; re-sending RECONNECT_ACCEPT.")
                self._send(repeat, voice_mode)
                return
            if self._target is not None or not self._listening:
                return  # we are calling someone ourselves, or not in join mode

        dev = self._store.get(packet.sender_id)
        if dev is None:
            msg = (f"Device {packet.sender_id:04X} wants to reconnect but is not remembered here. "
                   "Pair the devices again (CREATE + LISTEN & JOIN).")
            logger.warning(msg)
            if self.on_status:
                self.on_status(msg)
            return
        if not hmac.compare_digest(tag, request_tag(dev.pairing_key, packet.session_id, packet.sender_id, me, n_i)):
            logger.warning(f"RECONNECT_REQUEST from {packet.sender_id:04X} failed authentication; ignored.")
            return

        n_r = os.urandom(NONCE_LEN)
        accept = Packet(
            session_id=packet.session_id, sender_id=me, seq_num=2,
            msg_type=MessageType.RECONNECT_ACCEPT,
            payload=n_r + accept_tag(dev.pairing_key, packet.session_id, packet.sender_id, me, n_i, n_r),
        )
        cipher = session_cipher(dev.pairing_key, packet.session_id, packet.sender_id, me, n_i, n_r, False)
        with self._lock:
            self._answered[key] = accept
            self._listening = False
        logger.info(f"Remembered device {packet.sender_id:04X} authenticated; accepting.")
        self._send(accept, voice_mode)
        self._store.touch(packet.sender_id)
        if self.on_connected:
            self.on_connected(packet.session_id, cipher, packet.sender_id)

    def _handle_accept(self, packet: Packet) -> None:
        with self._lock:
            if self._request is None or packet.session_id != self._sid or packet.sender_id != self._target:
                return
            if len(packet.payload) != ACCEPT_LEN:
                return
            dev = self._store.get(self._target)
            if dev is None:
                return
            me = self._local_id()
            n_r, tag = packet.payload[:NONCE_LEN], packet.payload[NONCE_LEN:]
            expected = accept_tag(dev.pairing_key, self._sid, me, self._target, self._n_i, n_r)
            if not hmac.compare_digest(tag, expected):
                logger.warning("RECONNECT_ACCEPT failed authentication; ignored.")
                return
            cipher = session_cipher(dev.pairing_key, self._sid, me, self._target, self._n_i, n_r, True)
            sid, peer = self._sid, self._target
            self._cancel_timer()
            self._request = None
            self._target = None
        logger.info(f"Reconnected to {peer:04X} (session {sid:08X}).")
        self._store.touch(peer)
        if self.on_connected:
            self.on_connected(sid, cipher, peer)
