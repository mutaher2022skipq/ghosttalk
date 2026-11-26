# Design: automatic channel switching and recovery

## Overview

Three new pieces sit between the session and the audio hardware.

```
UI (Signal) <- CommunicationService <- LinkStatus callbacks
                     |
CommunicationSession --> ReliableSender / ReliableReceiver   (communication/)
                     |
                ChannelManager (PhysicalChannel)              (core/channel/)
                  |-- LinkQualityMonitor                      (core/channel/)
                  |-- AcousticChannel (modes: MFSK, BFSK_100, BFSK_50)
                  `-- OpticalChannel  (stub, unavailable)
```

Layering follows `structure.md`: `core/` imports nothing from `communication/`, `services/` or `ui/`. The reliable transfer logic uses a `PhysicalChannel` and a clock, never audio hardware. `CommunicationService` is the only place that builds the graph.

## Components

### 1. `core/channel/link_mode.py` (new)

```python
class LinkMode(IntEnum):        # ladder order, fastest first
    MFSK = 0
    BFSK_100 = 1
    BFSK_50 = 2

def raw_bitrate(mode: LinkMode) -> float            # bit/s on air
def frame_airtime_s(mode: LinkMode, frame_bytes: int) -> float
def more_robust(mode: LinkMode) -> Optional[LinkMode]
def less_robust(mode: LinkMode) -> Optional[LinkMode]
```

`frame_airtime_s` includes the pilot and the sync preamble (see `AcousticModulator.modulate_bytes_bfsk` and `MfskModulator.modulate_frame`). Tests compare it against the real modulator output length so the numbers cannot drift.

### 2. `core/channel/link_monitor.py` (new)

`LinkQualityMonitor(clock: Callable[[], float])` holds a failure window and a recovery counter. No I/O, no threads. Callers pass observations.

```python
class LinkState(Enum): GOOD, DEGRADED
class FailureReason(Enum): LOW_SNR, CRC, ACK_TIMEOUT

def record_snr(snr_db: float, transfer_active: bool) -> None
def record_failure(reason: FailureReason) -> None
def record_success(snr_db: Optional[float]) -> None   # an ACKed chunk
def state() -> LinkState
def last_reason() -> Optional[FailureReason]
def reset_window() -> None
```

Rules: see R1 and R4. SNR counts only while a transfer is active, because `SignalAnalyzer.estimate_snr` measures in-band power against all other power in one buffer, so silence or a nearby conversation looks like a bad link.

A lock guards the state because CRC reports come from the audio thread and timeouts from timer threads.

### 3. `core/protocol/transfer.py` (new) and message types

New `MessageType` values (protocol change, mirror in Kotlin and `docs/PROTOCOL.md`):

| Value | Name | Payload |
|---|---|---|
| 0x09 | `ACK` (exists, now used) | `transfer_id(2) chunk_count(1) bitmap(ceil(count/8))` |
| 0x10 | `DATA_CHUNK` (new) | `transfer_id(2) chunk_index(1) chunk_count(1) data(n)` |

A new type is safer than reusing `TEXT_MESSAGE`: an old peer drops an unknown type at frame decode (`MessageType.is_valid`), while it would show chunk headers as text. `MessageType.is_valid` and the MFSK header check must accept 0x10.

- `transfer_id` is 16 bits, chosen by the sender, never reused within a session until wrap.
- `DATA_CHUNK` carries UTF-8 text only. Voice keeps its own fragment path.
- `chunk_count` is at most `ceil(MAX_TRANSFER_BYTES / CHUNK_PAYLOAD_BYTES)` = 6 for the defaults, so the ACK bitmap is 1 byte.
- All chunks except the last carry exactly `CHUNK_PAYLOAD_BYTES`. The last carries 1 to `CHUNK_PAYLOAD_BYTES`. The receiver uses this to reject wrong lengths.

Functions: `encode_chunk`, `decode_chunk`, `split_payload`, `encode_ack`, `decode_ack`. Decoders raise `ValueError` on malformed input. Callers catch it, log lengths, and continue.

Frames have no ACK-specific flag. The packet is `ENCRYPTED` in a paired session, like all other packets.

### 4. `communication/reliable_transfer.py` (new)

`ReliableSender(send_packet, clock, scheduler, timeout_for)`:

- `start(payload) -> Optional[int]` returns the transfer id or None if refused (R5.2).
- Holds per-transfer state: `acked: set[int]`, `attempts: dict[int, int]`, `status`.
- `on_ack(transfer_id, indexes)` unions the indexes into `acked` (idempotent).
- `on_timeout(transfer_id)` retransmits unacked chunks. Each retransmission calls `send_packet(chunk_index, data)`; the session builds a new `Packet` with `_take_seq()` and encrypts it again, so every transmission has a fresh sequence number (R6.4).
- `on_mode_changed()` does not reset state. It only recomputes the timeout. The transfer continues with the unacked set (R6.1).
- `cancel()` stops the timer.
- Callbacks: `on_progress(acked, total)`, `on_finished(status, acked, total)`.

`ReliableReceiver(send_ack, on_payload)`:

- Key: `(sender_id, transfer_id)`. Stores `chunks: dict[int, bytes]`, `chunk_count`, `last_activity`.
- `on_chunk(sender_id, chunk)` validates, stores, sends an ACK with the full bitmap, and delivers once when complete.
- A completed transfer id stays in a bounded "recently completed" set (size 32) so a late duplicate gets an ACK but no second delivery (R5.4, R6.3).
- Bounds: 4 open transfers, discard after 120 s idle (R5.10).

The ACK timeout is `max(MIN_TIMEOUT_S, 2 * (frame_airtime_s(mode, chunk_frame) + frame_airtime_s(mode, ack_frame)))`. The mode comes from `ChannelManager.current_mode`. Half-duplex: the ACK is sent after the chunk ends and in the same mode the chunk arrived in (`last_rx_voice_mode` already tells the channel which modem to answer with).

The scheduler is a small interface (`call_later(delay, fn) -> handle`, `cancel(handle)`). Production uses `threading.Timer` (daemon). Tests use a fake scheduler driven by a fake clock, so Hypothesis runs need no sleeping.

### 5. `core/channel/acoustic_channel.py` (changed)

- `set_tx_mode(mode: LinkMode)`, `tx_mode`, `supported_modes()`.
- `transmit(packet)` sends in `tx_mode` (MFSK uses `transmit_burst([packet])`; BFSK_100 uses the current path; BFSK_50 uses a second `AcousticModulator(symbol_rate=50)`).
- `is_available` property (True).
- A `on_crc_failure` callback fired where `parser.crc_errors` increases (the place that logs the warning today). Note that `StreamParser.crc_errors` also counts junk and false syncs. The callback therefore treats it as "frame seen but not valid".
- For `BFSK_50` (optional): add a second `AcousticDemodulator(symbol_rate=50)` in the receive loop next to the existing two. This costs more CPU on the audio thread, which needs a measurement before it is enabled.

`PhysicalChannel` gains no abstract methods. New optional attributes are read with `getattr`/`hasattr`, as `send_voice_message` already does for `transmit_burst`. Alternatively add non-abstract defaults on the base class: `is_available -> True`, `supported_modes() -> []`. The design uses the base-class defaults so the optical stub needs no edit beyond `is_available`.

### 6. `core/channel/channel_manager.py` (new)

`ChannelManager(PhysicalChannel)`:

- `__init__(channels: List[PhysicalChannel], monitor: LinkQualityMonitor, clock)`. The first channel is primary.
- Forwards `transmit`, `start_listening`, `stop_listening` to the active channel. It registers its own `_emit_packet` as the callback on every channel, so upper layers keep one callback (R3.4). Note the existing code sets `set_packet_callback` in three places in the service. The service sets it on the manager only.
- `on_failure(reason)`: calls `monitor.record_failure`. If the state becomes `DEGRADED` and the cooldown has passed, call `_step_down()`.
- `_step_down()`: ladder step on the active channel, else the next available channel, else publish `NO_FALLBACK`.
- `on_chunk_acked(snr)`: calls `monitor.record_success`. When the monitor asks for recovery and the cooldown has passed, `_step_up()`.
- `status` is a `LinkStatus` dataclass: `state`, `channel_name`, `mode`, `reason`, `since`. `on_status_changed(LinkStatus)` is the callback the service forwards to the UI.
- All state changes happen under one lock. Callbacks run outside the lock to avoid deadlocks with the UI Signal hop.
- Never raises from callback paths: wrap, log at `error`, continue (conventions).

### 7. `communication/session.py` (changed)

- `send_text_message` keeps its single-frame path for payloads up to `MAX_TEXT_BYTES`, so existing behavior and the Android peer stay compatible. A new `send_reliable_text(text) -> Optional[int]` uses the chunked path and works for any size from 1 to `MAX_TRANSFER_BYTES`. The UI uses it when the peer supports it (open question 3).
- `handle_incoming_packet` routes `DATA_CHUNK` and `ACK` after the existing session id, encryption and decrypt checks. A duplicate chunk arrives with a new sequence number, so the cipher accepts it; dedupe happens in `ReliableReceiver`.
- `on_transfer_progress`, `on_transfer_finished`, `on_text_received` (reused for the delivered payload).
- `close()` cancels the sender (R6.6).

### 8. `services/communication_service.py` (changed)

- Builds `LinkQualityMonitor`, `ChannelManager([acoustic_channel, optical_channel_if_available])`, and passes the manager to pairing, reconnect and session instead of the raw acoustic channel.
- Feeds the monitor: SNR from `DiagnosticsService.get_snapshot().snr_db` on a timer while `active_session` has an active transfer; CRC failures from `AcousticChannel.on_crc_failure`; timeouts from `ReliableSender`.
- Writes the real counters into `DiagnosticsService` (R9.1).
- Exposes `on_link_status(LinkStatus)` and the session transfer callbacks. These arrive on non-GUI threads. Screens connect them to a Qt `Signal` (existing pattern in `SessionScreen`).

### 9. UI (changed)

- New component `ui/components/link_status_badge.py`: colour dot, text (`GOOD · BFSK 100 baud`), tooltip with the last switch reason.
- `CommunicationScreen` and `TextScreen` show the badge and a progress line. The text log marks messages `SENT` then `DELIVERED` (R8.6).
- `DiagnosticsScreen` shows the mode and channel (R9.2).

## Data flow for a degraded transfer

1. User sends 1200 bytes. `ReliableSender` creates 3 chunks and sends chunk 0..2 through `ChannelManager` in `BFSK_100`.
2. The peer ACKs chunk 0 and 2. Chunk 1 is lost.
3. The timeout fires. `ReliableSender` records a failure with the monitor and retransmits chunk 1 only, with a new sequence number.
4. Failures reach `FAILURE_LIMIT`. The monitor reports `DEGRADED`. The manager steps down to `BFSK_50`, publishes `SWITCHING` with reason `ACK_TIMEOUT`.
5. The sender recomputes the timeout for the new mode and sends chunk 1 again. The peer decodes it (all modes are always decoded), ACKs `{0,1,2}`, and delivers the payload once.
6. Later successful chunks with high SNR move the link back up one step.

## Correctness properties

Each property is a Hypothesis test in `tests/property/test_recovery_properties.py` unless noted. Sizes are bounded (`max_size` on payloads of about 2048 bytes, `max_examples` 50 to 100, `deadline=None` where a fake scheduler runs many steps).

**Test harness.** `LossyLoopbackChannel(PhysicalChannel)` connects a sender and a receiver without audio. A Hypothesis-drawn script decides, per transmission, whether it is delivered, dropped, duplicated, or delayed behind later ones. A `FakeClock` and `FakeScheduler` replace time. This extends the existing `_LoopbackChannel` pattern in `tests/property/test_voice_and_session_properties.py`.

| # | Property | Statement |
|---|---|---|
| P1 | Exact reassembly | For any payload of 1..`MAX_TRANSFER_BYTES` bytes and any loss, duplication and reordering script in which each chunk gets delivered at least once within the retry limit, the receiver delivers bytes equal to the payload. |
| P2 | Exactly-once delivery | For any script, the `on_payload` callback runs at most once per (sender id, transfer id). A duplicate or late chunk produces an ACK and no second delivery, including after the transfer completed. |
| P3 | Resume across a switch | For any payload and any point at which the mode or channel changes during the transfer, the delivered bytes equal the payload, and no chunk acknowledged before the switch is sent again afterward. |
| P4 | Codec round trip | `decode_chunk(encode_chunk(x)) == x` and `decode_ack(encode_ack(x)) == x` for valid inputs. |
| P5 | Malformed input is rejected, not fatal | For arbitrary bytes passed to `decode_chunk`, `decode_ack` and `ReliableReceiver.on_chunk`, the result is a valid parse or a `ValueError` handled by the caller. No other exception type, no state change when rejected, memory stays within the bounds in R5.10. |
| P6 | Bounded retries | Under a script that drops everything, each chunk is transmitted at most `MAX_RETRIES_PER_CHUNK + 1` times and the transfer ends `FAILED` with the correct count of acknowledged chunks. |
| P7 | ACK order independence | Applying any permutation of the same ACKs, with repeats, to `ReliableSender` gives the same `acked` set (set union, idempotent). |
| P8 | Fresh sequence numbers | Over a transfer with retransmissions in an encrypted session, all packet sequence numbers sent are distinct, so no (key, nonce) pair repeats (bounded to fewer than 65535 packets). |
| P9 | Ladder bounds | For any sequence of failures and successes, the mode stays within `MFSK..BFSK_50` and the channel index stays within the registered channels. |
| P10 | No flapping | For any sequence of timestamped observations, the number of mode or channel changes in a time span T is at most `floor(T / MODE_COOLDOWN_S) + 1`. |
| P11 | Escalation reaches the end | Under only failures, the manager reaches the most robust mode, then the next available channel, then `NO_FALLBACK`, and never moves up. |
| P12 | Recovery steps one at a time | Under only good observations starting from the most robust mode, the manager moves up one step per recovery and stops at the fastest mode. |
| P13 | Monitor determinism | The same observation list and clock values give the same state sequence on two fresh monitors. |
| P14 | Monitor ignores bad numbers | NaN and infinity observations leave the state unchanged. |
| P15 | Timeout covers airtime | For every mode and chunk length, `timeout >= 2 * (airtime(chunk frame) + airtime(ack frame))`. A separate example test checks `frame_airtime_s` against the length of real modulator output. |
| P16 | Status consistency | After any event sequence, `LinkStatus` matches the manager's real channel and mode, and the final transfer status is `DELIVERED` iff the receiver delivered. |

Example tests (not property tests) cover: the oversize and empty payload refusal, unencrypted `DATA_CHUNK` dropped in an encrypted session, optical stub reported unavailable, `NO_FALLBACK` status, and a regression test for the `BitInterleaver` padding case `data=b'\x00\x10', rows=3`.

## Error handling

- Receive, timer and audio callbacks catch all exceptions, log context (ids, indexes, lengths), and continue.
- A transfer that exhausts retries ends `FAILED`. Nothing is retried silently forever.
- If the active channel's `transmit` returns False, the sender counts it as a failure and tries again at the next timeout.

## Security notes

- Retransmissions get new sequence numbers and are re-encrypted. Resending identical ciphertext would be rejected by `SessionCipher.decrypt` as a replay.
- Packets are authenticated by AES-GCM. A forged ACK in an encrypted session fails decryption and is dropped.
- The apps no longer offer an unencrypted (manual) session; every session comes from pairing or reconnect. If a session without a cipher is ever created (for example in tests), anyone nearby could inject an ACK or chunk, so `DATA_CHUNK` and `ACK` must be dropped unless the session is encrypted.
- A known limit outside this spec: `SessionCipher` compares sequence numbers as plain integers while the session wraps them at 65535. Long sessions could hit it. A transfer uses few packets, so the feature does not make it likely, but it is worth a separate fix.

## Alternatives considered

| Option | Decision |
|---|---|
| Reuse `RetransmissionQueue` | Rejected as-is: no lock, 2 s timeout shorter than one frame's airtime, silent drops, no tests. The new sender replaces it. The old class stays unchanged and documented as unused. |
| Hamming(7,4) FEC as the "robust" tier | Deferred. It doubles size, needs a frame flag (protocol change on both platforms), and `BitInterleaver` had a padding bug (fixed in task 1). Modes alone meet the requirement. |
| Use `ai/` `AdaptiveChannelSelector` for decisions | Rejected. It needs BER and latency, which the app never measures, and it returns only the string "Acoustic" or "Optical". A small rule-based monitor with named thresholds is easier to test. |
| Reuse `TEXT_MESSAGE` with `IS_FRAGMENT` | Rejected. Old peers would show chunk headers as text. A new type fails closed. |
| Selective repeat with cumulative ACK number | Rejected for a bitmap. At most 6 chunks fit in one byte, and ACKs commute (P7). |
| Retransmit identical ciphertext | Rejected: replay window drops it. |

## Risks

- SNR estimate quality. Thresholds are guesses until measured on hardware. Constants are named and tested with fake observations. A hardware script in `scripts/` collects real SNR and loss numbers.
- `BFSK_50` costs CPU on the audio thread and needs an Android receiver.
- Half-duplex timing. An ACK collides with a retransmission if timeouts are too short, which P15 guards against.
- Optical fallback cannot be tested until a working `OpticalChannel` exists. Tests use a fake second channel.
