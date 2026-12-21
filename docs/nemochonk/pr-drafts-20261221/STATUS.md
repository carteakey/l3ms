> Sanitized archive of `.local/nemochonk-recovery/upstream-prs-20261221/STATUS.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Upstream PR draft state — 2026-12-21 20:48:00 UTC

## Serving state

Prior readings from 2026-12-21 19:06 UTC (not re-checked during this follow-up pass; GPU and `llama-swap.service` were untouched):

- `llama-swap.service` is `active`; `maintenance/l3ms-ctl.sh health` returns `OK`.
- The resident server is `nemochonk-95b-a7b`, not the vision peer. Its command confirms `-c 131072 -b 4096 -ub 512 --cache-ram 0` and forced partial 24/28 pinning.
- Last GPU reading: 11,409 MiB used, 517 MiB free, 0% utility at the instant of the check.
- `nemochonk-95b-a7b-vision` is deployed at 131,072 tokens and passed isolated and live qualification. It is not the currently resident profile.
- Vision evidence: `logs/results/nemochonk-vision-128k-20261221/README.md`.
- No router stop is needed or planned for the current local PR-draft work.

## Upstream target and duplicate check

- Target: `V3sr/chonk.cpp`, local branch `draft/nemochonk-sparse-fattn`.
- Base: `origin/main` at `a3f5383dd20c9eb6da1125e4cc2c0305097c5616` (`a3f5383`).
- `ggml-org/llama.cpp#35176` is still `OPEN`, last checked at 2026-12-21 18:53 UTC. Do not open a duplicate ggml-org PR.
- The only open `V3sr/chonk.cpp` PR found is #10, `low-ram: run models that are larger than RAM (--pin-experts, --disk-stream)`.
- No matching V3sr sparse-attention or partial-pin PR was found in the search performed.
- No `carteakey/chonk.cpp` fork exists. `carteakey/megachonk` and `carteakey/adastrata` are independent repositories, not forks of V3sr/chonk.cpp.
- GitHub CLI is authenticated as `carteakey` with `repo` and `workflow` scopes.

## Sparse-attention draft

Current uncommitted files in `chonk-upstream/`:

- Modified: `.github/workflows/ci-preflight.yml`, `.github/workflows/release-binaries.yml`, `README.md`, `docs/LINUX.md`, `docs/V2_RELEASE_ROADMAP.md`, `scripts/build_linux_cuda.sh`, `tests/test_build_linux_cuda.py`, `tests/test_release_kit.py`.
- New: `patches/nemochonk-sparse-fattn.patch`, `tests/test_nemochonk_sparse_fattn.py`.
- Current `chonk-upstream/` diff stat (tracked files): 8 files changed, 257 insertions(+), 12 deletions(-).
- Rebased patch SHA-256: `3f0ad35bb9148786c13787897559a0ffa96b9cd20de8777c6e2b6277cc573fe0`.
- Pinned llama.cpp base: `80ca635e13fe0baadbb82861e5937b0400ce7ba2`.
- Consolidated engine base: `2f2ac13f27b785c79689b4f5bd628d173b51230e`.

Review follow-ups completed in this pass:

- **Release workflow pinned-base provisioning:** `.github/workflows/release-binaries.yml` `resolve-config` now fetches `${LLAMA_CPP_BASE_SHA}` into `llama_src` and exports `CHONK_LLAMA_SRC: ${{ github.workspace }}/llama_src` for the `Run CPU-only test suite` step, matching `ci-preflight.yml`. Covered by `tests/test_nemochonk_sparse_fattn.py::test_release_workflow_resolve_config_provides_the_pinned_repo`.
- **Combined-rerun fast-path guard:** `scripts/build_linux_cuda.sh` adds `is_v2_0_and_sparse_applied()`, which reverses `nemochonk-sparse-fattn.patch` in an isolated temp copy of its touched files and reverse-checks `chonk-v2.0.patch` in full across the temp copy (`--include`) and `SRC_DIR` (`--exclude`). Clean combined reruns succeed idempotently; only-sparse or incomplete combined trees fail loudly with an actionable error. Missing `chonk-v2.0.patch` also fails cleanly. Covered by `tests/test_build_linux_cuda.py::test_v2_0_rerun_guard_accepts_combined_and_rejects_sparse_only` (using fake cmake/nvcc; not a compile).
- **Bundle metadata cleanup:** `.github/workflows/release-binaries.yml` no longer hardcodes `nemochonk_sparse_fattn_sha256` in Linux or Windows `BUNDLE_INFO.txt`. Both packaging steps now compute the SHA-256 at bundle time (`sha256sum` on Linux, `Get-FileHash -Algorithm SHA256` on Windows) and emit the line only when `use_v2_0 == true`. Legacy `use_v2_0=false` (`v1.1`/`v1.2`) paths keep `apply_nemochonk_sparse_fattn=false` with no SHA line. Updated `tests/test_release_kit.py::test_release_workflow_yaml_and_schema` to assert both dynamic computation and gating.

Validation run during this pass (CPU-only; no compile or GPU run):

- `bash -n scripts/build_linux_cuda.sh`: passed.
- Targeted pytest (`tests/test_nemochonk_sparse_fattn.py`, `tests/test_build_linux_cuda.py`, `tests/test_release_kit.py`) with `CHONK_LLAMA_SRC` pointing to the local pinned base checkout (Python 3.13, pytest 9.2.0 via `uv`): 43 passed, 3 skipped (PowerShell tests), 2 failed only on the two PATH-sensitive tests (`test_no_nvidia_smi_falls_back_to_release_set`, `test_help_exits_0`) because `/usr/sbin` contains `nvidia-smi` on this host.
- Those 2 PATH-sensitive tests re-run separately with a sanitized `PATH` (no `nvidia-smi`): 2 passed. Combined targeted total: 45 passed, 3 skipped (48 collected).
- `idempotence-first.log`, `idempotence-second.log`, and `chonk-v2.0-upstream.patch` were preserved untouched.

Previously recorded validation, not rerun during this pass:

- Full suite: 188 passed, 3 skipped, 4 failed only because DejaVu fonts are absent locally. Two PATH-sensitive tests passed separately.
- C++ host self-test: 10 tests passed.
- Fresh apply and byte-identity checks passed. Fake-CMake idempotence checks passed but were not a compile.

Fresh read-only state check recorded previously using a temporary clean clone:

- The sparse patch does not apply to the clean pinned base alone.
- The consolidated patch followed by the sparse patch applies cleanly.
- The sparse patch reverse-check succeeds on the combined tree.
- The consolidated patch does not reverse-apply cleanly after the sparse patch. This explains why `is_v2_0_and_sparse_applied()` reverses the sparse patch in a temp copy of its touched files before checking `chonk-v2.0.patch`.
- The temporary clone was removed. No source checkout was changed by this check.

`PR-BODY.md` reflects the completed follow-ups, the unwired `n_kv_max` cap, the existing `kq_mask`, the defensive `kv_rows` change, the logged metric `Same top p`, and the partial-24 KLD configuration. It omits held partial-pin throughput claims and lists all exact-v2.0 compile, runtime, and CI gates as unrun.

Sparse review status:

- The C++ cap, mask, null-mask, and MTP-hot semantics are correct. The `kv_rows` change is defensive and a no-op for NemoChonk today.
- Release workflow pinned-base provisioning: fixed and unit-tested locally.
- Combined-rerun fast-path guard: fixed and verified locally (clean combined rerun, only-sparse clone, and missing-one-file partial tree).
- Bundle metadata cleanup (dynamic SHA-256 and `use_v2_0=false` gating): fixed and unit-tested locally.
- Exact-v2.0 compilation, GPU/runtime validation (KLD, Same top p, 4K/22K/128K retrieval), and remote GitHub CI/release workflow runs remain unrun.

## Partial-pin draft

- Current review-fix patch: `partial-pin-reviewfix.patch`.
- SHA-256: `594c1a32bf95d1d756c613ec29d58a8f39c302b475d2d8de55faaa26dbd60374`.
- Independent review is complete. It verified the expert-only mmap exemption, missing-weight fallback, allocation/revert mechanics, scale ordering, and group-stat alignment.
- **Blocker B1: double RAM budgeting is real and unfixed.** The partial-pin budget and `pins.pin` do not subtract each other. Linux CPU memory reporting can make `pins.pin` ignore the new copies. Buffered reads can also repopulate page cache.
- **Blocker B2: this exact review-fix SHA has never been built or run.** The partial tree contains the older rebase. There is no exact-patch compile, KLD, or performance evidence.
- Prefetch is disabled for all mmap layers when the feature is active. Override ordering and fit/failure-path gaps remain.
- Mixed pinning splits MoE-cache groups and disables CUDA prefill streaming.
- The patch applies cleanly to `llama-v122-base` at `80ca635`. It fails on the checked v2.0 trees.
- Only an explicit blocked-draft body is honest now, and only after B1 is resolved or explicitly accepted. Do not submit this as a ready or validated PR.
- V3sr PR #10 covers related low-RAM concepts. Any partial-pin draft must explain the distinction and must not duplicate it.

## Held patches

- `borrow-from-megachonk.patch`: held. Do not submit as ready. Realloc invalidation, margin, split-graph semantics, Issue #9, and long-session soak concerns remain.
- Strata `dslot-evict-fix.patch`: valid for the local experimental path, but that path is absent from the checked upstream heads. No valid upstream PR as written.
- Strata `w2-blk8-sparse.patch`: bitwise-exact unit result but drift-confounded live decode. Existing Niko PRs #10438 and #10604 overlap; do not open a competing PR.

## Publication state and next actions

- No commit, push, fork, external PR, or external comment has been created during this PR-draft pass.
- Next: exact-v2.0 compilation and runtime validation (or explicit acceptance of draft status), resolve or explicitly accept the partial-pin B1 budget blocker, and remove only disposable artifacts created for this work. All three sparse-attention code/CI review follow-ups are now complete and verified by targeted CPU-only tests.
- Preserve `idempotence-first.log` and `idempotence-second.log`.
- Disposable paths previously identified for cleanup after PR work: `v20-apply-check`, `v20-verify`, `v20-idempotence-clone`, `fake-cmake-bin`, and `test-bin`. Do not delete them until the final evidence and any needed reruns are complete.
- Do not commit the temporary consolidated `chonk-v2.0-upstream.patch`.
- Confirm the exact publication scope with the user before fork/push/open actions.
