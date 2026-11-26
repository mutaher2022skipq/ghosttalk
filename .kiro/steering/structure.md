# GhostTalk: project structure

```
main.py              Desktop entry point
app/                 Startup: Qt application, logging setup, constants
core/                Hardware-independent engine (no UI)
  audio/             Microphone capture, speaker playback, device list, ring buffers
  dsp/               BFSK and MFSK modems, filters, Barker sync, signal analysis
  protocol/          Packet, frame encode/decode, stream parser, message types
  error_correction/  CRC-16/32 (used); Hamming(7,4), interleaver, retransmission (not wired in)
  codec/             IMA-ADPCM, GT-LPC8 voice codec, VAD, voice packetizer
  crypto/            X25519 handshake, key derivation, AES-GCM session cipher, replay window
  channel/           PhysicalChannel base, acoustic channel (works), optical channel (stub)
  optical/           Starter code for camera and LED, not connected
communication/       Pairing, reconnect to known devices, session, floor control, voice messages
services/            CommunicationService (wires everything together), diagnostics service
storage/             Settings, known devices (DPAPI protected), message history (unused)
config/              Alternative settings system, not used by the app
ai/                  Channel quality scoring and failure prediction (rule-based, not called by the app)
ui/                  PySide6 screens, components, theme
android/             Kotlin and Compose app; mirrors core/, communication/ and crypto/
tests/               pytest tests: unit/, dsp/, integration/, ai/, property/ (Hypothesis)
scripts/             Hardware tests and benchmarks
GhostTalk.spec       PyInstaller spec used for the current exe (folder build)
packaging/           Alternative single-file PyInstaller spec (not verified)
docs/                Architecture, protocol, security, DSP, testing, and Devpost material (docs/devpost/)
.kiro/               Steering, hooks, specs
```

## Responsibilities

- `core/` must not import from `ui/`, `services/` or `communication/`.
- `communication/` holds protocol behavior (pairing, sessions). It talks to a `PhysicalChannel`, never to audio hardware directly.
- `services/communication_service.py` is the only place that builds the object graph for the UI.
- `ui/` talks to `services/` only. Audio and radio callbacks arrive on non-GUI threads, so UI code must hop to the GUI thread with a Qt `Signal`.
- `android/app/src/main/java/com/ghosttalk/app/` has `dsp/`, `protocol/`, `crypto/`, `communication/`, `audio/`, `storage/`, `ui/`. Keep each file's behavior equal to its Python twin.
- New code in a folder marked "not used" is allowed, but do not describe it as a working feature until the app calls it.
