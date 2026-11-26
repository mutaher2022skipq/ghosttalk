# GhostTalk: offline communication using sound

> "Communication Beyond Networks."

GhostTalk is an experimental, air-gapped communication system inspired by the walkie-talkie. Two devices pair and exchange encrypted text messages and short push-to-talk voice messages **using only sound**: one device's speaker plays tones and the other device's microphone decodes them.

It comes as two apps that talk to each other:
- **Desktop app** (Python + PySide6, Windows)
- **Android app** (Kotlin + Jetpack Compose), in `android/`

**GhostTalk does not use any network.** Neither app contains networking code, and the Android app does not request the internet permission (see `android/app/src/main/AndroidManifest.xml`):
- No internet, cellular, Wi-Fi, Bluetooth, NFC or local network sockets
- No cloud signaling, accounts or servers

Throughput is low (about 57 bit/s of goodput for text), so GhostTalk is for short messages, not files or live calls.

---

## Feature status

"Working" means the feature is reachable from the running app and covered by the desktop test suite. The Android app mirrors the desktop code but has no automated tests in this repository.

| Feature | Desktop | Android | Status |
|---|---|---|---|
| Acoustic modem (BFSK tones, 1800 / 2200 Hz, 100 baud) | Yes | Yes | Working |
| Discovery and pairing with a 4-digit security code (SAS) | Yes | Yes | Working |
| X25519 key exchange + AES-256-GCM encryption | Yes | Yes | Working |
| Encrypted text messages | Yes | Yes | Working |
| CRC-16-CCITT packet integrity check | Yes | Yes | Working |
| Reconnect to remembered devices (no code check after the first pairing) | Yes | Yes | Working |
| Live signal diagnostics (RMS, peak, SNR, dominant frequency) | Yes | Yes | Working |
| Push-to-talk floor control (record / sending / receiving) | Yes | Yes | Working |
| **Push-to-talk voice messages** (GT-LPC8 codec + 17-tone IFK voice modem) | Yes | Yes | Implemented. Tested in simulation; needs more over-the-air testing |
| Optical channel (screen/LED to camera) | No | No | Planned. Starter code in `core/optical/`, not connected |
| AI channel selection (`ai/`) | No | No | Planned. Rule-based scorer, not called by the app |

### How voice works
Push-to-talk sends **voice messages**, like a walkie-talkie that records first:
1. Hold **TALK** and speak (up to 5 s). Release to send.
2. The recording is compressed with the **GT-LPC8** codec (1,100 bit/s, 40 ms frames), split into 1-second fragments, encrypted with AES-256-GCM, and played in **voice mode**: a 17-tone IFK modem, 4 bits per symbol, about 4x faster than the text modem.
3. The other device shows "Receiving voice message... 2/3 parts" and plays the message automatically. A lost part becomes a gap of silence; the rest still plays.

Air time is about **3.8 s per second of speech** (a 3 s message takes about 11 s). Live, two-way voice is not possible at these data rates. Pairing and text use the slower BFSK modem.

Both apps use the same formats, so voice works phone to phone, phone to laptop and laptop to laptop. Specs: `core/dsp/mfsk.py`, `core/codec/lpc_voice.py`, `communication/voice_message.py` (mirrored in the Android `dsp/MfskModem.kt`, `audio/VoiceCodec.kt`, `communication/VoiceMessage.kt`).

### Built but not yet used by the app
These modules exist and some have unit tests, but the running app does not call them:
- Hamming(7,4) error correction and bit interleaver (`core/error_correction/fec.py`)
- Retransmission queue / ACKs (`core/error_correction/retransmission.py`)
- 4-FSK modulator and automatic gain control (`core/dsp/`)
- Voice activity detector (`core/codec/vad.py`)
- Message history (`storage/history.py`)

### Every session is encrypted
Both apps start a session only through pairing with the 4-digit security code or through a reconnect to a remembered device. Both paths set up AES-256-GCM keys. Earlier builds had a "manual session code" field that joined a session without encryption; it has been removed from both apps.

---

## Project structure

```
ghost/
  main.py                 Desktop app entry point
  requirements.txt        Python dependencies
  pyproject.toml          Package metadata
  app/                    App startup, logging, constants
  core/
    audio/                Microphone and speaker (WinMM, winsound, optional sounddevice)
    dsp/                  Modulation, demodulation, filters, Barker sync
    protocol/             Packets, frame encoder/decoder, stream parser
    error_correction/     CRC-16/32 (used); Hamming, interleaver, retransmission (unused)
    codec/                IMA-ADPCM, GT-LPC8 voice codec, VAD
    crypto/               X25519, HKDF, AES-256-GCM, SAS code
    channel/              Acoustic channel (working), optical channel (stub)
    optical/              Optical starter code (not connected)
  communication/          Pairing, reconnect, session, push-to-talk floor control, voice messages
  services/               Communication and diagnostics services
  storage/                Settings, remembered devices (used); message history (unused)
  config/                 Alternative settings system (not used by the app)
  ai/                     Channel quality scoring (not used by the app)
  ui/                     PySide6 desktop screens and widgets
  android/                Android app (Kotlin / Jetpack Compose)
  tests/                  pytest + Hypothesis tests (desktop code)
  scripts/                Hardware tests and benchmarks
  packaging/              PyInstaller spec
  docs/                   Architecture, protocol, security, DSP, testing
    devpost/              Project description, Kiro write-up, demo script, blog and social drafts
  .kiro/                  Kiro steering, hooks and specs
```

---

## Installation and setup

### Windows: run the prebuilt exe

1. Download the GhostTalk Windows zip from the repository's **Releases** page.
2. Unzip it anywhere, open the `GhostTalk` folder and run `GhostTalk.exe`. Keep the `_internal` folder next to the exe.
3. Windows SmartScreen may warn because the exe is not code-signed. Click **More info**, then **Run anyway**.
4. Allow microphone access: **Settings > Privacy & security > Microphone > Let desktop apps access your microphone**.

### Windows: build the exe yourself

Run these from the repository root (requires the desktop setup below plus PyInstaller):

```powershell
pip install pyinstaller

# Folder build (exe + _internal folder in dist\GhostTalk\, console window shown).
# This is the spec used for the current build.
pyinstaller GhostTalk.spec

# Alternative: single-file windowed exe, from packaging\ghosttalk.spec
pyinstaller packaging\ghosttalk.spec
```

The output goes to `dist\`. The single-file spec in `packaging\` has not been verified against the current code.

### Desktop app from source

**Requirements:** Windows, Python 3.10+ (Anaconda works), a working microphone and speaker.

From the repository root:

```powershell
pip install -r requirements.txt

# Run the automated tests (119 tests)
python -m pytest tests -q

# Start the app
python main.py
```

`sounddevice` is optional. Without it the app falls back to a native WinMM recorder and `winsound` playback.

### Android: install the APK (sideload)

1. Download `app-debug.apk` from the repository's **Releases** page to your phone.
2. Open it. Android asks you to allow installs from that source (for example your browser or file manager). Allow it, then tap **Install**.
3. Or, with USB debugging enabled: `adb install app-debug.apk`.
4. On first launch, grant the microphone permission.

Requires Android 8.0 (API 26) or newer. The APK is a debug build signed with the Android debug key.

### Android: build from source

With Android Studio:
1. Open the `android/` folder in Android Studio.
2. Set **File > Settings > Build Tools > Gradle > Gradle JDK** to **Java 17**. The project uses Gradle 8.4, which does not run on Java 21 or newer.
3. The first build needs internet to download libraries. After that you can enable Gradle offline mode.
4. Connect a phone (USB or wireless debugging) and click **Run**, or use **Build > Build Bundle(s) / APK(s) > Build APK(s)**.

With Gradle on the command line (the repo has no `gradlew` script, so use a locally installed Gradle 8.4 and JDK 17):

```powershell
cd android
gradle assembleDebug
# Output: android\app\build\outputs\apk\debug\app-debug.apk
```

There is no release signing config in `android/app/build.gradle`, so `assembleRelease` produces an unsigned APK that Android will not install until you sign it.

See `android/README.md` for details.

---

## Running the tests

```powershell
python -m pytest tests -q
```

The suite has 119 tests (unit, DSP, integration, AI scorer and Hypothesis property tests). It needs no microphone or speaker: audio paths use simulated capture or direct function calls. Android code has no automated tests.

---

## Testing utilities

| Command | Purpose |
|---|---|
| `python scripts/mic_probe.py` | Records from each microphone and reports OK / SILENT / FAULTY |
| `python scripts/device_diagnostics.py` | Lists sound devices |
| `python scripts/audio_test.py` | Interactive microphone and speaker test |
| `python scripts/modem_test.py` | Acoustic modem test over the air |
| `python scripts/benchmark.py` | Bit / packet error rate benchmarks |

---

## How to use

### Pair two devices

```
Device A (Host)                                        Device B (Client)
  |--- 1. Create Session                               |
  |--- 2. Plays discovery beacon ~ ~ ~ ~ ~ ~ ~ ~ ~ >   |--- 1. Listen & Join
  |                                                    |--- 2. Decodes beacon
  |   < ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ 3. Replies with PAIR_ACCEPT |
  |--- 4. Shows code: 4821                             |--- 4. Shows code: 4821
  |                 users check both codes match       |
  |--- 5. Confirm                                      |--- 5. Confirm
  |================ ENCRYPTED SESSION ACTIVE ==========|
```

1. **Device A:** click **CREATE ACOUSTIC SESSION (HOST)**. It starts playing the discovery beacon.
2. **Device B:** click **LISTEN & JOIN ACOUSTIC SESSION**. Hold it near Device A.
3. **Both:** check that the same 4-digit code appears, then click **CONFIRM SECURITY CODE & ENTER**.

After the first pairing, both devices remember each other. Next time, one device picks the other from its list of remembered devices and the other presses **LISTEN & JOIN**; no code check is needed.

### Send text messages
Open **TEXT CHAT**, type a message and click **TRANSMIT**. The message is encrypted, played as tones, decoded by the other device and checked with CRC.

### Push-to-talk voice messages
Hold **TALK**, speak (max 5 s), release. The button shows RECORDING, then SENDING. On the other device it shows RECEIVING, and the message plays when all parts have arrived. Keep the room quiet and the devices close while a message is on air.

---

## Troubleshooting

**The log shows `rms=0.0000` all the time.** GhostTalk is receiving silence from the microphone.
- Check the microphone mute key on the laptop.
- In `mmsys.cpl` > **Recording**, make sure the microphone you want has the green **Default Device** tick.
- Run `python scripts/mic_probe.py` while talking. It should say **OK**.
- With a Bluetooth headset: turn Bluetooth off on other devices, and turn the headset off and on again if it goes silent.

**`mic_probe.py` says FAULTY (rms about 1.0).** The microphone driver sends a stuck signal. Update the laptop's audio drivers (for example Intel Smart Sound and Realtek) from the manufacturer's support tool, or use another microphone.

**Sound plays into the headset instead of the room.** Set the laptop **Speakers** as the default playback device, so the other device can hear the tones.

---

## Built with Kiro

This project was developed with Kiro. Everything below exists in the `.kiro/` folder of this repository.

**Steering** (`.kiro/steering/`): four files that Kiro loads into every session.
- `product.md`: what GhostTalk is, who it is for, and an honest list of what works, what is built but not wired in, and what does not work.
- `tech.md`: the Python and Android stacks, and the protocol constants that must match on both platforms.
- `structure.md`: folder responsibilities and dependency rules (for example, `core/` must not import from `ui/`).
- `conventions.md`: coding, logging, error-handling, crypto, testing and documentation rules, including "never log message text or keys" and "do not claim a feature works unless it is reachable and tested".

**Hook** (`.kiro/hooks/pytest-on-save.kiro.hook`): whenever a `.py` file is saved, Kiro runs `python -m pytest tests -q -p no:cacheprovider` (falling back to the Anaconda interpreter if `python` is not on PATH) and reports pass/fail counts and the reason for each failure. Kiro reports results only; the hook tells it not to edit files.

**Spec** (`.kiro/specs/channel-recovery/`): `requirements.md`, `design.md` and `tasks.md` for a planned "channel recovery" feature: link quality monitoring, reliable transfer with retries, and switching to a more robust modem when the link degrades. **This feature is not implemented.** Only task 1 of the 16 tasks in `tasks.md` is checked off: the interleaver padding fix described below. Tasks 2 to 16 have not been started.

**Property-based tests** (`tests/property/`): Hypothesis tests written with Kiro for round-trips and invariants in framing, crypto (both key directions), FEC, voice packetizing and sessions. Sizes and `max_examples` are bounded so the suite runs in seconds.

These tests found a real bug. `test_interleaver_round_trip` showed that `BitInterleaver` lost data when `rows * cols` was not a multiple of 8: the last partial byte was packed into the low bits, but the deinterleaver read it from the high bits. The bug was fixed in the code (`core/error_correction/fec.py` now pads the bit list to a whole byte before packing), not by weakening the test, and the example regression test `tests/unit/test_fec.py::test_interleaver_partial_byte_regression` was added. The interleaver is not yet used by the app, so this bug never affected messages on air.

**Not used:** MCP servers, custom agents and powers.

---

## Third-party libraries and pre-existing code

GhostTalk uses these open-source libraries. Their code is not copied into this repository; they are installed by `pip` or Gradle.

**Desktop (from `requirements.txt` and `pyproject.toml`):**

| Library | Used for | License |
|---|---|---|
| numpy | Signal arrays and math | BSD-3-Clause |
| scipy | Filters and signal processing | BSD-3-Clause |
| cryptography | X25519, HKDF-SHA256, AES-256-GCM | Apache-2.0 or BSD-3-Clause |
| PySide6 (Qt for Python) | Desktop UI | LGPL-3.0 (or commercial Qt license) |
| sounddevice (optional) | Audio I/O through PortAudio | MIT (PortAudio: MIT-style) |
| pydantic | Listed in `requirements.txt`, but not imported by the code | MIT |
| pytest (tests) | Test runner | MIT |
| Hypothesis (tests) | Property-based tests | MPL-2.0 |
| PyInstaller (build only) | Windows exe | GPL-2.0 with bootloader exception (the built exe is not GPL-bound) |

**Android (from `android/app/build.gradle`):**

| Library | Used for | License |
|---|---|---|
| AndroidX (AppCompat, Core KTX, Lifecycle, Activity Compose, Navigation Compose, DataStore) | App framework, navigation, settings storage | Apache-2.0 |
| Jetpack Compose (BOM 2024.02.00) and Material 3 | UI | Apache-2.0 |
| Kotlin and kotlinx.coroutines | Language runtime and background audio/DSP work | Apache-2.0 |
| Bouncy Castle (`bcprov-jdk15on` 1.70) | X25519 key exchange | Bouncy Castle License (MIT-style) |

AES-GCM, HMAC and the Android Keystore come from the Android platform and the JDK.

**Standard algorithms implemented from public descriptions:** BFSK/MFSK modulation, Barker-13 sync, CRC-16-CCITT and CRC-32, Hamming(7,4), IMA-ADPCM (standard step and index tables), and linear predictive coding for the GT-LPC8 voice codec.

---

## License
MIT License. Copyright (c) 2026 GhostTalk Team. See `LICENSE`.
