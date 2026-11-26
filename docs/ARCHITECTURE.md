# GhostTalk System Architecture

## 1. Overview
GhostTalk is an offline digital voice and text communication application engineered to operate without conventional wireless networking (no Wi-Fi, Bluetooth, Cellular, Internet, or external radio hardware). Instead, communication uses **acoustic waves** from the built-in speaker to the other device's microphone. An optical channel (screen or flashlight to camera) is planned: `core/channel/optical_channel.py` is a stub and `core/optical/` is starter code, and neither is connected to the app.

Modules marked *(not wired in)* in the diagram exist in the repository, but the running app does not call them.

```
+-----------------------------------------------------------------+
|                       USER INTERFACE                            |
|     PySide6 Tactical Console (Dark Mode / Glowing Indicators)   |
|  [Splash] [Home] [Pairing/SAS] [PTT Walkie-Talkie] [Text Chat]  |
|                 [Hardware Settings] [Diagnostics]               |
+-----------------------------------------------------------------+
                                |
                                v
+-----------------------------------------------------------------+
|                    COMMUNICATION SERVICES                       |
|   • Session State Management      • Half-Duplex Floor Control   |
|   • Acoustic Device Discovery     • Live Physical Telemetry     |
+-----------------------------------------------------------------+
                                |
                                v
+-----------------------------------------------------------------+
|                  SECURITY & PROTOCOL LAYER                      |
|   • X25519 Ephemeral Key Exchange • SAS 4-Digit Code Derivation |
|   • AES-256-GCM Session Cipher    • Monotonic Anti-Replay Window|
|   • Standard Protocol Packet Framing (Version, Type, Flags, CRC)|
|   • Hamming(7,4) FEC & Bit Interleaver       (not wired in)     |
|   • Retransmission queue / ACKs              (not wired in)     |
+-----------------------------------------------------------------+
                                |
                                v
+-----------------------------------------------------------------+
|               DIGITAL SIGNAL PROCESSING (DSP)                   |
|   • CP-BFSK 1800/2200 Hz, 100 baud (pairing, text)              |
|   • 17-tone IFK voice modem, 4 bits/symbol (voice messages)     |
|   • 4-FSK Modulator & AGC                    (not wired in)     |
|   • Hann / Raised-Cosine Symbol Pulse Shaping                   |
|   • 13-Bit Barker Code Synchronizer (Correlation Metric)        |
|   • Non-Coherent Quadrature Correlators (Mark / Space Energy)   |
|   • 4th-Order Butterworth Bandpass Pre-Filter                   |
+-----------------------------------------------------------------+
                                |
                                v
+-----------------------------------------------------------------+
|                      AUDIO HARDWARE LAYER                       |
|   • Unified Audio Manager (Safe Volume Limiter)                 |
|   • Windows Native WinMM Capture (Double-buffered Ring Buffer)  |
|   • PortAudio / Sounddevice & Native Winsound Playback          |
|   • Built-in Smartphone / Laptop Speakers & Microphones         |
+-----------------------------------------------------------------+
```

## 2. Component Structure
- `core/audio/`: Hardware abstraction layer with cross-platform device enumeration, ring buffers, and double-buffered audio capture.
- `core/dsp/`: Modulation, demodulation, synchronization, and real-time spectral analysis.
- `core/protocol/`: Framing, header packing, streaming parser, and CRC-16-CCITT integrity verification.
- `core/crypto/`: X25519 key exchange, SAS code calculation, and AES-256-GCM session encryption.
- `core/codec/`: Speech compression for the low-rate acoustic channel. Voice messages use the GT-LPC8 codec (`lpc_voice.py`: 8 kHz, 40 ms frames, 44 bits per frame, 1,100 bit/s). IMA-ADPCM and the voice activity detector are also here; the VAD is not wired in.
- `core/error_correction/`: CRC-16-CCITT is used on every frame. Hamming(7,4), the bit interleaver and the retransmission queue are not wired in.
- `core/channel/`: `AcousticChannel` (used) and `OpticalChannel` (stub, not connected).
- `storage/`: Settings and remembered devices (used). Message history is not wired in.
- `ai/` and `config/`: not called by the app.
- `communication/`: Floor control (push-to-talk state machine), pairing coordinator, reconnect to remembered devices, active session manager, and voice messages (record, split into fragments, reassemble).
- `ui/`: PySide6 graphical user interface following a dark military console aesthetic.
- `services/`: Unified service registry coordinating hardware and UI events.
- `docs/`: Technical specifications and porting documentation.
- `scripts/`: Diagnostic utilities and benchmark test harnesses.

## 3. Threading and Concurrency Model
1. **Main UI Thread**: Runs Qt event loop (PySide6). Never blocks on audio I/O or DSP computation.
2. **Audio Capture Thread**: Dedicated low-latency background thread capturing incoming PCM audio from the sound hardware into double-buffers.
3. **DSP Demodulator Thread**: Operates on audio chunks, executing bandpass filtering, Barker code synchronization, and quadrature energy correlation.
4. **Audio Playback Thread**: Dispatches outgoing acoustic waveform bursts asynchronously to avoid freezing the user interface.
