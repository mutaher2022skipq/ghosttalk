# Demo video script (target: under 3 minutes)

Check the hackathon rules for the exact length limit before recording. Record in a quiet room. Before recording, turn off Wi-Fi and Bluetooth on both devices and put the phone in airplane mode, so the "no network" claim is visible.

## Setup

- Windows laptop running `GhostTalk.exe` (rebuilt from the current code).
- Android phone with the current `app-debug.apk`.
- Devices 0.5 to 1 m apart. Laptop speakers at about 50% volume.

## Shots

| Time | Screen | Voice-over |
|---|---|---|
| 0:00–0:15 | Title card, then both devices on the desk | "When the network is gone, your phone and laptop still have a speaker and a microphone. GhostTalk sends encrypted messages using only sound." |
| 0:15–0:30 | Phone in airplane mode; laptop with Wi-Fi off | "No Wi-Fi, no cellular, no Bluetooth. The Android app does not even ask for internet permission." |
| 0:30–1:00 | Laptop: CREATE ACOUSTIC SESSION (HOST). Phone: LISTEN & JOIN. Tones audible. Both screens show the same 4-digit code. Both confirm. | "The laptop plays a pairing beacon. The phone answers. They agree on keys with X25519, and both screens show the same 4-digit code. We check it matches, so nobody in the middle can listen in." |
| 1:00–1:30 | Type a short text on the laptop, press TRANSMIT. It appears on the phone. Reply from the phone. | "Text is encrypted with AES-256-GCM, played as tones at 100 baud, and checked with a CRC on arrival. It's slow, about 57 bits per second, so this is for short messages." |
| 1:30–2:05 | Hold PUSH TO TALK on the phone, say a short sentence, release. Laptop shows the parts arriving and plays it. | "Push-to-talk records up to five seconds, compresses it with our own 1,100 bit-per-second voice codec, and sends it on a faster 17-tone modem. It's a voice message, not a live call." |
| 2:05–2:20 | Diagnostics screen with live signal levels | "Live diagnostics show signal level, SNR and frequency, which helps when a microphone is muted or broken." |
| 2:20–2:45 | Kiro: `.kiro/steering`, the hook firing on save with "119 passed", the spec's `tasks.md`, a property test file | "We built it with Kiro: steering files that keep both apps byte-compatible and the docs honest, a hook that runs the tests on every save, a spec for the next feature, and property tests that found a real bug in our interleaver." |
| 2:45–3:00 | End card: repo URL, "MIT License" | "GhostTalk: communication beyond networks." |

## Do not show or say

- Do not call voice "real-time" or "live".
- Do not show or describe the optical channel, FEC, retransmission or the `ai/` scorer as working.
- Do not say the channel-recovery spec is implemented.
