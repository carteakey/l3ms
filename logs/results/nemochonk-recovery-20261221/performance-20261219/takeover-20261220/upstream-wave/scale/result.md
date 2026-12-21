> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/scale/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk upstream scale-255 result

Status: static port complete. The patch applies to the actual dirty baseline. Runtime verification was prohibited, and a local CPU-parity caveat remains explicit below.

## Upstream and baseline identity

- Upstream commit verified with `gh api repos/Niko1221/Strata/commits/7a89b57843a2`: `7a89b57843a27a9d7dfdb581e440623d81e718e3`.
- Upstream parent: `5f988b222a662c79b8342b7a526244ac63762211`.
- Local source: `vendor/strata-nemochonk-ab/src-pre`, HEAD `545158e5bb1efe057a134a6117883744731b8b47`, using the actual dirty files as required.
- L3MS HEAD: `dec3d57d8263395efc909723d853f8ea65045c7f`.
- Branch/commit: none created or modified. No vendor or Git state was changed.

## Artifact and hash

- Patch: `scale-255-gpu-parity.patch`
- SHA-256: `7efc4431d59f2a7a00ba6149a2515c0bdca4d61a108f24bb351160285e29b459`
- Additional artifact hashes: `hashes.sha256`
- Apply receipt: `apply-check-receipt.txt`
- Full path inventory and CPU comparison: `inventory.md`

Baseline SHA-256 values, identical to the private baseline copies:

```text
016102bfafc2be44e9b859429fa5d4367c7e7db789df1a73e3f797349158a863  engine/src/nemochonk/nc_kernels.cu
8bf90e34b1be7629b2a9aa742f6c92f2a4277a6424e3cdcdc0d138bc691bb637  engine/src/nemochonk/nc_unit_test.cpp
```

## Scope

Patch stat from `git apply --stat` (not a repository diff):

```text
 engine/src/nemochonk/nc_kernels.cu    |  2 +-
 engine/src/nemochonk/nc_unit_test.cpp | 70 ++++++++++++++++++++++++++++++++++
 2 files changed, 71 insertions(+), 1 deletion(-)
```

- Ports the exact upstream GPU decoder change: scale byte 255 now returns `0.0f` instead of +inf.
- Adds the focused upstream batched-plus-grouped regression and one `main()` registration. Executable test statements compare byte-identical to upstream; only the comment was adapted because the local CPU helpers do not currently share the upstream 255-as-zero semantics.
- Makes no direct edits to CPU, GGUF-reference, generic-quant, FP8, device-route, or TC source files; shared-helper effects are inventoried separately.

## Important CPU finding

The upstream commit's CPU premise does not hold in this older dirty baseline. Local `nc_cpu_mxfp4.cpp` and `nc_cpu_mxfp4_avx2.cpp` still map 255 to +inf, including their vector-loop guards. Upstream parent `5f988b222a66` already has the 255 guards in scalar, AVX2, and AVX-512 CPU paths; local AVX-512 is absent.

Therefore this patch ports the exact upstream GPU behavior but does **not** establish local CPU/GPU parity. CPU alignment is a separate follow-up decision, not silently included here. `nc_gguf.hpp` also retains its old reference decoding in both local and upstream-parent versions. See `inventory.md` for every affected path.

## Verification

Static checks: **6/6 passed, 0 failed**. Build/runtime tests: **0 run** because the dispatch prohibited them.

1. `gh api repos/Niko1221/Strata/commits/7a89b57843a2` -- PASS; full commit and two-file scope verified.
2. `cmp` of each actual vendor target file against `private-baseline/engine/src/nemochonk/<file>` -- PASS for both files.
3. `cmp upstream-test-statements.txt candidate-test-statements.txt` -- PASS; executable regression statements match upstream.
4. `git -C vendor/strata-nemochonk-ab/src-pre apply --numstat <absolute-patch-path>` -- PASS; received `1 1` for `nc_kernels.cu` and `70 0` for `nc_unit_test.cpp`.
5. From `vendor/strata-nemochonk-ab/src-pre`, `git apply --check <L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/scale/scale-255-gpu-parity.patch` -- PASS, exit 0, no output.
6. Before/after `cmp vendor-before.sha256 vendor-after.sha256` and `cmp git-status-before.txt git-status-after.txt` -- PASS; target hashes and Git status were unchanged by the apply check.

## Test plan for a later authorized GPU/build window

1. Apply `scale-255-gpu-parity.patch` to an approved isolated source copy, configure an sm_89 build, and run `cmake --build <approved-build-dir> --target nc_unit_test -j2`.
2. Run `<approved-build-dir>/nc_unit_test`. Require `[PASS/CHECK] GPU UE8M0 scale=255 -> 0.0f parity (batched+grouped): bad=0` and `ALL UNIT TESTS: PASS`.
3. Add targeted scale-255 runtime cases for the dirty local device-route W1/W2 path and the FP8_B32 users of the shared helper. Exercise the TC grouped path only on a supported sm_120 build; it is not the sm_89 path.
4. Decide local CPU/reference alignment separately, then run CPU/GPU parity and the mandatory teacher-forced top-1/KLD quality gate before any serving promotion.

## Not run and remaining risks

- No build, compiler, GPU kernel, unit binary, benchmark, service, router, commit, push, public write, or additional worker was run or created.
- Compilation and runtime behavior remain unverified.
- Local CPU scalar/AVX2/NEON paths still disagree with the patched GPU on scale 255.
- The shared helper also affects FP8_B32; local device-route and TC paths inherit the change but lack direct scale-255 regression coverage.
- `nc_dq::e8m0_to_f32`, test-reference lambdas, and the separate generic-quant decoder remain unchanged and need separate semantic review if scale 255 is reachable.
