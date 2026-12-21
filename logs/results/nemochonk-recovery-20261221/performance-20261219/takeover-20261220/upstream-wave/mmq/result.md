> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/mmq/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk upstream mmq wave — result (dispatch disp-031)

Date: 2026-12-20 (UTC). Static audit only. No GPU, builds, services, commits, pushes, or vendor/git modifications performed. All writes confined to this directory.

## Identity

| Item | Value |
|---|---|
| Audited tree | `vendor/llama.cpp-chonk`, HEAD `e5d71b5898c758d9eb3f5a1ab464c41848afb9e7` ("ggml: prefix SpacemiT vendor instructions (#31677)"), working tree DIRTY: 23 modified files (incl. `src/llama-moe-cache.cpp` +15, `src/llama-moe-cache.h` +3, `src/models/nemochonk.cpp`, `src/llama-graph.cpp`; NOT modified: `mm.cu`, `mmvq.cu`, `mmq.cu`, `mmq-few.cu`) |
| Upstream commit | `fc811bad2d1cf4ddc179b4671fb7a28e81b498ae` "CUDA: few-row MMQ for MXFP4 (#34768)", committed 2026-12-19T08:54:49Z, merged on ggml-org/llama.cpp master (verified via `gh api`) |
| Upstream PR | ggml-org/llama.cpp #35306, OPEN, head `790e6b5fb9d2118be564f976a7c5de7ae6b7380a`, base `18e1bd7e513971330432b4d0f5b217cf5237dbc1`, 1 file, +542/−8, mergeable=true (verified via `gh api`) |
| Strata primary source | `vendor/strata-nemochonk-ab/src-pre` HEAD `545158e`, 10 dirty paths, read-only inspected; contains `engine/` own sources and NO `mmq-few*` files — this wave's patch is chonk/llama.cpp-line only, zero overlap with the Strata engine |

## Finding 1 — fc811bad (MXFP4 few-row MMQ): actual path hit on sm_89

The commit adds `GGML_TYPE_MXFP4` to the few-row MMQ kernel (`ggml/src/ggml-cuda/mmq-few.cu`, +29/−8) plus test coverage in `tests/test-backend-ops/gemm.cpp` (+7/−2). It is NOT in the local tree: local `mmq-few.cu` has zero MXFP4 references and `fc811bad` is not an ancestor of local HEAD.

Current MXFP4 CUDA path in the dirty tree on sm_89 (Ada, cc=890), from `mm.cu` dispatch order:
- MUL_MAT_ID (expert FFN, `ggml_mul_mat_id_ext` in `src/llama-graph.cpp:2015`): dst shape `[N, top_k, T, 1]` (ggml.c:3560), so dispatch `ne2` = token count T. T ≤ 8 → MMVQ-MMID (`vec_dot_mxfp4_q8_1`; on Ada `get_mmvq_mmid_max_batch` returns `MMVQ_MAX_BATCH_SIZE=8` for all quant types, mmvq.cu:318-328). T > 8 → MMQ W4A8 int8-MMA (`mmq-config-ampere.cuh` MXFP4 Q8_1 cases; src1 prec forced to Q8 on non-Blackwell, mmq.cu:141). Few-row today: never (MXFP4 absent from `mmq_few_unit_size` → `min_ncols=0`, and absent from the final `min_ncols` switch).
- Dense MUL_MAT: small column counts → MMVQ; else MMQ W4A8; few-row never for MXFP4.

With the patch on sm_89 (all gates traced in local source):
- New decoder instructions that would execute: funnel-shift 32-bit load (`__funnelshift_r`), `get_int_from_table_16(q4, kvalues_mxfp4)` table lookup, E8M0 scale `ggml_cuda_e8m0_to_fp32(e) * 0.5f`, then int8 MMA (`mmq_few_mma_add`). All sm_80+ compatible; no Blackwell-only instruction in the added decoder. Dependencies (`kvalues_mxfp4`, `ggml_cuda_e8m0_to_fp32`, `block_mxfp4` 17 bytes, `get_int_from_table_16`) all exist locally. `mmq_few_id_supported` already admits MXFP4 (excludes only NVFP4/F8_E4M3). `mmq_few_use_fp4` is NVFP4-only → MXFP4 always takes the W4A8 int8-MMA variant, valid on Ada.
- New eligibility window: dense MUL_MAT 3–24 columns (`min_ncols` switch adds `MXFP4 → 3`, tuned by upstream on RTX 5090, NOT Ada); MUL_MAT_ID T in [9, 24] (`min_ncols = get_mmvq_mmid_max_batch+1 = 9` on Ada; max = `MMQ_FEW_MAX_NCG*MMQ_FEW_NCOLS` = 3×8 = 24). The patch's Blackwell W4A4 cap (`max_ncols=16`) does not apply on sm_89.
- Also contains a shared alignment fix: `x_alignment` now uses `mmq_few_unit_size(type)` instead of `ggml_type_size(type)` (stricter 4-byte gate for some unaligned types; for MXFP4 default ncg/nmt the row is 16-byte aligned either way, so MXFP4 gating is unchanged by this hunk).

Reachability verdict against our exact benchmark shapes (gpu-quick README: pp2048 chunk 128/256, tg384 decode, serving recipe `-c 6144 -b 4096 -ub 4096`):
- Decode T=1 → stays MMVQ-MMID. Patch-neutral.
- Prefill chunks T=128/256 → T > 24 → stays MMQ W4A8. Patch-neutral.
- The changed instructions execute ONLY for small-batch shapes: MoE ubatches with T in 9–24 tokens (short prompts, small `-ub`, tail chunks, concurrent small batches) and dense matmuls with 3–24 columns. None of the measured Wave-10 shapes fall in this window.
- Conclusion per the NEXT-PLAN reachability rule: the patch is real and applicable, but expected impact on the current benchmark shapes is none; it targets small-batch/agentic shapes. Upstream's `min_ncols=3` crossover was tuned on Blackwell; the sm_89 crossover is unverified and would need local re-tuning before any adoption.

## Finding 2 — PR #35306 (Tier-2 host-RAM MoE cache): audited, NOT staged

- Host-side subsystem in `src/llama-moe-cache.cpp` only (+542/−8): opt-in `LLAMA_MOE_RAM_CACHE_MIB` Tier-2 block cache, `LLAMA_MOE_RAM_CACHE_PINNED` CUDA_Host zero-copy DMA via `ggml_backend_tensor_set_async`, `MADV_HUGEPAGE` pre-fault, `LLAMA_MOE_RAM_CACHE_BLOCK_KIB`/`_POLICY`/`_HALFLIFE` (Decayed-CRF admission), 256 KiB blocks <16 GiB. Verified in the fetched diff.
- Not an MXFP4 kernel path: it changes where expert weights reside and how misses are filled, not the matmul kernel.
- Local overlap: the dirty tree's own `llama-moe-cache.cpp` changes are a different mechanism (opt-in `LLAMA_NEMOCHONK_MOE_PREFETCH` + `can_prefetch()` gating device lookups with side-stream fills). PR 35306 sits in the same miss/fill path as the local `NC_PIN_EXPERTS_GB=8` / `NC_PREFILL_DIRECT_PIN=1` pinned-arena work; the standing review guidance (upstream-20261220/chonk.md, NEXT-PLAN) is explicit: semantic overlap review first, mine ideas only, do not port wholesale — a straight port risks recreating pinned host arenas that OMNI-V4 raw mmap deliberately eliminates.
- `git apply --check` passes (rc=0, one hunk at +7 line offset) because the PR is additive, but clean apply ≠ semantic compatibility with the dirty chonk MoE path. Verdict: no stage; any adoption requires a design-level, default-off, RAM-gated port plus the mandatory quality gate.

## Staged artifact (smallest relevant single optimization patch)

`fc811bad-mmq-few.cu.patch` — the mmq-few.cu portion of `fc811bad` only (29 insertions, 8 deletions, 1 file). The gemm.cpp test hunks are excluded (test coverage, not an optimization); full commit diff preserved in `fc811bad-full.diff` if the test coverage is wanted later.

- sha256 `b9381411bbdd8b98dc0a3c5ecf8c3a537e12b942556cb28d938fc52b025d6339` (patch), `ee224778bc9b2df4e2909bc054d69044a00781ebf50275fff644b44a29cb93d2` (full commit diff), `ca0a29c65e116fbaa0b2c1713f33fdfcdca7293fde05943b79bff6c0f808549f` (PR 35306 diff).
- `git apply --stat` receipt: `ggml/src/ggml-cuda/mmq-few.cu | 37 +++++++-------`, 1 file changed, 29 insertions(+), 8 deletions(-).
- `git apply --check --verbose` receipt against the dirty `vendor/llama.cpp-chonk` working tree (read-only, run from repo root): `Checking patch ggml/src/ggml-cuda/mmq-few.cu...` rc=0 (clean).
- PR 35306 `git apply --check --verbose` receipt (evidence for Finding 2): `Checking patch src/llama-moe-cache.cpp... Hunk #8 succeeded at 3411 (offset 7 lines).` rc=0.

## Test plan (no build/GPU authorized in this dispatch; for a separately approved window)

1. Compile gate: sm_89 build with the patch; confirm the `mmq_few_unit_size_of<GGML_TYPE_MXFP4>` / decoder template instantiations compile (all type traits exist locally).
2. Reachability instrumentation first (per NEXT-PLAN): log which kernel fires per MUL_MAT/MUL_MAT_ID shape on the exact NemoChonk GGUF; confirm whether any real workload lands in the 3–24 dense / 9–24 MoE-token window before spending GPU time. Expected: current pp2048-chunk-128/256 and batch-1 decode shapes do NOT hit it.
3. If a hitting shape is found: A/B few-row vs MMQ W4A8 on sm_89 with adjacent control–candidate–control runs; re-tune `min_ncols` for Ada (upstream value tuned on RTX 5090).
4. Mandatory quality gate before any promotion: teacher-forced top-1/KLD candidate vs reference on identical token ids plus noise-floor rerun (this patch changes which kernel computes matmuls in its window; bit-exactness is not claimed upstream). Record under `logs/results/<name>-<date>/` per repo rules.
5. Optional: add the excluded gemm.cpp MXFP4 few-row test cases from `fc811bad-full.diff` when a build window exists.

## Not run / remaining risks

- No build, no GPU, no runtime verification; all reachability conclusions are static source traces of the dirty tree.
- Whether chonk's MoE-cache graph rewrites (`build_lookup`, slots path in `llama-graph.cpp:2014-2016`) alter effective T per matmul was not traced end-to-end; instrumentation (step 2) covers this.
- PR 35306 semantic compatibility with `NC_RAW_MMAP_EXPERTS=1` / pinned-arena direct reads unverified beyond the overlap noted above.

## Constraints compliance

Writes only under `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/mmq/` (this file, `fc811bad-mmq-few.cu.patch`, `fc811bad-mmq-few.patch` [raw API hunks], `fc811bad-full.diff`, `pr35306-full.diff`). Vendor trees and git state untouched (all vendor commands read-only: `git status`, `git diff`, `git log`, `git apply --check/--stat`). No GPU, builds, services, public writes, commits, or additional workers. Upstream verified via `gh api` only.
