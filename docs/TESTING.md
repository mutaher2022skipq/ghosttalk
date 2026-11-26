# GhostTalk Testing Guide

## 1. Automated Unit & Integration Tests
Run the complete automated test suite using `pytest` (119 tests, about 45 s, no microphone or speaker needed):

```powershell
python -m pytest tests -q -p no:cacheprovider
```

Android code has no automated tests.

### Test Coverage Areas:
1. **CRC Verification (`tests/unit/test_crc.py`)**:
   - Standard CRC-16-CCITT and CRC-32 checksum calculations.
   - Single-bit and multi-bit corruption detection.
2. **Forward Error Correction (`tests/unit/test_fec.py`)**:
   - Hamming(7,4) single-bit error correction verification.
   - Block interleaver / deinterleaver roundtrip under burst noise.
3. **Protocol Framing (`tests/unit/test_protocol.py`)**:
   - Header serialization, sync word locking, frame encoding/decoding.
   - Stream parser noise rejection and multi-frame extraction.
4. **Cryptography & Security (`tests/unit/test_crypto.py`)**:
   - X25519 key generation, ECDH shared secret derivation.
   - SAS 4-digit code calculation consistency across both peers.
   - AES-256-GCM authenticated encryption, replay attack window testing, and ciphertext tampering rejection.
5. **Speech Codecs (`tests/unit/test_speech_codec.py`, `tests/unit/test_lpc_voice.py`)**:
   - IMA-ADPCM 4:1 compression and signal correlation check.
   - GT-LPC8 voice codec (44-bit frames, 1,100 bit/s): bit packing and encode/decode.
6. **DSP & Demodulation (`tests/dsp/test_modulation.py`)**:
   - Bandpass filter attenuation outside passband.
   - Signal analyzer RMS, peak frequency, and SNR estimation.
   - End-to-end continuous-phase FSK loopback.
7. **End-to-End Integration (`tests/integration/test_acoustic_channel.py`)**:
   - Packet -> Frame -> Audio -> Noisy Channel (20 dB SNR) -> Demodulation -> Verified Packet.
8. **Voice modem and messages (`tests/dsp/test_mfsk.py`, `tests/dsp/test_streaming_demod.py`, `tests/integration/test_voice_message.py`, `tests/unit/test_voice_packetizer.py`)**:
   - 17-tone voice modem loopback, streaming demodulation, fragmenting and reassembling voice messages.
9. **Reconnect and keys (`tests/integration/test_reconnect.py`, `tests/unit/test_directional_keys.py`, `tests/unit/test_known_devices.py`)**:
   - Remembered-device reconnect, separate send and receive keys, stored-key round trip.
10. **Not-wired-in modules (`tests/unit/test_history.py`, `tests/unit/test_vad.py`, `tests/unit/test_sequence.py`, `tests/ai/test_channel_selector.py`)**:
    - Unit tests for code the app does not call yet.
11. **Hypothesis property tests (`tests/property/`)**:
    - `test_framing_properties.py`: frame encode/decode and stream-parser round trips.
    - `test_crypto_properties.py`: encryption round trips in both key directions, tamper and replay rejection.
    - `test_fec_properties.py`: Hamming and interleaver round trips. This test found the interleaver padding bug (regression test: `tests/unit/test_fec.py::test_interleaver_partial_byte_regression`).
    - `test_voice_and_session_properties.py`: voice packetizing and session behavior.
    - Sizes and `max_examples` are bounded so the suite stays fast.

## 2. Hardware Diagnostic Scripts
- **Test sound devices**:
  ```powershell
  python scripts/device_diagnostics.py
  ```
- **Interactive speaker & microphone test**:
  ```powershell
  python scripts/audio_test.py
  ```
- **Acoustic channel simulation harness**:
  ```powershell
  python scripts/modem_test.py
  ```
- **Performance benchmarks across SNR levels**:
  ```powershell
  python scripts/benchmark.py
  ```

## 3. Physical Two-Computer Air-Gap Test Protocol
1. Place Computer A and Computer B on the same desk (distance: 0.5 to 2 meters).
2. Set speakers to moderate volume (~40-60%).
3. Computer A: Click **CREATE ACOUSTIC SESSION (HOST)**.
4. Computer B: Click **LISTEN & JOIN ACOUSTIC SESSION**.
5. Once discovery beacon is heard and decoded, verify that both screens show the **exact same 4-digit SAS pairing code**.
6. Click **CONFIRM SECURITY CODE & ENTER** on both computers.
7. Test text messaging: Type "Hello from Node A" and click **TRANSMIT**. Computer B displays the message with **✓ CRC-VERIFIED** badge.
8. Test push-to-talk voice messages: hold the large circular **PUSH TO TALK** button, speak for up to 5 s into Computer A's microphone, and release. Computer B shows the parts arriving and plays the message when all parts are in (a 3 s message takes about 11 s on air).
