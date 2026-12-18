# Engine comparison: measured rows (KPC, RTX 4070 12 GB sm_89, 2026-12-18)

Scope: what is actually measured locally for four model families, llama.cpp against specialised engines.
Every number cites a repository file. `t/s` is decode unless marked prefill. Rows that differ in quant,
harness or drafter are labelled and must not be read as like-for-like.

## 1. Engine deltas

| Model | Weights | Specialised engine | llama.cpp | Ratio (specialised / llama.cpp) | Evidence |
|---|---|---|---|---|---|
| Qwen4-35B-A3B | **not matched**: Strata `GSQ-RCO-IQ3_XXS`, llama.cpp `UD-Q4_K_XL` | Strata 0.1.81 `k8v4` + DFlash 2: 240.5 greedy / 229.8 sampled `t/s` | `b13300`, `cache7g`, MTP depth 2: 83.7 / 71.5 `t/s` | **2.87x / 3.21x**, cross-quant, both sides speculate | `docs/qwen4-35b-a3b-internal.md:112-113`; `llama-swap.yaml:228-244`; `AGENTS.md:49` |
| Qwen4-35B-A3B | same `IQ3_XXS` pack, calibrated `STRP` added | 222.5 greedy / 217.3 sampled `t/s` | no `STRP` path in llama.cpp | n/a | `logs/results/qwen4-strp-20261216/speed/calibrated.greedy.json`, `.../calibrated.sample.json` |
| Qwen3.8-Flash-Next | same `UD-IQ2_XS` + `Q8_0` PLE | Strata 0.1.66 plat + MTP Q2_0: 76.3-76.7 `t/s` | `b13300` gold + `ngram-mod`: 22.97 `tg_steady_mean` | **3.32-3.34x**, both sides speculate, different harness | `AGENTS.md:50`; `llama-swap.yaml:253`; `llama-swap.yaml:361`; `logs/results/qwen38-gold-ab.jsonl` |
| Inkling 2 Mini | **not matched**: Strata `IQ3_S`, llama.cpp `UD-Q4_K_XL` | PolyStrata re-slice 113.0 `t/s` | `b12621` 5.89 / Unsloth `b12651` 65.80 `t/s` | 19.2x / 1.72x, **cross-quant** | `docs/inkling-2-mini-optimization.md:5,36,37,294`; `logs/results/lean-v2-ab-20261210-1049.log` |
| NemoChonk Nano 95B-A7B | **matched**: same two `MXFP4_MOE` shards | Strata PR `10138` native: 19.05 `t/s` | `e5d71b589` + `--cpu-moe --moe-cache-mib 5632`: 19.36 / 15.08 `t/s` | **0.98x / 1.26x** | `logs/results/nemochonk-20261218/README.md:13-17,21` |

Bare file names such as `README.md`, `PLAN.md` and `THEORY.md` below refer to
`logs/results/nemochonk-20261218/` unless a path is given.

Only two rows in this table are genuinely engine-isolated. Qwen3.8 compares the same GGUF on both
sides. NemoChonk compares byte-identical shards on both sides. Qwen4 and Inkling compare different
quants, so part of their gap is bit-width, not engine.

Qwen3.8 gold regression in the same file: `b13148` 20.34 against `b13300` 22.97 `t/s` (`+13%`, spread
8.59 to 1.29) in `logs/results/qwen38-gold-ab.jsonl`, so the llama.cpp side of that row is itself moving
and its absolute number is a range, not a constant.

## 2. What the Qwen4 numbers are

The Qwen4 figures are **decode throughput in tokens per second**, not a score. `bench-models/qwen4-quick-suite.py`
reports `summary.overall.decode_tps_micro` as total completion tokens divided by total streaming
generation time (`bench-models/qwen4-quick-suite.py:101-103`, exported at line 110). The harness is streaming OpenAI chat with
thinking off, 16 prompts across prose, code, JSON, edit and long-context categories, micro-averaged so
long replies weigh more than short ones (`bench-models/qwen4-quick-suite.py:5-7`).

Raw artifacts behind the Strata numbers: `decode_tps_micro` 240.48 in
`logs/results/qwen4-strata0181-20261215/speed3/q0181_t1.greedy.json` and 229.83 in
`.../q0181_t1.sample.json`.

Two caveats on the 2.87x / 3.21x pair:

1. **The quants differ.** The served Strata tier packs `GSQ-RCO-IQ3_XXS`
   (`vendor/strata-q4-next/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json:9,45-46`), while the `qwen4-35b-a3b-llama`
   tier loads `UD-Q4_K_XL` (`llama-swap.yaml:236`). Four-bit experts stream more bytes per token, so the
   ratio mixes engine with quant.
2. **Both sides speculate, with different drafters.** Strata runs DFlash 2 at `--spec 6 --draft-conf 0.35`
   (`vendor/strata-q4-next/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json:68-81`), and the llama.cpp tier runs
   MTP at `--spec-type draft-mtp --spec-draft-n-max 2` (`llama-swap.yaml:244`). Draft acceptance in the
   committed fallback rows is 0.38 to 0.73 (`logs/results/qwen4-fallback-ab.jsonl`), so the llama.cpp side
   was drafting too. Neither side is draft-free, so the ratio is a serving ratio that includes two
   different drafters, not a bare-kernel ratio.

The 83.7 / 71.5 pair has no committed `qwen4-quick-suite.py` artifact. `bench-models/bench-qwen4-speed-ab.sh`
runs the suite and its own probes in one arm (`bench-models/bench-qwen4-speed-ab.sh:83-87`), and only the
probe means were committed for that tier. Treat those two numbers as probe means, not `decode_tps_micro`.

## 3. Serving comparisons (real, but not engine-isolated)

| Model | Serving tier | Decode | Prefill | Caveat |
|---|---|---|---|---|
| Qwen4-35B-A3B | `qwen4-35b-a3b` | 240.5 greedy / 229.8 sampled `t/s` | pp8k 3,444, pp16k 3,488 `t/s` | Multi-prompt micro-average, not a single-request figure; 256k ctx |
| Qwen4-35B-A3B | `qwen4-35b-a3b-q4` (`UD-Q4_K_XL`, MTP `--spec 4`) | 117.8 sampled / 122.1 greedy `t/s` | not measured | **Cross-quant** against the row above |
| Qwen4-35B-A3B | `qwen4-35b-a3b-llama` (`UD-Q4_K_XL`, `cache7g`, MTP depth 2) | 83.7 greedy / 71.5 sampled `t/s` | not measured | `b13300`, 64k ctx, cross-quant |
| Qwen3.8-Flash-Next | `qwen38-flash-next-plat` | 76.3-76.7 `t/s` | pp2k 1,231, pp8k 1,784, pp32k 1,849 `t/s` | 128k ctx, `--kv-grow`, MTP Q2_0 |
| Qwen3.8-Flash-Next | `qwen38-flash-next-plat-abliterated` | about 62-76 `t/s` | not measured | Different weights, same engine family |
| Inkling 2 Mini | `inkling-2-mini-128k` | 113.0 `t/s` (poly.6 cut 105.7) | pp2k 2,379, pp8k 2,477 (2,353 / 2,439 on the old cut) | 256k elastic, `IQ3_S`, DFlash 2 |
| NemoChonk | none, experiment only | 19.05 Strata, 19.36 llama.cpp cache best | pp 22.99 Strata, 18.71 llama.cpp cache best | 2,048 ctx, short prompts, no alias or default changed |

Prefill figures come from different prompt sets (pp2k/pp8k/pp16k/pp32k) and are **not** comparable
across models, only within a row's own pair. Qwen4's 3,444/3,488 and Inkling's 2,379/2,477 were taken in
different harnesses (`qwen4-quick-suite.py` against `bench-strata-tuning-ab.sh`). Sources: `AGENTS.md:49-53`,
`docs/inkling-2-mini-optimization.md:294`, `logs/results/nemochonk-20261218/README.md:13-17`.

## 4. NemoChonk: now measured

NemoChonk Nano 95B-A7B runs on this box. Two independent paths load the same shards:
`vendor/llama.cpp-master-next` at `e5d71b589`, which carries `src/models/nemochonk.cpp`, and a native
Strata build from open PR `10138` at `545158e5b` plus the local spill patch in this directory
(`logs/results/nemochonk-20261218/README.md` "Reproduce").

| Run | Configuration | Ready in s | Prompt `t/s` | Decode `t/s` | Median reply s | Read GiB | Peak card MiB | Exact |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `first/0` | llama.cpp, CPU experts | 55.10 | 18.39 | 9.91 | 3.75 | 12.56 | 6,255 | 6/6 |
| `first/1` | llama.cpp, GPU expert cache 5,632 MiB | 25.64 | 18.71 | 19.36 | 2.66 | 6.70 | 11,729 | 6/6 |
| `first/2` | llama.cpp, CPU experts | 25.06 | 11.81 | 5.94 | 6.14 | 7.57 | 6,079 | 6/6 |
| `second/0` | Strata, experimental | 158.65 | 22.99 | 19.05 | 2.34 | 13.90 | 11,109 | 6/6 |
| `second/1` | llama.cpp, GPU expert cache 5,632 MiB | 31.59 | 13.57 | 15.08 | 3.36 | 12.68 | 11,729 | 6/6 |

Rates are medians over six measured prompts after one warm-up request, regenerated with
`python3 summarize.py first second` (`logs/results/nemochonk-20261218/summarize.py`). Harness: 2,048 ctx,
one slot, up to 96 generated tokens, low reasoning effort, greedy sampling, no MTP or draft head in these
shards (`README.md:72`). Both engines load the same two shards, so this row carries no quant confound.

Strata caveats: it held 1,736 of 14,336 experts in VRAM and hit 60-78%, its startup PCIe probe read
6.6 GB/s against the 20 GB/s gate, and a standalone transfer test reached 25.15 GB/s after sustained
copies, so the link warm-up, not the engine, may explain part of the gap
(`logs/results/nemochonk-20261218/README.md:21`; `logs/results/nemochonk-20261218/PLAN.md`).

Structure and placement come from the GGUF headers: `95.192 B` parameters in 1,048 tensors, routed
experts `44.625 GiB` at MXFP4 (17 bytes per 32 weights) across 28 layers, 10 of 512 experts active per
layer, latent width 768, remaining `5.073 GiB` mostly `Q8_0` (`THEORY.md:3,12`). Each token activates
`892.5 MiB` of expert weights (`THEORY.md:16`).

**Contrast.** Strata leads llama.cpp by 2.9x to 3.3x on Qwen4 and Qwen3.8, where it keeps almost all
experts in VRAM and compresses KV. On NemoChonk the same comparison lands at 0.98x to 1.26x, because
1,736 of 14,336 experts fit in VRAM on either engine and both then stream expert pages from the host. At
this size the winner is the harness and the page cache, not the engine.

## 5. Gap to bound

Bounds are the roofline-style estimates already written down in the repository. Measured decode is from
sections 1 and 3.

| Model | Measured decode `t/s` | Bound `t/s` | Share of bound | Bound source |
|---|---:|---:|---:|---|
| NemoChonk, llama.cpp CPU experts | 9.91 and 5.94 | 39 | 25% / 15% | `THEORY.md:16` |
| NemoChonk, llama.cpp GPU cache | 19.36 and 15.08 | 39 | 50% / 39% | `THEORY.md:16` |
| NemoChonk, Strata native | 19.05 | 39 | 49% | `THEORY.md:16` |
| Inkling 2 Mini `UD-Q4_K_XL`, 4K ctx | 74.65 (peak 76.9) | 86-98 | 79-90% (the doc's own figure) | `docs/rtx4070-inference-ceilings.md:49-50` |
| Inkling 2 Mini `IQ3_S`, 256k (served tier) | 113.0 | not stated | not computed | no bound in `docs/rtx4070-inference-ceilings.md` |
| Qwen4-35B-A3B | 240.5 greedy / 229.8 sampled | not stated | not computed | no bound in `docs/rtx4070-inference-ceilings.md` |
| Qwen3.8-Flash-Next plat | 76.3-76.7 | not stated | not computed | no bound in `docs/rtx4070-inference-ceilings.md` |

The NemoChonk bound is `10.1 ms` for the GPU-resident core at 455.8 GB/s plus `15.6 ms` for `892.5 MiB`
of experts read at 60 GB/s, serialized, which caps decode near 39 `t/s` (`THEORY.md:16`). It assumes no
dequantization, synchronization, SSD faults, recurrent state or attention traffic, so it is a ceiling,
not a target. The two CPU-expert arms sit at a quarter and a sixth of it, which is the honest reading of
an exploratory configuration.

`docs/rtx4070-inference-ceilings.md` gives active bytes per token for Qwen3.8 (`2.2-2.3 GB/tok`, line 63)
and for Inkling (`3.92 GB/tok`, line 28), but it only states a tok/s ceiling for Inkling `UD-Q4_K_XL`. No
Qwen4 or Qwen3.8 bound is written down, so none is derived here.

## 6. Portable optimisations (transferred with evidence, not model-specific)

- **KV compression + elasticity** (`--kv k8v4 --kv-grow`): shipped on Qwen4 (256k) and Qwen3.8 (128k) at 12 GB.
- **Speculative decode with a matched drafter**: DFlash 2 on Qwen4 (`--spec 6`), MTP Q2_0 on Qwen3.8 (`--spec 4`),
  DSpark on Inkling, MTP depth 2 on the Qwen4 llama.cpp tier. All gained; none exceeded the 12 GB cap.
- **Prefill/decode split placement** (`--pcie-frac 0.55` Qwen4, `0.30` Qwen3.8) to avoid Gen1-ASPM cold-probe dips.
- **Expert-profile calibration**: `qwen4_strp_ranks.bin` cut cold PCIe misses 3.2x and added `+1.6%` sampled decode
  in the same 7.46 GiB (`logs/results/qwen4-strp-20261216/README.md:23-31`).
- **Harness hygiene**: `TG_WARMUP=6` / `TG_PROBES=4` reading `tg_steady_mean`, bracketing `base` arms,
  `governor=performance`, and the `PCIe probe >= 20 GB/s` gate, which is exactly what disqualified the
  NemoChonk Strata run (`README.md:21`).
- **PLE/embedding on NVMe via mmap** (`-ot per_layer_token_embd\.weight=CPU`), never `--mlock`.
- **Whole-layer expert spill to unnamed scratch files** when host RAM cannot hold all experts
  (`logs/results/nemochonk-20261218/strata-spill.patch`, Linux `O_TMPFILE`, never on tmpfs).

## 7. Model-specific limitations (do not expect these to port)

- **Inkling**: loop-dedup MoE LRU cache and DSpark only exist for `inkling2_loop`; banded FA and SiTU/conv/depth-mix
  fusions are Unsloth `b12651` only. `vendor/llama.cpp-master b12621` cannot load `dspark` (`joint_proj` 5120x768
  mismatch), so its 5.89 `t/s` is not the fair llama.cpp number (`docs/inkling-2-mini-optimization.md:36-37`).
- **Qwen4**: `STRP` calibrated ranks and the `q4_lite` unified engine are Qwen4-specific artifacts, so tier choice
  dominates engine choice (122.1 greedy on the `-q4` fallback against 240.5 on the primary).
- **Qwen3.8**: `-ncmoe 45/46` and the Q4_K_M MTP head are tuned to 12 GB VRAM; the `#29393` RMS_NORM+SCALE fusion
  helps small-batch prefill only.
- **NemoChonk**: latency here is dominated by expert paging, not kernels. 1,766 of 14,336 experts fit in a
  5,632 MiB cache, so every token still needs a backing store (`THEORY.md:12`). The Strata path also needs
  writable local scratch supporting `O_TMPFILE` with 40 GiB free, and its 158.65 s startup makes it a poor fit
  for frequent model switches (`README.md`).

## 8. Reading rules

1. Compare only inside a section 1 row, and read the weights column first: only the Qwen3.8 and NemoChonk
   rows are same-quant. Section 3 rows answer "what does the serving tier do today", not "which engine is faster".
2. Inkling's only genuinely quant-matched pair in the repo is PolyStrata re-slice against the poly.6 cut
   (105.7 to 113.0, `+7%`); its llama.cpp numbers are a different quant.
3. Qwen4 figures are decode `t/s` from `qwen4-quick-suite.py` `decode_tps_micro`, a micro-average over 16
   prompts. The llama.cpp side of that row was committed as probe means, so the 2.87x / 3.21x pair mixes
   two statistics as well as two quants. Never read it as a quality score.
4. Both sides of the Qwen4 and Qwen3.8 rows speculate. A ratio that includes DFlash 2, MTP or `ngram-mod`
   says nothing about bare-kernel speed.
5. NemoChonk numbers are short-prompt, 2,048 ctx, no speculation, six-request medians. They do not
   establish sustained speed, long context, tool use or quality parity (`README.md:72`).

## 9. Verification notes

Confirmed against raw artifacts: the 240.5 / 229.8 pair (`speed3/q0181_t1.{greedy,sample}.json`), the
222.5 / 217.3 pair (`logs/results/qwen4-strp-20261216/speed/`), the 22.97 / 20.34 gold pair
(`logs/results/qwen38-gold-ab.jsonl`), the five NemoChonk medians (regenerated with `summarize.py`), and
the `--spec 6` / `--spec-type draft-mtp` flags in the two tier configs.

Not confirmed, kept because a repository file states them:

- Qwen4 llama.cpp 83.7 / 71.5 `t/s`: stated in `AGENTS.md:49` and as `~71-84 t/s` in
  `docs/qwen4-35b-a3b-internal.md:24`. No committed row carries build `b13300` and no
  `.greedy.json` / `.sample.json` exists for this tier. The nearest committed rows are the
  `qwen4-llama-cache7g` entries in `logs/results/qwen4-fallback-ab.jsonl` (83.11-84.18 steady,
  70.16-72.78 sampled, builds `b13146` / `b13298`).
- Qwen3.8 plat 76.3-76.7 `t/s`: stated in `AGENTS.md:50` and `llama-swap.yaml:253`. No per-probe ledger
  row was located; `docs/strata-perf-next-steps-2026-10.md:626` records a `76.7` probe in a `base` arm.
- Qwen3.8 abliterated "about 62-76 `t/s`": `AGENTS.md:51` only.
- Qwen4 `-q4` fallback 117.8 sampled / 122.1 greedy: `AGENTS.md:49` only.
  `docs/qwen4-35b-a3b-local-post.md:60` lists `117.8 tok/s` in a `--spec 4` ablation column, so the pair
  is not independently confirmed.
- Inkling 105.7 to 113.0: `docs/inkling-2-mini-optimization.md:294`. The raw log shows
  `tg_steady_mean` 104.93 on the poly.6 arm against 112.33 and 113.73 on the two re-slice arms
  (`logs/results/lean-v2-ab-20261210-1049.log`), so 113.0 is the pair mean.
