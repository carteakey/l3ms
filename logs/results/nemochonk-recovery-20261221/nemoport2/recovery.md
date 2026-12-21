> Sanitized archive of `.local/nemochonk-recovery/nemoport2/recovery.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk nemoport2 recovery receipt

## Status

**Complete.** The exact original new-delta patch and all identified small companion artifacts were recovered into this directory. The patch SHA-256 matches the original delivery receipt exactly. No GPU work, model launch, benchmark, build, commit, push, serving change, or new worktree was performed. `systemctl --user is-active llama-swap.service` returned `active` during recovery.

The erased `/tmp/<WORK_DIR>` tree was not recreated. Recovery used the archived task data and persistent Vibe session `956016d7-41b9-ff4a-ba63-06c6a43ef31b`. The patch was restored from the original draft read from the session log plus the two exact post-draft edit records, then regenerated with the original `diff -u --label` format. This was recovery of the logged implementation, not a redesign.

## Intended dirty baseline

Base: `<L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre`

- HEAD: `545158e5bb1efe057a134a6117883744731b8b47`
- The baseline was already dirty before the original port. It has these 10 modified files:
  - `engine/src/nemochonk/nc_cpu_mxfp4.cpp`
  - `engine/src/nemochonk/nc_cpu_mxfp4.hpp`
  - `engine/src/nemochonk/nc_cpu_mxfp4_avx2.cpp`
  - `engine/src/nemochonk/nc_engine.cu`
  - `engine/src/nemochonk/nc_engine.hpp`
  - `engine/src/nemochonk/nc_http_server.hpp`
  - `engine/src/nemochonk/nc_kernels.cu`
  - `engine/src/nemochonk/nc_kernels.cuh`
  - `engine/src/nemochonk/nc_main.cpp`
  - `engine/src/nemochonk/nc_unit_test.cpp`
- Baseline diff stat: **10 files changed, 2,357 insertions(+), 198 deletions(-)**.
- Baseline `nc_engine.cu` SHA-256: `db07627b331fcabc637a3f7514cab47e968250f1c2817aca8d6f658eef88f723`.
- Recovery-time `git -C <src-pre> diff --binary | sha256sum` fingerprint: `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`. It was identical before and after recovery.

**Do not apply the pre-existing dirty-baseline patch.** `strata-chonk-prefill.patch` is only the new delta against this already-dirty working tree, not against clean HEAD.

## Recovered artifacts

| File | Bytes | Mode | SHA-256 |
|---|---:|---:|---|
| `strata-chonk-prefill.patch` | 20,624 | 644 | `d98d50db931a96a2d8c4153f11ec9cfc2669181d1b47502d928c5055ec1e7590` |
| `strata-chonk-prefill.md` | 17,340 | 600 | `605350329b4926a61300346540772fc57f2386bde2f2acffe2f0e5cbb19a617b` |
| `nemoport2-scratch-audit.py` | 3,012 | 644 | `ebe17f41404ee1c6078c125d9da128c5b5debd896ba409c75fd8b6a0df7e6b49` |
| `nemoport2-scratch-audit.txt` | 8,633 | 644 | `302182c57de7a9b1fb3c0bcf3b8084ceeacd10bbe2df12c642011b19095a3e3a` |
| `strata-chonk-prefill-ab.syntax.sh` | 1,845 | 644 | `d49aad36f386f4803c50dc9420d355868430d1c16ed4fd86b2726b426be05e89` |

The patch changes only `engine/src/nemochonk/nc_engine.cu`: **300 insertions(+), 5 deletions(-)**. It retains the original opt-in `NC_PREFILL_GPU_RING=1`, `NC_PIN_RAW_EXPERTS_GB`, and `NC_PREFILL_GPU_RING_SLOTS` implementation. Patch B remains design-only in the companion report.

The original delivery did not record SHA-256 values for the companion files. Their hashes above are recovery-time fingerprints. Supporting exactness checks are below.

## Required apply check

Exact command run against the recovered deliverable:

```bash
git -C <L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre apply --check <L3MS_ROOT>/.local/nemochonk-recovery/nemoport2/strata-chonk-prefill.patch
```

Result: **PASS**, exit code `0`; stdout and stderr were empty. This was a read-only check and did not modify `src-pre`.

## Additional verification

- `sha256sum strata-chonk-prefill.patch`: **PASS**, exactly `d98d50db931a96a2d8c4153f11ec9cfc2669181d1b47502d928c5055ec1e7590`, matching the original final verification log.
- `git -C <src-pre> apply --numstat strata-chonk-prefill.patch`: `300  5  engine/src/nemochonk/nc_engine.cu`.
- Fresh application to a scratch copy of the dirty baseline, followed by `cmp` against the reconstructed final source: **PASS**.
- Reverse dry-run against that scratch final source: **PASS**.
- `bash -n strata-chonk-prefill-ab.syntax.sh`: **PASS**.
- Python syntax compilation of `nemoport2-scratch-audit.py`: **PASS**.
- Running the recovered audit script and grepping its receipt lines produced output byte-for-byte identical to the original logged receipt.
- The report was reconstructed from its original `write_file` payload plus all three logged edits. The archived `tasks/task-026.result.md` is byte-for-byte identical except that the archive appends **one additional blank line at EOF** (17,341 archived bytes versus 17,340 original bytes). The recovered report preserves the original byte stream.
- The A/B syntax file is the first `bash` code block extracted from that report with the original extraction method. The final report edit was after this block and did not alter it.
- Final `src-pre` HEAD, 10-file status, 2,357/198 diff stat, and full-diff fingerprint remained unchanged. No shared source file was edited.

## Not recovered / limitations

- The volatile original worktrees, build directory, build logs, and saved pre-existing baseline patch under `/tmp/<WORK_DIR>` were not recovered. They are not needed to inspect or apply the delivered new-delta patch. The original build and verification receipt survives in the companion report and persistent session log; no new build was attempted while `llama-swap` was active.
- No separate standalone arms file appeared in the original deliverable receipt. The complete A/B bracket is preserved in `strata-chonk-prefill.md`, and its extracted syntax-check copy is preserved as `strata-chonk-prefill-ab.syntax.sh`.
- No GPU load, CUDA unit test, benchmark, registered-H2D measurement, or quality/KLD run was performed during recovery. Those remain unverified exactly as stated in the original report.
