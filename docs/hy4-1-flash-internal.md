# Hy4.1-flash: internal page

Living page for `tencent/Hy4.1-flash` (`ISTA-DASLab/Hy4.1-flash-GSQ-RCO-GGUF`): what is live, benchmark comparison against our current models, hardware fit on KPC, what was skipped and why, and what would change the call.

**Live:** nothing. No weights, engine, or `llama-swap.yaml` profile on KPC.

Status: **skipped / parked 2026-12-29.** Nothing has been downloaded, moved, or deleted. Disk space and benchmark figures below are from that day; re-check before acting.

## Decision

- **Skip for now.** On the same ISTA-DASLab evaluation harness, our live `nemochonk-95b-a7b-iq3s` and `muse-glimmer-1.5-30b` already beat `Hy4.1-flash` (including BF16) across coding and agentic benchmarks at a fraction of the disk footprint and 4x to 5x the decode speed.
- **Preferred build if resumed:** `IQ2_S` (2.75 bpw, 54.10 GB backbone) for quality parity without agentic retry overhead; `IQ2_XXS` (2.25 bpw, 44.41 GB) if RAM headroom matters more.
- **Skip `Q2_K_XL` (58.93 GB) and `Q3_K_S` (68.67 GB):** too tight or spilling on 64 GB RAM + 12 GB VRAM once KV, OS, and engine buffers are counted.
- **Skip `DFly2.1` drafter on 12 GB VRAM:** only 23% to 28% acceptance and 1.10x to 1.19x speedup even on an H200, requires an unmerged `llama.cpp` PR (`#35929`), and takes 0.91 to 1.71 GB of VRAM better spent on expert cache.

## Is it worth running?

Not right now. **NemoChonk `IQ3_S` is the baseline to beat**, and it outperforms `Hy4.1-flash` on the 5-benchmark average while needing 38.3 GB total instead of ~171 to 181 GB.

### Head-to-head against our bigger live models

All scores below come from ISTA-DASLab's `GSQ-RCO-eval` cards unless marked otherwise (`qwen38-flash-next-plat` agentic rows come from Unsloth's Dynamic V3.1 evaluation in [strata-evaluation-internal.md](strata-evaluation-internal.md)).

| Model & Quant | Disk (Weights + Table) | Live Speed on KPC | AIME25 | GPQA-D | LCB v6 | TB 2.1 | DeepSWE 1.1 | 5-Bench Avg |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`nemochonk-95b-a7b-iq3s`** (live, `IQ3_S`) | 38.3 GB | 70-78 t/s | 92.71 | 89.39 | 89.14 | **87.64** | 69.91 | **85.76** |
| **`nemochonk-95b-a7b`** (live, MXFP4) | 56.5 GB | ~52 t/s | 93.96 | 89.56 | 88.57 | 86.52 | **70.80** | **85.88** |
| **`muse-glimmer-1.5-30b`** (live, `IQ3_XXS`) | 12.6 GB | 49-84 t/s | 98.96 | 90.40 | **91.62** | - | 69.03 | - (3-avg 93.66) |
| **`qwen38-flash-next-plat`** (live, `UD-IQ2_XS`) | 75.8 GB | 60-75 t/s | *100.00*¹ | *91.41*¹ | *90.2* / *86.3*¹ | *66.9* | *58.4* | - |
| **`Hy4.1-flash` Base** (BF16 ref) | 437 GB | - | 99.58 | 92.76 | 83.05 | 78.65 | 63.72 | 83.55 |
| **`Hy4.1-flash` `IQ2_S`** (candidate) | 180.8 GB | ~10-18 t/s* | 99.17 | **93.43** | 83.43 | 74.16 | 67.26 | 83.49 |
| **`Hy4.1-flash` `IQ2_XXS`** (candidate) | 171.1 GB | ~10-20 t/s* | 99.58 | 90.74 | 84.76 | 76.40 | 64.60 | 83.22 |
| **`qwen4-35b-a3b`** (live daily, `IQ3_XXS`) | ~25 GB | 217-241 t/s | 95.00 | 87.54 | 71.24 | 62.90 | 63.70 | 76.08 |

*¹ `qwen38-flash-next` DASLab scores are from the iso-size `IQ3_XXS` card (BF16 base: 100.00 / 91.92 / 87.43); Unsloth V3.1 evaluated our live `UD-IQ2_XS` at LCB v6 90.2, TB 2.1 66.9, DeepSWE 1.1 58.4.*
*\*Estimated raw `llama.cpp` hybrid DDR5 decode throughput; not measured on KPC.*

Key takeaways from the table:

- **NemoChonk `IQ3_S` beats even BF16 `Hy4.1-flash` on coding and agents:** +9.0 pts on Terminal-Bench 2.1 (87.64 vs 78.65), +6.2 pts on DeepSWE 1.1 (69.91 vs 63.72), and +6.1 pts on LiveCodeBench v6 (89.14 vs 83.05), winning the 5-bench average 85.76 vs 83.55.
- **Muse Glimmer 1.5 30B (`IQ3_XXS`, 12.6 GB)** beats `Hy4.1-flash` on LiveCodeBench v6 (91.62 vs 83.05-84.76) and DeepSWE 1.1 (69.03, single run), and matches it on AIME25 (98.96).
- **Qwen4-35B-A3B (`IQ3_XXS`)** ties BF16 `Hy4.1-flash` on DeepSWE 1.1 (63.70 vs 63.72) at ~220+ t/s.
- **Where `Hy4.1-flash` actually leads:**
  - **GPQA-Diamond:** 92.76 (BF16) / 93.43 (`IQ2_S`), ahead of Qwen3.8 (~91.4-91.9), Glimmer (90.40), and NemoChonk (89.39).
  - **AIME25:** 99.17-99.58, tied with Qwen3.8 and Glimmer at the ceiling (+6.5 to +6.9 pts over NemoChonk).
  - **Agentic beats Qwen3.8-Flash-Next** (TB 2.1 74-76 vs 66.9; DeepSWE 64.6-67.3 vs 58.4), though NemoChonk sits well ahead of both.
  - **Outside these five benchmarks:** Tencent reports strong GUI/computer-use agent scores (OSWorld 2.1 ~74.9%) alongside native vision and a 1M context window.
- **Agentic token tax on `IQ2_XXS`:** DASLab's token table shows `IQ2_XXS` uses +18% more input tokens / +12% more tool calls on DeepSWE 1.1 (125.3 vs 111.6) and +31% more input tokens / +16% more tool calls on TB 2.1 (52.3 vs 45.2). `IQ2_S` brings tool calls back near BF16 (118.1 and 46.3).

## Architecture & Files

Source: [`ISTA-DASLab/Hy4.1-flash-GSQ-RCO-GGUF`](https://huggingface.co/ISTA-DASLab/Hy4.1-flash-GSQ-RCO-GGUF) (derivative of `tencent/Hy4.1-flash`, Tencent Hy License 1.0: Apache-2.0-like with commercial MaaS thresholds at >$50M/yr revenue or >100M MAU).

- **Parameters:** 220B total = **155.6B language backbone** + **63.5B Engram** n-gram lookup table (~12B active per token).
- **Backbone layout:** 42 layers (12 sparse attention, 30 sliding-window attention; friendly KV growth at long context), 41 MoE layers with **512 routed experts (16 active)** + 1 shared expert. Routed experts account for 148.6B of the 155.2B non-embedding backbone weights; the remaining ~6.6B are attention, latent projections, dense FFN, shared experts, and output head.
- **Context & reasoning:** 1M context window, native vision, `reasoning_effort` supports `high` (default) and `no_think`. Sampling defaults: temperature 0.9, top-p 1.0.

| Build | bpw | On GPU (`-ngl 99`) | Embedding (RAM) | Model File | Total w/ BF16 Engram | KPC RAM Fit |
|---|---:|---:|---:|---:|---:|---|
| `IQ2_XXS` | 2.25 | 43.66 GB | 0.74 GB | 44.41 GB | 171.13 GB | Fits (~18-20 GB headroom) |
| `IQ2_S` | 2.75 | 53.36 GB | 0.74 GB | 54.10 GB | 180.82 GB | Tight (~10-14 GB headroom) |
| `Q2_K_XL` | 3.00 | 58.19 GB | 0.74 GB | 58.93 GB | 185.65 GB | Edge (spills under load) |
| `Q3_K_S` | 3.50 | 67.92 GB | 0.74 GB | 68.67 GB | 195.39 GB | Does not fit |

Shared companion files (all builds):

| File | Size | Notes |
|---|---:|---|
| `Hy4.1-flash-Engram-BF16.gguf` | 126.72 GB | Required (`--ple`); mmap on SSD via `--lazy-mode auto` |
| `mmproj-Hy4.1-flash-BF16.gguf` / `Q8_0` | 1.04 GB / 0.78 GB | Vision projector (`--mmproj`) |
| `dfly-Hy4.1-flash-BF16.gguf` / `Q8_0` | 1.71 GB / 0.91 GB | DFly2.1 0.85B drafter (needs `llama.cpp#35929`) |

## Hardware fit & bottlenecks on KPC

Measured local free space on 2026-12-29 (`df -hlT`): `/` 26 GB free (95%), `/mnt/dev` 16 GB free (94%), `/mnt/media` 41 GB free (91%) = **83 GB combined across all three NVMe drives**.

1. **Storage wall:** The unquantized **126.72 GB BF16 Engram** shard plus `IQ2_XXS`/`IQ2_S` requires **171 to 181 GB**. Just like Qwen3.8's PLE table (see [qwen3-8-flash-next-ple-precision.md](qwen3-8-flash-next-ple-precision.md)), an n-gram lookup table rarely needs BF16; a `Q8_0` (~67 GB) or `Q4` (~36 GB) Engram repack would save 60 to 90 GB.
2. **12 GB VRAM squeeze:** Backing out routed experts (~37.5 GB in `IQ2_XXS`) from the 43.66 GB GPU footprint leaves **~6.2 GB for non-routed backbone tensors** (BF16 attention/latent/dense FFN + Q8_0 shared experts + Q4/IQ4 attention projections + output head). After KV cache and compute buffers (~1.5-2 GB), only **~3 to 4 GB of VRAM** remains for a hot-expert cache, and loading `mmproj` or `DFly2.1` on GPU shrinks that further.
3. **Engine & speed gap:** As of Strata v0.2.44, Strata does not support the `ISTA-DASLab/Hy4.1-flash-GSQ-RCO-GGUF` builds, leaving `llama.cpp` as the only runner. Streaming ~12B active weights (~3.1-4.1 GB/tok at 2.25-2.75 bpw) mostly over DDR5-5600 in `llama.cpp`, plus CPU dequant overhead on `Q1_0`/`IQ2_XXS` codebooks, puts expected decode roughly in the **~10 to 20 t/s** range.

## Resume when

- [ ] Strata adds native support for `ISTA-DASLab/Hy4.1-flash-GSQ-RCO-GGUF` (so `IQ2_XXS` / `IQ2_S` get GPU dequant and dynamic expert caching).
- [ ] A quantized Engram table (`Q8_0` or `Q4`) is published, or ~180 GB of NVMe space is freed (see [model-storage.md](model-storage.md)).
- [ ] There is a concrete need for a local GPQA-Diamond / GUI computer-use (OSWorld) / 1M-context vision specialist that justifies replacing or sitting alongside `qwen38-flash-next-plat` and `nemochonk-95b-a7b-iq3s-vision`.

## History

- **2026-12-29:** Evaluated `ISTA-DASLab/Hy4.1-flash-GSQ-RCO-GGUF` against live L3MS tiers (`nemochonk-95b-a7b-iq3s`, `muse-glimmer-1.5-30b`, `qwen38-flash-next-plat`, `qwen4-35b-a3b`) on the ISTA-DASLab harness and KPC's hardware envelope. Parked/skipped: NemoChonk and Glimmer already lead on coding/agentic benchmarks at 4x-5x higher speed, KPC lacks the ~171-181 GB NVMe space for BF16 Engram, and Strata v0.2.44 does not yet support these builds.
