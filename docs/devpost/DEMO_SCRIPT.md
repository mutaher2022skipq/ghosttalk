# Demo video script (Resurrection category, under 3 minutes)

Kiroween rules: the video must be under 3 minutes, public on YouTube, show the project running on the real devices, and contain no third-party trademarks or copyrighted music without permission.

## Before recording

- Windows laptop running `GhostTalk.exe` from the current release.
- Android phone with the current `app-debug.apk`.
- Phone in airplane mode. Laptop Wi-Fi and Bluetooth off. Both visible on camera.
- Devices 0.5 to 1 m apart, laptop speakers at about 50%, quiet room.
- Screen recording on the laptop (for example OBS Studio) and a second camera (a phone on a stand) filming both devices.
- Record the voice-over afterwards. Speaking during a transmission disturbs the acoustic link.
- Do not use a recorded dial-up sound unless you have the rights. GhostTalk's own tones work as the "modem" sound.

## Shots

| Time | Screen | Voice-over |
|---|---|---|
| 0:00–0:15 | Title card "GhostTalk · Resurrection", then a few seconds of GhostTalk's own tones over an old-computer image you have rights to | "In the 90s, computers talked over phone lines using sound. That technology is dead. We brought it back." |
| 0:15–0:30 | Both devices on the desk. Close-up of phone airplane mode and laptop Wi-Fi off | "GhostTalk sends encrypted messages between a phone and a laptop using only the speaker and microphone. No Wi-Fi, no cellular, no Bluetooth. The Android app doesn't even request internet permission." |
| 0:30–1:00 | Laptop: CREATE ACOUSTIC SESSION (HOST). Phone: LISTEN & JOIN. Tones audible. Same 4-digit code on both screens. Both confirm | "The laptop plays a pairing beacon and the phone answers. They agree on keys with X25519, and both screens show the same 4-digit code. If the codes match, nobody in the middle is listening." |
| 1:00–1:30 | Type a short text on the laptop, press TRANSMIT. It appears on the phone. Reply from the phone | "Like an old modem, it uses two tones, 1800 and 2200 hertz, at 100 baud. What's new is that every message is encrypted with AES-256-GCM and checked with a CRC. It's slow, about 57 bits per second, so this is for short messages." |
| 1:30–2:05 | Hold PUSH TO TALK on the phone, say a short sentence, release. Laptop shows the parts arriving and plays it | "Push-to-talk records up to five seconds and compresses it with our own 1,100 bit-per-second voice codec. It goes out on a faster 17-tone modem. This is a voice message, not a live call." |
| 2:05–2:20 | Diagnostics screen with live signal levels | "Live diagnostics show signal level, SNR and frequency, so you can tell when a microphone is muted or too far away." |
| 2:20–2:45 | Kiro: `.kiro/steering`, the hook firing on save with "123 passed", the spec's `tasks.md`, a property test file | "We built it with Kiro. Steering files keep the Python and Kotlin apps byte-compatible and the docs honest. A hook runs all tests on every save. Property tests found a real bug in our interleaver." |
| 2:45–3:00 | End card: github.com/mutaher2022skipq/ghosttalk, "MIT License", "#KiroweenHackathon26" | "GhostTalk. A dead technology, resurrected for when the network is gone." |

Aim for about 2:50 so the video stays under the limit after editing.

## Do not show or say

- Do not call voice "real-time" or "live".
- Do not show or describe the optical channel, FEC, retransmission or the `ai/` scorer as working.
- Do not say the channel-recovery spec is implemented.
