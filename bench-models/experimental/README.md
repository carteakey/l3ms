# Experimental & One-Off Benchmarks (`bench-models/experimental/`)

Dated, PR-specific, and single-purpose investigation scripts moved out of the supported `bench-models/` baseline so operators, the TUI (`--list bench`), and CI ShellCheck/heavy-slot gates focus on maintained harnesses.

All scripts here are preserved for provenance and remain syntax-checked (`bash -n`), with repository-relative paths adjusted (`../..`) so they can still resolve the checkout root. See [`../README.md`](../README.md) and [`../../maintenance/scripts-manifest.json`](../../maintenance/scripts-manifest.json).

## PolyStrata / Strata Investigations

- `bench-inkling-bisect.sh` — 2026-12-10 bisect of Inkling 2 Mini +6% decode uplift on upstream PolyStrata.
- `bench-inkling-main-rollbacks.sh` & `bench-inkling-main-confirm.sh` — 2026-12-10 rollback ladder isolating upstream PolyStrata defaults (`ASYNC_RETURN`, `BELL_MULTI`, etc.).
- `bench-lean-v2-ab.sh` — 2026-12-10 `polystrata-lean` poly.6 vs re-sliced `polystrata-lean-v2` A/B.
- `bench-polystrata-main-ab.sh` — `polystrata-lean` vs `polystrata-main` paired ladder.
- `bench-sanity-5200.sh` — 2026-12-09 DDR5-5200 served-config sanity check.
- `bench-strata-lookahead-ab.sh` — Historical `strata-latest` router-lookahead A/B.
- `test_vision_model.py` — One-off `Strata v0.1.45` multimodal vision probe.
- `challenge_3d_train.py` — Qualitative 3D train HTML probe for PLE comparisons.

## Historical `llama.cpp` / `ik_llama.cpp` PR & Quant Sweeps

- `bench-llama-qwen38-flash-next-build-ab.sh` — Production vs PR-stack build A/B on `AD-4.27bpw`.
- `bench-llama-qwen38-flash-next-graphopt.sh` — `GGML_CUDA_GRAPH_OPT=1` x placement 2x2 attribution.
- `bench-llama-qwen38-flash-next-mtp.sh` & `bench-llama-qwen38-flash-next-mtp144-sweep.sh` — PR `#27836` / PR `#144` MTP parameter sweeps.
- `bench-llama-qwen38-flash-next-pp.sh` & `bench_pp_sweep.py` — Early prefill (`pp`) matrices.
- `bench-llama-qwen38-flash-next-quant-ab.sh` — `AD-4.27bpw` vs `GSQ-RCO IQ3_XXS` quant A/B.
- `bench-llama-qwen38-28243-q4km.sh` & `bench-llama-qwen38-28243-unique.sh` — PR `#28243` draft-head tests.
- `bench-llama-qwen38-direct-reads.py` — PR `#29030` direct-reads benchmark matrix.
- `bench-llama-qwen38-mtp-qsa.py` & `bench-llama-qwen38-qsa-sparsity.py` — QSA sparsity stack (`#28770` + `#28699` + `#28213`) probes.
- `bench-llama-qwen38-plain-compare.sh` — Plain `llama.cpp` build comparison on `AD-4.27bpw`.
- `bench-llama-qwen38-flash-next-ik-campaign.sh`, `bench-llama-qwen38-flash-next-ik-mtp.sh` & `bench-llama-qwen38-flash-next-ik-unique.sh` — `ik_llama.cpp` Qwen3.8-Flash-Next campaigns.
- `test-gold-layer-fitting.sh` & `test_ub2048_feasibility.py` — Early `AD-4.27bpw` layer-fit and `-ub 2048` feasibility probes.

## One-Off `llama-cli` / Unserved Dense Probes

- `bench-llama-gemma-26b-qat-mtp.sh` — One-off `llama.cpp-dc72703` `llama-cli` probe before `--fit` MTP support landed in master.
- `bench-llama-qwen3-8-27b-q2-ctx.sh`, `bench-llama-qwen3-8-ridge-baseline.sh` & `bench-llama-qwen3-8-ridge-mtp.sh` — `llama.cpp-571d0d5` dense Qwen3.8-27B probes.
