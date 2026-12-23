# Benchmark Harnesses (`bench-models/`)

Supported local LLM benchmark scripts, shared runners, quality gates, and structured JSONL logs for `L3MS` (RTX 4070 12 GB `sm_89` + i5-12600K + 64 GB DDR5). See [docs/bench-runbook.md](../docs/bench-runbook.md) for preflight hygiene, CPU governor checks (`performance`), and steady-state measurement rules.

## Directory Boundaries & CI Policy

All scripts under `bench-models/` and `maintenance/` are classified in [`../maintenance/scripts-manifest.json`](../maintenance/scripts-manifest.json) and verified by `python3 maintenance/check-serving-configs.py`:

| Tier | Location | Policy |
| :--- | :--- | :--- |
| **Supported** | `bench-models/` (top level) | Shown in TUI/CLI (`--list bench`). Enforced by `bash -n`, `shellcheck -S error`, `test-heavy-slot.sh`, and `check-serving-configs.py` (`bench-env.sh` + heavy-slot/router invariants). |
| **Experimental** | [`experimental/`](experimental/) | Historical, dated, or PR-specific one-off investigations preserved for provenance. Excluded from TUI discovery and strict heavy-slot/ShellCheck gates; syntax-checked (`bash -n`). |
| **Archive** | [`archive/`](archive/) | Retired-model benchmark scripts whose weights were deleted or moved off the primary node. Preserved for historical reproducibility only; syntax-checked (`bash -n`). |

## Shared Infrastructure (Supported)

| File / Directory | Purpose |
| :--- | :--- |
| [`bench-env.sh`](bench-env.sh) | Host preflight warnings, YAML/JSON system frontmatter capture, and the two shared heavy-run gates: `require_heavy_slot` (#42: lock + `MemAvailable` + GPU owner) and `require_router_down`/`bench_router_restore` (#52: stop `llama-swap` for a full-VRAM run and restore its prior state on `EXIT`). |
| [`test-heavy-slot.sh`](test-heavy-slot.sh) | Offline self-test for both gates (mocked `nvidia-smi` and `systemctl`, no live service). Runs in CI. |
| [`log-result.sh`](log-result.sh) | Append structured benchmark rows to `logs/results/<MODEL_KEY>.jsonl`. |
| [`run-llama-bench.sh`](run-llama-bench.sh) | Shared `llama-bench` runner invoked by per-model wrapper scripts. |
| [`run-llama-fit-bench.sh`](run-llama-fit-bench.sh) | Shared `--fit` solver benchmark runner. |
| [`run-llama-fit-params.sh`](run-llama-fit-params.sh) | Inspect `llama-fit-params` layer placement without running generation. |
| [`run-ik-llama-bench.sh`](run-ik-llama-bench.sh) | Shared `ik_llama.cpp` benchmark runner. |
| [`run-strata-tuning-dark.sh`](run-strata-tuning-dark.sh) | Unattended overnight Strata tuning wrapper (stops/restarts `llama-swap`). |
| [`strata-identity-probe.py`](strata-identity-probe.py) | Greedy identity probe used by `bench-strata-tuning-ab.sh` quality gates. |
| [`qwen4-pretokenize.py`](qwen4-pretokenize.py) | Pretokenizer helper used by `bench-qwen4-dflash2-direct.sh`. |
| [`presets/`](presets/) | Reusable environment presets (`fast.env`, etc.). |
| [`templates/`](templates/) | Template scripts for onboarding new models. |
| [`prompts/`](prompts/) | Fixed prompt sets for reproducible A/B sweeps. |
| [`logs/`](logs/) | Tracked structured results (`logs/results/*.jsonl`); raw `.log` files are gitignored. |

## Supported Model & Quality Harnesses

### Qwen4-35B-A3B (`Strata q4` & `llama.cpp` Fallback)

- [`bench-qwen4-speed-ab.sh`](bench-qwen4-speed-ab.sh) — Canonical 16-prompt decode speed A/B across quants, drafters, and engines.
- [`bench-qwen4-dflash2-direct.sh`](bench-qwen4-dflash2-direct.sh) — Direct `strata-q4` DFlash 2 engine harness.
- [`bench-llama-qwen4-fallback.sh`](archive/bench-llama-qwen4-fallback.sh) — retired `qwen4-35b-a3b-llama` tier (`llama.cpp`) A/B harness.
- [`qwen4-strata-kld.sh`](qwen4-strata-kld.sh) & [`qwen4-strata-kld.py`](qwen4-strata-kld.py) — Mandatory teacher-forced KLD / top-1 quality gate against `llama.cpp` f16 KV.

### Qwen3.8-Flash-Next (`Strata` Platinum & `llama.cpp` Gold/Exp)

- [`bench-strata-tuning-ab.sh`](bench-strata-tuning-ab.sh) — Canonical Strata `strata-lean` / `adastrata` switch A/B harness (with warmup/steady split and identity gate).
- [`bench-qwen38-refresh-ab.sh`](bench-qwen38-refresh-ab.sh) & [`bench-qwen38-refresh-probe.py`](bench-qwen38-refresh-probe.py) — Multi-tier parity refresh benchmark (`Strata` vs `llama.cpp` master/exp) and shared HTTP probe.
- [`bench-qwen38-gold-ab.sh`](bench-qwen38-gold-ab.sh) — A/B `llama.cpp` builds on the served `qwen38-flash-next` Gold command line.
- [`bench_strata_long_horizon.py`](bench_strata_long_horizon.py) — Long-context Strata scaling probe (1k–60k tokens).

### Inkling 2 Mini, Gemma 4, Humanizer 12B & Nemotron 3.5 Bolt

- [`inkling-quality-run.sh`](inkling-quality-run.sh), [`inkling-quality.sh`](inkling-quality.sh) & [`inkling-quality.py`](inkling-quality.py) — Mandatory full-vocab KLD / top-1 quality gate for Inkling 2 Mini builds.
- [`bench-llama-cpp-inkling-2-mini.sh`](bench-llama-cpp-inkling-2-mini.sh) — Inkling 2 Mini `llama.cpp` baseline harness.
- [`bench-llama-humanizer.sh`](bench-llama-humanizer.sh) — Humanizer 12B Q6_K full-GPU harness.
- [`bench-llama-cpp-gemma-4-26b-a4b.sh`](bench-llama-cpp-gemma-4-26b-a4b.sh) (plus `-fit`, `-strategies`, and `-q6-x-l*` variants) — Gemma 4 26B `llama-bench` / `--fit` harnesses.
- [`bench-llama-cpp-nemotron-3.5-bolt.sh`](bench-llama-cpp-nemotron-3.5-bolt.sh) — Nemotron 3.5 Bolt (74B-A9B) harness.

## Experimental (`experimental/`)

[`experimental/`](experimental/) holds 31 dated, PR-specific, or one-off investigation scripts (PolyStrata bisect/rollback probes, DDR5-5200 sanity checks, `AD-4.27bpw` / PR `#28243` / `#29030` / QSA / `ik_llama` sweeps, and `571d0d5` / `dc72703` `llama-cli` probes). See [`experimental/README.md`](experimental/README.md).

## Archive (`archive/`)

[`archive/`](archive/) holds 32 historical benchmark scripts for retired models whose weights have been deleted or archived off the primary node (`gpt-oss-*`, `mistral-small-4-119b-*`, `qwen3-coder-next-*`, `qwen3-5-122b-a10b-*`, `qwen3-6-*`, `nemotron-super-120b-*`, `sarvam-30b-*`, `qwen3-30b-a3b`, `qwen3-cpu-only`).
