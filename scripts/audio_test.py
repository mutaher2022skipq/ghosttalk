"""
Interactive Microphone and Speaker Hardware Verification Test
"""
import sys
import os
import time
import numpy as np
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.audio.audio_manager import AudioManager


def main():
    print("=" * 60)
    print(" GHOSTTALK AUDIO HARDWARE INTERACTIVE TEST")
    print("=" * 60)

    mgr = AudioManager(sample_rate=16000, volume_limit=0.7)

    # 1. Speaker output test
    print("\n[STEP 1] Testing speaker output (1000 Hz pulse)...")
    sr = 16000
    t = np.linspace(0, 0.3, int(sr * 0.3), False)
    chime = (np.sin(2 * np.pi * 1000 * t) * 0.4).astype(np.float32)
    chime *= np.linspace(1, 0, len(chime))
    mgr.play_sound(chime, blocking=True)
    print("Speaker test chime played.")

    # 2. Microphone capture test
    print("\n[STEP 2] Testing microphone capture for 3 seconds...")
    print("Speak into your microphone now:")

    recorded_rms = []

    def on_samples(samples):
        rms = float(np.sqrt(np.mean(samples ** 2)))
        bars = int(min(1.0, rms * 10) * 40)
        sys.stdout.write(f"\rLevel: [{'#' * bars}{' ' * (40 - bars)}] RMS: {rms:.4f}")
        sys.stdout.flush()
        recorded_rms.append(rms)

    mgr.capture.add_callback(on_samples)
    mgr.start_listening()
    time.sleep(3.0)
    mgr.stop_listening()

    print("\n\n" + "=" * 60)
    avg_rms = np.mean(recorded_rms) if recorded_rms else 0.0
    print(f" Microphones captured: {len(recorded_rms)} buffers | Average RMS: {avg_rms:.4f}")
    if avg_rms > 0.0001:
        print(" STATUS: Microphone is functioning and capturing real audio.")
    else:
        print(" STATUS: Very low microphone input detected. Check input gain or muted mic.")
    print("=" * 60)


if __name__ == "__main__":
    main()
