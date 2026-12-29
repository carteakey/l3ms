# NemoChonk `--conversation-cache-ckpts 3` GPU Multi-Chat A/B (2026-12-29)

## 1. Pin & Setup

- **Source / Tag:** `carteakey/adastrata` `develop` (`df826d838`, `build-ncx/strata-nemochonk` carrying [`7bde81d64`](https://github.com/carteakey/adastrata/commit/7bde81d6445142c778a3d06782eec2e616ab0755))
- **Hardware & Power State:** RTX 4070 12 GB (`sm_89`, driver `620.85.02`), i5-12600K (`governor=performance`, `EPP=performance`, `no_turbo=0`), 64 GB DDR5-5200 (`llama-swap.service` stopped via `maintenance/gpu-slot.sh run --router-down`). Full frontmatter in [`run.log`](run.log).
- **Model / Profile:** `nemochonk-95b-a7b-iq3s-vision` (`NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf`, 128K `q8_0` elastic KV, DMTP-5, `--conversation-cache-mib 6144 --conversation-cache-slots 8`)
- **Baseline vs Candidate:** Identical `develop` binary with `--conversation-cache-ckpts 0` (stock legacy unlimited checkpoints) vs **`--conversation-cache-ckpts 3`** (capped at 3 checkpoints per parked conversation).
- **Workload ([`ab_ckpts.py`](ab_ckpts.py)):** Two alternating 6-turn conversations (`Conv A` and `Conv B`, ~11.1K tokens / 12 live checkpoints each), testing:
  1. Parking `Conv A` when starting `Conv B`;
  2. Restoring `Conv A` from its exact end token (`11,096` reused) while parking `Conv B`;
  3. Restoring `Conv B` with trailing `[THINK]` (`34`) / `[/THINK]` (`35`) stripped at the turn-5 prompt boundary (`11,081` reused) to exercise `ncx_select_park_ckpts()`'s `pre_tail` priority rule.

## 2. Measured Results

| Arm | Host link | Parked RAM per 11K chat | Total parked RAM (2 chats) | Process RSS growth (`ready -> 2 parked`) | Park latency (`p0 / p1 / p2`) | Restore latency (`r0 / r1`) | End-to-end restore `pp_ms` (end / `[THINK]`-stripped) | Prefix reuse (`14` turns) | Greedy token parity |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `stock-ckpts0` (`cap=0`) | 25.0 GB/s | `397.4 MiB` (`12 ckpts`) | `794.9 MiB` | `+1,494.9 MiB` | `183.6 / 149.0 / 46.0 ms` | `34.4 / 26.1 ms` | `274.5 / 146.9 ms` | `11,096` / `11,081` (baseline) | baseline (14/14) |
| **`cand-ckpts3` (`cap=3`)** | 24.9 GB/s | **`153.2 MiB` (`3 ckpts`)** | **`306.7 MiB`** | **`+1,050.7 MiB`** | **`58.2 / 59.9 / 12.1 ms`** | **`17.2 / 11.6 ms`** | **`167.5 / 96.4 ms`** | **`11,096` / `11,081` (14/14 exact)** | **14/14 bit-exact** |
| **Delta (`cap=3` vs `0`)** | flat | **`-244.2 MiB` (`-61.4%`)** | **`-488.2 MiB` (`-61.4%`)** | **`-444.2 MiB`** | **`2.5–3.8× faster`** | **`2.0–2.3× faster`** | **`-39%` / `-34%` faster** | **0 lost reuse** | **0 drift** |

Raw data in [`results.jsonl`](results.jsonl), [`run.log`](run.log), [`stderr-stock-ckpts0.log`](stderr-stock-ckpts0.log), and [`stderr-cand-ckpts3.log`](stderr-cand-ckpts3.log).

## 3. Mechanism (Why)

Each NemoChonk `NcxCkpt` snapshots all 32 GDP recurrent mixer layers (`~27.1 MiB` per checkpoint). Under stock unlimited retention (`cap=0`), parking a 6-turn conversation copies all 12 live checkpoints (`325 MiB` of recurrent state + `~72 MiB` of 8-layer DSA KV = `397.4 MiB`), and restoring copies all 12 checkpoints back into the live `cks` vector.

Capping retention at `--conversation-cache-ckpts 3` drops the 9 redundant older checkpoints (`9 × 27.13 MiB = 244.2 MiB` saved per parked conversation — matching the offline analytical prediction to `0.2 MiB`), while explicitly preserving both the exact conversation end (`11,096` tokens) and the `[THINK]`-stripped prompt boundary (`11,081` tokens). Fewer host-RAM checkpoint copies also cut park time by `2.5–3.8×` and restore time by `2.0–2.3×`, scaling to **`~1.91 GiB` of host RAM saved across 8 parked slots** with zero quality or reuse regression.

## 4. Verdict & Revisit Condition

- **Verdict:** **Verified opt-in win on `develop` (`7bde81d64`).** Ready to enable (`--conversation-cache-ckpts 3`) as soon as `vendor/adastrata-integration/build-ncx/strata-nemochonk` finishes its remaining NemoChonk qualification gate (full-vocab KLD + individual patch ablations), and ready to propose upstream to `Niko1221/Strata` (Draft 4 in `UPSTREAM_PR_DRAFTS.md`).
- **Revisit only if:** A workload heavily branches back more than 2 turns earlier in parked conversations (in which case increase `N` from `3` to `4–6`).

## 5. Serving Impact & Links

- **Serving impact:** Serving unchanged (`vendor/strata-ncx-0244/build-ada/strata-nemochonk` stays live until NemoChonk's full-vocab KLD + ablation gate closes). `llama-swap.service` restored `active` (`health: OK`) after the run.
- **Model living page:** [`docs/nemochonk-95b-a7b-internal.md`](../../../docs/nemochonk-95b-a7b-internal.md) (`[E23]`)
- **Fork ledger:** `vendor/adastrata-integration/docs/ADA_FIXES.md`
- **Raw artifacts:** [`ab_ckpts.py`](ab_ckpts.py), [`results.jsonl`](results.jsonl), [`run.log`](run.log), [`stderr-stock-ckpts0.log`](stderr-stock-ckpts0.log), [`stderr-cand-ckpts3.log`](stderr-cand-ckpts3.log)
