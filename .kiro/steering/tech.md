# GhostTalk: tech stack

## Desktop (Python)

- Python 3.10 or newer. Developed on Windows with Anaconda Python.
- GUI: PySide6 (Qt for Python).
- Signal processing: numpy, scipy.
- Cryptography: `cryptography` (X25519, HKDF-SHA256, AES-256-GCM). SAS code from SHA-256.
- Audio I/O: `sounddevice` (PortAudio) when installed. Otherwise a native WinMM recorder via `ctypes` and `winsound` for playback.
- Remembered-device keys are protected with Windows DPAPI (`ctypes`).
- `pydantic` is listed in requirements; check before assuming it is used.
- Tests: pytest, plus Hypothesis for property-based tests.
- Packaging: PyInstaller. `pyinstaller GhostTalk.spec` at the repo root builds the current exe into `dist\GhostTalk\`. `packaging/ghosttalk.spec` is an unverified single-file alternative. There is no build script.

Install: `pip install -r requirements.txt`. Run: `python main.py`. Test: `python -m pytest tests -q`.

## Android (Kotlin)

- Kotlin 1.9.22, Jetpack Compose (BOM 2024.02.00), Material 3, Navigation Compose.
- Android Gradle Plugin 8.2.2, Gradle 8.4, Java 17 for the Gradle JDK. compileSdk and targetSdk 34, minSdk 26.
- Bouncy Castle (`bcprov-jdk15on` 1.70) for X25519. AES-GCM from the JDK.
- Android Keystore wraps stored pairing keys.
- Coroutines for audio and DSP work off the main thread.
- No Android unit tests exist in the repo. Python tests cover the desktop code only.

## Protocol constants (must match on both platforms)

- Sample rate 16000 Hz. BFSK mark 1800 Hz, space 2200 Hz, 100 baud, Barker-13 sync.
- Frame: preamble `AA AA`, sync `3D 4E`, 13-byte header, payload up to 512 bytes, CRC-16-CCITT, trailer `7E`.
- Keys: protocol v2 derives separate send and receive keys. See `docs/PROTOCOL.md` and `docs/SECURITY.md`.

When you change a constant, packet layout or key derivation, change the Python and the Kotlin side in the same task and update the docs.

## Build tools

- PyInstaller for the Windows exe (`pyinstaller GhostTalk.spec`).
- Android Studio or Gradle for the APK. The repo has no `gradlew` script, so use Android Studio or a locally installed Gradle 8.4.
