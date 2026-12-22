# MegaChonk v2.1 — P1b: Direct `topk_indices` Sparse MQA (Bypass Dense F16 Mask & 8x Prefill Union Bloat)

## Context & Goal
Read `docs/nemochonk/mistral-vllm-fork-audit-20261221.md` §3.2 carefully!
Right now in `vendor/llama.cpp-chonk` (`b6a31fc`, `#35176` sparse attention):
1. `build_top_k_mask` (`src/llama-graph.cpp:3895-3927`) materializes a dense `[n_kv, T]` F16 mask (`128 MiB` at 128K × 512).
2. `flash_attn_mask_to_sparse_indices` (`ggml/src/ggml-cuda/fattn.cu:172-286`) then scans ALL `n_kv` entries of that dense F16 mask on GPU to compact `int32` indices back out!
3. Worse, for prefill (`ncols1 = 8`), `fattn.cu:207-214` unions 8 queries' masks (`n_kv_max = 8 * 2048 = 16,384`) and `fattn.cu:380` disables sparse FA completely whenever `n_kv < 2 * n_gather = 32,768`!
4. Meanwhile, `mistral-vllm` (`sparse_mqa_triton.py:65-194`, `sparse_mqa.py:610-632`) passes `topk_indices` (`[topk, T]` `int32`, `-1`-padded) **directly** into sparse MQA — zero dense mask, zero compaction scan, and exact per-query `topk = 2048` sparse prefill at every `n_kv > 2048`!

## Isolated Workspace Rules (STRICT)
- Clone `vendor/llama.cpp-chonk` (`HEAD = b6a31fc`) with `git clone --shared vendor/llama.cpp-chonk .local/nemochonk-recovery/v21-20261221/p1-direct-sparse/src` and checkout branch `v21/p1-direct-sparse-mqa`.
- Do NOT edit `vendor/llama.cpp-chonk`, do NOT run GPU jobs, do NOT touch `llama-swap.service`, do NOT commit to `/home/kchauhan/repos/l3ms`.
- Do NOT run a full CUDA `nvcc` build (coordinator will build CUDA once after integrating patches). You MAY syntax-check your modified `.cu` file ONLY with `nvcc -c` if needed, or fast CPU-only compile of `libllama` (`-DGGML_CUDA=OFF`) to verify all C++ interfaces!

## Scope of Implementation
Inspect `src/models/nemochonk.cpp`, `src/llama-graph.cpp:3895-3927`, `ggml/src/ggml-cuda/fattn.cu:150-420`, `ggml/src/ggml-cuda/fattn-tile.cuh`, `ggml/src/ggml-cuda/fattn-mma-f16.cuh`, and `ggml/src/ggml-cuda/fattn-vec.cuh`:
1. Trace the exact dataflow from `ggml_lightning_indexer` / `ggml_top_k` (`int32` `[topk, T]`) into `ggml_flash_attn_ext` (`kq_mask` vs direct `topk_indices`).
2. Design and implement the cleanest, minimal-diff **direct `topk_indices` path** (gated by an opt-in env var `LLAMA_CHONK_DIRECT_SPARSE_IDX=1` or clean op-param so we can run an exact 0-ULP / KLD A/B against `#35176`!):
   - Eliminate `build_top_k_mask` dense `[n_kv, T]` F16 allocation and `flash_attn_mask_to_sparse_indices` full-context scan when direct `topk_indices` are supplied!
   - Handle causal validity (`idx <= q_pos`, `-1` / out-of-range sentinel padding) and `n_kv <= topk` (skip sparse gather and run normal dense causal FA!).
   - Address `ncols1` query-group union bloat cleanly: check whether `fattn-tile` / `fattn-mma-f16` can use `ncols1 = 1` (since NemoChonk MQA has `n_heads = 16, n_kv_heads = 1` -> `ncols2 = 16` ALREADY fills a full warp/tile with 16 query heads per single query token!! WAIT A SECOND — verify that!! In MQA with `16` Q heads sharing `1` KV head (`GQA ratio = 16`), a single query position ALREADY has `16` Q heads (`ncols2 = 16`), so `ncols1 = 1` gives full Tensor Core utilization with **ZERO cross-query union bloat (`n_gather = 2048` instead of `16,384`!)**!!).
   - Verify exact alignment with `fattn-mma-f16` (`ncols1=1, ncols2=16`!) and `fattn-vec` (decode) so BOTH prefill (4K, 16K, 64K, 128K) AND decode work with exact numerical parity!
3. Double-check CUDA graph capture compatibility (`fattn.cu` workspace / pointers must stay static across graph replays!).

## Deliverables (under `.local/nemochonk-recovery/v21-20261221/p1-direct-sparse/`)
- `0001-p1-direct-topk-sparse-mqa.patch` (clean `git format-patch` against `b6a31fc`).
- `STATUS.md`: exact architecture & `ncols1=1, ncols2=16` MQA analysis, VRAM/bandwidth saved at 16K/64K/128K, CUDA graph safety check, exact KLD + prefill A/B test recipe for coordinator.
- Report completion via `orcherd done`.
