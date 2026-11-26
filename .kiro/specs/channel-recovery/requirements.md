# Requirements: automatic channel switching and recovery

## Introduction

When the acoustic link degrades, GhostTalk should notice, retry with a more robust mode, fall back to another channel when one exists, finish the transfer without losing or duplicating data, and tell the user what is happening.

This spec covers only what is missing. The "Existing code" section lists what the repository already has, so nothing is built twice.

## Existing code (scan result)

Reachable from the running app:

| Item | Where | Limit |
|---|---|---|
| Live SNR from the microphone | `core/dsp/signal_analysis.py::SignalAnalyzer.estimate_snr`, `services/diagnostics_service.py` | One capture buffer. Counts any off-band sound as noise. Silence is not distinguished from a bad link. |
| CRC failure counter | `core/protocol/parser.py::StreamParser.crc_errors` | Also counts junk and false syncs. Not exposed outside `AcousticChannel` (log line only). |
| Session counters | `communication/session.py::SessionStats` | `crc_errors` really counts AES-GCM failures. Loss is estimated from sequence gaps. |
| Two modems, both always listening | `core/channel/acoustic_channel.py` (BFSK 100 baud and 17-tone MFSK) | `transmit()` always sends BFSK, `transmit_burst()` always sends MFSK. The receiver needs no switch signal. |
| Blind modem alternation | `communication/reconnect.py::_send_attempt` | Only during the reconnect handshake. Not driven by link quality. |
| Voice reassembly with timeout | `communication/voice_message.py::VoiceReassembler` | Lost fragments become silence. It never asks for a resend. |
| Replay protection | `core/crypto/session_cipher.py::SessionCipher.decrypt` | Rejects a repeated `seq_num`, so a resend must use a new sequence number. |
| `PhysicalChannel` interface | `core/channel/base.py` | A wrapper channel can be injected into `PairingManager`, `ReconnectManager` and `CommunicationSession`. |

Built but not called by the app (do not call these "working"):

- `core/error_correction/retransmission.py::RetransmissionQueue`: no lock, 2 s timeout (shorter than one frame's airtime), no failure callback, no tests.
- `core/error_correction/fec.py` (Hamming(7,4), `BitInterleaver`). `BitInterleaver` has a padding bug that fails `tests/property/test_fec_properties.py::test_interleaver_round_trip`.
- `ai/` (`FeatureExtractor`, `AdaptiveChannelSelector`, `ChannelFailurePredictor`): rule-based scoring. It can only name "Acoustic" or "Optical".
- `core/protocol/sequence.py::SequenceManager` and `core/crypto/replay_protection.py`.
- `MessageType.ACK`, `NACK` and `PacketFlag.REQUIRES_ACK`: defined, never sent, never handled.
- `core/channel/optical_channel.py::OpticalChannel`: stub. `transmit()` returns False.

Missing (this spec):

- Link-quality state machine that decides when to degrade or recover.
- Per-mode transmit selection on `AcousticChannel`.
- ACK protocol, chunking, transfer id and resume. Today text is one frame (max 496 bytes) and has no delivery confirmation.
- A channel manager that holds several channels and falls back between them.
- Plumbing of real counters into `DiagnosticsService` (its counters are never written).
- A user-visible link and transfer status.

## Glossary

- **Link mode**: a transmit configuration. `MFSK` (fast), `BFSK_100` (default), `BFSK_50` (robust, half the baud rate).
- **Mode ladder**: modes ordered from fastest to most robust: `MFSK`, `BFSK_100`, `BFSK_50`.
- **Channel**: a `PhysicalChannel` (acoustic today, optical later).
- **Transfer**: one payload (up to `MAX_TRANSFER_BYTES`) sent as numbered chunks.
- **Chunk**: one `DATA_CHUNK` packet of a transfer.
- **Link monitor**: `LinkQualityMonitor`, the component that classifies link quality.
- **Channel manager**: `ChannelManager`, a `PhysicalChannel` that wraps one or more channels.

## Defaults used below (named constants, tuned on hardware)

| Constant | Default |
|---|---|
| `SNR_DEGRADED_DB` | 10 dB (matches the green threshold on the diagnostics screen) |
| `SNR_RECOVERED_DB` | 14 dB |
| `FAILURE_LIMIT` | 3 failures (CRC failure or ACK timeout) in `FAILURE_WINDOW_S` |
| `FAILURE_WINDOW_S` | 60 s |
| `GOOD_OBSERVATIONS_TO_RECOVER` | 5 consecutive ACKed chunks with SNR above `SNR_RECOVERED_DB` |
| `MODE_COOLDOWN_S` | 20 s between mode or channel changes |
| `MAX_RETRIES_PER_CHUNK` | 4 |
| `MAX_TRANSFER_BYTES` | 2048 |
| `CHUNK_PAYLOAD_BYTES` | 400 |

## Requirements

### R1. Detect a degraded link

User story: as a user, I want GhostTalk to notice a bad link on its own, so I do not have to guess why messages are not arriving.

Acceptance criteria:

1. WHEN a transfer is active AND the measured SNR stays below `SNR_DEGRADED_DB` for 3 consecutive observations, THE link monitor SHALL count each observation as a failure.
2. WHEN a CRC failure is reported by the receive path, THE link monitor SHALL record one failure.
3. WHEN a sent chunk is not acknowledged within its timeout, THE link monitor SHALL record one failure.
4. WHEN `FAILURE_LIMIT` failures occur within `FAILURE_WINDOW_S`, THE link monitor SHALL move the link state from `GOOD` to `DEGRADED`.
5. WHILE no transfer is active, THE link monitor SHALL NOT record SNR observations, because silence and ambient sound are not link failures.
6. THE link monitor SHALL be deterministic: the same ordered observations and clock values SHALL produce the same state sequence.
7. IF an observation is not a finite number, THEN THE link monitor SHALL ignore it and log at `debug` level.

### R2. Retry with a more robust mode

Acceptance criteria:

1. WHEN the link state becomes `DEGRADED` AND a more robust mode exists on the current channel, THE channel manager SHALL switch the transmit mode one step down the ladder.
2. WHEN a mode change happens, THE channel manager SHALL NOT make another mode or channel change until `MODE_COOLDOWN_S` has passed.
3. THE receiver SHALL decode every mode on the ladder without being told which mode the sender uses.
4. WHEN a mode change happens, THE channel manager SHALL reset the failure window.
5. THE ladder position SHALL always stay within the ladder bounds.

### R3. Fall back to another channel

Acceptance criteria:

1. WHEN the link is `DEGRADED` AND the most robust mode on the current channel is already in use AND another registered channel reports it is available, THE channel manager SHALL switch to that channel and restart at that channel's default mode.
2. IF no other channel is available, THEN THE channel manager SHALL keep the current channel, publish the status `NO_FALLBACK`, and let the retry limit end the transfer.
3. THE `OpticalChannel` SHALL be treated as unavailable until `is_hardware_available` is true. THE feature SHALL NOT report optical fallback as working while the channel is a stub.
4. WHEN a channel switch happens, THE channel manager SHALL keep one packet callback for the upper layers, so `PairingManager`, `ReconnectManager` and `CommunicationSession` need no change.

### R4. Recover to a faster mode

Acceptance criteria:

1. WHEN `GOOD_OBSERVATIONS_TO_RECOVER` consecutive chunks are acknowledged with SNR above `SNR_RECOVERED_DB`, THE channel manager SHALL move one step up the ladder.
2. THE channel manager SHALL move at most one step per recovery, and SHALL respect `MODE_COOLDOWN_S`.
3. THE `SNR_RECOVERED_DB` threshold SHALL be higher than `SNR_DEGRADED_DB` so the mode does not flap.

### R5. Reliable transfer with acknowledgements

User story: as a user, I want a message to arrive complete even when some frames are lost.

Acceptance criteria:

1. WHEN the user sends a payload of at most `MAX_TRANSFER_BYTES`, THE sender SHALL split it into chunks of at most `CHUNK_PAYLOAD_BYTES`, each carrying a transfer id, a chunk index and a chunk count.
2. IF the payload is larger than `MAX_TRANSFER_BYTES` or is empty, THEN THE sender SHALL refuse it, return False, and not transmit anything.
3. WHEN the receiver accepts a chunk, THE receiver SHALL send an ACK that lists the chunk indexes received so far for that transfer.
4. WHEN the receiver gets a chunk it already has, THE receiver SHALL send an ACK again and SHALL NOT deliver it a second time.
5. WHEN all chunks of a transfer have arrived, THE receiver SHALL deliver the reassembled payload exactly once.
6. THE ACK timeout for a chunk SHALL be at least twice the airtime of that chunk and its ACK in the current mode.
7. WHEN a chunk's ACK timeout expires, THE sender SHALL retransmit only the unacknowledged chunks.
8. WHEN a chunk has been sent `MAX_RETRIES_PER_CHUNK + 1` times without an ACK, THE sender SHALL mark the transfer `FAILED` and report how many chunks were acknowledged.
9. IF a received chunk has an out-of-range index, a chunk count above the limit, a count that disagrees with earlier chunks of the same transfer, or a wrong length, THEN THE receiver SHALL drop it, log the lengths and ids only, and keep running.
10. THE receiver SHALL bound its memory: at most 4 transfers in progress, each limited to `MAX_TRANSFER_BYTES`. A transfer with no new chunk for 120 s SHALL be discarded.

### R6. Resume without loss or duplication

Acceptance criteria:

1. WHEN the mode or channel changes during a transfer, THE sender SHALL continue the same transfer id and send only chunks not yet acknowledged.
2. THE reassembled payload SHALL equal the original bytes exactly, for any combination of lost, duplicated and reordered chunks and ACKs, provided every chunk is delivered at least once before the retry limit.
3. THE receiver SHALL deliver each transfer id at most once, including after a mode or channel change.
4. WHEN a retransmission is sent, THE sender SHALL use a new packet sequence number and encrypt it again, so no (key, nonce) pair is reused and the replay window accepts it.
5. THE receiver SHALL deduplicate on (sender id, transfer id, chunk index), not on the packet sequence number.
6. WHEN the session ends or is left, THE sender SHALL cancel the transfer and stop its timers.

### R7. Security of the new messages

Acceptance criteria:

1. IN an encrypted session, THE session SHALL drop unencrypted `DATA_CHUNK` and `ACK` packets.
2. THE feature SHALL use only the existing AES-256-GCM session cipher. No new cipher or key derivation.
3. THE feature SHALL NOT log payload text, keys or key material. Logs SHALL carry ids, indexes and lengths only.
4. Text shown in the UI from a received transfer SHALL be escaped like other received text.

### R8. User-visible status

Acceptance criteria:

1. THE UI SHALL show one link status: `GOOD`, `DEGRADED`, `SWITCHING`, `RECOVERING` or `NO_FALLBACK`, with the current channel and mode name.
2. WHILE a transfer is active, THE UI SHALL show progress as acknowledged chunks out of total chunks.
3. WHEN a transfer ends, THE UI SHALL show `DELIVERED` or `FAILED (n of m chunks acknowledged)`.
4. WHEN the mode or channel changes, THE UI SHALL show a one-line notice that names the new mode and the reason (low SNR, repeated CRC failures, or ACK timeouts).
5. THE status SHALL reach the UI through a Qt `Signal`. Callbacks from audio or timer threads SHALL NOT touch widgets.
6. THE UI SHALL stop labelling a sent text "CRC-OK" when no ACK has been received. It SHALL show `SENT` until the ACK arrives, then `DELIVERED`.

### R9. Diagnostics

Acceptance criteria:

1. THE `DiagnosticsService` counters (`packets_sent`, `packets_received`, `crc_errors`, `packet_loss_count`) SHALL be updated from the real sources, so the diagnostics screen no longer shows constant zeros.
2. THE diagnostics screen SHALL show the current link mode and channel.

### R10. Compatibility and honesty

Acceptance criteria:

1. A peer that does not implement this feature SHALL NOT crash. Old peers drop an unknown message type at frame decode, and a sender that gets no ACK SHALL fail the transfer after the retry limit.
2. WHEN the protocol changes, THE change SHALL land in the Python code, the Kotlin code, `docs/PROTOCOL.md` and `README.md` in the same task group.
3. THE documentation SHALL list optical fallback as "not working" until an optical channel passes its own tests and is wired in.
4. THE feature SHALL NOT add networking code or permissions.
5. WHEN `BFSK_50` is added, THE protocol constants table SHALL document it as an optional receive mode, and the default 100 baud mode SHALL stay unchanged.

## Open questions

1. Should `BFSK_50` be included? It halves throughput and needs a second receiver. Without it, "more robust" means only MFSK versus BFSK_100, and MFSK is faster, not clearly more robust. The tasks mark it optional.
2. Is `MAX_TRANSFER_BYTES = 2048` right? At about 57 bit/s a 2 KB transfer takes about 5 minutes.
3. Should Android parity ship in the same release? The rules require it for a protocol change. Without it, an Android peer cannot receive long messages, and the feature works desktop to desktop only.
