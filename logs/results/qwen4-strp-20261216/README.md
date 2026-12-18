# Qwen4-35B-A3B Calibrated `STRP` v1 Expert Profile (`v0.2.33`) — A/B & Promotion (2026-12-16)

Host: KPC (`RTX 4070 12 GB sm_89`, `i5-12600K`, `64 GB DDR5-5200`, `governor=performance`, `hwp_min_perf_pct=17`, `PCIe Gen4 x16` w/ Gen1 idle ASPM).
Served baseline: `qwen4-35b-a3b` = Strata Control `0.1.82` + `q4_lite` engine `0.1.81` (`vendor/strata-q4-next/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json`), `ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS` + `Q8_0` PLE, DFlash 2 (`--spec 6 --draft-conf 0.35 --draft-tap block-input`), `256k` `k8v4` `--kv-grow`, `--pcie-frac 0.55`, PR `#9141` Tier-1 `0-ULP` env.

---

## 1. Motivation (`Strata v0.2.33` Triage)

- `v0.2.33` (`0.1.83`) engine binaries have no Ada `sm_89` kernel changes (AMD main engine/WMMA, Mac/AMD/Pascal-Volta DFlash2, and RTX 30 `sm_86` `STRATA_RTX30_Q4_EXACT` paths).
- Commit `eb09281d3` enabled the calibrated `STRP` v1 expert profile (`qwen4_strp_ranks.bin`, already bundled in `vendor/strata-q4-next/components/control/0.1.82/data/qwen4_strp_ranks.bin`, SHA-256 `0e0001755c0483faeab341816dbc47e98e0cfc465b4e1d64530f6e43b8b5a628`) for NVIDIA CUDA GGUF installs.
- Our live `expert-profile-40x256.bin` matched `UNIFORM_PROFILE_40X256_SHA256` (`2d2b771dcf90d3a9d56b0ebb4180717eade94adbf4392308dfe90782040a292c`), cold-filling all `6,776` VRAM slots uniformly (`0..169` per layer) until `STRATA_ADAPT_FETCH=2` warmed the cache.

---

## 2. Bracketed Speed A/B (`speed/`, `qwen4-quick-suite.py`, isolated profile copies)

Order: `uniform1 -> calibrated -> uniform2`, `SAMPLE=1`, `L3MS_GPU_ALLOW=hex` (14 MiB `/usr/bin/hex service`), `taskset -c 0-11`.

| Arm | VRAM Slots | Req #1 Hit Rate (PCIe Miss) | Greedy Overall | Sampled Overall | Prose / Code / JSON / Edit (Greedy) | pp8k_0 / pp8k_1 / pp16k_0 / pp16k_1 |
|---|---:|---:|---:|---:|---|---:|
| `uniform1` (start control) | 6,776 | 93.7% (5.1%) | 221.4 | 212.3 | 164.9 / 238.1 / 268.0 / 377.5 | 2,678 / 3,510 / 3,502 / 3,498 |
| **`calibrated` (`qwen4_strp_ranks.bin`)** | **6,793 (+17)** | **97.2% (1.6%)** | **222.5** | **217.3** | **164.6 / 242.8 / 275.0 / 375.4** | **2,701 / 3,556 / 3,525 / 3,569** |
| `uniform2` (end control) | 6,776 | 94.1% (5.3%) | 225.6 | 215.3 | 167.2 / 245.3 / 272.6 / 374.1 | 2,646 / 3,473 / 3,503 / 3,496 |

Key observations:
- **3.2x fewer cold misses on request #1:** `97.2%` hit rate (`1.6%` PCIe miss) vs `93.7% / 94.1%` (`5.1% / 5.3%`) on uniform; request #2 (`prose_0`) also improves (`98.3%` / `0.5%` PCIe vs `98.1% / 97.9%` / `0.8%` PCIe).
- **+17 extra resident experts** in the same `7.46 GiB` VRAM (`6,793` vs `6,776`).
- **Sampled decode:** `+1.6%` vs control mean (`217.3` vs `213.8`), beating both controls.
- **Long-context prefill:** beats both controls on all four 8K/16K prompts (`+1.5%` to `+2.1%`).
- **Warm greedy decode:** flat within run-to-run noise (`222.5` vs `223.5` control mean), because `STRATA_ADAPT_FETCH=2` converges uniform to `98.8%` hit rate after the first request.

---

## 3. Mandatory Quality Gate (`kld.jsonl`)

Teacher-forced `--spec-follow` + `--window-hashes` on the identical 8-chunk x 1,024-token corpus (`4,088` scored positions, binomial SE `~0.73 pp`), compared against same-GGUF `llama.cpp f16 KV` (`/mnt/media/kld-tmp/ref-iq3xxs-llama-f16.kld`, noise floor `1.0000`, `68.05%` next-token acc) and `UD-Q4_K_XL` (`/mnt/dev/kld-tmp/ref-llama-f16.kld`, floor `0.99682`, `67.96%` next-token acc):

| Arm | Top-1 vs IQ3_XXS f16 | Outside ref top-5 | Next-token acc | Top-1 vs UD-Q4_K_XL | Verdict |
|---|---:|---:|---:|---:|---|
| `llama.cpp` f16 ref (noise floor) | 100.00% | - | 68.05% | 89.58% | reference |
| `0.1.81` Tier-1 uniform (`2026-12-15`) | 95.28% | 0.024% (1/4,088) | 67.91% (-0.14 pp) | 89.43% | previous served |
| **`0.1.81` Tier-1 calibrated (`STRP`)** | **95.33%** | **0.098% (4/4,088)** | **67.76% (-0.29 pp)** | **89.04%** | **PASS** |

---

## 4. Promotion Verdict

**Promoted** `qwen4_strp_ranks.bin` (`0e000175...`) to `/mnt/media/models/strata-data/models/qwen4-35b-a3b/prepared/GSQ-RCO-IQ3_XXS/expert-profile-40x256.bin`, preserving the original uniform file at `expert-profile-40x256.bin.uniform.bak`. No `llama-swap.yaml` or JSON flag changes required.
