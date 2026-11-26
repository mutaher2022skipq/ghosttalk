# GhostTalk: coding conventions

## Python

- Type hints on all function signatures. Use `Optional[...]` / `List[...]` from `typing` to match the existing code.
- Naming: `snake_case` for functions and variables, `PascalCase` for classes, `UPPER_CASE` for constants. Private members start with `_`.
- Every module has a docstring. Public classes and functions explain behavior, not syntax.
- Logging: `logger = logging.getLogger("GhostTalk.<Component>")`. Never use `print` in app code.
  - Never log message text, keys, or key material. Log lengths and identifiers instead.
- Error handling:
  - Raise specific exceptions (`FrameError`, `CryptoError`, `ValueError`). No bare `except:`.
  - Code that runs on audio, timer or receive threads must not let an exception escape. Catch, log with context and continue.
  - Do not swallow errors silently. If you must ignore one, log it at `warning` or `debug` level.
  - Treat everything received over the air as untrusted. Validate lengths, ranges and message types before use. Escape it before showing it in the UI.
- Threads: guard shared state with a lock. Do not touch Qt widgets from non-GUI threads.
- Crypto: use `cryptography` only. Never reuse a (key, nonce) pair. Drop unencrypted packets in an encrypted session.

## Kotlin

- Follow the Kotlin style guide: `camelCase` functions, `PascalCase` classes, `UPPER_SNAKE_CASE` constants.
- Log with `Log.i/w/e(TAG, ...)`, no message text or keys.
- Do audio and DSP on background dispatchers. Keep the main thread free.
- Behavior must stay byte-compatible with the Python side (frame layout, key derivation, voice format).

## Tests

- Run `python -m pytest tests -q` before finishing any change. All tests must pass.
- Every bug fix gets a regression test. Every new module in `core/` or `communication/` gets unit tests.
- Use Hypothesis property tests (`tests/property/`) for encoders, decoders, framing and crypto round-trips.
- Tests must not need a microphone or speaker. Use `SimulatedAudioCapture` or direct function calls.
- Hypothesis tests use bounded sizes and `max_examples` so the suite finishes in seconds.

## Docs

- Do not claim a feature works unless it is reachable from the running app and tested. Say "planned" or "not wired in" otherwise.
- Update `README.md` and `docs/` in the same change when behavior changes.

## Repository hygiene

- Never commit `local.properties`, keystores, `.env`, `build/`, `dist/` or `dist.zip`.
- `.kiro/` is part of the project and must be committed.
