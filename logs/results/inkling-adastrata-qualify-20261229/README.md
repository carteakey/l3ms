# Inkling 2 Mini Full-Vocabulary Quality Gate: adastrata develop vs polystrata-lean (2026-12-29)

## 1. Pin & Setup

- **Source / Tag:** `carteakey/adastrata` `develop` at `4385774e8` (`v0.2.20-poly.12-90-g4385774e8`; last PolyStrata engine commit `bff707d4d`) vs live `polystrata-lean` at `d0dfb7d29` (`v0.2.20-poly.12-78-gd0dfb7d29`)
- **Hardware & Power State:** RTX 4070 12 GB (`sm_89`, driver `620.85.02`), i5-12600K (`governor=performance`, `EPP=performance`, `no_turbo=0`), 64 GB DDR5-5200 (`MemAvailable` `47.0–50.9 GiB` during chunks with `llama-swap.service` stopped via `maintenance/gpu-slot.sh run --router-down`). Full frontmatter in [`run.log`](run.log).
- **Model / Profile:** `inkling-2-mini` (`Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf`, `vocab=200058`, `--kv fp8 --max-context 2048 --prompt-batch 2048 --format raw --loop-bf16 --lock-experts --threads 12`)
- **Served Env (identical across all 4 arms):** `STRATA_PREFILL_NVFP4=w4a8`, `STRATA_PREFILL_IQ1S=int8`, `STRATA_INK_FAST_CTRL=1`, `STRATA_INK_PRESTAGE=0`, `STRATA_FORCE_BLOCK_DRAFT=1`, `STRATA_POLY_ASYNC_RETURN=0`
- **Method:** `poly_logits_dump` (`sm_89`-only in both checkouts), interleaved `served1 -> develop1 -> served2 -> develop2`, 4 chunks × (512-token prompt + 256 single-token teacher-forced decode steps) = **1,024 full-vocabulary (200,058-wide) logit rows per arm** (`bench-models/inkling-quality.sh` + `bench-models/inkling-quality.py`). Reference: `served1`; run-to-run noise floor: `served2`. Raw JSONL in [`kld.jsonl`](kld.jsonl).

## 2. Measured Results

| Arm | Build | PCIe probe (`c0..c3`) | top-1 agree vs `served1` | KLD mean | KLD p99 | Next-token acc | Status |
|---|---|---|---:|---:|---:|---:|---|
| `served1` (live ref) | `polystrata-lean` (`d0dfb7d29`) | **`3.4` (`c0`, 9 swaps)**; `24.6` (`c1..c3`, 63 swaps) | 100.00% | 0.000000 | 0.00000 | 70.41% | reference |
| `served2` (live floor) | `polystrata-lean` (`d0dfb7d29`) | `24.6–24.8 GB/s` (63–64 swaps) | **98.24%** | **0.004202** | **0.03841** | **70.51%** | noise floor |
| `develop1` (candidate) | `adastrata` `develop` (`4385774e8`) | `24.6–24.8 GB/s` (63 swaps) | **98.15%** | **0.002713** | **0.02858** | **70.70%** | **PASS** |
| `develop2` (repeat) | `adastrata` `develop` (`4385774e8`) | `24.6–24.8 GB/s` (63–64 swaps) | **98.24%** | **0.003704** | **0.03743** | **70.51%** | **PASS** |
| `develop1` vs `develop2` | `adastrata` `develop` (`4385774e8`) | warm | 98.34% | 0.003086 | 0.02794 | 70.51% | self-consistency |

- **Pass bar check:** Next-token accuracy (`70.70%` / `70.51%`) is within `+0.29` / `+0.10` points of `served1` (`70.41%`), well inside the `~1.4`-point binomial standard error (`n=1,024`). Full-vocab KLD (`0.002713` / `0.003704`) is **below** the live `polystrata-lean` run-to-run noise floor (`0.004202`) and less than one-third of the `0.013` `q8_0`-KV yardstick.

## 3. Mechanism (Why)

Between `polystrata-lean` (`d0dfb7d29`) and `develop` (`4385774e8`), the only non-NemoChonk engine diff is commit `bff707d4d` (`engine/src/poly/engine.cpp`, 9 lines), which retries a cold PCIe H2D bandwidth probe (`< 20 GB/s`) for up to `1.5 s` before choosing the expert swap budget. No math, quantization, attention, MoE, or KV cache kernel changed.

The `~1.7–1.8%` top-1 / `0.003–0.004` KLD run-to-run spread is PolyStrata's normal non-deterministic floating-point reduction and BF16 loop-controller jitter, identical between `served1` vs `served2` (`0.004202`) and `develop1` vs `develop2` (`0.003086`). As an incidental live reproduction of the bug `bff707d4d` fixes, `served1 c0` (started right after the 5-second post-stop idle settle) again hit a cold Gen1 probe (`3.4 GB/s -> 9 swaps`), while all warm chunks and `develop` arms probed `24.6–24.8 GB/s -> 63–64 swaps`.

## 4. Verdict & Revisit Condition

- **Verdict:** **PASS (Full-Vocabulary Quality Gate Closed for Inkling on `develop`).** Together with the 2026-12-29 isolated cold-link probe test, 20,697-token recall, and private-router decode check (`logs/results/adastrata-integration-20261229/`), Inkling's `strata-poly` binary on `develop` has passed its quality gate. One clean paired warm-control bracket (`live -> develop -> live` with both controls passing the `>= 20 GB/s` link gate) is the only remaining speed confirmation if promoting `strata-poly` to live serving.
- **Revisit only if:** Any future commit modifies PolyStrata CUDA/CPU math, DFlash 2 drafting, KV precision, or `engine/src/poly/` beyond `bff707d4d`.

## 5. Serving Impact & Links

- **Serving impact:** Serving unchanged (`vendor/polystrata-lean/build/strata-poly` stays live on `inkling-2-mini`). `llama-swap.service` restored `active` (`health: OK`) after the run.
- **Model living page:** [`docs/inkling-2-mini-optimization.md`](../../../docs/inkling-2-mini-optimization.md)
- **Fork ledger:** `vendor/adastrata-integration/docs/ADA_FIXES.md`
- **Raw artifacts:** [`kld.jsonl`](kld.jsonl), [`run.log`](run.log); dense float32 logit dumps remain in `/mnt/dev/kld-tmp/inkling/{served1,served2,develop1,develop2}/` (not committed).
