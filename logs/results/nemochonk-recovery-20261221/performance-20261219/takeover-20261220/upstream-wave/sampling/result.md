> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/sampling/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk upstream sampling fix port — result

Date: 2026-12-20
Dispatch: `disp-006` (from super)
Upstream commit: `e431c81d2f0511be67e7a0a445da10421847c8aa` (Niko1221/Strata PR #10138, cherry-picked from `081ea304f533a239ade22c5b2d68012bd573c552`)
Verified via `gh api repos/Niko1221/Strata/commits/e431c81d2f05` at 2026-12-20 ~14:40 UTC.

## Scope

Port the top-k sampling fix from upstream `e431c81d2f05` against the **dirty** local Strata OMNI-V4 source at `vendor/strata-nemochonk-ab/src-pre` (HEAD `545158e`, 10 modified files). The local tree has diverged from upstream — the patch was adapted to local context, not blindly cherry-picked.

### Two bugs separated

**Bug A — correctness (top-k truncation missing from fused GPU sample path):**
`NcEngine::forward_and_sample` called `nc_filter_logits_f32` without passing `top_k`. When `top_p < 1.0` or `top_k > 0` (and `temp > 0`), the GPU candidate filter applied only the min_p cut, silently ignoring top-k truncation. Up to MAX_CAND=1024 candidates could be returned where top_k intended far fewer.

**Bug B — MTP speed (CPU full-vocab sampling in `step_mtp_impl`):**
Two fallback blocks in `step_mtp_impl` used `forward_tokens(..., need_logits=true, &lg, ...)` + CPU `nc_sample_logits` instead of the fused GPU `forward_and_sample`. This caused a full-vocab D2H transfer plus host-side sampling per token — a speed problem, not a correctness problem (CPU `nc_sampling_dist` correctly applies top_k).

### Does the greedy path benefit?

**No.** Greedy decoding (`temp <= 0`) delegates to `forward_tokens(..., need_logits=false, ..., out_id, ...)` which uses `nc_argmax_f32` directly on GPU. It never touches `nc_filter_logits_f32`. Teacher-forced top-1/KLD quality gates (greedy) are unaffected by Bug A. Only sampled decoding with `top_k > 0` was silently wrong.

## Files changed (4)

| File | Change | Bug |
|---|---|---|
| `engine/src/nemochonk/nc_kernels.cuh` | Add `int top_k = 0` default param to `nc_filter_logits_f32` declaration | A |
| `engine/src/nemochonk/nc_kernels.cu` | Add `k_logit_hist_topk_f32` + `k_hist_resolve_cut_f32` kernels; rework `k_filter_logits_f32` to take `d_cut_val`+`add_off`; add histogram top-k path to `nc_filter_logits_f32` host function | A |
| `engine/src/nemochonk/nc_engine.cu` | Pass `top_k` at the `nc_filter_logits_f32` call in `forward_and_sample` (line ~5243); replace 2 CPU-sampling blocks in `step_mtp_impl` with `forward_and_sample` calls (lines ~5640, ~5677) | A + B |
| `engine/src/nemochonk/nc_unit_test.cpp` | Add `test_gpu_topk_histogram_filter` (50 lines) + wire into `main()` | A (test) |

### Local adaptation notes

- Local `forward_and_sample` uses `int32_t cnt = 0; cudaMemcpyAsync(&cnt, ...)` (stack) instead of upstream's `gl.h_cand_cnt` — the call-site fix is a one-argument addition, no structural change needed.
- Local `step_mtp_impl` block conditions differ slightly from upstream (`(!impl_->mtp.loaded || req_depth <= 0) && !have_lookup` vs upstream's `!hist_ok || (...)`); the CPU-sampling pattern inside is identical and was replaced in both places.
- Buffer allocations verified sufficient for the histogram reuse trick: `d_argmax_val` = 64 floats (needs ≥2 for `d_max_val[1]` cut), `d_cand_id` = 1088 int32 (needs ≥256 for histogram). Both satisfied.
- Existing `test_gpu_sampling` call to `nc_filter_logits_f32` (line ~1680) uses the old signature; the default `top_k = 0` parameter keeps it compiling unchanged.

## Deliverables

| File | SHA256 |
|---|---|
| `nemochonk-topk-sampling-fix.patch` | `6d3e5db062523c33bb8b53bd9dcff756386244391dac22cae9d1d69bca5273d7` |
| `git-apply-check-receipt.txt` | see file |
| `hashes.txt` | see file |
| `priv-copy/` | private file copies (`.orig` = dirty baseline, `.new` = patched) |

## git apply --check receipt

```
Checking patch engine/src/nemochonk/nc_kernels.cuh...
Checking patch engine/src/nemochonk/nc_kernels.cu...
Checking patch engine/src/nemochonk/nc_engine.cu...
Checking patch engine/src/nemochonk/nc_unit_test.cpp...
rc=0
```

Run from `vendor/strata-nemochonk-ab/src-pre` against the dirty tree (HEAD `545158e`, 10 modified files). All four files apply cleanly.

## Test plan (not executed — no GPU/builds authorized)

1. **Build** the engine + unit test binary from the patched tree.
2. **Run** `nc_unit_test` — new `test_gpu_topk_histogram_filter` must PASS: with `min_p=0.0, top_k=0` the candidate count must exceed MAX_CAND=1024 (overflow without top-k); with `top_k=20` it must stay in [20, 1024] and the top-20 candidate IDs must match expected.
3. **Sampled decode A/B**: run the same prompt with `top_k=40, temp=0.7` before/after the patch. Pre-patch: top-k silently ignored (candidate pool up to 1024). Post-patch: candidate pool truncated to ~40. Token outputs will diverge — this is the correctness fix manifesting.
4. **Greedy parity**: teacher-forced top-1/KLD on the same GGUF must be byte-identical pre/post patch (greedy path untouched).
5. **MTP speed**: with MTP/draft loaded and sampling enabled, measure decode t/s pre/post. Post-patch should eliminate the per-token full-vocab D2H + CPU sample in the `step_mtp_impl` fallback.

## Constraints honored

- No GPU, no builds, no services, no public writes, no commits, no additional workers.
- Vendor directory and git state untouched — all work done on private copies under `.local/.../upstream-wave/sampling/priv-copy/`.
- Patch verified with `git apply --check` only (no actual apply).
