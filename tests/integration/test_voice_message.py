"""
End-to-end push-to-talk voice message: record -> encode -> encrypt -> MFSK audio ->
receive -> decrypt -> reassemble -> decode, between two paired sessions.
"""
import threading

import numpy as np
from scipy.signal import lfilter

from communication.floor_control import FloorState
from communication.session import CommunicationSession
from communication.voice_message import FRAMES_PER_FRAGMENT, VoiceReassembler, split_into_payloads
from core.channel.base import PhysicalChannel
from core.crypto.handshake import KeyExchange
from core.dsp.mfsk import MfskDemodulator, MfskModulator
from core.protocol.frame import FrameEncoder
from core.protocol.parser import StreamParser

SR = 16000


class _BurstChannel(PhysicalChannel):
    """Records what the session transmits instead of playing it."""

    def __init__(self):
        super().__init__("Test")
        self.bursts = []

    def start_listening(self):
        return True

    def stop_listening(self):
        pass

    def transmit(self, packet, blocking=False):
        return True

    def transmit_burst(self, packets):
        self.bursts.append(list(packets))
        return 0.01


def _speech_like(seconds):
    n = int(seconds * SR)
    exc = np.zeros(n)
    exc[:: SR // 120] = 1.0
    y = lfilter([1.0], [1.0, -1.6, 0.8], exc)
    return (0.3 * y / np.max(np.abs(y))).astype(np.float32)


def _paired_sessions():
    a, b = KeyExchange(), KeyExchange()
    cipher_a, sas_a = a.derive_session(b.public_bytes, is_initiator=True)
    cipher_b, sas_b = b.derive_session(a.public_bytes, is_initiator=False)
    assert sas_a == sas_b
    tx_ch, rx_ch = _BurstChannel(), _BurstChannel()
    sender = CommunicationSession(0x1A2B3C4D, 0xAAAA, tx_ch, cipher_a)
    receiver = CommunicationSession(0x1A2B3C4D, 0xBBBB, rx_ch, cipher_b)
    return sender, receiver, tx_ch


def test_voice_message_over_simulated_air():
    sender, receiver, tx_ch = _paired_sessions()
    done = threading.Event()
    result = {}

    def on_msg(pcm8k, received, total):
        result.update(pcm=pcm8k, received=received, total=total)
        done.set()

    receiver.on_voice_message = on_msg

    assert sender.start_talk()
    assert sender.floor_control.state == FloorState.TRANSMITTING
    pcm = _speech_like(2.5)
    assert sender.send_voice_message(pcm, SR) > 0
    assert sender.floor_control.state == FloorState.SENDING

    packets = tx_ch.bursts[0]
    assert len(packets) == 3                     # 2.5 s -> 62 frames -> 25 + 25 + 12
    assert all(p.is_encrypted for p in packets)

    # Over the "air": MFSK modulate, add noise, demodulate in streaming chunks
    mod = MfskModulator()
    audio = np.concatenate([mod.modulate_frame(FrameEncoder.encode(p)) for p in packets]) * 0.4
    audio += np.random.default_rng(0).normal(0, 0.01, len(audio)).astype(np.float32)
    demod, parser = MfskDemodulator(), StreamParser()
    for i in range(0, len(audio), 1024):
        for pkt in parser.feed(demod.feed(audio[i : i + 1024])):
            receiver.handle_incoming_packet(pkt)

    assert done.wait(2.0)
    assert result["received"] == result["total"] == 3
    assert abs(len(result["pcm"]) / 8000.0 - 62 * 0.04) < 0.05
    assert receiver.floor_control.state == FloorState.IDLE


def test_short_tap_sends_nothing():
    sender, _, tx_ch = _paired_sessions()
    assert sender.start_talk()
    assert sender.send_voice_message(_speech_like(0.1), SR) == 0.0
    assert tx_ch.bursts == []
    assert sender.floor_control.state == FloorState.IDLE


def test_lost_fragment_still_plays_after_timeout():
    done = threading.Event()
    result = {}

    def on_complete(frames, received, total):
        result.update(frames=frames, received=received, total=total)
        done.set()

    reasm = VoiceReassembler(lambda r, t: None, on_complete, timeout_s=0.2)
    frames = [0x123456789AB] * 60
    payloads = split_into_payloads(frames, message_id=7)
    reasm.add(0x1111, payloads[0])
    reasm.add(0x1111, payloads[2])               # fragment 1 lost
    assert done.wait(2.0)
    assert result["received"] == 2 and result["total"] == 3
    assert result["frames"][FRAMES_PER_FRAGMENT] is None
    assert len(result["frames"]) == 25 + 25 + 10
