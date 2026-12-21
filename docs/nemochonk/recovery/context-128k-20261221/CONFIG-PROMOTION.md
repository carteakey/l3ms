> Sanitized archive of `.local/nemochonk-recovery/context-128k-20261221/CONFIG-PROMOTION.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# 128K serving promotion — applied and verified

## Candidate

- Engine: MegaChonk `76a83626ab2398bd6254b1deda8966ebfb08fe6c` (`fc700c9` + the exact tested three-file PR #35176 backport, patch SHA-256 `09002cd67cac23186af3db31d3cd07219701471ab305b79f7502d1ac08358834`).
- Main text profile: `-c 131072 -np 1 -b 4096 -ub 512 --cache-ram 0 --moe-cache-mib 4608 --moe-cache-cpu-share 0.00` (`--cache-ram 0` matches the tested long-context runner and prevents the default 8 GiB prompt cache from consuming the RAM reserve).
- Load policy: force `--load-mode auto`, `LLAMA_MOE_PIN_RESERVE_MIB=6144`, `LLAMA_MOE_PIN_LAYERS=24`, `LLAMA_MOE_CACHE_DIRECT_IO=0`; do not select full pin merely because MemAvailable is high.
- Vision profile: leave at 6K until a separate mmproj + 128K test passes.

## Required before editing `llama-swap.yaml`

- [x] Real 131,072-token allocation.
- [x] 21,999-token retrieval at about 50%.
- [x] 129,999-token retrieval at about 98% (full-pin and partial-pin).
- [x] Partial-pin 24/28 near-128K retrieval with at least 6 GiB minimum MemAvailable (10,266 MiB minimum).
- [x] 4K teacher-forced reference, noise floor, unpatched control, and PR #35176 candidate KLD/top-1 gate: 4,094 positions, floor 0/100%, control and candidate both KLD 0.002889 / 98.290% top-1. Receipt: `logs/results/nemochonk-kld-20261221-megachonk-128k/`.
- [x] Clean build from the exact source that will be promoted; binary, library, and patch hashes recorded. The clean vendor candidate reproduced KLD 0.002889 / 98.290% top-1 exactly with swap_peak=0.
- [x] Snapshot `llama-swap.yaml` to `.local/backups/llama-swap.yaml.bak-20261221-180802` (SHA-256 `ff4351734f4c312c1c45a40e70866964f4d1c88df3678038e48e5c3620806253`).
- [x] Ran `bash -n`, fake-binary launcher tests, `python3 maintenance/check-serving-configs.py --local-paths`, `python3 maintenance/gen-serve-schema.py`, and `python3 docs/generate_dashboard_data.py`; all passed.
- [x] Restarted `llama-swap.service`; service is active and router health is `OK`. Copied the edited YAML into the systemd effective root after preserving the old deployed file at `.local/backups/llama-swap.yaml.bak-20261221-181045-deployed`; repo/deployed SHA-256 now match. Journal confirms 131,072 context and 24/28 pinned layers. Smoke returned `OK`; fresh 22K HTTP 200 measured 306.33 t/s prefill / 39.69 t/s decode, and a cached rerun returned exact `ZEBRA-7241` final content. Receipt: `logs/results/nemochonk-kld-20261221-megachonk-128k/live/`.

## Measured tradeoff to document

- Previous live 6K full-pin recipe: about 51.6 t/s steady decode and 1,210 t/s pp4096.
- Deployed 128K partial 24/28: fresh 22K measured 306.33 t/s prefill and 39.69 t/s decode with 13,784 MiB minimum MemAvailable; exact final-content needle retrieval passed on the cached 256-token rerun.
- Isolated 128K full-pin: about 45-48 t/s decode and 347-362 t/s long prefill, but only 3.2 GiB minimum RAM in the 130K test; reject for serving.
- Isolated 128K partial 24/28: 39.5 t/s decode and 323.7 t/s prefill over 129,999 tokens, with 10.3 GiB minimum RAM; at 22K it measured 42.0 t/s decode and 307.5 t/s prefill with 12.6 GiB minimum RAM.
- 256K and above are not qualified. Do not claim the model's 1M trained context is practical on this 12 GB card without KV offload and new measurements.
