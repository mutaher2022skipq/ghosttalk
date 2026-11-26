"""
GhostTalk Audio Device Diagnostics Tool
Enumerates hardware audio devices and tests supported sampling configurations.
"""
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.audio.devices import DeviceEnumerator


def main():
    print("=" * 60)
    print(" GHOSTTALK HARDWARE AUDIO DIAGNOSTICS")
    print("=" * 60)

    print("\n[INPUT DEVICES (MICROPHONES)]")
    inputs = DeviceEnumerator.get_input_devices()
    for i, dev in enumerate(inputs):
        print(f"  [{i}] ID: {dev.device_id} | Name: '{dev.name}' | Default SR: {dev.default_sample_rate} Hz")

    print("\n[OUTPUT DEVICES (SPEAKERS)]")
    outputs = DeviceEnumerator.get_output_devices()
    for i, dev in enumerate(outputs):
        print(f"  [{i}] ID: {dev.device_id} | Name: '{dev.name}' | Default SR: {dev.default_sample_rate} Hz")

    print("\n" + "=" * 60)
    print(" Diagnostics completed successfully.")
    print("=" * 60)


if __name__ == "__main__":
    main()
