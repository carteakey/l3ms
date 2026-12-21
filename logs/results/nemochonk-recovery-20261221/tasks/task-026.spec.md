> Sanitized archive of `.local/nemochonk-recovery/tasks/task-026.spec.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Seat nemoport2, wave 9: Port chonk.cpp's 658+ t/s GPU PCIe prefill architecture to strata-nemochonk (CPU-only, NO GPU)

Repo: `<L3MS_ROOT>`.
Engine base (READ-ONLY — create your own fresh git worktree from `vendor/strata-nemochonk-ab/src-pre` or clone a scratch copy to edit; NEVER edit `src-pre` in place and NEVER run anything on the GPU).

## Context (Verified Measurements)

On our RTX 4070 12 GB (`sm_89`, PCIe 4.0 x16 ~25 GB/s, i5-12600K 6P+4E, 64 GB DDR5):
- `strata-nemochonk` (`src-pre`) decodes at **50.17 t/s** steady, **1.70x faster** than `chonk.cpp` (`29.50 t/s`).
- BUT `chonk.cpp` (`vendor/llama.cpp-chonk`) prefills `pp4096` at **658.6 t/s** and `pp2048` at **582.0 t/s** (`-ub 4096`, `--load-mode auto`), **2.97x faster** than `strata-nemochonk` (`221.9 t/s` at chunk 512, collapsing to `135.5 t/s` at chunk 4096!).

Why `chonk.cpp` crushes `strata-nemochonk` on prefill (inspect these exact files):
1. `vendor/llama.cpp-chonk/ggml/src/ggml-cuda/internal-ops.cu:491-646` (`cache_fill`): GPU kernel with `__ldcs uint4` streaming loads pulls raw 17-byte GGUF MXFP4 experts directly from `cudaHostRegister`-pinned host memory over PCIe on non-blocking side streams into VRAM cache slots — zero single-threaded host `memcpy`, zero CPU format repack!
2. `vendor/llama.cpp-chonk/src/llama-moe-cache.cpp:854-990` (`moe_cache_pins`): `cudaHostRegister`s mmap'd raw expert tensors in-place (up to safe RAM margin) so the GPU can read raw GGUF experts directly over PCIe!
3. Contrast with `vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk/nc_engine.cu`:
   - `STRATA_PCIE_COLD_PREFILL=1` regressed `-66%` (`84` vs `237 t/s`) because a single host thread copies/converts each 3.34 MiB expert twice per staging round.
   - `--chunk 4096` allocates `1.72 GiB` of activation scratch, stealing 23 expert slots/layer (`73 -> 49/512`), AND `CpuExpertGroup::token_idx[8]` re-reads each 3.19 MiB cold expert once per 8 tokens!

## Your Task (CPU-only, design + implement + compile-check)

1. Audit `nc_engine.cu`, `nc_kernels.cu`, and `nc_gguf.cpp` in your scratch copy of `src-pre`:
   - Pinpoint every allocation that blows up with `--chunk 4096` (why did `kv+scratch` jump from `0.24 GiB` at chunk 512 to `1.72 GiB` at chunk 4096?) and whether MoE prefill can accumulate in bounded sub-chunks OR stream cold experts on GPU using a small 2-slot/4-slot double-buffered VRAM staging ring directly fed from `cudaHostRegister`'d raw mmap experts (`__ldcs uint4` or async `cudaMemcpyAsync` + our existing 7 us `k_convert_mxfp4_raw_to_ocp` GPU kernel on `copy_stream`!).
   - Notice we ALREADY have `k_convert_mxfp4_raw_to_ocp` (7 us on GPU!) and `NC_RAW_MMAP_EXPERTS=1`! If we `cudaHostRegister` the raw mmap expert ranges (bounded by safe Linux RAM margin, e.g., `NC_PIN_RAW_EXPERTS_GB` or auto up to `min(ram_total/2 - 4 GiB, ram_free - 6 GiB)`), then during prefill a GPU staging ring can pull each cold expert ONCE over PCIe via `cudaMemcpyAsync` (or a `cache_fill`-style `__ldcs uint4` kernel) straight into GPU -> `k_convert_mxfp4_raw_to_ocp` -> GPU MXFP4 GEMM over ALL tokens routed to that expert (no 8-token cap!), overlapping H2D copy of expert `i+1` on `copy_stream` with GPU compute of expert `i` on `compute_stream` (and optionally letting the CPU pool handle the low-token-count tail experts in parallel!).
2. Implement the cleanest, safest, **opt-in and default-off** first milestone as a unified git patch:
   - Guarded by explicit env var(s) (e.g. `NC_PREFILL_GPU_RING=1`, `NC_PIN_RAW_EXPERTS_GB=28`), printing a one-line `[nc]` load receipt when armed.
   - Zero behavior change when unset; exact math (same weights, same FP32 accumulation, passes `nc_unit_test`).
   - Fix or bound the chunk-scratch bloat if feasible in the same patch (or clearly separate as Patch B if large).
3. Wait to run `ninja` compile ONLY if `pgrep -f llama-server` is empty (so you don't add CPU noise during the active 5-min `chonk.cpp` GPU run); once clear, compile-check cleanly in your scratch build dir (`sm_89`). NEVER run anything on the GPU.

## Deliverables

1. `/tmp/<WORK_DIR>/wave9/strata-chonk-prefill.patch` — applies cleanly with `git apply --check` on `src-pre`.
2. `/tmp/<WORK_DIR>/wave9/strata-chonk-prefill.md` — concise architecture breakdown (scratch audit + PCIe ring design + exact env flags + expected pp512/pp2048/pp4096 ceiling + compile receipt + exact A/B bracket command for supervisor to run on GPU).

Finish with `orcherd done --result-file /tmp/<WORK_DIR>/wave9/strata-chonk-prefill.md`.

