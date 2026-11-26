# Social post drafts

Replace `[repo link]` before posting. Each version starts with the required hashtag.

## Short (X / Bluesky, under 280 characters)

#KiroweenHackathon26 GhostTalk: encrypted text and push-to-talk voice messages between phones and laptops using only sound. No Wi-Fi, no cellular, no Bluetooth. Built with Kiro steering, hooks, specs and property tests. [repo link]

## Longer (LinkedIn / Mastodon)

#KiroweenHackathon26

What if the network is gone? GhostTalk lets a Windows laptop and an Android phone exchange encrypted messages using only their speakers and microphones.

- Pairing with a 4-digit code check, X25519 and AES-256-GCM
- Text at about 57 bit/s over audible tones
- Push-to-talk voice messages with our own 1,100 bit/s codec
- No networking code at all

Built with Kiro: steering files kept the Python and Kotlin apps byte-compatible, a hook ran our 123 tests on every save, and a Hypothesis property test found a real bug in our interleaver.

[repo link]
