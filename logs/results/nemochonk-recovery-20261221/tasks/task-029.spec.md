> Sanitized archive of `.local/nemochonk-recovery/tasks/task-029.spec.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Seat nemoreview2, wave 9: Quality-gap root-cause audit — why chonk.cpp gets 98.15% top-1 vs strata-nemochonk 91.61% (CPU-only, NO GPU)

Repo: `<L3MS_ROOT>`.
READ-ONLY audit (no code edits, no GPU runs).

## Context
Look at the striking quality gap on the exact same NemoChonk 95B-A7B MXFP4 architecture:
- `V3sr/chonk.cpp` (`vendor/llama.cpp-chonk`, `/tmp/<WORK_DIR>/release_bundle/upstream_prs/`): **98.15% top-1**, **0.00211 mean KLD** vs stock f16 on WikiText-2!
  - Notably, `chonk.cpp` carries Patch `01` (`01_llamacpp_cuda_lightning_indexer_fp32_tile`: preserve key precision in 4-head CUDA lightning indexer), Patch `02` (`02_llamacpp_cuda_argmax_tiebreak_parity`), and Patch `05`/`06` (rectangular `GATED_DELTA_PRODUCT` + compact state).
- Our `strata-nemochonk` (`vendor/strata-nemochonk-ab/src-pre`): **91.61% +/- 0.43 pp top-1** over 4,088 positions vs `llama.cpp` f16 KV (`logs/results/nemochonk-kld-20261218-omni4pre8/kld.jsonl`, `0.59%` outside ref top-5).

## Task
Do a deep numerical/source comparison between `vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk/{nc_kernels.cu,nc_engine.cu,nc_cpu_mxfp4_avx2.cpp}` and `vendor/llama.cpp-chonk/` (including `/tmp/<WORK_DIR>/release_bundle/upstream_prs/01_*` through `06_*`):
1. Check every numerical divergence source that could explain 91.61% vs 98.15% top-1:
   - Lightning indexer / sparse attention top-k key precision (does Strata use fp16/bf16 where Patch `01` fixed fp32 tile precision?).
   - GDP3 recurrence / chunked WY (`STRATA_NC_GDP_WY_MIN_T`, fp16 vs fp32 state/accumulation, `use_fast_math`?).
   - KV cache quantization (`strata-nemochonk` KV type vs `llama.cpp` f16/q8_0 KV).
   - MXFP4 dequant / scale exponent / FMA rounding vs `llama.cpp` `ggml_type_mxfp4`.
   - Teacher-forced scorer prompt/BOS/position alignment in `nc_engine.cu` vs `llama-perplexity`.
2. Rank the top 3 concrete root causes with exact file:line citations, estimated top-1/KLD impact, and a minimal exact fix plan for each!

## Deliverable
Write `/tmp/<WORK_DIR>/wave9/quality-gap-audit.md` and finish with `orcherd done --result-file /tmp/<WORK_DIR>/wave9/quality-gap-audit.md`.

