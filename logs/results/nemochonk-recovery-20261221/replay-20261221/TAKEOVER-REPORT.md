> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/TAKEOVER-REPORT.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk Optimization Takeover Report (2026-12-21)

Took over from Codex supervisor `t14w` after it hit its usage limit at `01:25 EST` (just after reclaiming RAM to ~56 GiB `MemAvailable` and completing `handoff/pin6.log` + `handoff/matched.log`).

All builds and experiments were run in isolated directories under `.local/nemochonk-recovery/replay-20261221/` inside `MemorySwapMax=0` scopes (`swap_peak=0`). No live `vendor/` binaries or `llama-swap.yaml` entries were modified.

---

## 1. Isolated `NC_DEVICE_ROUTE=1` Stale `d_slot` Fix (`neon-fix`) — PASS

- **Patch:** `.local/nemochonk-recovery/replay-20261221/neon-fix/dslot-evict-fix.patch` (`sha256: 9a613b4cddb20637...`)
- **Build & Unit Test:** `.local/nemochonk-recovery/replay-20261221/fix-build/` (`unit.log`)
- **Result:** Clean compile (zero new warnings) and **`ALL UNIT TESTS: PASS`** on RTX 4070, including our new 5-phase GPU regression test:
  - `test_device_route_slot_reuse_and_elastic: init=ok inflight=ok reuse=ok elastic=ok fifo=ok (PASS)`
- **Scope:** Shared inline helpers `nc_devroute_invalidate_slot` (`cudaMemsetAsync(..., 0xFF, 4, stream)`) and `nc_devroute_publish_slot` in `nc_kernels.cuh`, wired into `finish_moe_routed`, `sync_elastic_moe_slots`, `drain_elastic_gpu`, and `commit_moe_promotions`, plus bit 26 (`dev_r`) in the `seg_graphs_on` CUDA graph key for elastic `vram_slots: 0 <-> >0` transitions.
- **95B Live Decode (`NC_DEVICE_ROUTE=1`, `--cuda-graph 1`, `--promote 3`, `55 GiB` RAM, `MemorySwapMax=0`):** **`54.08–54.57 t/s` mean** (`53.50–54.76` med, peak **`58.33 t/s`**), `7/7` exact, `swap_peak=0`.

---

## 2. Combined `d_slot` Fix + Opt-In `NC_SLRU=1` (`slru-build`) — PASS (UNIT) / DO NOT PROMOTE FOR DECODE-ONLY

- **Build & Logs:** `.local/nemochonk-recovery/replay-20261221/slru-build/` (`unit.log`, `ab.log`, `decode/`)
- **Clean Integration:** Applied `dslot-evict-fix.patch` first and omitted the 3 redundant `d_slot` sub-blocks from `neon-slru/slru-mxfp4.patch` (zero double invalidation, zero `nc_engine.hpp` conflict).
- **Unit Suite:** `ALL UNIT TESTS: PASS` (`test_device_route_slot_reuse_and_elastic: PASS`, `test_slru[eprof-seed/invariants/trace-75of512]: PASS`).
- **Controlled 95B A/B/A Bracket (`TG_WARMUP=6`, `TG_PROBES=6` × `384 tok`, `NC_DEVICE_ROUTE=1`, `--cuda-graph 1`, `MemorySwapMax=0`):**

| Arm | Decode Mean | Decode Median | Exact | Last-6 Hit % | Min RAM | Swap Peak |
|---|---|---|---|---|---|---|
| `off_a` (`NC_SLRU=0`) | `54.08 t/s` | `53.50 t/s` | `7/7` | `70.1–81.6%` | `52,459 MiB` | `0` |
| `slru_75` (`NC_SLRU=1`, `prot=75%`) | `53.58 t/s` | `53.66 t/s` | `7/7` | `68.9–81.0%` | `53,276 MiB` | `0` |
| `off_b` (`NC_SLRU=0`) | `54.57 t/s` | `54.76 t/s` | `7/7` | `71.5–81.1%` | `52,711 MiB` | `0` |

- **Counter Verification (`[nc-slru]`):** Exact integer conservation (`lookups=107,240 == vram_hits(86,608) + cpu_misses(20,632)`, `vram_hits(86,608) == prot_hits(81,496) + prob_hits(5,112)`).
- **Verdict:** On alternating short-prompt decode without interleaved long prefill scans, locking 56/75 slots in PROTECTED slightly narrows the probationary pool during topic switches (`-1.3%` mean vs flat LRU controls). Keep `NC_SLRU` default-off; it remains available only for prefill-scan-heavy workloads.

---

## 3. Porting PR #35314 (`mm-small-k`) to Live `vendor/llama.cpp-chonk` Head (`chonk-tinyk`) — CLEAR WIN + KLD PASS

### Why `handoff/matched.log` previously looked mixed
In `t14w`'s last run (`handoff/matched.log`), `candidate` (`tiny/experiment/bin`) was built on the older `v1.2.2` pin replay (`67.4%` MoE cache hit rate), while `original` (`vendor/llama.cpp-chonk`) had the newer `79.6%` MoE cache + `CUDA0 compute buffer: 9 layers, 631 slots` — causing `candidate` to win `pp4096` (`920.1` vs `850.9`) while losing `steady_mean` (`46.13` vs `49.49`).

### Porting `mm-small-k` cleanly onto `vendor/llama.cpp-chonk` (`chonk-tinyk/`)
Applied `tiny/experiment.patch` (PR #35314 `mm-small-k.cu`, `mm-small-k.cuh`, `mm.cu` with `L3MS_DISABLE_TINY_K=1` toggle) to a fresh copy of `vendor/llama.cpp-chonk` (preserving its `79.6%` MoE cache) and ran a same-binary 3-arm A/B/A on the exact live `nemochonk-95b-a7b` pinned recipe (`--load-mode none -c 6144 -b 4096 -ub 4096 -ctk q8_0 -ctv q8_0 --moe-cache-mib 4608 --moe-cache-cpu-share 0.00`, `LLAMA_NEMOCHONK_GDP3=compact`, `LLAMA_NEMOCHONK_MOE_PREFETCH=1`, `MemorySwapMax=0`):

| Metric | `off_a` | `on_tinyk` | `off_b` | Control Mean | Delta |
|---|---|---|---|---|---|
| **Steady Decode (`4×384`)** | `49.55 t/s` | **`51.78 t/s`** | `49.46 t/s` | `49.50 t/s` | **`+4.60%`** |
| **Peak Steady Probe** | `51.53 t/s` | **`54.40 t/s`** | `51.61 t/s` | `51.57 t/s` | **`+5.49%`** |
| **Short Decode (`q0..q6`)** | `46.8–50.3 t/s` | **`49.9–54.1 t/s`** | `47.0–51.0 t/s` | — | **`+6–8%`** (`6/6` exact) |
| **`pp512` median** | `315.35 t/s` | **`324.61 t/s`** | `315.16 t/s` | `315.26 t/s` | **`+2.97%`** |
| **`pp2048` median** | `769.90 t/s` | **`825.53 t/s`** | `769.87 t/s` | `769.88 t/s` | **`+7.23%`** |
| **`pp4096` median (4,325 tok)** | `850.76 t/s` | **`919.55 t/s`** | `850.90 t/s` | `850.83 t/s` | **`+8.08%`** |
| **Peak VRAM** | `11,455 MiB` | **`11,441 MiB`** | `11,455 MiB` | `11,455 MiB` | `-14 MiB` |
| **Post-load Disk Reads** | `20.0 MiB` | **`0 B`** | `10.1 MiB` | — | zero spill |
| **Swap Peak** | `0` | **`0`** | `0` | `0` | zero swap |

- Control drift (`off_a` vs `off_b`): `< 0.18%` on decode and `< 0.02%` on `pp4096`; `[tiny-k]` markers verified (`K=3 M=1`, `K=3 M=3`, `K=1 M=3`).

### Mandatory 4,088-Position Teacher-Forced KLD Quality Gate (`chonk-tinyk/kld/`)
Scored with `llama-perplexity --kl-divergence --kl-divergence-base <DEV_ROOT>/kld-tmp/nemochonk/ref-nemo-f16.kld` (8 chunks, `n_ctx=1024`, pinned `--load-mode none`, `q8_0` KV, `LLAMA_NEMOCHONK_GDP3=compact`, `LLAMA_NEMOCHONK_MOE_PREFETCH=1`, `MemorySwapMax=0`):

| Arm | Mean KLD (`< 0.013` pass) | Median KLD | Max KLD | Same Top-1 | PPL (`base=4.7030`) | Cor |
|---|---|---|---|---|---|---|
| **Pinned `chonk` (`tiny-K OFF`)** | **`0.002740 ± 0.000114`** | `0.000675` | `0.3038` | `97.750 ± 0.232%` | `4.7070` | `99.94%` |
| **Pinned `chonk-tinyk` (`tiny-K ON`)** | **`0.002763 ± 0.000109`** | **`0.000619`** | **`0.2634`** | **`98.043 ± 0.217%`** | `4.7149` | `99.94%` |

- **Gate Verdict:** **PASS.** KLD delta is `+0.000023` (`0.15σ`), `4.7×` below the `0.013` yardstick, median and max KLD are lower, and top-1 agreement is `98.043%` (within noise / `+0.29 pp` over control). Also closes the pending pinned-mode KLD check noted in `llama-swap.yaml`.

---

## 4. Recommended Next Actions (Ready for Owner Approval)

1. **Promote PR #35314 (`mm-small-k`) into live `vendor/llama.cpp-chonk`** (clean upstream patch without debug stderr print / toggle, rebuild `llama-server`, update `llama-swap.yaml` description to `51.8 t/s decode / 920 t/s pp4096`, `KLD 0.0028 / 98.04% top-1` pinned, record formal `logs/results/nemochonk-kld-20261221-chonk-tinyk/`).
2. **Apply `neon-fix/dslot-evict-fix.patch`** to any Strata NemoChonk tree running `NC_DEVICE_ROUTE=1` (fixes silent stale-slot corruption + elastic VMM faults + CUDA-graph `vram_slots 0 <-> >0` mismatch).
3. **Keep `NC_SLRU=1` and `NC_CPU_W2_SPARSE=1` unpromoted** (both verified unit-exact and cleanly archived as default-off patches, neither beats baseline on live 95B decode).
