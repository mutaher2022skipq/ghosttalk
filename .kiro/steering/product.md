# GhostTalk: product overview

GhostTalk is an offline communication app. Two devices exchange encrypted text messages and short push-to-talk voice messages using only sound: one device plays tones through its speaker and the other decodes them from its microphone. It works phone to phone, phone to laptop and laptop to laptop.

There are two apps that share one protocol:

- Desktop app: Python and PySide6, Windows.
- Android app: Kotlin and Jetpack Compose, in `android/`.

## Who it is for

- People in places with no network: disaster areas, remote sites, basements, secure rooms.
- People who want a message that never touches Wi-Fi, cellular, Bluetooth or the internet.
- Students and hobbyists interested in how acoustic modems and digital signal processing work.

## Why offline communication matters

- Networks fail. Phones and laptops still have a speaker and a microphone.
- No network means no account, no server, no cloud log and no metadata held by a provider.
- An air-gapped machine can still exchange short messages without a network port.

## What exists today (keep docs honest)

- Working: acoustic BFSK modem (1800/2200 Hz, 100 baud), pairing with a 4-digit security code, X25519 + AES-256-GCM, text messages, CRC-16 integrity, push-to-talk voice messages (GT-LPC8 codec, 17-tone modem), reconnect to remembered devices, live signal diagnostics.
- Built but not wired into the app: Hamming(7,4) FEC, retransmission queue, 4-FSK modulator, voice activity detector, message history.
- Not working: optical channel (stub only), machine-learning channel selection (`ai/` is a rule-based scorer that the app does not call).

Do not describe a feature as working unless the code path is reachable from the running app. The throughput is low (about 57 bit/s of goodput for text), so GhostTalk is for short messages, not files or live calls.

## Product rules

- No networking code and no internet permission in either app.
- Standard cryptography only. Never invent a cipher.
- Pairing requires the user to compare the 4-digit code on both screens.
