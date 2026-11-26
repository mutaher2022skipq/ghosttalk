# Tasks: automatic channel switching and recovery

Order matters: each task builds on the earlier ones and ends with passing tests. Test files are listed per task. Do not wire anything into the UI before task 12, and do not describe a feature as working in the docs until its wiring task is done (task 14).

Run after every task:

```
python -m pytest tests -q -p no:cacheprovider
```

Run only this feature's tests:

```
python -m pytest tests/unit/test_link_mode.py tests/unit/test_link_monitor.py tests/unit/test_transfer_codec.py tests/unit/test_reliable_transfer.py tests/unit/test_channel_manager.py tests/property/test_recovery_properties.py -q -p no:cacheprovider
```

Requirement numbers refer to `requirements.md`. Property numbers (P1 to P16) refer to `design.md`.

- [x] 1. Fix `BitInterleaver` padding (prerequisite, independent of the feature)
  - Left-align the last partial byte in `BitInterleaver.interleave` in `core/error_correction/fec.py`, or pad the bit list to a multiple of 8 before packing.
  - Tests: add example regression test `tests/unit/test_fec.py::test_interleaver_partial_byte_regression` for `data=b'\x00\x10', rows=3`. The existing `tests/property/test_fec_properties.py::test_interleaver_round_trip` must pass.
  - Why first: the suite was red when this spec was written, and the steering rule requires all tests to pass before any change ends.
  - Done: `interleave` now pads the bit list to a whole byte before packing. The full suite passes (119 tests).

- [ ] 2. Link modes and airtime (`core/channel/link_mode.py`)
  - `LinkMode`, `raw_bitrate`, `frame_airtime_s`, `more_robust`, `less_robust`.
  - Tests in `tests/unit/test_link_mode.py`: ladder order and bounds; `frame_airtime_s` equals the real modulator output length within 1 symbol for BFSK_100 and MFSK on a sample frame (P15 part 2).
  - Requirements: R2.5.

- [ ] 3. Link quality monitor (`core/channel/link_monitor.py`)
  - `LinkQualityMonitor` with an injected clock, a lock, failure window and recovery counter.
  - Tests in `tests/unit/test_link_monitor.py`: SNR ignored when no transfer is active; 3 failures in the window gives `DEGRADED`; failures outside the window do not count; NaN and infinity are ignored; recovery needs 5 good observations.
  - Property tests in `tests/property/test_recovery_properties.py`: P13, P14.
  - Requirements: R1.1 to R1.7, R4.3.

- [ ] 4. Transfer codec and message types (`core/protocol/transfer.py`)
  - Add `MessageType.DATA_CHUNK = 0x10`. Keep `ACK = 0x09`. Update `is_valid`.
  - `encode_chunk`, `decode_chunk`, `split_payload`, `encode_ack`, `decode_ack`, with the length and range checks from R5.9.
  - Tests in `tests/unit/test_transfer_codec.py`: example vectors, wrong lengths, index out of range, count above limit. Check that `FrameDecoder` and `MfskDemodulator` accept type 0x10.
  - Property tests: P4, P5 (decoder part).
  - Docs: update `docs/PROTOCOL.md` section on message types. Add the missing rows for 0x0E and 0x0F while there.
  - Requirements: R5.1, R5.2, R5.9, R10.2.

- [ ] 5. Reliable sender (`communication/reliable_transfer.py`, `ReliableSender`)
  - Add small `Scheduler` and `Clock` interfaces plus fake versions in `tests/support/` (or `tests/property/strategies.py` neighbour module).
  - Per-chunk attempt counting, `on_ack`, `on_timeout`, `on_mode_changed`, `cancel`, progress and finished callbacks. Timeout from `frame_airtime_s`.
  - Tests in `tests/unit/test_reliable_transfer.py`: only unacked chunks are resent; exhausted retries give `FAILED` with the right count; `cancel` stops timers; refused payloads return None and send nothing.
  - Property tests: P6, P7, P15 (timeout part).
  - Requirements: R5.1, R5.2, R5.6 to R5.8, R6.1, R6.6.

- [ ] 6. Reliable receiver (`communication/reliable_transfer.py`, `ReliableReceiver`)
  - Per (sender id, transfer id) state, ACK bitmap, one-time delivery, recently-completed set (32), at most 4 open transfers, 120 s idle discard.
  - Tests in `tests/unit/test_reliable_transfer.py`: duplicate after completion is ACKed and not redelivered; the fifth open transfer evicts or rejects per the documented rule; an idle transfer is discarded; a count that disagrees with earlier chunks is dropped.
  - Property test: P5 (receiver part).
  - Requirements: R5.3 to R5.5, R5.9, R5.10, R6.3, R6.5.

- [ ] 7. Lossy loopback harness and end-to-end sender/receiver properties
  - `LossyLoopbackChannel` in `tests/support/` (script of deliver, drop, duplicate, delay), connecting a `ReliableSender` and a `ReliableReceiver` with fake clock and scheduler.
  - Property tests: P1 and P2.
  - Requirements: R6.2, R6.3.

- [ ] 8. Acoustic channel transmit modes and CRC callback
  - Add base-class defaults on `PhysicalChannel`: `is_available`, `supported_modes()`, `tx_mode`, `set_tx_mode()`. Keep them non-abstract.
  - `AcousticChannel`: `set_tx_mode` for `MFSK` and `BFSK_100`, `supported_modes`, `on_crc_failure` callback fired where `crc_errors` increases. `OpticalChannel.is_available` returns False.
  - Tests in `tests/integration/test_acoustic_channel.py`: a packet sent in each mode decodes on a loopback of `AcousticChannel` with the simulated capture; the CRC callback fires when a corrupted frame is fed; the optical stub is unavailable.
  - Requirements: R2.3, R3.3.

- [ ] 9. (Optional, see open question 1) `BFSK_50` robust mode
  - Second `AcousticModulator(symbol_rate=50)` and a second streaming demodulator in the receive loop. Measure the extra CPU in the receive callback before enabling.
  - Tests in `tests/dsp/test_bfsk50.py`: loopback with and without added noise; a BFSK_50 frame is decoded while BFSK_100 and MFSK receivers run; the existing 100 baud tests still pass.
  - If skipped, remove `BFSK_50` from `LinkMode` and from P9 to P12 bounds.
  - Requirements: R2.3, R10.5.

- [ ] 10. Channel manager (`core/channel/channel_manager.py`)
  - `ChannelManager(PhysicalChannel)` with the ladder, channel fallback, cooldown, one packet callback, `LinkStatus` and `on_status_changed`. Callbacks run outside the lock and never raise.
  - Tests in `tests/unit/test_channel_manager.py`: step down on `DEGRADED`; cooldown blocks a second change; fallback to a fake second channel when available; `NO_FALLBACK` with only the acoustic channel; recovery steps up once; the packet callback survives a channel switch.
  - Property tests: P9, P10, P11, P12, P16.
  - Requirements: R2.1 to R2.5, R3.1, R3.2, R3.4, R4.1, R4.2.

- [ ] 11. Session integration (`communication/session.py`)
  - `send_reliable_text`, routing of `DATA_CHUNK` and `ACK` after the existing session id, encryption and decrypt checks, transfer callbacks, `close()` cancels the sender. A resend builds a new packet with `_take_seq()`.
  - Tests in `tests/property/test_voice_and_session_properties.py` or a new `tests/integration/test_reliable_session.py`: unencrypted chunk dropped in an encrypted session; transfer survives a scripted loss over two sessions with real ciphers; a retransmission is accepted by the replay window.
  - Property tests: P3 (with a mode switch mid-transfer) and P8.
  - Requirements: R5.1, R6.4, R7.1, R7.2.

- [ ] 12. Service wiring and diagnostics (`services/communication_service.py`, `services/diagnostics_service.py`)
  - Build the monitor and manager and pass the manager to pairing, reconnect and session. Set the packet callback on the manager only. Feed SNR from `DiagnosticsService` on a timer while a transfer is active. Write the real counters into `DiagnosticsService`. Expose `on_link_status`.
  - Tests: `tests/integration/test_service_wiring.py` builds the service with `SimulatedAudioCapture` and a fake playback, checks that counters change after traffic, and that a failed ACK path produces a status callback.
  - Keep the pairing and reconnect flows working. Existing integration tests must still pass.
  - Requirements: R1.2, R1.3, R8.5, R9.1.

- [ ] 13. UI status (`ui/components/link_status_badge.py`, screens)
  - Badge component, progress line, `SENT` then `DELIVERED` text markers, mode and channel on the diagnostics screen. Connect service callbacks to Qt `Signal`s.
  - Tests: unit test for the badge text and colour mapping as a pure function. Otherwise manual check (see commands below), because the repo has no UI tests.
  - Requirements: R8.1 to R8.4, R8.6, R9.2, R7.4.

- [ ] 14. Docs and honesty pass
  - `docs/PROTOCOL.md`: `DATA_CHUNK`, ACK payload, mode table, retry rules. `docs/SECURITY.md`: fresh sequence numbers for resends, unencrypted-session caveat. `README.md` and `.kiro/steering/product.md`: move the feature from "not working" to "working" only for what the app reaches. Optical fallback stays "not working".
  - Requirements: R10.2, R10.3.

- [ ] 15. Android parity (Kotlin)
  - Mirror in `android/app/src/main/java/com/ghosttalk/app/`: `protocol/` (message type 0x10, chunk and ACK codec), `communication/` (receiver with dedupe and ACK, sender and retry), `dsp/` (BFSK_50 receive only if task 9 is kept). Behavior must equal the Python twin byte for byte.
  - There are no Android unit tests in the repo. Add cross-platform test vectors under `docs/` or `tests/vectors/` generated by the Python codec, and check them in a Kotlin unit test if the Gradle test setup is added.
  - Requirements: R10.2. Until this task is done, mark the feature as desktop-to-desktop in the docs.

- [ ] 16. Hardware smoke test script (`scripts/recovery_smoke_test.py`)
  - Two laptops: send a 1.2 KB message at different distances and with a masking noise source, print mode changes, SNR, retries and delivery. Used to tune the constants in `requirements.md`.
  - No automated test. The script must not run in the test suite.

## Commands to run yourself

FEC property tests (red before task 1, green since):

```
python -m pytest tests/property/test_fec_properties.py -q -p no:cacheprovider
```

After each task (full suite):

```
python -m pytest tests -q -p no:cacheprovider
```

Only the property tests for this feature:

```
python -m pytest tests/property/test_recovery_properties.py -q -p no:cacheprovider
```

Show the Hypothesis example that failed, with more detail:

```
python -m pytest tests/property/test_recovery_properties.py -q -p no:cacheprovider --hypothesis-show-statistics
```

Manual UI check after task 13 (two terminals on two machines, or one machine with a loopback device):

```
python main.py
```

Hardware smoke test after task 16:

```
python scripts/recovery_smoke_test.py
```
