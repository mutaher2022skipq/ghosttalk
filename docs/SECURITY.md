# GhostTalk Security Architecture & Threat Model

## 1. Threat Model & Physical Air-Gap Assumptions
Acoustic digital signals broadcast into the physical environment and can theoretically be overheard by any microphone within physical earshot. Therefore, physical proximity alone **MUST NOT** be treated as proof of identity or authorization.

### Security Principles:
1. **Zero Unauthenticated Access**: Unpaired devices cannot eavesdrop on communication or inject arbitrary commands into an active session.
2. **Standard Cryptography Only**: Uses Curve25519 (X25519) Diffie-Hellman and AES-256-GCM. No custom or unproven crypto algorithms.
3. **Out-of-Band Visual/Acoustic Verification**: 4-digit Short Authentication String (SAS) protects against acoustic Man-in-the-Middle (MitM) attacks.
4. **Strict Replay Protection**: Sliding sequence window and nonce construction prevent packet replay attacks.

## 2. Key Exchange & Authentication (protocol v2)
Source: `core/crypto/handshake.py`, `core/crypto/keys.py`, `communication/pairing.py`. The Android app (`crypto/CryptoEngine.kt`) uses the same derivation.

1. The host (initiator) generates an ephemeral X25519 key pair and repeats `PAIR_REQUEST` with its public key every 11 s, up to 12 times.
2. The client generates its own ephemeral key pair, computes the shared secret and replies with `PAIR_ACCEPT` containing its public key.
3. Both devices derive 104 bytes of key material:

   ```
   shared  = X25519(my_private, peer_public)
   context = "GhostTalk-v2-ECDH:" || pub_host || pub_client
   okm     = HKDF-SHA256(shared, salt = "GhostTalk-Acoustic-Session-Salt", info = context, length = 104)

   okm[ 0:32]  AES key, host -> client        okm[32:36]  nonce salt, host -> client
   okm[36:68]  AES key, client -> host        okm[68:72]  nonce salt, client -> host
   okm[72:104] long-term pairing key, saved only after the user confirms the code
   ```

   Each direction has its own key and salt, so the two devices never encrypt with the same (key, nonce) pair even though both number their packets from 1.
4. The 4-digit code is `SHA-256(shared || context)[0:4]` read as a big-endian uint32, mod 10000. Both users must check that the same code is shown before pressing confirm. This is what protects against a man in the middle; without the check, pairing is unauthenticated.

## 2a. Reconnect to a remembered device
Source: `communication/reconnect.py`. After a confirmed pairing, both devices keep the 32-byte pairing key PK. A reconnect is `RECONNECT_REQUEST` and `RECONNECT_ACCEPT`, each carrying a random nonce and an 8-byte HMAC-SHA256 tag that proves knowledge of PK. Session keys come from `HKDF-SHA256(PK, salt = "GhostTalk-Reconnect-Salt", info = "GT-RK" || session || ids || both nonces, 72 bytes)`, laid out as above. Both nonces feed the keys, so every reconnect gets fresh session keys, and a recorded old exchange cannot be replayed into a new session.

## 2b. No unencrypted sessions
Both apps create a session only from a confirmed pairing or a successful reconnect. Earlier builds had a "manual session code" field that joined a session without a cipher; it has been removed from the desktop and Android UIs. In an encrypted session, `communication/session.py` drops any packet that does not have the `ENCRYPTED` flag.

## 3. Authenticated Encryption
Source: `core/crypto/session_cipher.py`.
- **Cipher**: AES-256-GCM with a 16-byte authentication tag. Any bit changed in transit makes decryption fail, and the packet is dropped.
- **Nonce**: 12 bytes, `salt (4 bytes) || sequence number (8 bytes, big-endian)`, using the salt for the sending direction.
- **Replay window**: the receiver remembers the sequence numbers it accepted within the last 128. A repeated sequence number, or one more than 128 below the highest seen, is rejected.
- **Known limit**: the frame header carries a 16-bit sequence number that wraps at 65535, while the replay window compares plain integers. A session long enough to wrap would start rejecting packets. Short sessions do not reach this.

## 4. Key Storage (Desktop)
- **Device identity key is stored in plain hex.** The desktop app keeps its long-term X25519 device private key as a hex string in the `private_key_hex` field of `~/.ghosttalk_settings.json` (see `storage/settings.py` and `services/communication_service.py`). The file is not encrypted or DPAPI-protected, so any program or person that can read the user's home folder can copy the key.
- **What the key is used for today:** only the device fingerprint and the 16-bit sender ID shown in the UI. Session encryption uses fresh ephemeral X25519 keys from each pairing, so a copied identity key does not decrypt past or future messages. Someone holding it could present the same fingerprint and sender ID as this device.
- **Remembered-device pairing keys** (used for reconnect without a new code check) are stored separately and protected with Windows DPAPI (`storage/known_devices.py`). On Android they are wrapped with an Android Keystore key.
- **Planned:** protect `private_key_hex` with DPAPI as well, or move it into the known-devices store.
