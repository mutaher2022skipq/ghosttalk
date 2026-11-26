# GhostTalk Acoustic Performance & Benchmark Report

## 1. Simulated text-modem benchmark

Source: `scripts/benchmark.py` (run with `python scripts/benchmark.py`). The script builds `TEXT_MESSAGE` frames with a 32-byte payload, modulates them with the BFSK modem (mark 1800 Hz, space 2200 Hz, 100 baud, 16000 Hz sample rate), adds white Gaussian noise at the given SNR, demodulates, and parses the result. It counts a packet as passed only if exactly one packet with the original payload comes out.

This is a **simulation**: no speaker, microphone, room echo or distance is involved. Over-the-air results are worse and depend on the hardware and the room.

Result of one run (5 packets per SNR level, the script's default):

| Simulated SNR | Packets | Packet error rate | Goodput (payload bit/s) |
|---|---|---|---|
| 30 dB | 5 | 0% | 57.3 |
| 20 dB | 5 | 0% | 57.3 |
| 15 dB | 5 | 0% | 57.3 |
| 10 dB | 5 | 0% | 57.3 |

57.3 bit/s is the ceiling set by the frame overhead at 100 baud: a 32-byte payload travels in a frame with preamble, sync, 13-byte header, CRC and trailer. The script does not measure bit error rate, and it does not test SNR below 10 dB. Five packets per level is too few to estimate a low packet error rate; increase `num_packets` in the script for a tighter number.

## 2. Voice messages

Voice is store-and-forward, not live. Numbers below come from the codec and modem parameters in the code (`core/codec/lpc_voice.py`, `core/dsp/mfsk.py`, `communication/voice_message.py`); they are not a separate measurement.

- Codec: GT-LPC8, 8000 Hz audio, 40 ms frames, 44 bits per frame, 1,100 bit/s.
- Maximum recording: 5 s per message, split into 1-second fragments.
- Modem: 17-tone IFK, 4 bits per symbol, about 4x faster than the text modem.
- Air time: about 3.8 s per second of speech, so a 3 s message takes about 11 s to send.
- A lost fragment becomes a gap of silence; the other fragments still play.

## 3. Not measured

CPU use, memory use and end-to-end latency on real hardware have not been measured. Earlier versions of this file listed figures for these; they were not backed by a measurement and have been removed.
