# Qwen4-35B-A3B Internal Guide: IQ vs Scalar K-Quants & Strata Upgrades

Canonical internal reference for serving **Qwen4-35B-A3B** on KPC (`RTX 4070 12 GB sm_89`, `i5-12600K`, `64 GB DDR5-5200`, NVMe).
Captures the architectural differences between ISTA-DASLab's **IQ** and **Scalar K-quant** GSQ-RCO families, the `Q8_0` vs `BF16` PLE n-gram table trade-off, and the complete Before/After receipts from upgrading all four Strata profiles from `0.1.77`/`0.1.74` to **Strata v0.2.32 (`0.1.81` engine / `0.1.82` Control + PR `#9141` `0-ULP` Tier-1)**.

## Version History (add a row at every update)

| Date | Strata release | Engine | Control | Verdict | Evidence |
|---|---|---|---|---|---|
| 2026-12-15 | `v0.2.32` | `0.1.81` | `0.1.82` | Retired: ran `-q4`, `-vision`, `-loop` until those profiles were removed on 2026-12-23 | §3.1 to §3.3 |
| 2026-12-16 | `v0.2.33` | `0.1.83` skipped | - | Only the calibrated `STRP` profile taken | §3.4 |
| 2026-12-23 | `v0.2.38` (Qwen4 engine unchanged since `v0.2.37`) | `0.1.89` | `0.1.90` | **Live on `qwen4-35b-a3b` only**: engine defaults, no Tier-1 env, no `--pcie-frac` | §3.5 |
| 2026-12-23 | - | - | - | `-q4`, `-vision`, `-loop`, `-llama` and the `UD-Q4_K_XL` files removed; numbers for them below are history | [record](.archive/retired-2026-12-23/README.md) |
| 2026-12-25 | same | `0.1.89` | `0.1.90` | **Live**: `qwen4-35b-a3b` now reads pictures (`--vision`, Unsloth `mmproj-BF16.gguf`, encoder on the CPU). Text speed unchanged, up to 1 GB more RAM. Rollback: point `strata_q4_next_iq3xxs_config` back to the JSON without `-vision` | [test](../logs/results/qwen4-vision-default-20261225/README.md) |
| 2026-12-28 | same | `0.1.89` | `0.1.90` | **Not promoted**: Unsloth `UD-IQ3_XXS` (Dynamic v3.5). Greedy writing was 9% slower (5,011 expert slots, not 6,100) and next-word accuracy tied. The two long-prompt crashes in the test match a known `0.1.89` bug, not a fault of this quant: the live GSQ quant hit the same error on 2026-12-28 at 20:04 ([#10724](https://github.com/Niko1221/Strata/issues/10724), Qwen4 fix published in `0.1.93`, [#11057](https://github.com/Niko1221/Strata/issues/11057)). Retested below | [test](../logs/results/qwen4-ud35-iq3xxs-20261228/README.md) |
| 2026-12-29 | same | `0.1.89` | `0.1.90` | Live for a few hours, removed with the move to `0.1.97`: `STRATA_PREFILL_LAYER_MAJOR=0` added as the reported workaround for the #10724 crash. Not proven here: our soak never entered the faulty path. | [test](../logs/results/qwen4-strata0197-20261229/README.md) |
| 2026-12-29 | `v0.2.45` | `0.1.97` | `0.1.97` | **Live**: reads 10 to 16% faster, writes the same, same quality, no crashes, no env switches. Picture and 32K-prompt requests checked on the live model. Rollback: restore `.local/backups/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4-vision.json.bak-20261229-134800-0189` and set `strata_q4_main_python` / `strata_q4_main_server` back to Control `0.1.90`, in both copies of `llama-swap.yaml` | [test](../logs/results/qwen4-strata0197-20261229/README.md) |
| 2026-12-29 | `v0.2.45` | `0.1.97` | `0.1.97` | **Not promoted**: `UD-IQ3_XXS` retest. No crash, but writes 9 to 10% slower and next-word accuracy tied. Files deleted the same day | [test](../logs/results/qwen4-strata0197-20261229/README.md) |

Update recipe: unpack the release beside the live version, leave the machine alone, and run
`bench-models/qwen4-engine-upgrade.sh ENGINE CONTROL`. It runs live / new / new without the env switches / live, then the quality
gate, and changes nothing live. After a switch, smoke-test `qwen4-35b-a3b`.

Evidence dirs:
- [`logs/results/qwen4-strata0189-20261222/`](../logs/results/qwen4-strata0189-20261222/README.md) (Strata `0.1.89` / `0.1.90` round 1: speed, long prompts, quality)
- [`logs/results/qwen4-strp-20261216/`](../logs/results/qwen4-strp-20261216/README.md) (Strata `v0.2.33` triage + calibrated `STRP` v1 profile A/B & KLD gate)
- [`logs/results/qwen4-strata0181-20261215/`](../logs/results/qwen4-strata0181-20261215/README.md) (Strata `0.1.81` A/B speed runs + 4,088-pos quality gate)
- [`logs/results/qwen4-iq3xxs-kld-20261211/`](../logs/results/qwen4-iq3xxs-kld-20261211/README.md) (initial `IQ3_XXS` + DFlash 2 vs `UD-Q4_K_XL` + MTP)
- [`logs/results/qwen4-kld-20261209/`](../logs/results/qwen4-kld-20261209/README.md) (`UD-Q4_K_XL` quality gate methodology)

---

## 1. Live Serving Matrix

**Since 2026-12-29 `qwen4-35b-a3b` runs engine and Control `0.1.97` with the engine's own defaults: 6,531 expert slots plus a CPU pool
for the rest** ([test](../logs/results/qwen4-strata0197-20261229/README.md)). The slot and speed figures in the table below are from `0.1.81`.

All four Qwen4 Strata profiles run on the unified `strata` binary from `strata-q4-lite-0.1.81-linux-x86_64-cuda-cuda13` with Control `0.1.82` and the verified PR `#9141` `0-ULP` Tier-1 env block (`vendor/strata-q4-next/components/`). Legacy `0.1.78`/`0.1.77` and `vendor/strata-q4` (`0.1.74`) binaries remain on disk for instant rollback.

| Profile (`llama-swap`) | Quant & Drafter | Context / KV | GPU Expert Slots (Before -> After) | Free VRAM Post-Capture | Host Page Cache Evicted | Role |
|---|---|---|---|---:|---:|---|
| **`qwen4-35b-a3b`** (default, `ttl: 0`) | `GSQ-RCO-IQ3_XXS` + `Q8_0` PLE + DFlash 2 (`--spec 6`) + calibrated `STRP` | 256k `k8v4` `--kv-grow` | `6,193` -> **`6,793`** (`7.46 GiB`, `66.3%` of 10,240) | `676 MiB` | `9.20 GiB` | Daily driver (`97.2%` cold req #1 hit, `99.0%` warm; `~223–241` greedy / `~217–230` sampled) |
| **`qwen4-35b-a3b-q4`** (unlisted) | `UD-Q4_K_XL` + `Q8_0` PLE + MTP (`--spec 4`) | 256k `k8v4` `--kv-grow` | `2,161` -> **`2,853`** (`5.55 GiB`, `+692` slots / `+1.35 GiB`) | `616 MiB` | `6.30 GiB` | Max-fidelity 4-bit fallback |
| **`qwen4-35b-a3b-vision`** | `UD-Q4_K_XL` + `Q8_0` PLE + MTP (`--spec 3`) + CPU `strata-vision` (`0.1.81`) | 256k `k8v4` `--kv-grow` | `2,161` -> **`2,853`** (`5.55 GiB`) | `628 MiB` | `6.30 GiB` | Multimodal Qwen4 (CPU vision tower, `0.5 s` load) |
| **`qwen4-35b-a3b-loop`** (unlisted) | `UD-Q4_K_XL` + `Q8_0` PLE + MTP (`--spec 3`) + Loop (`T=2`) | 256k `k8v4` `--kv-grow` | -> **`2,641`** (`5.14 GiB`) | `608 MiB` | `5.89 GiB` | 2-pass recurrent depth adapter |
| **`qwen4-35b-a3b-llama`** (unlisted) | `UD-Q4_K_XL` + BF16 mmproj on `llama.cpp-master` (`b13300`) | 64k `q8_0` | 7 GiB GPU LRU cache | - | - | Non-Strata emergency fallback (`~71–84 t/s`) |

---

## 2. Quantization Deep Dive: IQ Builds vs Scalar K-Quant Builds

Qwen4-35B-A3B has **35B total parameters** (3B active per token) across **40 layers** (30 Gated DeltaNet linear-attention + 10 Qwen Sparse Attention), **256 routed experts per layer** (8 active, `10,240` experts total = `32.2B` of the `34.53B` non-embedding weights), plus a separate **20.5B-parameter PLE n-gram lookup table**.

Both families in [`ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF`](https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF) are produced by the same two-stage pipeline:
1. **GSQ (Gumbel-Softmax Quantization):** learns optimal per-coordinate grid assignments and group scales for each tensor at every candidate GGUF type.
2. **RCO (Riemannian Constrained Optimization):** performs gradient-based mixed-precision bit allocation across layers under an exact total size budget (consistently giving `ffn_down_exps` more bits than `ffn_gate_exps`/`ffn_up_exps`).

### 2.1 Architectural Difference: What "IQ" vs "Scalar K-Quant" Actually Means

| Dimension | IQ Builds (`IQ2_S`, `Q2_K_XL`, `IQ3_XXS`, `IQ3_S`) | Scalar K-Quant Builds (`Q3_K_XXS`, `Q3_K`, `Q3_K_XL`, `Q4_K_S`) |
|---|---|---|
| **Expert weight format** | **Codebook / lookup-table formats** (`IQ1_S`, `IQ1_M`, `IQ2_XXS`, `IQ2_XS`, `IQ2_S`, `IQ3_XXS`, `IQ3_S`). Small groups of weights index into precomputed non-uniform grids. | **Uniform per-block linear integer grids** (`Q2_0`, `Q2_K`, `Q3_K`, `IQ4_XS`, `Q4_K`, `Q5_K`). Each weight is scaled linearly inside its block without multi-dimensional IQ codebooks. |
| **Attention projections (80 tensors)** | Searched by RCO across `IQ4_XS`, `Q4_K`, `Q5_K`, `Q6_K`, `Q8_0` (`IQ3_XXS` uses 20 `IQ4_XS`, 14 `Q4_K`, 37 `Q5_K`, 10 `Q6_K` across attention + output head). | **All 80 attention projections locked at `Q8_0`** (counted inside the total bpw budget); `output.weight` searched (`Q5_K` on `Q3_K_XXS`, `Q6_K` on the rest). |
| **Shared experts & HC / small tensors** | `Q8_0` / `BF16` / `F32` (identical in both families). | `Q8_0` / `BF16` / `F32` (identical in both families). |
| **Quality per bit (at 2.75–3.5 bpw)** | **Higher.** Non-uniform codebooks represent low-bit Gaussian weight distributions much more accurately than 2-bit scalar steps. | **Lower at <= 3.0 bpw.** Locking 80 attention layers at `Q8_0` inside a 3.0 bpw cap forces `Q3_K_XXS` experts down to 11 `Q2_0` + 28 `Q2_K` layers. Recovers strongly at 3.5–4.5 bpw. |
| **Dequant kernel complexity** | Higher (codebook table lookups). Fast on modern CUDA (Strata Ada/Blackwell kernels); slower on Metal, older GPUs, and some CPU/prefill paths. | Lower (simple bit-shifts + FMA). Fast everywhere: CUDA, Apple Silicon Metal (`158–171 t/s` on M5 Max), ROCm, Intel Arc, `llama.cpp`, LM Studio. |
| **Bit-width range covered** | `2.75` to `3.50` bpw (`13.39` to `16.61 GB`). | `3.00` to `4.50` bpw (`14.46` to `20.92 GB`). |

### 2.2 Full 9-Quant Comparison Table (Qwen4-35B-A3B)

| Build | Family | bpw | File Size | GPU Weights | Expert Mix (`gate+up` / `down`, 40 layers each) | Benchmark Recovery (BF16) | Strata Golden Top-1 / KL (`Q8_0` PLE) | 12 GB RTX 4070 Verdict |
|---|---|---:|---:|---:|---|---:|---:|---|
| `GSQ-RCO-IQ2_S` | IQ | 2.75 | 13.39 GB | 11.88 GB | Mostly `IQ2_XXS`/`IQ2_XS` + 6 `IQ1` | 95.3% (5-eval) | — | Too much quality loss when `IQ3_XXS` already hits 98.7% cache hits |
| `GSQ-RCO-Q2_K_XL` *(IQ family)* | IQ | 3.00 | 14.46 GB | 12.96 GB | `IQ2_XXS`/`IQ2_XS`/`IQ2_S`/`IQ3_S` | 96.0% (5-eval) | — | Worse quality than `IQ3_XXS` for minor size savings |
| **`GSQ-RCO-IQ3_XXS` (LIVE)** | **IQ** | **3.25** | **15.54 GB** | **14.03 GB** | **18 `IQ3_S`, 3 `IQ3_XXS`, 9 `IQ2_S`, 9 `IQ2_X`, 1 `IQ1_M` / 30 `IQ3_S`, 4 `IQ3_XXS`, 4 `IQ2_S`, 2 `IQ2_X`** | **100.2%** (5-eval: `76.08` vs `75.91`; 4-eval `79.37` / `99.9%`) | Local gate: `68.05%` next-tok (matches `UD-Q4_K_XL` `67.96%`) | **Pareto winner on 12 GB (`6,793` slots, `97.2%` cold / `99.0%` warm hit)** |
| `GSQ-RCO-IQ3_S` | IQ | 3.50 | 16.61 GB | 15.11 GB | 27 `IQ3_S`, 7 `IQ3_XXS` / 37 `IQ3_S` | 98.4% (5-eval, within noise of `IQ3_XXS`) | — | +1.07 GB spill for no measurable quality gain over `IQ3_XXS` |
| `GSQ-RCO-Q3_K_XXS` | Scalar K | 3.00 | 14.46 GB | 12.96 GB | 11 `Q2_0`, 28 `Q2_K`, 1 `Q3_K` / 2 `Q2_0`, 31 `Q2_K`, 6 `Q3_K`, 1 `Q4_K` | 96.9% (4-eval) | `94.2%` / `0.086` | **Skip:** weaker quality + 18–29% slower NVIDIA prefill vs `Q4_K_S` |
| `GSQ-RCO-Q3_K` | Scalar K | 3.50 | 16.61 GB | 15.11 GB | 2 `Q2_0`, 17 `Q2_K`, 20 `Q3_K`, 1 `Q5_K` / 1 `Q2_0`, 8 `Q2_K`, 31 `Q3_K` | 99.8% (4-eval: `79.26`, tied w/ `IQ3_XXS`) | `95.7%` / `0.050` | **Hold on 12 GB:** `+486 MiB` dense `Q8_0` attn + `1.181` vs `1.128 MiB` avg expert drops cache to ~`6,060` slots (`-715` / `-7.0 pp`) |
| `GSQ-RCO-Q3_K_XL` | Scalar K | 4.00 | 18.77 GB | 17.27 GB | 4 `Q2_K`, 29 `Q3_K`, 7 `IQ4_XS` / 12 `Q3_K`, 25 `IQ4_XS`, 3 `Q4_K` | 99.6% (4-eval) | `96.6%` / `0.034` | 24 GB card build; heavy spill on 12 GB |
| `GSQ-RCO-Q4_K_S` | Scalar K | 4.50 | 20.92 GB | 19.42 GB | 1 `Q2_K`, 4 `Q3_K`, 32 `IQ4_XS`, 3 `Q4_K` / 27 `IQ4_XS`, 13 `Q4_K` | 100.6% (4-eval) | `97.1%` / `0.021` | 24 GB+ build; slightly lower fidelity than our existing `UD-Q4_K_XL` |
| **`UD-Q4_K_XL` (FALLBACK)** | Unsloth K | ~4.5+ | ~24 GB | ~22.5 GB | Unsloth dynamic 4-bit K-quant | — | **`97.7%` / `0.015`** | **Best max-fidelity fallback** (`2,853` slots on `0.1.81` Tier-1) |

### 2.3 Good vs Bad: Why Scalar K-Quants Exist & Hardware Decision Matrix

The scalar K-quants are **not** "worse quants" — they optimize for a **different hardware regime and bit-budget**:

- **Where Scalar K-Quants are GOOD:**
  - **Apple Silicon (M-series Macs):** Metal has fast scalar K-quant kernels (`158–171 t/s` on M5 Max across all four builds) whereas IQ codebook kernels lag.
  - **24 GB+ NVIDIA GPUs (RTX 3090 / 4090 / 5090 / A6000) & 32 GB+ Arc/Radeon:** `Q3_K_XL` (18.8 GB) and `Q4_K_S` (20.9 GB) fill the `4.0–4.5 bpw` gap above `IQ3_S`, fit 100% resident in VRAM, keep all 80 attention projections at `Q8_0`, and prefill **18–29% faster** (`Q4_K_S` hits `8,094 t/s` pp16k on 4090 / `10,759 t/s` on 5090) than 2–3-bit builds.
  - **Broad runtime portability (`llama.cpp`, LM Studio, CPU/AMD/Intel):** No dependence on custom Ada/Blackwell IQ kernels.
- **Where Scalar K-Quants are BAD (specifically on our 12 GB RTX 4070):**
  - **At `3.0 bpw` (`Q3_K_XXS`):** Information-theoretically weaker than IQ codebooks; locking attention at `Q8_0` starves routed experts down to `Q2_0`/`Q2_K`, costing both accuracy (`96.9%` vs `100.2%`) and NVIDIA prefill speed.
  - **At `3.5–4.5 bpw` (`Q3_K`..`Q4_K_S`):** Every +1 GB of weight size directly evicts ~500–600 experts from our 12 GB VRAM cache. Because `IQ3_XXS` on `0.1.81` Tier-1 is **already at `98.7%` decode cache hit rate** (`0.3–0.4%` PCIe miss rate) with near-BF16 task accuracy, moving smaller loses quality for almost no speed gain, and moving larger loses decode speed via VRAM spill.

### 2.4 PLE N-Gram Table: `Q8_0` (21.76 GB) vs `BF16` (40.96 GB)

| Metric | `Q8_0` PLE (Current) | `BF16` PLE (Optional in `0.2.32`) |
|---|---:|---:|
| Disk footprint | `21.76 GB` | `40.96 GB` (`+19.2 GB`, won't fit on `/mnt/dev`) |
| VRAM usage | `0 MiB` (direct NVMe lookup) | `0 MiB` |
| Row fidelity (20,000 rows, Strata `0.2.32`) | `0.53%` median / `0.79%` max diff, **`0.99997` min cosine** | Exact checkpoint precision |
| KL delta | Baseline | `-5.3%` relative on `Q4_K_S` (`~0.021 -> ~0.020`); **`+0.5–0.9%` worse** (noise) on `Q3_K_XXS` |
| 64 GB RAM impact | Low | +19 GB page-cache pressure competing with spilled experts in RAM |

**Verdict:** Keep `Q8_0` PLE permanently. Zero practical upside left in `BF16` PLE on KPC.

---

## 3. Strata `0.1.77`/`0.1.74` -> `0.1.81` + PR `#9141` `0-ULP` Tier-1: Before vs After

### 3.1 What Each Promoted `0-ULP` Env Switch Does

All 8 switches below are active across `qwen4-35b-a3b`, `qwen4-35b-a3b-q4`, `qwen4-35b-a3b-vision`, and `qwen4-35b-a3b-loop`:

| Switch | Origin | Measured Effect on KPC (RTX 4070 12 GB) | Quality Impact |
|---|---|---|---|
| `STRATA_NATIVE_DENSE_ARENA=1` | PR `#9040` / `#9141` | Packs dense weights into one contiguous VRAM slab, eliminating allocator fragmentation (**`~+539 MiB`** reclaimed on `IQ3_XXS`; even larger on `UD-Q4_K_XL`) | `0-ULP` |
| `STRATA_ROPE_TABLE_SKIP=1` | PR `#8734` / `#9141` | Omits precomputed QSA RoPE cos/sin table at 256k (`+64.0 MiB` VRAM freed to expert cache) | `0-ULP` |
| `STRATA_CUDA_STACK_BYTES=256` | PR `#9092` / `#9141` | Caps per-thread CUDA stack `1024 -> 256 B` (`+52.0 MiB` VRAM reclaimed) | `0-ULP` |
| `STRATA_EVICT_VRAM_PAGE_CACHE=1` | PR `#9093` / `#9141` | Drops Linux OS page cache for weights already copied to VRAM (`9.20 GiB` evicted in `85 ms` on `IQ3_XXS`; `6.30 GiB` on `Q4`) | `0-ULP` |
| `STRATA_HC_SOA128=1` | PR `#9069` / `#9318` | Repacks 160 HC `Q8_0` matrices in-place (`+0.0 MiB`) for 16B SoA `LDG.128` + direct-to-MMA up | `0-ULP` |
| `STRATA_GDN_PIPE_T8=1` | PR `#9077` / `#9141` | Zero-spill 2-warp double-buffered `cp.async.cg` GDN recurrence for `T>=2` verify windows | `0-ULP` |
| `STRATA_SLOT_KV_ELASTIC=1` | PR `#9037` / `#9141` | Elastic VMM slot KV management (avoids idle-slot page retention under long-prompt pressure) | `0-ULP` |
| `STRATA_GR_NORM_FAST=1` | Prior + `#9141` `fmaf` fix | Fast fused gated-residual norm kernel (`#9141` fixed `fmaf` rounding to `0-ULP`) | `0-ULP` |

### 3.2 Measured Before vs After (`GSQ-RCO-IQ3_XXS` + DFlash 2, `256k k8v4`)

Bracketed 16-prompt A/B (`bench-models/qwen4-quick-suite.py`, `governor=performance`, Run 3):

| Metric | Before (`0.1.77` control mean) | `0.1.81` Stock (no Tier-1) | After (`0.1.81` + Tier-1 `0-ULP`) | Delta (Before -> After) |
|---|---:|---:|---:|---:|
| **VRAM expert cache** | `6,193` slots (`6.82 GiB`, `60.5%`) | `6,187` slots (`6.81 GiB`) | **`6,776` slots (`7.46 GiB`, `66.2%`)** | **`+583` slots (`+655 MiB`)** |
| **Decode cache hit rate** | `98.4%` (`0.6%` PCIe) | `98.5%` | **`98.7%` (`0.3–0.4%` PCIe)** | `+0.3 pp` (halves PCIe misses) |
| **Greedy overall decode** | `218.9 t/s` (`223.8` / `214.0`) | `234.1 t/s` *(Run 2 vs `232.9` ctrl)* | **`240.5 t/s`** | **`+9.9%`** (`+7.4%` vs best ctrl) |
| **Sampled overall decode** | `216.4 t/s` (`222.6` / `210.1`) | `220.7 t/s` | **`229.8 t/s`** | **`+6.2%`** (`+3.2%` vs best ctrl) |
| **Prose / Code / JSON / Edit (greedy)** | `165.6 / 238.1 / 264.7 / 339.5` | `184.2 / 253.0 / 271.9 / 349.1` | **`187.6 / 262.2 / 293.6 / 366.4`** | **Wins every category** |
| **Prefill `pp8k` / `pp16k`** | `3,261 / 3,448 t/s` | `3,439 / 3,471 t/s` | **`3,444 / 3,488 t/s`** | `+1–5%` |
| **Host RAM page cache** | Retained in OS cache | Retained | **`9.20 GiB` evicted in `85 ms`** | More free RAM for spilled experts |
| **Web-chat follow-up KV reuse** | Re-reads full chat on Qwen4 thinking | Cached (PR `#9728` in Control `0.1.82`) | **Cached (re-reads ~20 tok)** | Huge multi-turn TTFT win |

And on the upgraded 4-bit fallback profiles (`UD-Q4_K_XL` + MTP):
- **`qwen4-35b-a3b-q4` & `qwen4-35b-a3b-vision`:** VRAM expert cache jumped from **`2,161` slots (`4.20 GiB`) -> `2,853` slots (`5.55 GiB`)** — **`+692` more 4-bit experts (`+1.35 GiB` reclaimed, +32% larger cache)** plus `6.30 GiB` page cache evicted!
- **`qwen4-35b-a3b-loop`:** **`2,641` slots (`5.14 GiB`)** + `5.89 GiB` page cache evicted, `608 MiB` free VRAM post-capture.

### 3.3 Mandatory Quality Gate (4,088 Teacher-Forced Positions)

Evaluated via `--spec-follow` + `--window-hashes` against same-GGUF `llama.cpp` f16 KV (`/mnt/media/kld-tmp/ref-iq3xxs-llama-f16.kld`, binomial SE `~0.73 pp`):

| Arm | Top-1 vs `llama.cpp` f16 IQ3_XXS | Outside ref top-5 | Next-token acc (ref `68.05%`) | Top-1 vs `UD-Q4_K_XL` | Verdict |
|---|---:|---:|---:|---:|---|
| `llama.cpp` f16 rerun (noise floor) | `100.00%` | - | `68.05%` | `89.58%` | reference |
| `0.1.77` served (`2026-12-11`) | `95.25%` | `0.049%` (`2/4,088`) | `67.59%` (`-0.46 pp`) | `89.55%` | previous |
| `0.1.81` stock (ablation) | `95.03%` | `0.024%` (`1/4,088`) | `67.61%` (`-0.44 pp`) | `89.16%` | PASS |
| `0.1.81` Tier-1 `0-ULP` (uniform `STRP`) | `95.28%` | `0.024%` (`1/4,088`) | `67.91%` (`-0.14 pp`) | `89.43%` | PASS (beats `0.1.77`) |
| **`0.1.81` Tier-1 `0-ULP` + calibrated `STRP` (LIVE)** | **`95.33%`** | **`0.098%` (`4/4,088`)** | **`67.76%` (`-0.29 pp`)** | **`89.04%`** | **PASS (`logs/results/qwen4-strp-20261216/`)** |

### 3.4 Strata `v0.2.33` (`0.1.83`) Triage & Calibrated `STRP` Profile Promotion (2026-12-16)

- **Engine `0.1.83` binary: skipped on Ada `sm_89`.** Upstream `v0.2.33` carries AMD main-engine/WMMA, Mac/AMD/Pascal-Volta DFlash2, and RTX 30 (`sm_86`) `STRATA_RTX30_Q4_EXACT` kernels (explicitly disabled on RTX 40/50 cards).
- **Calibrated `STRP` v1 profile (`eb09281d3`): promoted.** Our `GSQ-RCO-IQ3_XXS` `expert-profile-40x256.bin` matched `UNIFORM_PROFILE_40X256_SHA256` (`2d2b771d...`), while the calibrated ranks file was already bundled in Control `0.1.82` (`vendor/strata-q4-next/components/control/0.1.82/data/qwen4_strp_ranks.bin`, SHA-256 `0e000175...`).
- **Bracketed A/B (`uniform1 -> calibrated -> uniform2`, `logs/results/qwen4-strp-20261216/`):**
  - **Cold request #1 hit rate:** **`97.2%`** (`1.6%` PCIe misses) vs **`93.7% / 94.1%`** (`5.1% / 5.3%` PCIe misses) — **3.2x fewer cold misses** after load/model-swap.
  - **VRAM expert slots:** **`6,793`** vs **`6,776`** (**`+17`** extra resident experts in the same `7.46 GiB`).
  - **Throughput:** sampled decode **`217.3 t/s`** vs `212.3 / 215.3` controls (**`+1.6%`**), 8K/16K prefill **`+1.5%` to `+2.1%`** across all four long prompts, warm greedy decode flat within noise (`222.5` vs `221.4 / 225.6`, since `STRATA_ADAPT_FETCH=2` converges uniform to `98.8%` after request #1).
  - **Rollback:** original uniform profile saved alongside as `expert-profile-40x256.bin.uniform.bak`.

### 3.5 Strata `v0.2.38` (`0.1.89` engine / `0.1.90` Control): promoted 2026-12-23

**Verdict: live on `qwen4-35b-a3b`, with no Tier-1 env and no `--pcie-frac`.** Reading is about 6% faster, writing is level or slightly
faster, quality passes. Do not expect a big jump: the best runs of both engines are about 243 and 249 t/s greedy.

| Five paired runs, t/s (mean) | `0.1.81` live settings | `0.1.89` defaults (`auto`) |
|---|---:|---:|
| Greedy | 208.7 (178.8 to 242.9) | **246.2** (243.3 to 248.8) |
| Sampled | 207.7 (190.9 to 232.9) | **225.1** (210.1 to 238.7) |
| Prefill, 9.6K / 21K tokens | not averaged | 3,681 / 3,742 |

The `0.1.81` mean is pulled down by slow runs; on a quiet machine the two are close. Rounds 1 to 3 had other work on the machine. Round 4 is four runs stopped before the last arm.

**Quality:** without `--pcie-frac` the engine measures the PCIe link at start and picks the split itself, so both splits the
runs used were scored: 0.09 gives next-token 67.81%, top-1 95.03%; 0.55 gives 67.64% to 67.76%, 94.69% to 95.16%. `0.1.81` gives 67.42% to 67.86%,
95.06% to 95.47%. All next-token scores are within one standard error (0.73 pp).

**2026-12-26, [#74 follow-up](../logs/results/q4-switch-20261226/README.md)**. Switching from Gemma gave 234–236 tok/s on six short prompts. An extra 512-token warm-up slowed both trials. The original source profile was retired, so its slowdown remains unexplained.

**After switching from the former Q4 profile, both engines wrote about 25% slower** (greedy t/s, three swaps from `-q4` each, two passes per load):

| | First pass | Second pass |
|---|---|---|
| `0.1.81` | 185, 179, 177 | 211, 202, 204 |
| `0.1.89` | 194, 186, 184 | 219, 212, 204 |

A plain restart of `0.1.89` gave 215 to 252. Cause unknown. It is not the measured link speed: a launcher that waited for an idle link made
the engine pick the idle split every time, but two of three loads were still slow, so it was removed.

**Live server, 2026-12-23** (not restarted, nothing else busy, `bench-qwen38-refresh-probe.py`): greedy code 201.6 t/s (180 to 218),
sampled prose 135.0, prefill 3,284 at 2K and 3,942 at 8K. These prompts differ from the paired runs above, so the two do not compare
directly; the model was loaded after a switch, which also fits the slower case. Row: `logs/results/qwen4-live-20261223.jsonl`.

**Rollback:** copy `vendor/strata-q4-next/rollback-0181-iq3xxs-df2-k8v4.json.bak` over the live config, change the two
`strata_q4_main_*` macros to Control `0.1.82`, then restart `llama-swap`.

#### Rounds 1 and 2 (as recorded 2026-12-22)

What changed upstream for this card (release notes, not verified here): per-architecture CUDA defaults including Ada,
concurrent CPU handling of missed experts, automatic K/V spill to RAM, faster prefill readahead, restored
`reasoning_content` for prefix reuse, a fix for expert slots left stale after a cancelled long prompt (`v0.2.36`), and a fix for
stalls when thinking is followed directly by a fenced code block (Control `0.1.90`).

Same model files and launch args in every arm. `new` keeps the eight Tier-1 env switches; `newstock` drops them.

| t/s | `cur1` | `new` | `newstock` | `cur2` |
|---|---:|---:|---:|---:|
| Greedy overall | 236.0 | 240.7 | 242.9 | 187.1 |
| Sampled overall | 207.0 | 211.6 | 234.5 | 201.8 |
| Decode after 18K / 42K / 110K | 179 / 173 / 165 | 196 / 194 / 179 | 196 / 170 / 168 | 164 / 152 / 155 |
| Prefill 18K / 42K / 110K | 3,531 / 3,546 / 3,373 | 3,742 / 3,750 / 3,635 | 3,736 / 3,735 / 3,582 | 3,506 / 3,531 / 3,376 |

| Quality (4,088 positions) | `0.1.81` | `new` | `newstock` |
|---|---:|---:|---:|
| Next-token accuracy (ref 68.05%, SE 0.73 pp) | 67.86% | 67.49% | 67.69% |
| Top-1 vs `llama.cpp` f16 | 95.47% | 94.74% | 94.91% |
| Outside ref top-5 | 0.024% | 0.122% | 0.073% |
| Paired McNemar p vs `0.1.81` | - | 0.035 | 0.119 |

- **Prefill is about 6% faster.** Decode gain is unproven: the two control arms are 26% apart (cause unknown; file and web
  searches ran on the machine during `cur2`).
- **Quality passes on next-token accuracy.** The small top-1 drop is borderline, so the gate is repeated.
- **The Tier-1 env may be redundant now.** Neither arm wins clearly; on a tie, use the defaults.
- **Long prompts are fine on `GSQ-RCO-IQ3_XXS`:** 5/5 planted facts at 18K, 42K and 110K in all four arms, no repetition.
  Betelgeuse's "GSQ degenerates above 32K" note is about its own BasinKV long path, not this quant.

**Round 2 (same day, [`round2/`](../logs/results/qwen4-strata0189-20261222/round2/summary.txt)): quality usable, speed not.**
Greedy was 237.6 / 204.2 / 198.5 / 221.6 and sampled 215.9 / 200.4 / 167.4 / 164.8 t/s in the order `cur1` / `new` / `stock` / `cur2`.
A video render started during `stock` and ran through `cur2`. `new` was slow before that render began, cause unknown.

| Quality, round 2 | `cur1` | `new` | `stock` | `cur2` |
|---|---:|---:|---:|---:|
| Next-token accuracy | 67.81% | 67.47% | 67.64% | 67.42% |
| Top-1 vs `llama.cpp` f16 | 95.25% | 94.64% | 94.69% | 95.06% |
| Paired McNemar p vs `cur1` | - | 0.079 | 0.111 | 0.604 |

Next-token accuracy passes: every arm in both rounds is within one standard error. Top-1 agreement with the reference was 0.2 to
0.8 pp lower for `0.1.89` in every comparison, and `0.1.81` moves up to 0.4 pp against itself. So a small real difference is possible, but it does not show up in
next-token accuracy.

---

### 3.6 Strata `v0.2.45` (`0.1.97` engine and Control): promoted 2026-12-29

Numbers and method: [results](../logs/results/qwen4-strata0197-20261229/README.md). What to remember:

- **Open: slow writing after long prompts.** Sampled replies after 8K to 22K prompts sometimes drop to 22 to 66 t/s (normal is 110 to 220). Seen on
  `0.1.89` and `0.1.97`, with normal cache hits and accepted drafts. Cause unknown. If it happens in daily use, note the time and read the engine log.
- **The #10724 crash fix is not proven here.** Our soak never entered the faulty path on `0.1.89`. On `0.1.97` that path ran without a crash.
- **Keep earlier thinking (`preserve_thinking`, the server default).** Stripping it made replies 26 to 28% longer on both quants. Unsloth reports that
  GSQ-RCO quants behave unlike FP8 when it is stripped; our short test did not reproduce that. Some clients may strip it themselves.
- **`UD-IQ3_XXS`: look again** if a UD3.5 quant near 15.5 GB appears, or on a card with more VRAM.
- **Shared Python:** the two NemoChonk IQ3_S profiles used Qwen4's Control Python. They now have their own macro, `strata_ncx_python`, still on `0.1.90`.
  Not loaded since that change.

## 4. What Failed / Gotchas to Remember (Do NOT Re-Enable)

| Rejected Item | What Happened on KPC (Ada `sm_89` 12 GB) | Rule |
|---|---|---|
| **`STRATA_NV8211=1`** | Crashed decode **`-31.6%` greedy (`240.5 -> 164.6 t/s`)** and **`-22.7%` sampled (`229.8 -> 177.7 t/s`)** across prose/code/JSON/long-context. | **Never enable on RTX 4070 12 GB.** |
| **`STRATA_PCIE_FAST_LINK=1`** (removing `--pcie-frac 0.55`) | Two separate failures: (1) when probing `24.8 GB/s` (`pcie_frac 1.00`), it ran **`-7%` slower** (`217.4` vs `234.1` greedy) because i5-12600K P-cores beat streaming 100% of misses over PCIe 4.0 x16; (2) removing `--pcie-frac 0.55` exposed upstream's un-warmed probe to Gen1 ASPM (`7.1 GB/s -> pcie_frac 0.20`). | **Always pin `--pcie-frac 0.55` and leave `STRATA_PCIE_FAST_LINK` unset.** |
| **`strata-engine-0.1.81` tarball** | `strata-engine-*` is the **Qwen3.8-Flash-Next** engine and rejects Qwen4 packs with `native experts: expert geometry is not whole blocks`. | Always download **`strata-q4-lite-<ver>-linux-x86_64-cuda-cuda13.tar.gz`** for Qwen4 (ships unified `strata` + `strata-vision`). |
| **Cold first arm in A/B runs** | First arm right after stopping `llama-swap` read `174.6` vs `230.4 t/s` (`-24%`) due to cold NVMe page-in. | Always bracket candidates with control arms at start and end. |
| **Tier-2 prefill (`MXFP8` / `P2=3`)** | Non-`0-ULP` quantized prompt attention; zero decode speedup. | Skip while adhering to zero-quality-loss serving. |

---

## 5. Future Revisit Triggers

1. **`GSQ-RCO-Q3_K` (`16.61 GB`, `Q8_0` attention, `0.050` KL):** Worth a single A/B + KLD check later *only* if we want cleaner `Q8_0` attention than `IQ3_XXS` while staying faster than `UD-Q4_K_XL` (store on `/mnt/media`, not `/mnt/dev` which has only 15 GB free).
2. **GPU upgrade to 16–24 GB+:** Immediately revisit **`GSQ-RCO-Q3_K_XL`** (`18.77 GB`) or **`GSQ-RCO-Q4_K_S`** (`20.92 GB`) — once 100% of experts fit in VRAM, scalar K-quants flip from a spill penalty into a prefill + fidelity win.
3. **`adastrata` (`qwen38-flash-next-plat` & `inkling-2-mini`):** Stay on our custom Ada `sm_89` slice (`be488820f`) until upstream ships a verified Ada decode/prefill win for Flash-Next or Inkling.
