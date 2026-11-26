# How we used Kiro

Everything described here is in the `.kiro/` folder of the repository, or in the tests it points to.

## Steering (`.kiro/steering/`)

Four files that Kiro loads into every session:

- `product.md`: what GhostTalk is, who it is for, and an explicit list of what works, what is built but not wired in, and what does not work. It tells Kiro not to describe a feature as working unless the running app reaches it.
- `tech.md`: the Python and Android stacks, build tools, and the protocol constants that must match on both platforms (sample rate, tones, frame layout, key derivation).
- `structure.md`: what each folder is for and the dependency rules, for example `core/` must not import from `ui/`, and the UI only talks to `services/`.
- `conventions.md`: coding, logging, error-handling, crypto, testing and documentation rules. Examples: never log message text or keys; treat everything received over the air as untrusted; use Hypothesis for encoders, decoders, framing and crypto; run the full test suite before finishing any change.

The steering mattered most for keeping the two apps in step and the docs honest. When Kiro changed a key derivation or a frame field, `tech.md` reminded it to change the Kotlin twin and the docs in the same task.

## Hook (`.kiro/hooks/pytest-on-save.kiro.hook`)

- **Event:** a file matching `**/*.py` is edited.
- **Action:** Kiro runs `python -m pytest tests -q -p no:cacheprovider` (falling back to the Anaconda interpreter if `python` is not on PATH) and reports the pass/fail counts in two lines, with the name and reason of each failure and whether the saved file likely caused it.
- The hook tells Kiro not to edit files on its own, so it reports and does not "fix" things behind our backs.

This gave us a test run after every Python save, for example after removing the unencrypted manual-join field from the session screen (119 passed).

## Spec (`.kiro/specs/channel-recovery/`)

`requirements.md`, `design.md` and `tasks.md` for a planned feature: automatic channel switching and recovery (link-quality monitor, reliable chunked transfer with ACKs and retries, a ladder of more robust modem modes).

- The requirements start with a scan of the existing code, so the spec reuses what exists and lists what is not wired in.
- The design lists 16 correctness properties (P1 to P16) that become Hypothesis tests.
- `tasks.md` has 16 ordered tasks, each with its tests and requirement numbers.

**Status:** task 1 (the interleaver padding fix) is done and checked off. Tasks 2 to 16 are not started. The feature is not implemented, and the README says so.

## Property-based tests (`tests/property/`)

Kiro wrote Hypothesis tests for round trips and invariants: frame encode/decode and stream parsing, CRC, encryption in both key directions, tamper and replay rejection, Hamming and interleaver round trips, voice packetizing, and session behavior. Sizes and `max_examples` are bounded so the suite runs in under a minute.

`test_interleaver_round_trip` found a real bug: `BitInterleaver` lost data when `rows * cols` was not a multiple of 8, because the last partial byte was packed into the low bits while the deinterleaver read the high bits. We fixed `core/error_correction/fec.py` instead of weakening the test, and added `tests/unit/test_fec.py::test_interleaver_partial_byte_regression`. The interleaver is not used by the app yet, so the bug never affected messages on air.

## Reviews and honesty passes

We asked Kiro for read-only compliance checks of the repository against the hackathon rules. It compared README and docs claims with the code and flagged overclaims: a stale description of the removed manual-join field, docs that listed unused modules as part of the running system, benchmark figures that the benchmark script does not produce, and an outdated key-derivation description. Those were corrected.

## Not used

- MCP servers: not used.
- Custom agents: not used.
- Powers: not used.
