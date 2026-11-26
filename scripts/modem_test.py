"""
Acoustic Modem End-to-End Test Utility
Tests frame encoding, modulation, channel impairment simulation, and demodulation.
"""
import sys
import os
import numpy as np
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.protocol.packet import Packet
from core.protocol.message_types import MessageType
from core.protocol.frame import FrameEncoder
from core.protocol.parser import StreamParser
from core.dsp.modulation import AcousticModulator
from core.dsp.demodulation import AcousticDemodulator


def test_modem_channel(snr_db: float = 20.0, message: str = "GHOSTTALK OFFLINE TEST 2026"):
    print(f"\n--- Testing Acoustic Modem with simulated SNR = {snr_db} dB ---")

    # 1. Packet creation
    packet = Packet(
        session_id=0x11223344,
        sender_id=0xABCD,
        seq_num=101,
        msg_type=MessageType.TEXT_MESSAGE,
        payload=message.encode("utf-8"),
    )
    frame_bytes = FrameEncoder.encode(packet)
    print(f"Frame encoded: {len(frame_bytes)} bytes")

    # 2. Acoustic Modulation (BFSK)
    mod = AcousticModulator(sample_rate=16000, symbol_rate=100)
    audio = mod.modulate_bytes_bfsk(frame_bytes)
    duration_s = len(audio) / 16000.0
    print(f"Modulated to {len(audio)} audio samples ({duration_s:.2f} seconds)")

    # 3. Simulate Acoustic Air Channel (Attenuation + Gaussian Noise)
    # Attenuate by 6 dB (distance drop)
    attenuated = audio * 0.5
    # Calculate noise power for target SNR
    sig_power = np.mean(attenuated ** 2)
    noise_power = sig_power / (10.0 ** (snr_db / 10.0))
    noise = np.random.normal(0, np.sqrt(noise_power), len(attenuated)).astype(np.float32)
    impaired_audio = attenuated + noise

    # 4. Demodulation
    demod = AcousticDemodulator(sample_rate=16000, symbol_rate=100)
    decoded_bytes, conf = demod.demodulate_signal(impaired_audio)
    print(f"Demodulated bytes: {len(decoded_bytes)} | Sync Confidence: {conf:.2f}")

    # 5. Packet Parsing & CRC verification
    parser = StreamParser()
    packets = parser.feed(decoded_bytes)

    if len(packets) == 1:
        rx = packets[0]
        text = rx.payload.decode("utf-8", errors="replace")
        print(f"SUCCESS: Decoded Packet: {rx.summary()}")
        print(f"Message content: '{text}'")
        assert text == message, f"Text mismatch: {text} != {message}"
        return True
    else:
        print(f"FAILURE: Expected 1 packet, received {len(packets)} (CRC errors: {parser.crc_errors})")
        return False


def main():
    print("=" * 60)
    print(" GHOSTTALK ACOUSTIC MODEM VERIFICATION HARNESS")
    print("=" * 60)

    # Test clean channel
    res_clean = test_modem_channel(snr_db=30.0)

    # Test noisy channel (15 dB SNR)
    res_noisy = test_modem_channel(snr_db=15.0)

    print("\n" + "=" * 60)
    if res_clean and res_noisy:
        print(" ALL ACOUSTIC MODEM CHANNEL TESTS PASSED.")
    else:
        print(" SOME CHANNEL TESTS FAILED.")
    print("=" * 60)


if __name__ == "__main__":
    main()
