"""
GhostTalk microphone check.

Plays a short 1800/2200 Hz test beep through the laptop speaker while recording from
every microphone, so you can see which input device actually hears sound.

Usage (from the project folder):
    python scripts/mic_check.py           # test all microphones
    python scripts/mic_check.py --use 3   # make device 3 GhostTalk's microphone
    python scripts/mic_check.py --use default   # go back to the Windows default mic
"""
import argparse
import io
import os
import sys
import threading

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from storage.settings import SettingsStorage  # noqa: E402

SAMPLE_RATE = 16000
SECONDS = 1.5


def _test_tone() -> np.ndarray:
    """Alternating 1800/2200 Hz beeps, like GhostTalk's own signal."""
    t = np.arange(int(SAMPLE_RATE * SECONDS)) / SAMPLE_RATE
    freq = np.where((t * 10).astype(int) % 2 == 0, 1800.0, 2200.0)
    return (0.6 * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def _play_async(tone: np.ndarray) -> threading.Thread:
    """Plays the tone with winsound so it does not clash with sounddevice recording."""
    import winsound
    from scipy.io import wavfile

    buf = io.BytesIO()
    wavfile.write(buf, SAMPLE_RATE, (tone * 32767).astype(np.int16))
    data = buf.getvalue()
    th = threading.Thread(target=winsound.PlaySound, args=(data, winsound.SND_MEMORY), daemon=True)
    th.start()
    return th


def _analyse(audio: np.ndarray, rate: int = SAMPLE_RATE):
    rms = float(np.sqrt(np.mean(audio ** 2)))
    spectrum = np.abs(np.fft.rfft(audio)) ** 2
    freqs = np.fft.rfftfreq(len(audio), 1.0 / rate)
    band = (freqs >= 1600) & (freqs <= 2400)
    tone_pct = 100.0 * float(spectrum[band].sum() / (spectrum.sum() + 1e-12))
    return rms, tone_pct


def run_check(talk: bool = False) -> None:
    import sounddevice as sd

    settings = SettingsStorage.load()
    default_in = sd.default.device[0]
    hostapis = sd.query_hostapis()
    tone = _test_tone()

    print(f"GhostTalk currently uses input device: {settings.input_device_id!r} "
          f"(None = Windows default, which is device {default_in})\n")
    if talk:
        print("TALK TEST: keep speaking out loud continuously until the table is finished...\n")
    else:
        print("Playing a test beep through the speaker for each microphone...\n")
    print(f"{'ID':>3}  {'API':<18} {'RATE':>6} {'CH':>2}  {'RESULT':<30} NAME")
    print("-" * 100)

    best = None
    current = settings.input_device_id if settings.input_device_id is not None else default_in
    for idx, dev in enumerate(sd.query_devices()):
        if dev["max_input_channels"] <= 0:
            continue
        api = hostapis[dev["hostapi"]]["name"]
        if "WDM-KS" in api:
            continue  # kernel-streaming devices can hang; the same mic appears under MME/WASAPI

        # Test at GhostTalk's 16 kHz mono AND at the device's native rate/channels.
        # Some drivers return silence when Windows has to convert to 16 kHz.
        native_rate = int(dev["default_samplerate"])
        native_ch = int(min(dev["max_input_channels"], 8))
        modes = [(SAMPLE_RATE, 1)]
        if (native_rate, native_ch) != (SAMPLE_RATE, 1):
            modes.append((native_rate, native_ch))

        for rate, ch in modes:
            try:
                player = None if talk else _play_async(tone)
                rec = sd.rec(int(rate * SECONDS), samplerate=rate, channels=ch,
                             dtype="float32", device=idx, blocking=True)
                if player:
                    player.join(timeout=3)
                # Use the loudest channel (array mics may leave some channels empty)
                chan = rec[:, int(np.argmax(np.sqrt(np.mean(rec ** 2, axis=0))))]
                rms, tone_pct = _analyse(chan, rate)
                if rms < 0.0005:
                    peak = float(np.max(np.abs(chan)))
                    result = f"SILENT rms={rms:.5f} pk={peak:.4f}"
                elif talk:
                    result = f"HEARS VOICE rms={rms:.3f}"
                elif tone_pct < 30:
                    result = f"sound, no beep ({rms:.3f})"
                else:
                    result = f"OK  rms={rms:.3f} beep={tone_pct:.0f}%"
                    if rate == SAMPLE_RATE and (best is None or rms > best[1]):
                        best = (idx, rms, dev["name"])
            except Exception as e:
                result = f"can't open ({type(e).__name__})"
            marker = " <- current" if idx == current and rate == SAMPLE_RATE else ""
            print(f"{idx:>3}  {api:<18} {rate:>6} {ch:>2}  {result:<30} {dev['name']}{marker}")

    print()
    if talk:
        print("If a device HEARS VOICE here but was SILENT in the beep test, Windows/Intel voice\n"
              "processing (echo cancellation / noise suppression / Voice Clarity) is removing the beeps.")
        return
    if best:
        print(f"Best microphone: device {best[0]} '{best[2]}'.")
        print(f"To use it:  python scripts/mic_check.py --use {best[0]}")
    else:
        print("No microphone heard the test beep. Check: hardware mic-mute key/LED, "
              "Windows Sound settings > Input volume, and that the laptop mic is enabled.")


def set_device(value: str) -> None:
    settings = SettingsStorage.load()
    settings.input_device_id = None if value == "default" else int(value)
    SettingsStorage.save(settings)
    print(f"Saved. GhostTalk will now use input device: {settings.input_device_id!r}. Restart main.py.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="GhostTalk microphone check")
    parser.add_argument("--use", help="device ID to save as GhostTalk's microphone, or 'default'")
    parser.add_argument("--talk", action="store_true", help="record while you speak (no beep)")
    args = parser.parse_args()
    if args.use is not None:
        set_device(args.use)
    else:
        run_check(talk=args.talk)
