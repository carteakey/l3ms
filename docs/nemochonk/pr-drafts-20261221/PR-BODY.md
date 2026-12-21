> Sanitized archive of `.local/nemochonk-recovery/upstream-prs-20261221/PR-BODY.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Draft: backport NemoChonk sparse-attention cap to v2.0

> Working draft. Do not submit yet. Exact-v2.0 compilation, runtime validation, and remote CI runs remain unrun.

## What this changes

This backports ggml-org/llama.cpp#35176 to the consolidated v2.0 patch stack. The NemoChonk wrapper passed literal zero as FlashAttention's `n_kv_max` cap. The sparse indexer mask was already passed as `kq_mask`. The missing piece was the cap that enables the sparse top-k flash-attention path.

The patch adds an optional `n_kv_max` argument to the shared wrapper. It preserves the null-mask and MTP-hot path. It passes `mask ? hparams.indexer_top_k : 0` from NemoChonk.

The patch also sets `kv_rows` to null when an explicit mask is present. This is defensive and matches the existing DSA pattern. It is a no-op for NemoChonk today because `self_attn_mask.rows` is null for this architecture. It protects a future case where fused KV rows and a whole-cache top-k mask could otherwise be paired incorrectly.

The patch applies only after `patches/chonk-v2.0.patch` in the `--v2.0` and `use_v2_0_engine=true` paths. Legacy v1.1/v1.2 patch selection is unchanged.

## Base and provenance

- V3sr base: `a3f5383dd20c9eb6da1125e4cc2c0305097c5616`.
- Pinned llama.cpp base: `80ca635e13fe0baadbb82861e5937b0400ce7ba2`.
- Consolidated engine base: `2f2ac13f27b785c79689b4f5bd628d173b51230e`.
- Rebased patch: `patches/nemochonk-sparse-fattn.patch`.
- Patch SHA-256: `3f0ad35bb9148786c13787897559a0ffa96b9cd20de8777c6e2b6277cc573fe0`.
- Upstream reference: https://github.com/ggml-org/llama.cpp/pull/35176. It was open when last checked on 2026-12-21.
- The earlier v1.2.2/MegaChonk patch had SHA-256 `09002cd67cac23186af3db31d3cd07219701471ab305b79f7502d1ac08358834`. It did not apply cleanly to v2.0 and is not the patch submitted here.

The build script and release workflow apply the consolidated patch first and this patch second. On reruns, `build_linux_cuda.sh` reverses the sparse patch in a temp copy of its touched files and verifies `chonk-v2.0.patch` in full across the temp copy and working tree, rejecting only-sparse or incomplete trees. Bundle metadata records the engine base and computes the sparse-patch SHA-256 at bundle time (only when `use_v2_0=true`). Both `ci-preflight.yml` and the release workflow's `resolve-config` job fetch the pinned base and export `CHONK_LLAMA_SRC`. Documentation and CPU-only regression tests cover patch integrity, apply order, rerun guard behavior, legacy-path inertness, dynamic bundle metadata, and CI provisioning.

## Checks run locally

- A fresh clone of pinned `80ca635` accepted `chonk-v2.0.patch` and then `nemochonk-sparse-fattn.patch`. The sparse patch passed `git apply --whitespace=error --check`. The three resulting C++ files were byte-identical to the reviewed tree.
- The sparse patch did not apply to the clean pinned base alone. The consolidated patch did not reverse-apply cleanly after the sparse patch. `is_v2_0_and_sparse_applied()` handles this by reversing the sparse patch in a temporary copy of its touched files before reverse-checking `chonk-v2.0.patch` in full.
- Combined-rerun guard and existing-v2.0 upgrade tests used fake cmake/nvcc. These tests cover patch logic only and are not a compile. They verify that a clean combined rerun succeeds idempotently, a manually created only-sparse tree fails loudly, and a partial tree missing a non-overlapping `chonk-v2.0.patch` file fails loudly.
- `bash -n scripts/build_linux_cuda.sh`: passed.
- Standalone C++ host self-test (prior run, not rerun in this follow-up pass): 10 tests passed.
- Targeted pytest (`tests/test_nemochonk_sparse_fattn.py`, `tests/test_build_linux_cuda.py`, `tests/test_release_kit.py`) with `CHONK_LLAMA_SRC` set: 43 passed, 3 platform/tool-dependent (PowerShell) skipped, plus the 2 PATH-sensitive tests (`test_no_nvidia_smi_falls_back_to_release_set`, `test_help_exits_0`) passed separately with a sanitized `PATH` (45 passed, 3 skipped across 48 collected tests).
- Full local pytest (prior run before follow-ups, not rerun) with two PATH-sensitive tests deselected: 188 passed, 3 skipped, 4 failed. All four failures were visual-card tests that require DejaVu fonts absent on this host. CI installs `fonts-dejavu-core`. The two deselected tests passed separately with a sanitized PATH.
- Independent review confirmed the cap, mask, null-mask, and MTP-hot semantics. All three code/CI follow-ups from that review are now resolved locally.

## Earlier v1.2.2 evidence, not exact-v2.0 validation

The earlier v1.2.2/MegaChonk version was built on an RTX 4070 12 GB (`sm_89`), i5-12600K, and 64 GB DDR5. The host used driver 620.85.02 and CUDA 13 with the native MXFP4_MOE NemoChonk GGUF.

The clean vendor binary used this build shape:

```bash
cmake -S vendor/llama.cpp-chonk -B vendor/llama.cpp-chonk/build -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DGGML_CUDA=ON \
  -DCMAKE_CUDA_ARCHITECTURES=89 \
  -DGGML_CUDA_FA_ALL_QUANTS=OFF \
  '-DGGML_CUDA_FA_QUANTS=q4_0-q4_0;q8_0-q8_0;f16-f16;bf16-bf16;f8_e4m3-f8_e4m3' \
  -DGGML_CUDA_GRAPHS=ON \
  -DGGML_CUDA_COMPRESSION_MODE=size \
  -DGGML_NATIVE=ON \
  -DLLAMA_BUILD_TESTS=OFF \
  -DLLAMA_BUILD_EXAMPLES=OFF
cmake --build vendor/llama.cpp-chonk/build --target llama-server llama-perplexity -j6
```

All older KLD arms used partial 24/28 pinning, a 6,144 MiB reserve, and direct I/O 0. “Clean vendor” describes the binary. It does not describe an unpinned run.

The 4,094-position teacher-forced gate measured KLD `0.002889 +/- 0.000155` and Same top p `98.290 +/- 0.203%`. The candidate and matched unpatched control were identical at reported precision. Scoped swap was zero. No greedy-argmax environment variables were set.

A separate fresh 129,999-token retrieval on that partial-24 recipe found the exact needle at 98.05% depth. This PR body omits throughput figures from the held partial-pin recipe. These are quality-neutrality and retrieval results for the older tree. They are not a speed claim and do not validate the rebased v2.0 patch.

Public provenance for the older tested tree: https://github.com/carteakey/megachonk/commit/76a83626ab2398bd6254b1deda8966ebfb08fe6c.

## Remaining gates before submission

- Compile the exact v2.0-plus-sparse tree on the Linux and Windows CUDA/Vulkan release matrix (unrun).
- Run teacher-forced KLD and Same top p plus fresh 4K, 22K, and 128K retrieval checks on that exact tree (unrun; no exact-v2.0 GPU runtime result exists yet).
- Run GitHub CI preflight and the manual release workflow (unrun).

Resolved locally in this pass (CPU-only tests): release workflow `resolve-config` pinned-base fetch + `CHONK_LLAMA_SRC` provisioning, combined-rerun fast-path guard rejecting only-sparse/partial trees, and dynamic `nemochonk_sparse_fattn_sha256` bundle metadata gated on `use_v2_0=true`.

Partial CUDA_Host pinning, cache borrow, W2 sparsity, and Strata `d_slot` changes are not included.

_Written with Mistral Vibe_
