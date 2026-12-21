> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/llama-cherrypicks/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Upstream `ggml-org/llama.cpp` CUDA/NemoChonk Cherry-Picks for `chonk.cpp v1.2.2`

Prepared against `.local/nemochonk-recovery/replay-20261221/llama` (`chonk.cpp v1.2.2`, which already has `chonk-pin.patch` applied) stacked on top of `tiny.patch` (`#35314` `mm-small-k`, `ggml/` hunks).

All 6 raw upstream commit patches are saved unmodified under `raw/`.
All 6 ordered patches (`01-*.patch` through `06-*.patch`) are verified to apply sequentially with **`patch --batch -p1 -F 0`** (0 offset, 0 fuzz, 0 rejects) on a clean copy of `replay-20261221/llama` + `tiny.patch` (`ggml/` hunks).

> **Note:** No builds, GPU runs, or edits to `replay-20261221/llama` were performed. These patches are syntax- and symbol-verified against `v1.2.2` source only.

## Patch Matrix

| # | Patch File | Upstream SHA | PR # | Title / RTX 4070 (`sm_89`) Effect | Apply Status | Interaction with `tiny.patch` / `chonk.cpp v1.2.2` |
|---|---|---|---|---|---|---|
| 01 | `01-mmq-few-row-mxfp4.patch` | `fc811bad` | #34768 | **CUDA: few-row MMQ for MXFP4.** Enables int8 MMA few-row MMQ (`min_ncols = 3`, up to 24 cols) for `GGML_TYPE_MXFP4` weights during small-batch decode / spec verification. Fixes `x_alignment` to use `mmq_few_unit_size()`. | **Adapted** (test hunk stripped) | **Zero overlap with `tiny.patch`** (`tiny.patch` touches `mm-small-k.{cu,cuh}` and `mm.cu`; `01` touches only `mmq-few.cu`). Stripped `tests/test-backend-ops/gemm.cpp` because `v1.2.2` uses monolithic `tests/test-backend-ops.cpp`. All required symbols exist (`quantize-types.cuh:72`, `kvalues_mxfp4` in `ggml-common.h:1159`, `ggml_cuda_e8m0_to_fp32` in `common-float.cuh:5`, `blackwell_mma_available` in `common-arch.cuh:112`). |
| 02 | `02-fa-group-q-heads.patch` | `d2413cef` | #33995 | **CUDA: group Q heads for indexed bias in MMA FA kernel.** Enables grouped Q heads (`64`-col tiles on `sm_89`, `cp.async` bias-bin staging, `fastmodulo` wrap for padded Q heads/sinks). | **Adapted** (test hunk stripped, re-anchored) | Stripped `tests/test-backend-ops/attention.cpp` (missing directory in `v1.2.2`). Re-anchored line offsets in `fattn-mma-f16.cuh` (`-5`) and `fattn.cu` (`-99`). Required helpers exist (`ggml_flash_attn_ext_bias_is_indexed`, `cp_async_available`, `cp_async_cg_16`, `init_fastdiv_values`, `fastmodulo`). **NemoChonk relevance note:** `src/models/nemochonk.cpp` does not use indexed attention bias, so this is a general CUDA FA optimization (no expected NemoChonk speedup). |
| 03 | `03-rms-norm-launch-bounds.patch` | `f8de6578` | #34667 | **CUDA: add `__launch_bounds__(block_size, 1)` to all 6 norm kernels** (`norm_f32`, `group_norm_f32`, `rms_norm_f32`, `rms_norm_back_f32`, `l2_norm_f32`, `l2_clip_f32`). Caps register pressure and keeps SM occupancy predictable on `sm_89` (originally fixed `sm_50` launch failure). | **Clean** | Identical to raw patch (0 offset, 0 fuzz). Touches only `ggml/src/ggml-cuda/norm.cu`. |
| 04 | `04-nemochonk-recurrent-rollback.patch` | `67c5ad3d` | #35206 | **models: enable NemoChonk recurrent replay rollback.** Adds `LLM_ARCH_NEMOCHONK` to `cparams.rs_replay` and adds `n_steps = ssm_householder_count` handling in `llama-graph`, `llama-memory-recurrent`, `delta-net-base`, and `test-llama-archs`. | **Adapted** (**compile-fix**, re-anchored) | **CRITICAL:** Stripped `src/llama-arch.cpp` because `chonk.cpp v1.2.2` **already has** `case LLM_ARCH_NEMOCHONK: // compact GDP only, checked at context creation` at `src/llama-arch.cpp:1563`; applying the raw patch creates a duplicate `case` compile error (and `patch` did not flag it because it fell outside hunk context). Also note: `v1.2.2` native compact GDP (`ssm_gdp_compact_state`, `src/models/nemochonk.cpp:436-464`) uses F32 snapshot planes and does **not** call `build_recurrent_attn_replay`. Moreover, `src/llama-context.cpp:196` in `v1.2.2` still clamps `n_rs_seq = 0` for `padded_nemo` (`!hparams.ssm_gdp_compact_state`). On compact GDP, this patch is orthogonal; it only activates for padded fallback if that clamp is lifted. |
| 05 | `05-moe-cache-warmup.patch` | `cf11ccf4` | #35301 | **Add MoE Cache Warmup.** Populates non-borrowed MoE cache groups front-to-back during `sched_reserve()` (enabled by default; disable with `LLAMA_MOE_CACHE_WARMUP=0`). Aims to improve cold-request TTFT. | **Adapted** (re-anchored to `v1.2.2`, 0 fuzz) | Raw patch required `fuzz 1` in `src/llama-context.cpp` (`v1.2.2` uses `moe_borrow_budget(...)`) and `fuzz 2` in `src/llama-moe-cache.cpp` (`#ifdef GGML_USE_CUDA` include block and `if (json_stats)` at top of `log_stats()`), with offsets up to `+944`. All referenced APIs exist in `v1.2.2` (`reader`, `pins.has(w)`, `read_upload`, `uploads`, `g.lru.*`, `g.dev.host_newer`, `is_borrowed`, `ggml_time_us`). `g.layers` stores only physical layers (`phys_il == il`), and virtual loop layers alias `slot_map`, so warming `g.layers` is safe without double-inserting. Bulk prefill (`begin_prefill`/`end_prefill`) calls `invalidate_range`, safely detaching warmed slots if overwritten. **Watch-out:** `chonk-pin.patch` is already applied at lines ~1782-1898 (non-overlapping), but `partial-pin-split-group.patch` (not present in `replay-20261221/`) may also touch `src/llama-moe-cache.cpp` — verify interaction before stacking. Also benchmark cold TTFT vs load time and `chonk.cpp` bulk prefill. |
| 06 | `06-mmproj-vram-moe-cache-fit.patch` | `d106dbe7` | #35356 | **server: allocate VRAM for mmproj with `--moe-cache-fit` and `--fit off`.** Adds measured mmproj memory to `fit_params_target` when `params_base.moe_cache_fit` is set so `--moe-cache-fit` reserves VRAM for mmproj. | **Clean** (re-anchored) | Raw patch applies cleanly with `-57` line offset (0 fuzz); re-anchored here to `0` offset in `tools/server/server-context.cpp:1333`. Verified `params_base.moe_cache_fit` and `common_moe_cache_fit` exist in `v1.2.2` (`common/common.cpp:1247` clears `moe_cache_fit = false` after first load, preventing double-add on resume). |

## Note on `tiny.patch` (`223a76a1`, `#35314`)

`tiny.patch` in `.local/nemochonk-recovery/replay-20261221/tiny.patch` includes a `tests/test-backend-ops/gemm.cpp` hunk, which does not exist in `v1.2.2` (monolithic `tests/test-backend-ops.cpp`). Apply only its `ggml/` hunks (`mm-small-k.cu`, `mm-small-k.cuh`, `mm.cu`) before `01`–`06`. There is **no** overlap between `tiny.patch` and `01-mmq-few-row-mxfp4.patch` (or any other patch in `01`–`06`).

## Exact Apply Order

From a clean copy of `.local/nemochonk-recovery/replay-20261221/llama` (with `tiny.patch`'s `ggml/` hunks already applied):

```bash
TARGET=/path/to/chonk-v1.2.2-work
PATCHES=.local/nemochonk-recovery/replay-20261221/llama-cherrypicks

for p in \
  01-mmq-few-row-mxfp4.patch \
  02-fa-group-q-heads.patch \
  03-rms-norm-launch-bounds.patch \
  04-nemochonk-recurrent-rollback.patch \
  05-moe-cache-warmup.patch \
  06-mmproj-vram-moe-cache-fit.patch
do
  patch --batch -p1 -F 0 -d "$TARGET" < "$PATCHES/$p"
done
```

Note: If skipping `02` (no indexed bias in NemoChonk) or `04` (compact GDP already supported; patch targets padded fallback) or evaluating `05` separately (enabled by default; interacts with `src/llama-moe-cache.cpp`), the remaining patches are mutually independent and each applies with `-F 0` except `04` and `05` both touch `src/llama-context.cpp` at non-overlapping regions (line ~201 vs line ~1117).
