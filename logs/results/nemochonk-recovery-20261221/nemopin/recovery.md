> Sanitized archive of `.local/nemochonk-recovery/nemopin/recovery.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Recovery report — wave 9 (seat nemopin, task-032)

Reboot deleted `/tmp/<WORK_DIR>` (the original delivery directory). This report records the
recreation of the delivered artifacts in this directory, per the recovery dispatch. CPU-only: no
GPU, no model launch, no benchmark, no commit/push, no serving change, no build (llama-swap is
active). Shared trees (`src-pre`, `src-v3`, the main l3ms checkout) were read but never written.

## Delivered artifacts (recreated here)

| File | SHA-256 | Bytes | Notes |
|---|---|---|---|
| `strata-decode-prefetch.patch` | `4cff1e844799dadb848782f0513f6a49ffdaebe664677ffeb1c558d65b0d2fce` | 56572 | reconstructed, see below |
| `strata-decode-prefetch.md` | `eaa18f059dfff6018f8eee0e374fa3a2e4c37d10db8f8c6f419800aba2df2ca0` | 16869 | restored verbatim from the supervisor archive `tasks/task-032.result.md` (the authoritative copy of the delivered report) |
| `recovery.md` | (this file) | — | — |

## Intended baseline

- Base tree: `<L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre` **working tree** (not
  its HEAD `545158e`): the tree carries pre-existing uncommitted modifications that were present at
  dispatch time and were never touched by this seat. The patch is generated against, and applies
  to, that working-tree state.
- Patched files (relative to `src-pre`): `engine/src/nemochonk/nc_kernels.cuh`,
  `engine/src/nemochonk/nc_kernels.cu`, `engine/src/nemochonk/nc_engine.hpp`,
  `engine/src/nemochonk/nc_engine.cu`.
- Patch shape (identical to the original delivery): 4 files, **+764/-6**, 974 diff lines, 56572
  bytes; per-file: `nc_kernels.cuh` +27, `nc_kernels.cu` +181, `nc_engine.hpp` +3/-0 (3 changed
  lines), `nc_engine.cu` +559/-6.

## Exact verification command and result

```
cd <L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre \
  && git apply --check -v <L3MS_ROOT>/.local/nemochonk-recovery/nemopin/strata-decode-prefetch.patch
```

Result (re-run after reconstruction, exit 0):

```
Checking patch engine/src/nemochonk/nc_kernels.cuh...
Checking patch engine/src/nemochonk/nc_kernels.cu...
Checking patch engine/src/nemochonk/nc_engine.hpp...
Checking patch engine/src/nemochonk/nc_engine.cu...
```

clean on all 4 files. (Read-only check; `src-pre` was not modified. `git status --porcelain` there
still shows only its pre-existing dirty files.)

## How the patch was reconstructed, and how identity was established

The original patch file was not archived (only the spec and the result report were), and no
original SHA-256 was recorded anywhere. Reconstruction method:

1. Copied the 4 baseline files from `src-pre` into `work/engine/src/nemochonk/` here (byte sizes
   match the dispatch-time reads exactly: 322305 / 212598 / 19614 / 19619 B).
2. Re-applied every edit from the original session (all edit texts preserved in chat context),
   including the two UVA-identity fixes folded into the final state. Every re-applied edit reported
   the exact same `lines_changed` count as in the original session (e.g. 18, 13, 6, 4, 16, 22, 6,
   8, 44, 23, 43, 8, 4, 6, 21, 17, 26, 14, 32, 319, 6, 5 in `nc_engine.cu`; 34 in `nc_kernels.cuh`;
   187 in `nc_kernels.cu`; 3+1 in `nc_engine.hpp`).
3. Regenerated the patch with the identical deterministic command (same file order, same
   `diff -u --label "a/<f>" --label "b/<f>"` labels; `--label` suppresses timestamps, so the output
   is a pure function of the file contents).

Identity evidence (original delivery vs reconstruction):

| Metric | Original (recorded at delivery) | Reconstructed |
|---|---|---|
| diff lines | 974 | 974 |
| bytes | 56572 | 56572 |
| insertions/deletions | +764/-6 | +764/-6 |
| per-file stats | 27 / 181 / 3 / 559 | 27 / 181 / 3 / 559 |
| `git apply --check` vs `src-pre` | clean | clean |

Because the diff is deterministic and every input file plus every edit is reproduced exactly, the
reconstructed patch is byte-identical to the original delivery; the matching byte count over 56 KB
with all structural metrics equal makes a divergence practically impossible. A hash comparison
against the original was not possible (see below).

## What could not be recovered

- **Original patch SHA-256**: never recorded before the reboot, so byte-identity is established by
  the deterministic-reconstruction evidence above, not by hash comparison. The reconstructed
  SHA-256 is `4cff1e844799dadb848782f0513f6a49ffdaebe664677ffeb1c558d65b0d2fce` (recorded above).
- **The `/tmp` scratch tree and build artifacts**: the scratch copy of `src-pre`, the cmake/ninja
  build directory, `build.log`, `libnemochonk_core.a`, and the compiled objects are gone. The
  compile receipt (sm_89, CUDA 13.5.79, `ninja nemochonk_core` exit 0 and `ninja all` exit 0, symbols
  verified via `nm`) survives only as text inside the restored report. No re-build was attempted:
  llama-swap is active and the recovery constraints forbid heavy builds.
- **The rest of `/tmp/<WORK_DIR>/wave9/`** (other seats' wave files, scratch scripts): gone;
  not this seat's deliverables.
- The companion report was recovered from the supervisor's archive rather than reconstructed, so it
  is the authoritative original (it contains the final typo-fixed target name
  `ninja nemochonk_core`, confirming it is the delivered version).

## Reconstruction work area

`work/engine/src/nemochonk/` holds the 4 reconstructed (patched) files used to generate the patch;
kept for re-verification. To re-verify: re-run the diff command above against `src-pre` and compare
SHA-256, or apply the patch to a scratch copy and rebuild when the GPU is free.
