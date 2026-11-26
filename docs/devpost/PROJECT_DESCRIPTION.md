# GhostTalk: project description (Devpost)

## Tagline

Encrypted messages between phones and laptops using only sound. No Wi-Fi, no cellular, no Bluetooth, no internet.

## Inspiration

Networks fail in the places where people most need to talk: disaster areas, remote sites, basements, secure rooms. Every phone and laptop still has a speaker and a microphone. We wanted to see how far those two parts alone could carry a private message.

## What it does

Two devices pair by playing tones to each other. Both screens show a 4-digit security code; the users check that the codes match and confirm. From then on the devices exchange:

- **Encrypted text messages**, sent as audible tones and checked with CRC-16.
- **Push-to-talk voice messages**: hold TALK, speak for up to 5 seconds, release. The message is compressed, encrypted and played as tones; the other device plays it when it has arrived.

Devices remember each other, so the next session starts without the code check. It works phone to phone, phone to laptop and laptop to laptop: the Windows desktop app and the Android app speak the same protocol.

There is no networking code in either app, and the Android app does not request the internet permission.

## How we built it

- **Desktop:** Python, PySide6, numpy, scipy, and the `cryptography` library.
- **Android:** Kotlin, Jetpack Compose, coroutines, Bouncy Castle for X25519.
- **Modem:** continuous-phase BFSK (1800 / 2200 Hz, 100 baud) with Barker-13 sync for pairing and text, and a 17-tone voice modem (4 bits per symbol) for voice messages.
- **Voice codec:** GT-LPC8, a small linear-predictive codec we wrote: 8 kHz audio, 40 ms frames, 44 bits per frame, 1,100 bit/s.
- **Security:** X25519 key exchange, HKDF-SHA256, AES-256-GCM with separate keys for each direction, a replay window, and a 4-digit code derived with SHA-256. Remembered-device keys are protected with Windows DPAPI and the Android Keystore.
- **Kiro:** steering files, a test-on-save hook, a spec for the next feature, and Hypothesis property tests. See `docs/devpost/KIRO_USAGE.md`.

## Challenges

- **Speed.** Sound is slow. Text gets about 57 bit/s of goodput in simulation, so we had to keep frames small and write our own low-rate voice codec. Voice takes about 3.8 s of air time per second of speech, which is why push-to-talk sends recorded messages instead of a live call.
- **Real microphones.** Laptop microphones that send silence or a stuck signal, Bluetooth headsets that steal the audio route, and echo cancellation that removes our tones. We added a microphone probe script and live signal diagnostics to find these problems.
- **Two platforms, one byte layout.** The Python and Kotlin code must produce the same frames, the same keys and the same voice bitstream.
- **Key reuse.** Both devices number their packets from 1. With one shared key that would reuse (key, nonce) pairs, so protocol v2 derives a separate key for each direction.

## Accomplishments

- Text and voice messages work between a Windows laptop and an Android phone without any network.
- 123 automated tests, including Hypothesis property tests for framing, crypto, FEC, voice packetizing and sessions. They run without a microphone or speaker.
- A property test found a real data-loss bug in the bit interleaver; we fixed the code and kept a regression test.

## What we learned

- How acoustic modems work in practice: sync words, symbol timing, and why ultrasonic tones are unreliable on phone microphones.
- Property-based tests find edge cases that example tests miss.
- Keeping the docs honest takes active work. We used a Kiro steering rule that says a feature is only "working" if the running app reaches it and it is tested.

## Limitations (honest status)

- Built but not wired into the app: Hamming(7,4) error correction, bit interleaver, retransmission queue, 4-FSK modulator, voice activity detector, message history.
- Not working: the optical (screen or LED to camera) channel is a stub, and `ai/` is a rule-based scorer the app does not call.
- The Android app has no automated tests in this repository.
- Throughput is low. GhostTalk is for short messages, not files or calls.

## What's next

The spec in `.kiro/specs/channel-recovery/` plans link-quality monitoring, reliable transfer with acknowledgments and retries, and switching to a more robust modem when the link gets worse. Task 1 of 16 is done.

## Built with

python, pyside6, numpy, scipy, cryptography, kotlin, jetpack-compose, bouncy-castle, pytest, hypothesis, pyinstaller, kiro
