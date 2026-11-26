# GhostTalk Android Porting Architecture & Cross-Platform Protocol Guide

## 1. Architectural Mapping (Python to Android Kotlin)

| GhostTalk Python Architecture | Target Android Architecture | Native Implementation Notes |
|---|---|---|
| `core/audio/capture.py` | `android.media.AudioRecord` | AudioSource.VOICE_COMMUNICATION or MIC; read in Kotlin Coroutine `Dispatchers.IO` |
| `core/audio/playback.py` | `android.media.AudioTrack` | Usage USAGE_VOICE_COMMUNICATION, ContentType SPEECH |
| `core/dsp/modulation.py` | Kotlin DSP / NDK C++ | Vectorized math; precomputed sine lookup tables for CPFSK |
| `core/dsp/demodulation.py` | Kotlin DSP / NDK C++ | Quadrature correlators; Barker 13 correlation on sliding window |
| `core/protocol/frame.py` | Pure Kotlin / ByteBuffer | Strict big-endian binary compatibility with `docs/PROTOCOL.md` |
| `core/crypto/` | `AndroidKeystore` + BouncyCastle / Tink | Curve25519 keypair and AES/GCM/NoPadding (Java standard crypto) |
| `core/channel/optical_channel.py`| `androidx.camera.core.ImageAnalysis` | Planned, not implemented on either platform (the Python file is a stub) |
| `ui/` (PySide6) | Jetpack Compose | Dark tactical theme (`#0B0F14` background, `#00E5BF` cyan accents) |

---

## 2. Cross-Platform Protocol Test Vectors
To guarantee interoperability between Python and Android implementations, both must serialize and parse identical binary frames.

### Vector 1: Discovery Beacon
- **Input Parameters**:
  - `version`: `1`
  - `session_id`: `0xCAFEBABE` (3405691582)
  - `sender_id`: `0x1234` (4660)
  - `seq_num`: `1`
  - `msg_type`: `0x01` (`DISCOVERY`)
  - `flags`: `0x00`
  - `payload`: `b"GHOST"` (`[0x47, 0x48, 0x4F, 0x53, 0x54]`)
- **Binary Frame Layout**:
  ```
  Preamble:   AA AA
  Sync Word:  3D 4E
  Header:     01 CA FE BA BE 12 34 00 01 01 00 00 05
  Payload:    47 48 4F 53 54
  CRC16:      Computed via polynomial 0x1021 over (Header + Payload)
  Trailer:    7E
  ```

---

## 3. Android Acoustic Permission & Background Execution
On Android 10+ (API 29 to 34):
1. **Manifest Permissions**:
   ```xml
   <uses-permission android:name="android.permission.RECORD_AUDIO" />
   <uses-permission android:name="android.permission.FOREGROUND_SERVICE" />
   <uses-permission android:name="android.permission.FOREGROUND_SERVICE_MICROPHONE" />
   <uses-permission android:name="android.permission.WAKE_LOCK" />
   ```
2. **Foreground Service**:
   Microphone access when the screen is off or app is in the background requires a Foreground Service with type `microphone`:
   ```kotlin
   startForeground(
       NOTIFICATION_ID,
       notification,
       ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
   )
   ```
3. **Hardware Considerations**:
   Use `AudioManager.MODE_IN_COMMUNICATION` to prevent aggressive hardware acoustic echo cancellation from notching out the FSK tones.
