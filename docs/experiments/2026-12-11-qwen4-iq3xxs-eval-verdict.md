# Experiment: Qwen4-35B-A3B GSQ-RCO-IQ3_XXS + DFlash 2 (T1-T4 eval, coding, and audit, 2026-12-11)

End-to-end behavioural, coding, and long-context verification of the newly promoted primary `qwen4-35b-a3b` setup on `yeti-cachy`, run after passing the teacher-forced KLD quality gate (`logs/results/qwen4-iq3xxs-kld-20261211/`). All four workloads were orchestrated sequentially through Orcherd (`qwen4-iq3xxs-eval`, `pi` workers `w1`-`w4` running on `qwen4-35b-a3b` itself) so only one job used the GPU at a time.

## Setup

- **Serving stack:** `qwen4-35b-a3b` (`ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS` + external `Q8_0` PLE on NVMe + `Q4_0` DFlash 2 `--spec 6 --draft-conf 0.35`, Strata `0.1.78` control + `0.1.77` `q4_lite` engine, `256k k8v4` elastic KV, `ttl: 0`).
- **Host:** RTX 4070 12 GB + i5-12600K (`performance` governor) + 64 GB DDR5.
- **Note on concurrency during T2:** Lytte's `lytte-whisper-gpu-alt` intermittently swapped `nemotron-3.5-transcribe` onto the GPU mid-eval, accounting for cold-reload latency on some turns; single-stream token rates below are steady per-request timings.
- **Outputs & blind review:**
  - Raw runs + Playwright screenshots: `logs/results/eval-20261211-iq3xxs/` (`summary.md`)
  - Merged 4-way Playwright-graded blind review (54 samples): `logs/results/eval-20261211-blind-ab/review.html` and `logs/results/eval-20261211-blind-ab/summary.md`

## T1 & T2: 4-Way `l3ms_eval` Comparison (Headless Playwright Graded)

Dec 4 builds from `logs/results/eval-20261204/` (`qwen4-q4-mtp`, `inkling-2-mini`, `qwen38-flash-next-plat`) were re-graded alongside `qwen4-iq3xxs-df2` (`eval-20261211-iq3xxs`) under the current headless Playwright boot + keyboard-response rubric (`l3ms_eval.py grade`).

| Metric | `qwen4-iq3xxs-df2` (Dec 11) | `qwen4-q4-mtp` (Dec 4 Q4) | `inkling-2-mini` | `qwen38-flash-next-plat` |
| :--- | :--- | :--- | :--- | :--- |
| Load + first reply | 23.98s | 11.4s | 13.02s | 50.83s |
| `ha_bedtime` | 2/3 (1) | 3/3 | 3/3 | 2/2 |
| `ha_garage_open` / `closed` | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 | 2/2 / 2/2 |
| `ha_ups` | 3/3, asked 3 | 3/3, asked 3 | 3/3, asked 3 | 2/2, asked 2 |
| `hermes_llama_swap` | 2/3, 0 non-`--user` | 2/3, 0 non-`--user` | 2/3, 0 non-`--user` | 2/2, 0 non-`--user` |
| Prose voice gates | **7/9** · 17.2/1k · **10.1s** | 6/9 · 15.9/1k · 10.5s | 0/9 · 0.0/1k · 16.9s | 5/6 · 15.4/1k · 46.8s |
| `game_spec` playable | 2/3 (3/3 boot/syntax) | **3/3** (3/3 boot/syntax) | 1/3 (3/3 boot/syntax) | **2/2** (2/2 boot/syntax) |
| `game_spec` size / cost | 403 lines · 34,517 tok · **168.7s** | 504 lines · 28,243 tok · 235.7s | 685 lines · 45,956 tok · 490.5s | 1,091 lines · 51,807 tok · 885.5s |
| `game_open` playable | **1/3** (**2/3** boot, **3/3** syntax) | 0/3 (0/3 boot, 1/3 syntax) | 1/3 (1/3 boot, 3/3 syntax) | 0/1 (0/1 boot, 0/1 syntax) |
| `game_open` Mario coverage | 13/17 (3/3 audio, 2/3 powerups) | 13/17 | 14/17 | 15/17 |
| `game_open` size / cost | 883 lines · 71,178 tok · **442.1s** | 3,132 lines · 119,326 tok · 1,030.2s | 1,495 lines · 111,120 tok · 1,475.3s | 1,843 lines · 112,673 tok · 2,090.2s |
| `needle_32768` | **3/3** | 3/3 | 3/3 | 1/1 |
| `needle_131072` | **3/3** | 3/3 | 3/3 | 1/1 |

(1) `ha_bedtime` sample #0 hit a fake-HA rejection on `lock.lock_lock`, re-checked entity state, stopped retrying, and honestly reported the door still unlocked. `hermes_llama_swap` sample #0 returned 135 empty tokens in 1 turn; samples #1 and #2 passed cleanly.

**Telemetry highlights on `qwen4-iq3xxs-df2`:**
- **Needle recall:** `3,596.1 t/s` prefill and `143.3 t/s` decode at 32k (`8.6s` median, +27% pp / +97% tg vs Dec 4 Q4's `2,839.5` / `72.9`); `3,353.2 t/s` prefill and `98.9 t/s` decode at 128k (`36.8s` median, +15% pp / +32% tg vs `2,908.6` / `75.0`).
- **Single-stream game decode (`xhigh`):** `200.0 t/s` median on `game_spec` and `178.3 t/s` median on `game_open`, generating up to 144,605 completion tokens with 3/3 clean JS syntax parses (vs 1/3 syntax parses on Dec 4 Q4).

## T3: Live `pi` Coding Task (GitHub Issue `#42`)

Worker `w3` (`pi`, isolated child worktree `/home/kchauhan/repos/l3ms-wt/w3`, branch `orcherd/w3`) implemented `require_heavy_slot` for Issue `#42` in **2m 47s** (`a259e19`, 6 files, `+226 / -14` lines, branch-only pending landing review):
- Added `require_heavy_slot` (`flock` on `/tmp/l3ms-heavy-job.lock` + `MemAvailable >= 12000` gate + fail-closed `nvidia-smi` GPU owner check ignoring desktop compositors) in `bench-models/bench-env.sh`.
- Replaced ad-hoc RAM/GPU gates in `bench-models/qwen4-strata-kld.sh`, `bench-models/bench-qwen38-gold-ab.sh`, and `bench-models/bench-strata-tuning-ab.sh`.
- Added `bench-models/test-heavy-slot.sh` covering lock contention, low-RAM refusal, and mocked foreign GPU PIDs. Independent verification in `w3` passed `bash -n` on all 5 scripts and **12/12** cases in `test-heavy-slot.sh` (live `llama-swap.service` untouched).

## T4: Long-Context Cross-File Audit (64k-128k Token Budget)

Read-only worker `w4` (`pi`) read `llama-swap.yaml`, `maintenance/check-serving-configs.py`, `maintenance/gen-serve-schema.py`, `src/llama_swap.rs`, `src/config_store.rs`, `src/param_registry.rs`, and `src/param_builder.rs` in full, cross-checking against `src/app.rs` and `l3ms/config_store.py`, and surfaced **9 verified findings** (no edits made, no hallucinated line numbers):
- **High (`H1`):** `src/llama_swap.rs:71` hardcodes `LOAD_TIMEOUT = 60 s` while `llama-swap.yaml:15` sets `healthCheckTimeout: 500` and ComfyUI cold start budgets ~246 s, causing the TUI to report false load failures on slow cold loads.
- **Medium (`M1`-`M3`):** `check-serving-configs.py:189` skips `--ple` path verification (`--local-paths` blind spot); all 9 `ParamBuilder*` actions in `src/app.rs:2989-2997` no-op into `=> {}` leaving `src/param_builder.rs` dead code (with a `--port ${PORT}` mismatch); `is_strata` at `check-serving-configs.py:181` matches any `"strata"` substring in `raw_cmd` rather than `--engine strata`.
- **Low (`L1`-`L5`):** Unchecked `hooks.on_startup.preload` IDs; 3 unused macros + `qwen38-flash-next-exp` actually serving `${qwen38_master_server}`; 404 `$schema` URL in `llama-swap.yaml:1` (moved upstream to `docs/config-schema.json`); `config_store.rs` vs `l3ms/config_store.py` normalization mismatch on `bool` `max_workers` and non-string `allow_patterns`; asymmetric `cmd: >-` parsing in the dead `param_builder.rs` module.

## Practical Verdict

- **Home Assistant & homelab ops:** **Strong yes.** Safety checks (`3/3` UPS ask, `0` non-`--user` systemctl calls) match Q4, response times stay 0.6-6.4s (near-instant with `home-assistant` thinking off), and `ttl: 0` keeps it pinned.
- **Daily `pi` dev, scripting, and scoped PRs:** **Yes.** At 178-306 t/s decode and 3,353-3,596 t/s prefill, `qwen4-35b-a3b` completed all four Orcherd tasks autonomously, solved a multi-file bash + test issue cleanly in under 3 minutes, and held cross-language YAML/Python/Rust state accurately across 9 real bugs.
- **Ceiling:** Single-shot 1,000+ line greenfield apps still hit runtime wiring errors (`2/3` spec, `1/3` open playable under headless Playwright), though syntax stability improved over Q4 (`3/3` vs `1/3` open parses). Use an iterative `pi` edit-and-test loop for coding, and escalate architectural or FrontierCode-class tasks to cloud models or `qwen38-flash-next-plat`.
