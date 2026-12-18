# Qwen4-35B-A3B on Strata v0.2.32 (`0.1.81` engine / `0.1.82` Control) — Evaluation & Promotion (2026-12-15)

Host: KPC (`RTX 4070 12 GB sm_89`, `i5-12600K`, `64 GB DDR5-5200`, `governor=performance`, `hwp_min_perf_pct=17`, `PCIe Gen4 x16` w/ Gen1 idle ASPM).
Served baseline before upgrade: `qwen4-35b-a3b` = Strata Control `0.1.78` + `q4_lite` engine `0.1.77`, `ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS` + `Q8_0` PLE, DFlash 2 (`--spec 6 --draft-conf 0.35 --draft-tap block-input`), `256k` `k8v4` `--kv-grow`, `--pcie-frac 0.55`, `STRATA_GR_NORM_FAST=1`.

---

## 1. Release Triage ([Strata v0.2.32](https://github.com/Niko1221/Strata/releases/tag/v0.2.32))

| Question | Decision | Evidence / Reasoning |
|---|---|---|
| New ISTA-DASLab scalar K-quant builds (`Q3_K_XXS`, `Q3_K`, `Q3_K_XL`, `Q4_K_S`) | **Hold (keep `GSQ-RCO-IQ3_XXS`)** | "Scalar" = plain per-block linear integer grids (`Q2_0`..`Q5_K`, `IQ4_XS`) with attention locked at `Q8_0`. Less bit-efficient than IQ builds: `Q3_K_XXS` (14.46 GB) drops to `94.2%` top-1 / `0.086` KL and prefills 18–29% slower on NVIDIA; `Q3_K_XL`/`Q4_K_S` are 24 GB-class (`UD-Q4_K_XL` fallback on disk already beats `Q4_K_S` at `0.015` vs `0.021` KL). Only `Q3_K` (16.61 GB, `0.050` KL) is worth revisiting later. |
| Upgrade PLE table (`Q8_0` 21.76 GB → `BF16` 40.96 GB) | **No** | Over 20,000 rows, `Q8_0` vs `BF16` differs by `0.53%` median / `0.79%` max (min row cosine `0.99997`); +19.2 GB disk/RAM page-cache pressure for negligible KL change (`~0.001` on `Q4_K_S`, slightly worse on `Q3_K_XXS`). |
| Upgrade Qwen4 engine (`0.1.77` → `0.1.81` + Control `0.1.82`) | **Yes (promoted)** | Unifies Qwen4 onto single `strata` binary (retiring `strata-q4-lite`), merges PR `#9141` (`0-ULP` CUDA VRAM reclamation + exact decode kernels) and PR `#9728` (web-chat reasoning KV reuse). |
| Upgrade `polystrata-lean` (Flash-Next / Inkling) | **Hold** | Release notes confirm `0.1.81` speed is flat/slightly faster for Flash-Next and Inkling; keep custom Ada `sm_89` lean slice. |

---

## 2. Staging & Harness Notes

- Verified `SHA256SUMS.txt` and installed Control `0.1.82` and `strata-q4-lite-0.1.81-linux-x86_64-cuda-cuda13.tar.gz` alongside `0.1.78`/`0.1.77` in `vendor/strata-q4-next/components/` (retaining `0.1.77` for instant rollback).
- **Tarball mapping note:** In Strata `v0.2.32`, `strata-engine-0.1.81` is the **Qwen3.8-Flash-Next** engine (rejects Qwen4 with `native experts: expert geometry is not whole blocks`). The **Qwen4-35B-A3B** package is still named `strata-q4-lite-0.1.81-linux-x86_64-cuda-cuda13.tar.gz`, which now ships only the unified `strata` binary (`278.6 MB`) and loads existing `GSQ-RCO-IQ3_XXS` packs directly with zero re-preparation.
- **Benchmark suite note:** `vendor/qwen4_fast/tools/bench_a2a_strata.py` was not present on KPC, so we added `bench-models/qwen4-quick-suite.py` (16 prompts: 4 prose, 4 code, 2 JSON, 2 edit, 2×8K, 2×16K; thinking off) and an optional `SUITE=` override in `bench-models/bench-qwen4-speed-ab.sh`. Compare arms within each bracketed run (not directly against `qwen4-speed-20261211`).

---

## 3. Speed A/B Benchmarks

### Run 1 (`speed/`): Cold-Cache Ordering Check
`b0177` (first arm after router stop): `174.6` greedy / `186.5` sampled vs `b0177b` (same config, end): `230.4` greedy / `225.8` sampled — confirming cold SSD page-in on the very first arm. All subsequent runs bracket candidates with controls.

### Run 2 (`speed2/`): `0.1.77` vs `0.1.81` Stock vs `STRATA_PCIE_FAST_LINK=1`
| Arm | VRAM Slots | Greedy | Sampled | Prose / Code / JSON / Edit (Greedy) | pp8k / pp16k |
|---|---:|---:|---:|---|---:|
| `b0177` (`0.1.77` baseline, start) | 6,193 | 216.8 | 218.4 | 166.9 / 218.0 / 266.3 / 331.5 | 3,434 / 3,460 |
| `q0181` (`0.1.81` stock, `--pcie-frac 0.55`) | 6,187 | **234.1** | **220.7** | 184.2 / 253.0 / 271.9 / 349.1 | 3,439 / 3,471 |
| `q0181f` (`0.1.81` + `STRATA_PCIE_FAST_LINK=1`, `pcie_frac 1.00`) | 6,187 | 217.4 | 209.2 | 174.8 / 235.7 / 246.8 / 307.4 | 3,381 / 3,460 |
| `b0177b` (`0.1.77` baseline, end) | 6,193 | 232.9 | 204.5 | 184.4 / 254.7 / 278.8 / 352.0 | 3,440 / 3,461 |

- Stock `0.1.81` matches `0.1.77` (PR `#9141` VRAM/kernel wins and PR `#8211` are opt-in).
- `STRATA_PCIE_FAST_LINK=1` (`pcie_frac 1.00`) regresses `-7%` on RTX 4070 12 GB + i5-12600K (`1.9–2.1%` PCIe miss traffic vs `0.4–0.7%` with `--pcie-frac 0.55`).

### Run 3 (`speed3/`): PR `#9141` `0-ULP` Tier-1 Stack & `STRATA_NV8211=1`
Tier-1 `0-ULP` env (`q0181_t1`): `STRATA_GR_NORM_FAST=1`, `STRATA_NATIVE_DENSE_ARENA=1`, `STRATA_CUDA_STACK_BYTES=256`, `STRATA_ROPE_TABLE_SKIP=1`, `STRATA_EVICT_VRAM_PAGE_CACHE=1`, `STRATA_HC_SOA128=1`, `STRATA_GDN_PIPE_T8=1`, `STRATA_SLOT_KV_ELASTIC=1`.

| Arm | VRAM Slots | Greedy | Sampled | Prose / Code / JSON / Edit (Greedy) | pp8k / pp16k |
|---|---:|---:|---:|---|---:|
| `b0177` (`0.1.77` baseline, start) | 6,193 | 223.8 | 222.6 | 169.4 / 244.3 / 271.4 / 329.0 | 3,439 / 3,431 |
| **`q0181_t1` (`0.1.81` + Tier-1 `0-ULP`)** | **6,776 (+583)** | **240.5** | **229.8** | **187.6 / 262.2 / 293.6 / 366.4** | **3,444 / 3,488** |
| `q0181_t1_nv` (`q0181_t1` + `STRATA_NV8211=1`) | 6,776 | 164.6 | 177.7 | 120.5 / 155.6 / 216.2 / 348.1 | 2,881 / 3,418 |
| `q0181_t1_nv_fl` (`q0181_t1_nv` + `FAST_LINK`) | 6,776 | 205.8 | 180.9 | 161.9 / 210.6 / 241.6 / 355.3 | 3,376 / 3,532 |
| `b0177b` (`0.1.77` baseline, end) | 6,193 | 214.0 | 210.1 | 161.7 / 231.8 / 257.9 / 349.9 | 3,082 / 3,465 |

- **`q0181_t1` wins every category** vs both `0.1.77` bracket controls: **+9.9% greedy** (`240.5` vs `218.9` control mean) / **+6.2% sampled** (`229.8` vs `216.4` control mean), reclaiming **+655 MiB VRAM** (`+539 MiB` dense arena + `64 MiB` RoPE table skip + `52 MiB` CUDA stack cap → **`6,776` resident experts**, `66.2%` of all 10,240 experts, `98.7%` decode hit rate, `770 MiB` free post-load) and evicting **`9.20 GiB`** of duplicate host page cache in `194 ms`.
- **`STRATA_NV8211=1` regresses `-31.6%` greedy / `-22.7%` sampled** on Ada `sm_89` 12 GB — excluded.

### Run 4 (`speed4/`): `STRATA_PCIE_FAST_LINK=1` Cold-Probe Check
Removing `--pcie-frac 0.55` for `STRATA_PCIE_FAST_LINK=1` exposed upstream's un-warmed PCIe probe to a Gen1 ASPM cold-probe drop (`PCIe probe: 7.1 GB/s -> pcie_frac 0.20`), confirming explicit **`--pcie-frac 0.55`** must be kept in production.

---

## 4. Mandatory Quality Gate (`kld.jsonl`)

Teacher-forced `--spec-follow` + `--window-hashes` on the identical 8-chunk × 1,024-token corpus (`4,088` scored positions, binomial SE `~0.73 pp`), compared against same-GGUF `llama.cpp f16 KV` (`/mnt/media/kld-tmp/ref-iq3xxs-llama-f16.kld`, noise floor `1.0000`, `68.05%` next-token acc) and `UD-Q4_K_XL` (`/mnt/dev/kld-tmp/ref-llama-f16.kld`, floor `0.99682`, `67.96%` next-token acc):

| Arm | Top-1 vs IQ3_XXS f16 | Outside ref top-5 | Next-token acc | Top-1 vs UD-Q4_K_XL | Verdict |
|---|---:|---:|---:|---:|---|
| `llama.cpp` f16 ref (noise floor) | 100.00% | - | 68.05% | 89.58% | reference |
| `0.1.77` served (`2026-12-11`) | 95.25% | 0.049% (2/4,088) | 67.59% (-0.46 pp) | 89.55% | previous served |
| `0.1.81` stock (ablation) | 95.03% | 0.024% (1/4,088) | 67.61% (-0.44 pp) | 89.16% | PASS |
| **`0.1.81` Tier-1 `0-ULP` (promoted)** | **95.28%** | **0.024% (1/4,088)** | **67.91% (-0.14 pp)** | **89.43%** | **PASS (beats `0.1.77`)** |

---

## 5. Promotion Verdict

**Promoted `q0181_t1` into live `qwen4-35b-a3b`** (`llama-swap.yaml` + `vendor/strata-q4-next/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json`, Control `0.1.82` + `q4_lite` engine `0.1.81`, keeping `0.1.78`/`0.1.77` on disk and `vendor/strata-q4` untouched as fallback).
- `python3 maintenance/gen-serve-schema.py` updated `schemas/serve/strata-q4-next-strata.json` (`257` flags).
- `python3 maintenance/check-serving-configs.py --local-paths` passed.
- Live verification (`systemctl --user start llama-swap.service`): ready in `16 s`, `l3ms-ctl.sh health` `OK`, `l3ms-ctl.sh ui-check` `HTTP 200` on `yeti-cachy.llama-alnair.ts.net:8089`, `l3ms-ctl.sh smoke qwen4-35b-a3b` returned `{"model": "qwen4-35b-a3b-gsq-rco-iq3_xxs", "content": "OK", "has_reasoning": true}`, `11,262 / 12,282 MiB` VRAM (`6,776` expert slots / `7.46 GiB`, `770 -> 676 MiB` free post-capture, `9.20 GiB` page cache evicted in `84.7 ms`).
