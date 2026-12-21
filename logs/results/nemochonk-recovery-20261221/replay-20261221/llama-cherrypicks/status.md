> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/llama-cherrypicks/status.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Status: Upstream `ggml-org/llama.cpp` CUDA/NemoChonk Cherry-Picks

- **Outcome:** Complete (patches fetched, adapted, verified with `-F 0` stacked dry-run/apply in `/tmp/`, temp dir removed).
- **Output directory:** `.local/nemochonk-recovery/replay-20261221/llama-cherrypicks/`
  - Raw patches: `raw/01-fc811bad-pr34768-mmq-few-row-mxfp4.patch` through `raw/06-d106dbe7-pr35356-mmproj-vram-moe-cache-fit.patch`
  - Clean ordered patches: `01-mmq-few-row-mxfp4.patch` through `06-mmproj-vram-moe-cache-fit.patch`
  - Documentation: `README.md`

## Key Findings
1. **Zero overlap with `tiny.patch` (`#35314`):** `01-mmq-few-row-mxfp4.patch` (`#34768`) touches only `mmq-few.cu`, not `mm.cu`. Stripped `tests/test-backend-ops/gemm.cpp` (missing directory in `v1.2.2`). Note: `tiny.patch` itself also contains a `tests/test-backend-ops/gemm.cpp` hunk that must be skipped on `v1.2.2`.
2. **Critical compile-fix in `04` (`#35206`):** `chonk.cpp v1.2.2` already has `case LLM_ARCH_NEMOCHONK:` in `src/llama-arch.cpp:1563`. The raw patch silently inserted a duplicate `case` (outside hunk context). Stripped `src/llama-arch.cpp` from `04-nemochonk-recurrent-rollback.patch`. Also note `v1.2.2` compact GDP (`ssm_gdp_compact_state`) does not use `build_recurrent_attn_replay`, and `src/llama-context.cpp:196` still clamps `n_rs_seq = 0` for `padded_nemo`.
3. **Adapted `05` (`#35301` MoE Cache Warmup):** Re-anchored to `v1.2.2` with 0 fuzz / 0 offset (raw had fuzz 1–2 and offsets up to +944 due to `moe_borrow_budget`, `#ifdef GGML_USE_CUDA` includes, and `json_stats`). Verified `phys_il` aliasing and `bulk` prefill `invalidate_range` compatibility; `chonk-pin.patch` is non-overlapping. `partial-pin-split-group.patch` was not present in `replay-20261221/`, so check `src/llama-moe-cache.cpp` before stacking it with `05`. Enabled by default (`LLAMA_MOE_CACHE_WARMUP=0` disables).
4. **`02` (`#33995`) NemoChonk note:** `src/models/nemochonk.cpp` does not use indexed attention bias; `02` applies cleanly (test hunk stripped, re-anchored) as a general CUDA FA optimization.
5. **`03` (`#34667`) and `06` (`#35356`):** Clean (`06` re-anchored `-57` -> `0` offset). Verified `moe_cache_fit` exists in `v1.2.2` and clears after first load.

## Verification
- Verified sequential `patch --batch --dry-run -p1 -F 0` and `patch --batch -p1 -F 0` for `tiny.patch` (`ggml/` hunks) + `01`..`06` on a clean temporary copy of the 16 touched files in `/tmp/cherrypick-verify.*` (cleaned up on exit). All passed with 0 offset, 0 fuzz, 0 rejects, 0 `.orig` files.
- Verified zero duplicate `case LLM_ARCH_NEMOCHONK` in `src/llama-arch.cpp`.
- Did not touch `.local/nemochonk-recovery/replay-20261221/llama`, `vendor/`, or any tracked repo files.

## Not Run / Risks
- No compilation or GPU runtime benchmarks run (per guardrails).
- Validate compilation of `01` (`mmq-few.cu` MXFP4) and `05` (warmup timing vs bulk prefill on RTX 4070 `sm_89`), and check `05` vs `partial-pin-split-group.patch` when stacking.
