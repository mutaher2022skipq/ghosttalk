# GhostTalk Physical-Agnostic Protocol Specification

## 1. Frame Layout
GhostTalk frames do not depend on the physical medium. Today the only working medium is sound (`AcousticChannel`): BFSK at 100 baud for pairing and text, and a 17-tone voice modem for voice messages and fast reconnect retries. An optical channel is planned but is only a stub.

```
+---------------+----------------+-----------------------------------------------------+------------------+-----------------+
| PREAMBLE (2B) | SYNC WORD (2B) | HEADER (13 Bytes)                                   | PAYLOAD (N Bytes)| CRC16-CCITT (2B)|
|   0xAAAA      |    0x3D4E      | Version(1B) | SessionID(4B) | SenderID(2B) | ...    | 0 to 512 Bytes   | Polynomial 1021 |
+---------------+----------------+-----------------------------------------------------+------------------+-----------------+
|                                                                                      |
|                                                                                      v
|                                                                              [TRAILER: 0x7E (1B)]
```

### Exact Binary Header Fields
1. **Preamble**: `0xAA 0xAA` (16 alternating bits `1010101010101010` for bit clock synchronizer lock).
2. **Sync Word**: `0x3D 0x4E` (16-bit high-autocorrelation sync marker).
3. **Protocol Version**: 1 byte (uint8, default `0x01`).
4. **Session Identifier**: 4 bytes (uint32, big-endian).
5. **Sender Identifier**: 2 bytes (uint16, big-endian).
6. **Sequence Number**: 2 bytes (uint16, big-endian, monotonically increasing).
7. **Message Type**: 1 byte (uint8).
8. **Flags**: 1 byte (uint8 bitmask):
   - `0x01`: `ENCRYPTED` (AES-256-GCM payload)
   - `0x02`: `REQUIRES_ACK`
   - `0x04`: `COMPRESSED` (Voice compressed with ADPCM/LPC)
   - `0x08`: `IS_FRAGMENT`
   - `0x10`: `LAST_FRAGMENT`
9. **Payload Length**: 2 bytes (uint16, big-endian).
10. **Payload**: 0 to 512 bytes.
11. **CRC-16-CCITT**: 2 bytes (uint16, big-endian, computed over Header + Payload with polynomial `0x1021`, initial value `0xFFFF`).
12. **Frame Trailer**: `0x7E` (1 byte).

## 2. Message Types
| ID | Name | Description |
|---|---|---|
| `0x01` | `DISCOVERY` | Periodic acoustic beacon announcing session existence |
| `0x02` | `PAIR_REQUEST` | Initiator beacon containing ephemeral X25519 public key |
| `0x03` | `PAIR_ACCEPT` | Responder reply containing ephemeral X25519 public key |
| `0x04` | `SESSION_START` | Handshake completed, session confirmed |
| `0x05` | `TEXT_MESSAGE` | Encrypted or plaintext chat payload |
| `0x06` | `TALK_START` | PTT button pressed, transmitter claims floor |
| `0x07` | `VOICE_DATA` | Compressed speech frames |
| `0x08` | `TALK_END` | PTT button released, floor released |
| `0x09` | `ACK` | Acknowledgment (reserved: the retransmission code is not wired in) |
| `0x0A` | `NACK` | Negative acknowledgment (reserved: not wired in) |
| `0x0B` | `HEARTBEAT` | Session keep-alive |
| `0x0C` | `DISCONNECT` | Graceful termination of communication session |
| `0x0D` | `ERROR` | Protocol violation or crypto failure notification |
| `0x0E` | `RECONNECT_REQUEST` | Remembered device asks to start a session (nonce + HMAC tag, see `docs/SECURITY.md`) |
| `0x0F` | `RECONNECT_ACCEPT` | Remembered device accepts (nonce + HMAC tag) |

In an encrypted session, every packet must carry the `ENCRYPTED` flag; packets without it are dropped.

## 3. Floor Control State Machine
Source: `communication/floor_control.py`. Voice is sent as recorded messages, not live audio.
- `IDLE`: The channel is free. Either device may press TALK.
- `TRANSMITTING`: TALK is held and the local device is recording (up to 5 s per message).
- `SENDING`: TALK was released; the recorded message is being played on air as `VOICE_DATA` fragments.
- `RECEIVING`: The peer holds the floor. The message plays when all parts have arrived.
- `REQUESTING`: Defined in the enum but not entered by the current code.

`FloorControl` also has a 15 s maximum talk time (`check_timeout`), which releases the floor if `TRANSMITTING` lasts longer.
