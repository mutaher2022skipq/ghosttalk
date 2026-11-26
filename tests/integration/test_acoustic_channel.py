"""
Integration Tests for End-to-End Physical Channel Simulation
"""
import numpy as np
from core.protocol.packet import Packet
from core.protocol.message_types import MessageType
from core.protocol.frame import FrameEncoder
from core.protocol.parser import StreamParser
from core.dsp.modulation import AcousticModulator
from core.dsp.demodulation import AcousticDemodulator


def test_end_to_end_packet_transmission():
    packet = Packet(
        session_id=0x55AA1234,
        sender_id=0x9999,
        seq_num=77,
        msg_type=MessageType.TEXT_MESSAGE,
        payload=b"Acoustic packet transmission verified!",
    )
    frame = FrameEncoder.encode(packet)

    mod = AcousticModulator(sample_rate=16000, symbol_rate=100)
    audio = mod.modulate_bytes_bfsk(frame)

    demod = AcousticDemodulator(sample_rate=16000, symbol_rate=100)
    raw_bytes, conf = demod.demodulate_signal(audio)

    parser = StreamParser()
    packets = parser.feed(raw_bytes)

    assert len(packets) == 1
    rx = packets[0]
    assert rx.session_id == packet.session_id
    assert rx.seq_num == 77
    assert rx.payload == packet.payload


def test_packet_transmission_with_channel_noise():
    packet = Packet(
        session_id=0x12344321,
        sender_id=0x1111,
        seq_num=12,
        msg_type=MessageType.TEXT_MESSAGE,
        payload=b"NOISY_CHANNEL_TEST",
    )
    frame = FrameEncoder.encode(packet)

    mod = AcousticModulator(sample_rate=16000, symbol_rate=100)
    audio = mod.modulate_bytes_bfsk(frame)

    # Add Gaussian noise with 20 dB SNR
    sig_power = np.mean(audio ** 2)
    noise_power = sig_power / (10.0 ** (20.0 / 10.0))
    noisy_audio = audio + np.random.normal(0, np.sqrt(noise_power), len(audio)).astype(np.float32)

    demod = AcousticDemodulator(sample_rate=16000, symbol_rate=100)
    raw_bytes, conf = demod.demodulate_signal(noisy_audio)

    parser = StreamParser()
    packets = parser.feed(raw_bytes)

    assert len(packets) == 1
    assert packets[0].payload == packet.payload
