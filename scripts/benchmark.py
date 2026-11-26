"""
GhostTalk Benchmark: Measures Bit Error Rate (BER), Packet Error Rate (PER), and Throughput
"""
import sys
import os
import time
import numpy as np
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.protocol.packet import Packet
from core.protocol.message_types import MessageType
from core.protocol.frame import FrameEncoder
from core.protocol.parser import StreamParser
from core.dsp.modulation import AcousticModulator
from core.dsp.demodulation import AcousticDemodulator


def run_benchmark(num_packets: int = 10, snr_levels = [30.0, 20.0, 15.0, 10.0]):
    print("=" * 70)
    print(" GHOSTTALK ACOUSTIC PERFORMANCE BENCHMARK REPORT")
    print("=" * 70)
    print(f"{'SNR (dB)':<10} | {'Packets':<8} | {'PER (%)':<10} | {'Throughput (bps)':<18} | {'Status'}")
    print("-" * 70)

    mod = AcousticModulator(sample_rate=16000, symbol_rate=100)
    demod = AcousticDemodulator(sample_rate=16000, symbol_rate=100)

    for snr_db in snr_levels:
        passed = 0
        total_payload_bits = 0
        total_time_sec = 0.0

        for i in range(num_packets):
            msg = f"TEST_PKT_{i:03d}_PAYLOAD_BENCHMARK"
            payload = msg.encode("utf-8")
            pkt = Packet(
                session_id=0x99887766,
                sender_id=0x5555,
                seq_num=i,
                msg_type=MessageType.TEXT_MESSAGE,
                payload=payload,
            )
            frame = FrameEncoder.encode(pkt)
            audio = mod.modulate_bytes_bfsk(frame)
            duration = len(audio) / 16000.0
            total_time_sec += duration

            # Add channel noise
            sig_p = np.mean(audio ** 2)
            noise_p = sig_p / (10.0 ** (snr_db / 10.0))
            noise = np.random.normal(0, np.sqrt(noise_p), len(audio)).astype(np.float32)
            rx_audio = audio + noise

            # Demodulate
            demod_bytes, _ = demod.demodulate_signal(rx_audio)
            parser = StreamParser()
            packets = parser.feed(demod_bytes)

            if len(packets) == 1 and packets[0].payload == payload:
                passed += 1
                total_payload_bits += len(payload) * 8

        per = ((num_packets - passed) / num_packets) * 100.0
        effective_throughput = total_payload_bits / max(0.001, total_time_sec)
        status = "EXCELLENT" if per == 0 else ("GOOD" if per < 20 else "DEGRADED")

        print(f"{snr_db:<10.1f} | {num_packets:<8} | {per:<10.1f} | {effective_throughput:<18.1f} | {status}")

    print("=" * 70)


if __name__ == "__main__":
    run_benchmark(num_packets=5)
