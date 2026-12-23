# Serving tiers: settings and numbers

Moved word for word from `AGENTS.md` on 2026-12-22, so that file can stay short. Newer results belong on each model's own page;
where a page and this one disagree, trust the page.

| Model | Page |
|---|---|
| Qwen4 35B-A3B | [qwen4-35b-a3b-internal.md](qwen4-35b-a3b-internal.md) |
| Qwen3.8-Flash-Next | [qwen38-flash-next-internal.md](qwen38-flash-next-internal.md) |
| Inkling 2 Mini | [inkling-2-mini-optimization.md](inkling-2-mini-optimization.md) |
| NemoChonk 95B-A7B | [nemochonk-95b-a7b-internal.md](nemochonk-95b-a7b-internal.md) |
| Gemma 4 26B | [gemma-4-26b-internal.md](gemma-4-26b-internal.md) |
| Muse Glimmer 1.5 30B | [muse-glimmer-1-5-30b-internal.md](muse-glimmer-1-5-30b-internal.md) |

## Tiers as of 2026-12-22

Model weights live on `/mnt/dev/models` (`ext4`, `nvme2n1p1`); smaller models/ComfyUI weights live in `~/models` (`~/models/SC117` and `~/models/unsloth/UD-IQ2_XS` symlink into `/mnt/dev/models/`).

- **`qwen4-35b-a3b` (Primary, startup preload):** `vendor/strata-q4-next` (Strata `0.1.82` control + `0.1.81` `q4_lite` unified `strata` engine, `strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json`), `ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS` + `Q8_0` PLE + calibrated `STRP` v1 expert profile (`qwen4_strp_ranks.bin`, `v0.2.33` CUDA default; `0.1.83` binary itself has no `sm_89` delta) + DFlash 2 (`q4_0-selq4.pack`, `--spec 6 --draft-conf 0.35 --draft-tap block-input`), 256k K8V4 elastic `--kv-grow`, `--pcie-frac 0.55`, PR `#9141` `0-ULP` Tier-1 env (`STRATA_GR_NORM_FAST=1`, `STRATA_NATIVE_DENSE_ARENA=1`, `STRATA_CUDA_STACK_BYTES=256`, `STRATA_ROPE_TABLE_SKIP=1`, `STRATA_EVICT_VRAM_PAGE_CACHE=1`, `STRATA_HC_SOA128=1`, `STRATA_GDN_PIPE_T8=1`, `STRATA_SLOT_KV_ELASTIC=1`; `STRATA_NV8211=1` and `STRATA_PCIE_FAST_LINK=1` verified regressions on Ada 12 GB). Reclaims **+655 MiB VRAM** (`6,793` resident experts vs `6,193`, `97.2%` cold req #1 / `99.0%` warm decode hit rate, `9.2 GiB` host page cache evicted), **+9.9% greedy / +6.2% sampled** vs `0.1.77` controls (`240.5` greedy / `229.8` sampled on `qwen4-quick-suite.py`, `3,444 / 3,488 t/s` pp8k/pp16k; calibrated `STRP` adds **3.2x fewer cold PCIe misses**, `+1.6%` sampled, `+1.5–2.1%` pp8k/16k in `logs/results/qwen4-strp-20261216/`). Peers: `qwen4-35b-a3b-vision`, `qwen4-35b-a3b-loop`. Fallbacks: `qwen4-35b-a3b-q4` (`vendor/strata-q4`, `UD-Q4_K_XL` + MTP `--spec 4`, **117.8 t/s** sampled / **122.1 t/s** greedy) and `qwen4-35b-a3b-llama` (`vendor/llama.cpp-master` `b13300`, `cache7g`, **83.7 t/s** greedy / **71.5 t/s** sampled). Quality: Strata `0.1.81` Tier-1 `k8v4` + calibrated `STRP` hits **95.33%** top-1 vs same-GGUF `llama.cpp` f16 (`4/4,088` outside top-5) and **67.76%** next-token accuracy (within `-0.29 pp` of `68.05%` ref / `67.96%` `UD-Q4_K_XL`, `logs/results/qwen4-strp-20261216/`); prior gates in `logs/results/qwen4-strata0181-20261215/`, `logs/results/qwen4-iq3xxs-kld-20261211/`, and `logs/results/qwen4-kld-20261209/`.
- **`qwen38-flash-next-plat` (`strata`, Deep Reasoning):** `vendor/polystrata-lean` (`build/strata` `0.1.66`, `strata-ud-iq2_xs-ple_q8.json`), Unsloth `UD-IQ2_XS` + external `Q8_0` PLE on NVMe, 128k `--kv-grow`, K8V4, MTP Q2_0 (`--spec 4`, verified faster than DFlash 2 on 12 GB), `--pcie-frac 0.30` (plus 4x ASPM warmup in `probe_pcie_h2d_gbps()`), 15 default Ada `sm_89` exact switches, layer-major fused-IQ prefill, `STRATA_HC_Q8=1`, `STRATA_ADAPT_FETCH=1`, `STRATA_PREFILL_CPU_SHARE_MAX=3072`, `STRATA_PREFILL_LEND_PCT=40`. **76.3–76.7 t/s** steady decode (`599 MiB` free VRAM post-capture, zero `#2065` warnings), **1,231 / 1,784 / 1,849 t/s** pp2k/pp8k/pp32k. Vision peer: `qwen38-flash-next-plat-vision`. Fallback `llama.cpp` tiers: `gold`, `exp`, `vision`.
- **`qwen38-flash-next-plat-abliterated` (`abliterated` / `abliterated-vision`, Uncensored Reasoning & Vision):** `vendor/polystrata-lean` (`build/strata` `0.1.66`, `strata-sc117-iq3_xxs-ple_q8.json` / `strata-sc117-vision-ple_q8.json`), `SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-IQ3_XXS` + external `Q8_0` PLE on NVMe, 128k context (`~62–76 t/s` decode). Dedicated uncensored reasoning and multimodal tier.
- **`gemma-4-26b-qat-mtp` (Primary VLM / Fast General):** `llama-server`, `gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf` + `mtp-gemma-4-26B-A4B-it.gguf` (`--spec-type draft-mtp --spec-draft-n-max 2`) + `mmproj-BF16.gguf`, 128k context (`--fit on --fit-target 1536`, **~101 t/s** decode). Best and fastest VLM for image reading; non-MTP peer: `gemma-4-26b-qat` (`~69 t/s`).
- **`inkling-2-mini` (`inkling-2-mini-128k`, Optional Prose / Second Opinions):** `vendor/polystrata-lean` (`build/strata-poly`, upstream main re-slice (DFlash 2, `#373` `cover()` fix and main's promoted CUDA defaults) + `STRATA_FORCE_BLOCK_DRAFT=1`, `polystrata-inkling2-iq3s-256k.json`), `Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf` (`99.2%` base task avg, `2,567 / 3,072` experts in VRAM) + `dflash2-Inkling-2-Mini-Q8_0.gguf`, 256k elastic `--vram-pool --kv fp8 --loop-bf16 --prompt-batch 2048 --window 4 --lookup 3`, `STRATA_PREFILL_NVFP4=w4a8`, `STRATA_PREFILL_IQ1S=int8`, `STRATA_INK_FAST_CTRL=1`, `STRATA_INK_PRESTAGE=0`, `STRATA_FORCE_BLOCK_DRAFT=1`, `STRATA_POLY_ASYNC_RETURN=0` (main's default costs ~4% pp2k on the 4070), pure-CPU `strata-vision`. **113.0 t/s** steady decode vs 105.7 on the poly.6 cut in the same harness, **2,379 / 2,477 t/s** pp2k/8k (`logs/results/lean-v2-ab-20261210-1049.log`); older shootout figures: 109.6 fresh / 112.5 edits / 100.2 post-20k. Quality vs the poly.6 cut: 97.5% top-1, KLD 0.005, next-token within noise (`logs/results/inkling-quality-20261210/`).

## Names and descriptions removed from `llama-swap.yaml` on 2026-12-23

Kept word for word so no number is lost. Many are out of date.

| Profile | Field | Old text |
|---|---|---|
| `qwen4-35b-a3b` | name | Qwen4 35B-A3B (Primary · 230–241 t/s) |
| `qwen4-35b-a3b` | description | Primary daily driver and startup preload: Qwen4-35B-A3B GSQ-RCO-IQ3_XXS + Q8_0 PLE + DFlash 2 (--spec 6 --draft-conf 0.35) on Strata 0.1.82/0.1.81 + PR #9141 0-ULP Tier-1 (+655 MiB VRAM / 6,776 expert slots). 256k K8V4 elastic KV, 229.8 t/s sampled / 240.5 t/s greedy (+6.2%/+9.9% vs 0.1.77), 3,444/3,488 t/s pp8k/pp16k. |
| `qwen4-35b-a3b-q4` | name | Qwen4 35B-A3B Q4 (Fallback · 128 t/s) |
| `qwen4-35b-a3b-q4` | description | 4-bit fallback: Qwen4-35B-A3B UD-Q4_K_XL + Q8_0 PLE + updated MTP (--spec 4) on Strata 0.1.82/0.1.81 + PR #9141 0-ULP Tier-1. 256k K8V4 elastic KV. |
| `qwen4-35b-a3b-vision` | description | Multimodal Qwen4-35B-A3B UD-Q4_K_XL + Q8_0 PLE + BF16 mmproj on Strata 0.1.82/0.1.81 + PR #9141 0-ULP Tier-1 with CPU-offloaded vision encoder. |
| `qwen4-35b-a3b-loop` | name | Qwen4 35B-A3B Loop (Strata · 81 t/s) |
| `qwen4-35b-a3b-loop` | description | Qwen4-35B-A3B with Strata's Loop add-on (2-pass recurrent-depth adapter, closer to the BF16 model) + MTP --spec 3 on Strata 0.1.82/0.1.81 + PR #9141 0-ULP Tier-1. Loop bypasses itself when reasoning_effort is off. |
| `qwen4-35b-a3b-llama` | description | Qwen4-35B-A3B UD-Q4_K_XL + BF16 mmproj on llama.cpp b12999+ (CPU experts + 7 GiB GPU LRU expert cache, MTP depth 2): ~71 t/s code / ~66 t/s chat fallback. |
| `qwen38-flash-next-plat` | name | Qwen3.8-Flash-Next Plat (Deep Reasoning · 76 t/s) |
| `qwen38-flash-next-plat` | description | Deep reasoning 180B MoE model on adastrata (Strata 0.1.66). 128k context, 76.3-76.7 t/s decode, 1,784/1,849 t/s pp8k/pp32k. |
| `qwen38-flash-next-plat-abliterated` | description | Uncensored SC117 variant of Qwen3.8-Flash-Next on Strata Lean at 128k context (~62-76 t/s decode). |
| `inkling-2-mini` | name | Inkling 2 Mini (GSQ-RCO IQ3_S + DFlash 2 + Vision · 110/112 t/s) |
| `inkling-2-mini` | description | Optional prose, second opinions, and vision MoE on adastrata (upstream main re-slice) + DFlash 2. GSQ-RCO IQ3_S (99.2% base quality), 256k context, 113 t/s decode, 2,477 t/s prefill. |
| `qwen38-flash-next` | description | Upstream llama.cpp fallback for Qwen3.8-Flash-Next at 96k context (~23 t/s decode). |
| `qwen38-flash-next-exp` | description | Experimental llama.cpp fallback with GPU MoE expert caching at 65k context (~25 t/s decode). |
| `qwen38-flash-next-vision` | description | Multimodal upstream llama.cpp fallback with vision support at 32k context (~18 t/s decode). |
| `gemma-4-26b-qat` | name | Gemma 4 26B QAT (VLM · 69 t/s) |
| `gemma-4-26b-qat` | description | Fast 26B QAT MoE VLM for general chat, vision, and writing at 128k context (~69 t/s decode). |
| `gemma-4-26b-qat-mtp` | name | Gemma 4 26B QAT + MTP (VLM · 101 t/s) |
| `gemma-4-26b-qat-mtp` | description | Fastest speculative-decoding Gemma 4 VLM profile on this GPU at 128k context (~100.6 t/s decode). |
| `muse-glimmer-1.5-30b` | name | Muse Glimmer 1.5 30B (Dense · 50-80 t/s) |
| `muse-glimmer-1.5-30b` | description | Optional dense 30B second opinion, text only, 64k context: GSQ-RCO IQ3_XXS + 887 MiB DFlash 2 drafter on strata-glimmer 0.1.90, q4_1 global KV. 35-43 t/s at 53k tokens. |
| `humanizer-12b` | name | Humanizer 12B (Rewrite · 29 t/s) |
