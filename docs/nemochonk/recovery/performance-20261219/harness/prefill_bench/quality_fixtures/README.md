> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/harness/prefill_bench/quality_fixtures/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Synthetic quality-gate fixtures

These fixtures contain only generated token IDs, position maps, hashes, and log strings. They are not measurements from NemoChonk and must not be cited as top-1 or KLD evidence.

- `cases.json` supplies position-mismatch, noise-allowance, default comparison, and mechanism control/direct cases.
- `test_teacher_forced_prefill.py` expands the cases to exactly 1,023 synthetic scored positions and builds temporary hash-bound receipts under `receipts/nemo-prefill-quality/`.
- Temporary receipts are removed after each test. Real `default.json` and `mechanism.json` pass receipts are never created by the tests or dry runs.

Run from the performance directory:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 harness/prefill_bench/quality_fixtures/test_teacher_forced_prefill.py -v
```
