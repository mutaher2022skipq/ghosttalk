"""
Audio Device Manager
"""
from typing import List, Optional
from .devices import AudioDeviceInfo, DeviceEnumerator


class AudioDeviceManager:
    """Manages audio device selection and capabilities."""

    @staticmethod
    def list_input_devices() -> List[AudioDeviceInfo]:
        return DeviceEnumerator.get_input_devices()

    @staticmethod
    def list_output_devices() -> List[AudioDeviceInfo]:
        return DeviceEnumerator.get_output_devices()

    @staticmethod
    def get_default_input() -> AudioDeviceInfo:
        inputs = DeviceEnumerator.get_input_devices()
        return inputs[0] if inputs else AudioDeviceInfo(0, "Default Mic", True, False)

    @staticmethod
    def get_default_output() -> AudioDeviceInfo:
        outputs = DeviceEnumerator.get_output_devices()
        return outputs[0] if outputs else AudioDeviceInfo(0, "Default Speaker", False, True)
