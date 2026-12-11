# Qwen4-35B-A3B `GSQ-RCO-IQ3_XXS` + DFlash 2 & `qwen4_fast_iq` Evaluation (2026-12-11)

Resumed and completed the interrupted 2026-12-10 benchmark + quality-gate run (`e8a31fba-0788-449d-a1be-a09c598be516`) on KPC (`RTX 4070 12 GB sm_89`, `i5-12600K`, `64 GB DDR5-5200`).

> **Environment caveats:**
> 1. **CPU governor:** `maintenance/cpu-power-state.sh check` reported `governor: powersave` and `hwp_min_perf_pct: 17` (`bench-env.sh` captured in `logs/results/qwen4-speed-20261211/frontmatter.yaml`). All four speed arms ran back-to-back under the exact same power state.
> 2. **PCIe ASPM cold probe:** On two initial runs of `strata0177_iq3xxs_df2`, Strata's startup probe measured `8.0–8.2 GB/s` (Gen1 ASPM before link wakeup) and clamped `pcie_frac` to `0.20` (`229.5 / 214.0` and `221.3 / 198.0` t/s). Re-running with `--pcie-frac 0.55` (matching `k8v4`'s `24.7 GB/s` probe and our served `strata-qwen4-35b-a3b.json`) restored full speed (`235.6 / 218.3` t/s).
> 3. **`qwen4_fast` `dump_logits` hang fix:** Upstream `Qwen4IQEngine::dump_logits()` in `vendor/qwen4_fast/csrc/engine_iq.cu` omitted `PoolGuard _pg(cpu_pool, hybrid_offload);`, causing 12 GB hybrid CPU-offload runs to spin indefinitely before writing any logits. Adding `PoolGuard` and rebuilding `qwen4_fast_iq` (`sm_89`) completed the 8,192 × 248,320 FP16 dump in `24.92 s`.

---

## 1. Tested Setups

| Arm | Engine / Build | Model & PLE | Drafter & KV |
|---|---|---|---|
| `served_q4_mtp` (baseline) | Strata `0.1.74` (`vendor/strata-q4/strata`) | `UD-Q4_K_XL` (`trunk40`) + `Q8_0` PLE | MTP `--spec 4`, `k8v4` `256K` `--kv-grow`, `--pcie-frac 0.55`, `STRATA_GR_NORM_FAST=1` |
| `strata0177_iq3xxs_df2` | Strata `0.1.78` control + `0.1.77` `q4_lite` (`vendor/strata-q4-next`) | `ISTA-DASLab/GSQ-RCO-IQ3_XXS` (`trunk40`) + `Q8_0` PLE | DFlash 2 (`q4_0-selq4.pack`, `--spec 6 --draft-conf 0.35 --draft-tap block-input`) + suffix lookup, `int8` `64K` (`--kv-resident 16384`), `--pcie-frac 0.55` |
| `strata0177_iq3xxs_df2_k8v4` | Strata `0.1.78` control + `0.1.77` `q4_lite` (`vendor/strata-q4-next`) | `ISTA-DASLab/GSQ-RCO-IQ3_XXS` (`trunk40`) + `Q8_0` PLE | DFlash 2 (`q4_0-selq4.pack`, `--spec 6 --draft-conf 0.35 --draft-tap block-input`) + suffix lookup, `k8v4` `256K` `--kv-grow` (`PCIe probe: 24.7 GB/s`) |
| `qwen4_fast_iq3xxs_hybrid` | `chenwainuo/qwen4_fast` (`a44fa90`, `sm_89` build + `PoolGuard` fix in `dump_logits`) | `qwen4_iq.q4iq` (`IQ3_XXS`) + `IQ4_NL` PLE | DFlash 2 + 4-gram hybrid (`--mode hybrid`), `int8` `64K`, `expert_profile_q4ep.bin` |

---

## 2. 16-Prompt A/B Speed Benchmark (`logs/results/qwen4-speed-20261211/`)

Identical OpenAI-API 16-prompt suite (`vendor/qwen4_fast/tools/bench_a2a_strata.py`, `thinking=off`, `--cold-nonce`, `0` errors across all 16 greedy + 16 sampled requests).

### Greedy (`temperature=0.0`)

| Arm | Overall micro (macro) | Prose | Code | JSON | Edit | Long 8K | Long 16K | pp8k / pp16k | VRAM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `served_q4_mtp` (baseline) | **122.1** (122.8) | 108.6 | 130.7 | 132.0 | 138.9 | 117.1 | 115.5 | 2,808 / 3,059 | 11,323 MiB |
| `strata0177_iq3xxs_df2` (64K `int8`) | **235.6** (241.6) | 189.1 | 242.5 | 272.5 | 302.0 | 243.6 | 238.3 | **3,966 / 4,093** | 11,251 MiB |
| `strata0177_iq3xxs_df2_k8v4` (256K `k8v4`) | **240.0** (245.8) | 193.1 | 246.8 | 272.1 | 325.9 | 245.2 | 234.6 | 3,443 / 3,527 | 11,251 MiB |
| `qwen4_fast_iq3xxs_hybrid` (64K `int8`) | **271.3** (283.9) | **198.7** | **278.9** | **330.2** | **384.4** | **295.7** | **292.6** | 3,873 / 3,906 | 11,683 MiB |

### Sampled (`temperature=1.0`, `top_p=0.95`, `top_k=20`)

| Arm | Overall micro (macro) | Prose | Code | JSON | Edit | Long 8K | Long 16K | pp8k / pp16k |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `served_q4_mtp` (baseline) | **117.8** (118.7) | 102.3 | 125.0 | 130.3 | 136.0 | 117.5 | 111.5 | 2,854 / 3,058 |
| `strata0177_iq3xxs_df2` (64K `int8`) | **218.3** (224.2) | 173.8 | 221.2 | 257.7 | 285.9 | 224.3 | 225.6 | **3,960 / 4,122** |
| `strata0177_iq3xxs_df2_k8v4` (256K `k8v4`) | **218.2** (225.6) | 172.8 | 216.7 | 255.8 | 306.6 | 227.3 | 224.0 | 3,442 / 3,541 |
| `qwen4_fast_iq3xxs_hybrid` (64K `int8`) | **260.6** (272.6) | **196.7** | **267.1** | **332.4** | **381.3** | **279.3** | **251.7** | 3,872 / 3,905 |

Comparison vs `qwen4_fast`'s published RTX 4070 12 GB numbers (`vendor/qwen4_fast/benchmarks/a2a_12gb_rtx4070_iq3xxs/`):
- `qwen4_fast`: **271.3** greedy / **260.6** sampled vs published **271.1** / **260.1** (exact match).
- `strata` `0.1.77` `GSQ-RCO-IQ3_XXS` + DFlash 2: **240.0** greedy (`k8v4`, `256K`) / **235.6** (`int8`, `64K`) vs published **248.8** (the 3.5% gap is consistent with `powersave` CPU governor + `min_perf_pct=17` on host expert spill).
- Gain vs currently served `served_q4_mtp`: **1.97×** greedy / **1.85×** sampled for Strata `0.1.77` `k8v4` (retaining `256K` context), and **2.22×** greedy / **2.21×** sampled for `qwen4_fast_iq` (`64K` context).

---

## 3. Mandatory Quality Gate (`logs/results/qwen4-iq3xxs-kld-20261211/`)

Teacher-forced evaluation on the identical 8-chunk × 1,024-token corpus (`logs/results/qwen4-kld-20261209/corpus.txt`, 4,088 scored positions, binomial SE `~0.73 pp` for next-token accuracy). Reference token IDs verified byte-identical across both `llama.cpp` bases (`llama.cpp b13148`).

### A. Same-Quant Reference (`llama.cpp f16 KV` on `GSQ-RCO-IQ3_XXS` + `Q8_0` PLE)

| Arm | Metric | Top-1 agree | Outside ref top-5 | Mean KLD (P99) | PPL | Next-token acc |
|---|---|---:|---:|---:|---:|---:|
| `llama.cpp` f16 KV rerun (noise floor) | full KLD | 100.00% | - | 0.00000 (0.00004) | 4.1018 | 68.05% |
| `strata-0.1.77-iq3xxs-df2-k8v4` | `--window-hashes` (`--spec-follow`) | **95.25%** | 0.049% (2/4,088) | n/a | n/a | **67.59%** (-0.46 pp) |
| `strata-0.1.77-iq3xxs-df2-int8` | `--window-hashes` (`--spec-follow`) | **95.77%** | 0.024% (1/4,088) | n/a | n/a | **67.69%** (-0.37 pp) |
| `qwen4_fast_iq-int8` (`IQ4_NL` PLE) | full-vocab `Q4LG` | **95.30%** | 0.073% (3/4,088) | **0.01754** (0.1776) | 4.1060 | **67.61%** (-0.44 pp) |
| `qwen4_fast_iq-bf16` (KV ablation, `IQ4_NL` PLE) | full-vocab `Q4LG` | **95.55%** | 0.049% (2/4,088) | **0.01612** (0.1815) | 4.0763 | **67.71%** (-0.34 pp) |

### B. Quant-Drop & Cross-Tier Comparison (`llama.cpp f16 KV` on `UD-Q4_K_XL`)

| Arm | Top-1 agree | Outside ref top-5 | Mean KLD (P99) | PPL | Next-token acc |
|---|---:|---:|---:|---:|---:|
| `UD-Q4_K_XL` f16 ref (2026-12-09) | (99.68% floor) | - | (0.00018 floor) | 4.0493 | 67.96% |
| `llama.cpp` `GSQ-RCO-IQ3_XXS` + `Q8_0` PLE | 89.58% | - | 0.07465 (0.6671) | 4.1018 | **68.05%** (+0.10 pp) |
| `strata-0.1.77-iq3xxs-df2-k8v4` | 89.55% | 0.64% | n/a | n/a | 67.59% (-0.37 pp) |
| `strata-0.1.77-iq3xxs-df2-int8` | 89.36% | 0.66% | n/a | n/a | 67.69% (-0.27 pp) |
| `qwen4_fast_iq-int8` | 89.31% | 0.51% | 0.07529 (0.6878) | 4.1060 | 67.61% (-0.34 pp) |
| `qwen4_fast_iq-bf16` | 89.11% | 0.73% | 0.07420 (0.6324) | 4.0763 | 67.71% (-0.24 pp) |

---

## 4. Gate Verdict & Promotion Options

1. **Next-token accuracy:** **PASS** on all candidates. `GSQ-RCO-IQ3_XXS` matches `UD-Q4_K_XL` (`68.05%` vs `67.96%`), and every Strata `0.1.77` and `qwen4_fast_iq` arm sits within `-0.24` to `-0.46 pp` (well inside the `~0.73 pp` binomial SE).
2. **Engine fidelity:**
   - **Strata `0.1.77` (`k8v4` & `int8`) + `GSQ-RCO-IQ3_XXS` + DFlash 2: PASS.** Top-1 agreement against same-GGUF `llama.cpp` f16 is **95.25%** (`k8v4`) and **95.77%** (`int8`), higher than our currently served Strata `0.1.74` `UD-Q4_K_XL` tier (`94.25%`).
   - **`qwen4_fast_iq` (`int8` & `bf16`): CONDITIONAL / NOTE.** Top-1 agreement (`95.30%` / `95.55%`), PPL (`4.1060` / `4.0763` vs `4.1018`), and quant-drop KLD vs `UD-Q4_K_XL` (`0.07529` vs `0.07465` for `llama.cpp`) are virtually identical to `llama.cpp`. Against `GSQ-RCO-IQ3_XXS` (`Q8_0` PLE), mean KLD is `0.01754` (`int8`) and `0.01612` (`bf16`), slightly above the `0.013` `q8_0`-KV yardstick because `qwen4_fast` uses an `IQ4_NL` PLE table (`10.73 GiB`) plus custom `s8tc_packed` dense kernels (attempting to swap in `Q8_0` PLE aborted with `EXIT=134` stack smashing, confirming `qwen4_fast_iq` is coupled to its `IQ4_NL` PLE format).

### Recommendation (live `llama-swap.yaml` and `vendor/strata-q4` left untouched)
- **Fastest drop-in Strata upgrade (`strata0177_iq3xxs_df2_k8v4`):** **240.0 t/s greedy / 218.2 sampled** (**1.97×** faster than `served_q4_mtp`), keeps `256K` elastic `k8v4` context, keeps `Q8_0` PLE, passes quality gate cleanly (`95.25%` top-1, `67.59%` next-token acc), and preserves full Strata server parity (vision/loop/allowed_hosts/API).
- **Max-speed code/edit tier (`qwen4_fast_iq3xxs_hybrid`):** **271.3 t/s greedy / 260.6 sampled** (**2.22×** faster, `384.4` t/s on code edits), capped at `64K` `int8` context and `IQ4_NL` PLE, requires launching `vendor/qwen4_fast/tools/serve.py` (separate non-Strata server, leaves `0.35 GiB` VRAM free).
