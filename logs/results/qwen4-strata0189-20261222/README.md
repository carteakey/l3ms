# Qwen4-35B-A3B: Strata `0.1.89` / Control `0.1.90` vs live `0.1.81` / `0.1.82` (2026-12-22)

Results and verdict: `docs/qwen4-35b-a3b-internal.md` §3.5. Round 1 only; a repeat round decides promotion.

- `run-all.sh`: stops `llama-swap`, runs the arms in order `cur1`, `new`, `newstock`, `cur2`, then the quality gate.
- `suite.py`: `bench-models/qwen4-quick-suite.py`, then five planted facts plus a summary at about 18K, 42K and 110K tokens
  (greedy pass only; answers in `speed/*.long.rows`).
- `run-kld-gate.sh`: the 2026-12-16 gate, taking engine and Control from each `cfg-*.json`; scores in `kld.jsonl`.
- `profiles/`: a separate expert-profile copy per arm.
- Engine archive `strata-q4-lite-0.1.89-linux-x86_64-cuda-cuda13.tar.gz` (`v0.2.37`) and Control `0.1.90` (`v0.2.38`) matched
  the SHA-256 lists published with their releases.
