# Talking without a network: building GhostTalk with Kiro

*Draft. Replace the bracketed placeholders before publishing.*

Turn off Wi-Fi. Turn off Bluetooth. Put your phone in airplane mode. Can two devices still exchange a private message?

They can, if they are willing to sing to each other. GhostTalk is a Windows app and an Android app that send encrypted text and short voice messages as audible tones: one device plays them through its speaker, the other decodes them from its microphone. We built it for [Kiroween 2026] with Kiro.

## The modem

The text modem uses binary frequency-shift keying: 1800 Hz for a one, 2200 Hz for a zero, 100 symbols per second. A frame starts with a preamble and a Barker-13 sync pattern, so the receiver can find the start of a message in room noise. Then come a 13-byte header, up to 512 bytes of payload, and a CRC-16.

We stayed in the audible range on purpose. Ultrasonic tones sound attractive, but many phone microphones filter them out, and they fade quickly over distance.

The cost is speed. In simulation, text gets about 57 bits per second of goodput. That is fine for "I'm in the basement, all OK", and useless for photos.

## Voice in 1,100 bits per second

Push-to-talk needed a voice codec small enough for this channel, so we wrote one: GT-LPC8. It models speech as a pitch, a gain and eight reflection coefficients per 40 ms frame, which comes to 44 bits per frame, or 1,100 bits per second. Voice uses a second, faster modem with 17 tones and 4 bits per symbol.

Even so, a second of speech takes about 3.8 seconds to send. So GhostTalk does what a careful walkie-talkie user would do: you hold TALK, speak for up to five seconds, release, and the message is sent. If one part is lost, it becomes a short gap of silence and the rest still plays.

## Security over an open channel

Anyone in the room can hear the tones, so sound gives no privacy at all. Pairing uses an X25519 key exchange, and both screens show a 4-digit code derived from the shared secret. If the codes match, nobody sat in the middle. Messages are encrypted with AES-256-GCM.

One detail we got wrong at first: both devices number their packets from 1. With a single shared key, the two devices would encrypt different messages with the same key and nonce, which breaks GCM. Protocol v2 derives a separate key for each direction.

We also removed an early "manual session code" shortcut that joined a session without encryption. Now every session comes from a confirmed pairing or a reconnect to a remembered device.

## How Kiro helped

**Steering files** carried the rules we kept forgetting: the protocol constants that must match in Python and Kotlin, "never log message text or keys", and "do not call a feature working unless the running app reaches it and it is tested".

**A hook** ran the full test suite every time a Python file was saved and reported the result in two lines.

**Property-based tests** with Hypothesis checked round trips for framing, crypto, voice packets and error correction. One of them found a real bug: our bit interleaver lost data when the block size was not a multiple of 8. We fixed the code, not the test.

**A spec** for the next feature, automatic recovery when the link gets worse, broke the work into 16 tasks with tests for each. Only the first one is done so far.

## What doesn't work yet

We wrote down what is not finished. Error correction, retransmission and an optical channel exist in the repository but are not used by the app. The Android app has no automated tests yet.

## Try it

[Repository link] · [Releases page with the Windows zip and the Android APK] · MIT License
