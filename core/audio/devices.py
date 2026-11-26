"""
Audio Device Enumeration and Hardware Queries
"""
import ctypes
import os
import sys
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class AudioDeviceInfo:
    device_id: int
    name: str
    is_input: bool
    is_output: bool
    default_sample_rate: int = 16000


class DeviceEnumerator:
    """
    Cross-platform query for physical microphones and speakers.
    """

    @classmethod
    def get_input_devices(cls) -> List[AudioDeviceInfo]:
        """Lists available recording microphones."""
        devices: List[AudioDeviceInfo] = []

        # Try sounddevice if installed
        try:
            import sounddevice as sd
            for i, dev in enumerate(sd.query_devices()):
                if dev.get("max_input_channels", 0) > 0:
                    devices.append(
                        AudioDeviceInfo(
                            device_id=i,
                            name=dev.get("name", f"Microphone {i}"),
                            is_input=True,
                            is_output=False,
                            default_sample_rate=int(dev.get("default_samplerate", 16000)),
                        )
                    )
            if devices:
                return devices
        except Exception:
            pass

        # Native Windows winmm fallback
        if sys.platform == "win32":
            try:
                winmm = ctypes.windll.winmm
                num_devs = winmm.waveInGetNumDevs()
                for i in range(num_devs):
                    # WAVEINCAPSW structure
                    class WAVEINCAPSW(ctypes.Structure):
                        _fields_ = [
                            ("wMid", ctypes.c_ushort),
                            ("wPid", ctypes.c_ushort),
                            ("vDriverVersion", ctypes.c_uint),
                            ("szPname", ctypes.c_wchar * 32),
                            ("dwFormats", ctypes.c_uint),
                            ("wChannels", ctypes.c_ushort),
                            ("wReserved1", ctypes.c_ushort),
                        ]
                    caps = WAVEINCAPSW()
                    res = winmm.waveInGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps))
                    name = caps.szPname if res == 0 else f"Default Audio Input {i}"
                    devices.append(
                        AudioDeviceInfo(
                            device_id=i,
                            name=name,
                            is_input=True,
                            is_output=False,
                            default_sample_rate=16000,
                        )
                    )
                if devices:
                    return devices
            except Exception:
                pass

        # Fallback default
        return [AudioDeviceInfo(device_id=0, name="System Default Microphone", is_input=True, is_output=False)]

    @classmethod
    def get_output_devices(cls) -> List[AudioDeviceInfo]:
        """Lists available output speakers."""
        devices: List[AudioDeviceInfo] = []

        try:
            import sounddevice as sd
            for i, dev in enumerate(sd.query_devices()):
                if dev.get("max_output_channels", 0) > 0:
                    devices.append(
                        AudioDeviceInfo(
                            device_id=i,
                            name=dev.get("name", f"Speaker {i}"),
                            is_input=False,
                            is_output=True,
                            default_sample_rate=int(dev.get("default_samplerate", 16000)),
                        )
                    )
            if devices:
                return devices
        except Exception:
            pass

        if sys.platform == "win32":
            try:
                winmm = ctypes.windll.winmm
                num_devs = winmm.waveOutGetNumDevs()
                for i in range(num_devs):
                    class WAVEOUTCAPSW(ctypes.Structure):
                        _fields_ = [
                            ("wMid", ctypes.c_ushort),
                            ("wPid", ctypes.c_ushort),
                            ("vDriverVersion", ctypes.c_uint),
                            ("szPname", ctypes.c_wchar * 32),
                            ("dwFormats", ctypes.c_uint),
                            ("wChannels", ctypes.c_ushort),
                            ("wReserved1", ctypes.c_ushort),
                            ("dwSupport", ctypes.c_uint),
                        ]
                    caps = WAVEOUTCAPSW()
                    res = winmm.waveOutGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps))
                    name = caps.szPname if res == 0 else f"Default Audio Output {i}"
                    devices.append(
                        AudioDeviceInfo(
                            device_id=i,
                            name=name,
                            is_input=False,
                            is_output=True,
                            default_sample_rate=16000,
                        )
                    )
                if devices:
                    return devices
            except Exception:
                pass

        return [AudioDeviceInfo(device_id=0, name="System Default Speaker", is_input=False, is_output=True)]
