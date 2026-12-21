> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-probe/report.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 prefill probe — builder completion report (seat nemoprefill-probe, dispatch disp-011)

## State
- Worktree `<L3MS_ROOT>-wt/nemochonk-prefill-probe`, detached HEAD `545158e5bb1efe057a134a6117883744731b8b47` (fix2 base), fix2 tracked diff applied and verified: post-apply diff SHA-256 `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552` (matches dispatch).
- **Probe changes are UNCOMMITTED** (dispatch: do not commit or push). `commit_sha` auto-resolved from HEAD is the fix2 base, not the probe work. The probe increment is preserved as `receipts/nemo-prefill-probe/nemo-prefill-probe-increment.patch` (SHA-256 `730f54683e3ab3fb1e162e8cd916cbb01ff850522be7d34577f584a325e8265e`, reverse-apply-checked against the worktree) plus the sources in the worktree.
- Diff stat of the increment vs fix2: `engine/src/nemochonk/CMakeLists.txt` (+15 lines, append-only probe target), `nc_prefill_probe.cu` (new, 929 lines), `nc_probe_sha256.hpp` (new, 154 lines). No engine serving behavior changed; no other worktree, config, service, router, or governor touched.

## Verification run (all CPU-side; no GPU executable was started)
- Clean configure+build via `receipts/nemo-prefill-probe/run-build.sh` (same recipe as sibling `nemo-pin-fix2`): cmake Release, `CMAKE_CUDA_ARCHITECTURES=89`, `/opt/cuda/bin/nvcc` 13.5, `ninja all -j6` → **PASS, exit 0**, 16/16 steps (`build.log`). Built: `nc_prefill_probe`, `nc_unit_test`, `strata-nemochonk`.
- Warnings: 5, all pre-existing third-party `stb_image.h` `#550-D` in the `nc_engine.cu` TU; **zero from probe TUs**.
- Converter identity: `nc_kernels.cu`/`.cuh` SHA-256 byte-identical to sibling fix2 worktree `nemochonk-decode-port`; host wrapper disassembly instruction-identical (102 lines) to sibling `build-decode-fix2` object. Probe calls the exact fix2 `nc_convert_mxfp4_raw_to_ocp_gpu` linked from `nemochonk_core`; only self-defined kernel is the parity byte-compare checker.
- SHA-256 helper CPU-verified vs 4 FIPS 180-4 vectors + incremental equivalence (`sha256-selftest.log`: PASS).
- JSON receipt assembly CPU-verified with `python3 json.loads` on 3 cases (normal / stopped-mid-size+error / empty) (`json-format-selftest.log`: PASS). Schema example with synthetic labeled values: `json-schema-example.json`.
- Binary hashes in `source-and-binary-sha256.txt`; probe binary `c7bbea2bcc054143ad7e41d4ee608ef8ab2bfcc84562ea583465ec7c16e485c7`.

## Not run (per dispatch)
`nc_prefill_probe`, `nc_unit_test`, `strata-nemochonk`, any model, any GPU executable. No runtime numbers exist yet; none are fabricated (JSON example is labeled synthetic).

## Deliverables
`receipts/nemo-prefill-probe/`: `result.md` (build command, pass/fail, warnings, hashes, tests-built-not-run, exact supervisor GPU-window command, expected runtime ~1-3 min, stop rule), `run-build.sh`, `build.log`, `source-and-binary-sha256.txt`, `nemo-prefill-probe-increment.patch`, `fix2-base-tracked.patch`, `json-schema-example.json`, self-test sources/logs.

## Remaining risks for the supervisor
1. Probe is compile-verified only; first execution may surface runtime issues (mitigations: every CUDA call checked with stage-tagged exit codes 2-8, fail-closed UVA/bounds/parity/mem-floor, partial JSON receipt on any failure).
2. Source bytes are deterministic synthetic (brief-permitted, labeled in receipt); real-GGUF-byte PCIe sensitivity untested.
3. Host tail canary cannot detect GPU over-reads; prevented by fail-closed range asserts + kernel index math; device guard bands catch OOB writes.
4. Run under the GPU lock with no concurrent GPU traffic; gate on `maintenance/cpu-power-state.sh check` per repo bench hygiene. Repeat any surprising win in a fresh process before designing larger brackets.
