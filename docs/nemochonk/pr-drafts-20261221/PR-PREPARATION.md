> Sanitized archive of `.local/nemochonk-recovery/upstream-prs-20261221/PR-PREPARATION.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Upstream PR preparation — historical preparation note

> **Superseded by [STATUS.md](STATUS.md) at 2026-12-21 20:48 UTC.** The sparse release-provisioning, combined-rerun, and metadata follow-ups below are now complete. Exact-v2.0 compilation, GPU/runtime validation, remote CI, and partial-pin B1/B2 remain open. This older note is retained for preparation history; use STATUS.md for current state.

Original update: 2026-12-21 19:06:05 UTC. See [STATUS.md](STATUS.md) for the full serving, evidence, review, and publication state.

## Current publication gate

No commit, push, fork, external PR, or external comment has been created. Confirm the exact publication scope with the user before external actions. Copying documentation into the L3MS working tree does not publish the PR source or create an external PR.

## 1. Sparse NemoChonk attention backport

- Target: `V3sr/chonk.cpp`, branch `draft/nemochonk-sparse-fattn`, base `a3f5383dd20c9eb6da1125e4cc2c0305097c5616`.
- Current patch: `chonk-upstream/patches/nemochonk-sparse-fattn.patch`, SHA-256 `3f0ad35bb9148786c13787897559a0ffa96b9cd20de8777c6e2b6277cc573fe0`.
- This supersedes the older v1.2.2/MegaChonk patch `09002cd67cac23186af3db31d3cd07219701471ab305b79f7502d1ac08358834` for the v2.0 draft.
- `ggml-org/llama.cpp#35176` remains open. Describe this as a backport and do not open a duplicate ggml-org PR.
- `PR-BODY.md` is corrected. It states the unwired `n_kv_max` cap, existing `kq_mask`, defensive `kv_rows` change, logged metric `Same top p`, and partial-24 test configuration. It omits held throughput claims.
- Independent review confirmed the C++ semantics. Code and CI follow-ups remain: release-job pinned-base provisioning, combined-rerun fast-path handling, and metadata cleanup.
- Exact-v2.0 compilation and runtime validation remain unrun. Fake-CMake checks are patch-logic checks only.

## 2. Partial CUDA_Host pinning

- Current patch: `partial-pin-reviewfix.patch`, SHA-256 `594c1a32bf95d1d756c613ec29d58a8f39c302b475d2d8de55faaa26dbd60374`.
- Independent review verified the expert-only exemption, missing-weight fallback, allocation/revert mechanics, scale ordering, and group-stat alignment.
- **B1 double RAM budgeting is confirmed and unfixed.** Resolve it or explicitly accept it before even an explicit blocked draft.
- **B2 this exact SHA has never been built or run.** The partial tree holds the older rebase. No exact-patch compile, KLD, or performance evidence exists.
- Prefetch, override ordering, fit/failure paths, and mixed-group prefill streaming also remain open.
- The patch applies cleanly to `llama-v122-base` at `80ca635` and fails on the checked v2.0 trees.
- V3sr PR #10 is related low-RAM work. Explain the distinction rather than duplicating it.

## Do not submit as ready

- `borrow-from-megachonk.patch`: held for realloc invalidation, margin, split-graph semantics, Issue #9, and long-session soak concerns.
- Strata `dslot-evict-fix.patch`: the local experimental path is absent from checked upstream heads, so there is no valid upstream PR as written.
- Strata `w2-blk8-sparse.patch`: live decode is inconclusive and existing Niko PRs #10438 and #10604 overlap. Do not open a competing PR.

## Evidence rules

- Record exact base commits, patch SHA-256, build command, hardware/backend, model, and every unrun gate.
- Label CPU-only checks and fake-CMake checks. Do not present them as compilation or GPU validation.
- Use real 4K/22K/128K runs for runtime claims. Do not use fit projections as sparse-attention evidence.
- Use the logged metric `Same top p`. Disclose pin mode, reserve, direct-I/O setting, sampler, and cache state.
- Keep weights, build products, private prompts, credentials, and private logs out of the diff.
- Follow `chonk-upstream/.github/CONTRIBUTING.md`: one focused change, a reproducer, exact patch order, tested platforms, and repeatable checks.

## Next actions

1. Apply the sparse CI and rerun follow-ups, then rerun targeted tests.
2. Resolve or explicitly accept partial-pin B1 before drafting its body. Keep all other blockers explicit.
3. Clean only disposable artifacts after evidence preservation is complete.
4. Confirm publication scope before fork/push/open actions.
