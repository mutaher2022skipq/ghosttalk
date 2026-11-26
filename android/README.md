# GhostTalk Android

Native Android app that communicates with the GhostTalk Windows desktop via acoustic signals.
Same protocol, same frequencies — full cross-platform interoperability.

## How to Build

### 1. Open in Android Studio
- Open Android Studio → **File → Open** → select the `android/` folder.
- Wait for Gradle sync to complete (it downloads dependencies automatically).

### 2. Set up local.properties
Android Studio creates `local.properties` automatically with your SDK path.
If it doesn't, copy `local.properties.template` → `local.properties` and set `sdk.dir`.

### 3. Run on device
- Enable **Developer Options** → **USB Debugging** on your Android phone.
- Connect via USB.
- Click **Run ▶** in Android Studio and select your device.

### 4. Build an installable APK
- **Build → Build Bundle(s) / APK(s) → Build APK(s)**, or from the command line with a locally installed Gradle 8.4 and JDK 17: `gradle assembleDebug` (the repo has no `gradlew` script).
- This builds the **debug** APK, signed with the Android debug key: `app/build/outputs/apk/debug/app-debug.apk`. This is the APK to sideload.
- A release build (`gradle assembleRelease`) goes to `app/build/outputs/apk/release/app-release-unsigned.apk`. `app/build.gradle` has no signing config, so that APK is unsigned and Android will not install it until you sign it with your own keystore. Keep the keystore and its passwords out of the repository.

## Cross-Platform Interoperability

| Parameter       | Desktop (Python)      | Android (Kotlin)       |
|-----------------|-----------------------|------------------------|
| Sample Rate     | 16,000 Hz             | 16,000 Hz              |
| Symbol Rate     | 100 baud              | 100 baud               |
| Mark Freq       | 1,800 Hz              | 1,800 Hz               |
| Space Freq      | 2,200 Hz              | 2,200 Hz               |
| Pilot Freq      | 1,400 Hz              | 1,400 Hz               |
| Sync Sequence   | Barker-13             | Barker-13              |
| CRC             | CRC-16-CCITT (0x1021) | CRC-16-CCITT (0x1021)  |
| Crypto          | X25519 + AES-256-GCM  | X25519 (BouncyCastle) + AES-256-GCM |
| Voice Codec     | GT-LPC8 (1,100 bit/s) | GT-LPC8 (`audio/VoiceCodec.kt`) |
| Voice Modem     | 17-tone IFK (`core/dsp/mfsk.py`) | 17-tone IFK (`dsp/MfskModem.kt`) |
| Frame Format    | PROTOCOL.md           | FrameCodec.kt          |

## Testing: Mobile ↔ Desktop

1. Place your phone and PC **within 1–2 metres** of each other.
2. On the **PC (Host)**: click **CREATE ACOUSTIC SESSION (HOST)**.
3. On the **Phone (Client)**: tap **LISTEN & JOIN ACOUSTIC SESSION**.
4. The phone's mic picks up the CPFSK beacon from the PC speaker.
5. Both devices display the **same 4-digit SAS code** — verify visually.
6. Both press **CONFIRM** → encrypted session established.
7. Text chat and push-to-talk **voice messages** now work in both directions. Push-to-talk records up to 5 s, then sends it as a voice message (about 3.8 s of air time per second of speech). It is not a live call: the other side plays the message after it has arrived.

## Android-Specific Notes

- Uses `AudioManager.MODE_IN_COMMUNICATION` to disable hardware echo cancellation
  that would otherwise notch out the FSK tones.
- Requires `RECORD_AUDIO` permission — granted on first launch.
- Minimum Android API 26 (Android 8.0 Oreo).
- Foreground service keeps the microphone alive in the background.
