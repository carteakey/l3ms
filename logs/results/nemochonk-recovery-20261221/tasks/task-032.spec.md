> Sanitized archive of `.local/nemochonk-recovery/tasks/task-032.spec.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Seat nemopin, wave 9: Port chonk.cpp's 100% pinned host + overlapped GPU decode miss fetch to strata-nemochonk (CPU-only, NO GPU)

Repo: `<L3MS_ROOT>`.
Base tree (READ-ONLY — make your own scratch copy/worktree of `vendor/strata-nemochonk-ab/src-pre`; NEVER edit `src-pre` in place and NEVER run anything on the GPU).

## Context (Breakthrough Measurement)
`chonk.cpp` (`vendor/llama.cpp-chonk`) just jumped from `29.5 -> 49.33 t/s` steady decode (`46.48 t/s` COLD q0!) and `854.8 t/s` pp4096 when switching to `--load-mode none` (100% pinned `CUDA_Host` memory) on ONLY `4,608 MiB` MoE cache with ZERO `.eprof` calibration.
Why:
1. `vendor/llama.cpp-chonk/ggml/src/ggml-cuda/internal-ops.cu:491-646` (`cache_fill`) uses `__ldcs uint4` streaming loads on a non-blocking side stream to pull missing raw 17-byte GGUF MXFP4 experts straight from pinned host RAM over PCIe.
2. `vendor/llama.cpp-chonk/src/models/nemochonk.cpp:265` (`LLAMA_NEMOCHONK_MOE_PREFETCH=1`) starts the PCIe fetch right after the router, overlapping the transfer with the GDP mixer + shared FFN!
3. Look at `strata-nemochonk` (`vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk/nc_engine.cu:5423..5509`):
   - `queue_moe_router` ALREADY runs before `run_gdp_mixer`!
   - We ALREADY have `NC_RAW_MMAP_EXPERTS=1` and the 7 us GPU kernel `k_convert_mxfp4_raw_to_ocp`!
   - Yet today on a `T=1` cache miss, `strata-nemochonk` runs the missed expert on CPU AVX2 AFTER the router instead of overlapping a direct pinned PCIe fetch + 7 us GPU convert + GPU GEMV during `run_gdp_mixer` + shared FFN!

## Task
1. Inspect `nc_engine.cu` (`queue_moe_router`, `run_gdp_mixer`, `sync_and_dispatch_moe`, `raw_mmap_experts`, `copy_stream`) and `vendor/llama.cpp-chonk/ggml/src/ggml-cuda/internal-ops.cu:491-646`.
2. Design and implement an **opt-in, default-off** unified patch:
   - `NC_PIN_EXPERTS_GB=<N>` (0 = off): `cudaHostRegister`s raw mmap expert tensors in-place (or `cudaHostAlloc` if requested via `NC_PIN_MODE=alloc`, respecting safe Linux RAM floor) and prints a `[nc] pin_experts: ...` receipt.
   - `NC_DECODE_GPU_MISS_OVERLAP=1` (0 = off): for `T <= 6` decode misses (or up to `NC_DECODE_GPU_MISS_MAX` misses/layer, e.g., 2-4, letting CPU AVX2 handle any overflow in parallel!), kicks off async raw H2D (`cudaMemcpyAsync` or `__ldcs uint4` kernel) + `k_convert_mxfp4_raw_to_ocp` into transient decode-miss VRAM slots on `copy_stream` IMMEDIATELY after `queue_moe_router`, so the PCIe transfer overlaps completely with `run_gdp_mixer` + shared FFN, then executes on GPU Tensor/CUDA cores!
   - Exact math (zero approximation, preserves CUDA graph compatibility when disabled, safe interaction with `NC_DEVICE_ROUTE`).
3. Wait until `pgrep -f 'llama-server|llama-perplexity'` is empty before running `ninja` compile-check in your scratch build dir (`sm_89`). NEVER touch the GPU.

## Deliverables
1. `/tmp/<WORK_DIR>/wave9/strata-decode-prefetch.patch` (`git apply --check` clean against `src-pre`).
2. `/tmp/<WORK_DIR>/wave9/strata-decode-prefetch.md` (architecture, overlap timing math on RTX 4070 PCIe 4.0 x16 ~25 GB/s vs mixer latency, exact env flags, compile receipt, and A/B test command).

Finish with `orcherd done --result-file /tmp/<WORK_DIR>/wave9/strata-decode-prefetch.md`.

