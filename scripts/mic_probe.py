"""
Microphone probe: records 1.5 s from the Windows default input and from every
listed input device, then prints the level of each.

A real microphone always shows rms above 0.0000 (even in a quiet room).
Exactly 0.00000 means that device delivers silence to GhostTalk.

Usage:  python scripts/mic_probe.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from core.audio.capture import WinMMAudioCapture
from core.audio.devices import DeviceEnumerator


RECORD_SECONDS = 6.0
# Speech near a working mic gives rms around 0.01-0.1. Below this it is
# effectively silence (digital zeros or a muted device).
SILENCE_RMS = 0.0005


def probe(dev_id: int, name: str) -> None:
    got = []
    cap = WinMMAudioCapture(16000, 1024, dev_id)
    cap.add_callback(lambda s: got.append(s.copy()))
    cap.start()
    time.sleep(RECORD_SECONDS)
    cap.stop()
    if not got:
        print(f"[{dev_id:>2}] {name}: NO AUDIO RECEIVED (device could not be opened)")
        return
    a = np.concatenate(got)
    # Report the loudest 1-second stretch, since a Bluetooth mic may need a
    # few seconds to switch on and deliver zeros until then.
    sec = 16000
    chunks = [a[i:i + sec] for i in range(0, len(a) - sec + 1, sec)] or [a]
    rms = max(float(np.sqrt(np.mean(c.astype(np.float64) ** 2))) for c in chunks)
    peak = float(np.max(np.abs(a)))
    # Real sound goes up and down; a stuck/faulty input sits at one value.
    variation = float(np.std(a))
    if rms < SILENCE_RMS:
        verdict = "SILENT (no usable sound)"
    elif rms > 0.9 or variation < 0.001:
        verdict = "FAULTY - signal stuck at a fixed level (not real sound)"
    else:
        verdict = "OK - receiving sound"
    print(f"[{dev_id:>2}] {name}: rms={rms:.5f} peak={peak:.5f} "
          f"variation={variation:.5f}  -> {verdict}")


def main() -> None:
    print(f"Keep talking loudly into the headset the whole time "
          f"({RECORD_SECONDS:.0f} s per device)...\n")
    probe(-1, "WINDOWS DEFAULT (what GhostTalk uses now)")
    for d in DeviceEnumerator.get_input_devices():
        probe(d.device_id, d.name)


if __name__ == "__main__":
    main()
