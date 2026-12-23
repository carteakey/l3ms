# Qwen4-35B-A3B: Strata `0.1.89` / Control `0.1.90` vs live `0.1.81` / `0.1.82` (2026-12-22)

Results and verdict: `docs/qwen4-35b-a3b-internal.md` §3.5. Promoted on `qwen4-35b-a3b` 2026-12-23.

- `run-all.sh`: stops `llama-swap`, runs the arms in order `cur1`, `new`, `newstock`, `cur2`, then the quality gate.
- `suite.py`: `bench-models/qwen4-quick-suite.py`, then five planted facts plus a summary at about 18K, 42K and 110K tokens
  (greedy pass only; answers in `speed/*.long.rows`).
- `run-kld-gate.sh`: the 2026-12-16 gate, taking engine and Control from each `cfg-*.json`; scores in `kld.jsonl`.
- `profiles/`: a separate expert-profile copy per arm.
- Engine archive `strata-q4-lite-0.1.89-linux-x86_64-cuda-cuda13.tar.gz` (`v0.2.37`) and Control `0.1.90` (`v0.2.38`) matched
  the SHA-256 lists published with their releases.

Later rounds, run with `bench-models/qwen4-engine-upgrade.sh`:

- `round2/`: quality usable, speed not (video render running). `round3/`: stopped, a build was running.
- `round4-try1` to `try4`: speed only, stopped before the last arm by a too strict load limit. Finished arms are used.
- `round5/`: speed in another order, plus quality of `cur1` and `auto` (seven of eight `auto` chunks ran at split 0.55).
- `round6/`: `low` = split fixed at 0.09, speed and quality.
- `live/`: the served profile. `load*` restarts, `swap*` model switches, `idleswap*` with the removed launcher, `swapcmp-old*` and
  `swapcmp-new*` the same switches on both engines.
