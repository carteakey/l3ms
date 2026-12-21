> Sanitized archive of `.local/nemochonk-recovery/nemoscratch/original-spec.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Seat nemoscratch, wave 9: Fix strata-nemochonk chunk-4096 VRAM scratch bloat + skew-aware expert slot allocator (CPU-only, NO GPU)

Repo: `<L3MS_ROOT>`.
Base tree (READ-ONLY — make your own scratch copy/worktree of `vendor/strata-nemochonk-ab/src-pre`; NEVER edit `src-pre` in place and NEVER run anything on the GPU).

## Context
Two high-leverage VRAM wins in `strata-nemochonk`:
1. **Chunk-4096 scratch bloat:** At `--chunk 512`, `kv+scratch = 0.24 GiB` leaving `73/512` expert slots/layer in 12 GB VRAM. At `--chunk 4096`, `kv+scratch` explodes to **`1.72 GiB`**, stealing **23 expert slots/layer** (`73 -> 49/512`)! That is a primary reason big-chunk prefill collapsed in Strata while `chonk.cpp` hit `854.8 t/s` at `-ub 4096` with `4,608 MiB` cache.
2. **Uniform vs skew-aware slot allocation:** Decoded `.eprof` (`3.86M` lookups across 28 MoE layers) shows 2x traffic spread across layers (busiest layer 185k hits, quietest 90k hits). Assigning per-layer `slots[layer]` (e.g., 35-108 slots/layer for the same total VRAM budget) yields a free `+0.95 pp` static decode hit rate (`81.41% -> 82.36%`).

## Task
1. Audit EVERY VRAM buffer in `nc_engine.cu` / `nc_gpu_ctx` whose size scales with `max_chunk` / `chunk_size`:
   - Produce an exact byte-by-byte table at `chunk=512` vs `chunk=2048` vs `chunk=4096`.
   - Identify which buffers can be (a) sub-chunked (e.g. dense/attention/GDP projections in 512-token micro-batches while only MoE routing/expert matmuls span 2048-4096 tokens, OR reusing an ephemeral scratch slice borrowed from the MoE cache pool during prefill like `llama.cpp`'s `moe_cache_borrow`), and (b) freed/shrunk when unused.
2. Implement TWO clean, **opt-in, default-off** patches (or one cleanly factored patch with two independent env switches):
   - `NC_SKEW_SLOTS=1` (0 = uniform `slots_per_layer`): reads loaded `.eprof` per-layer hit distribution and allocates `slots_per_layer[l]` greedily to maximize marginal covered hits within the exact same total VRAM slot budget (with sane min/max bounds, e.g. `min >= 16`, printing per-layer min/mean/max slots in `[nc]` load receipt).
   - `NC_COMPACT_PREFILL_SCRATCH=1` (0 = off): cuts `--chunk 2048/4096` VRAM scratch overhead by >= 60% so `chunk=4096` keeps >= 65/512 expert slots instead of 49/512!
3. Wait until `pgrep -f 'llama-server|llama-perplexity'` is empty before running `ninja` compile-check in your scratch build dir (`sm_89`). NEVER touch the GPU.

## Deliverables
1. `/tmp/<WORK_DIR>/wave9/strata-scratch-skew.patch` (`git apply --check` clean against `src-pre`).
2. `/tmp/<WORK_DIR>/wave9/strata-scratch-skew.md` (exact VRAM scratch breakdown table at chunk 512/2048/4096, skew-allocator math, compile receipt, and test commands).

Finish with `orcherd done --result-file /tmp/<WORK_DIR>/wave9/strata-scratch-skew.md`.

