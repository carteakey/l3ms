> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemopin-build.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Isolated decode-candidate build

Seat: `nemopin`.
Goal: rebuild the recovered decode miss-fetch candidate in a persistent isolated `sm_89` worktree.
Authorization: the user approved performance testing with `llama-swap` paused. This assignment is CPU-only build work. The supervisor will run all engine and GPU tests later.

## Hard limits

- Do not run `strata-nemochonk`, `nc_unit_test`, a model, or any CUDA executable.
- Do not use the GPU.
- Do not start or stop `llama-swap`. It must remain `inactive`.
- Do not change the CPU governor.
- Do not edit the live `src-pre`, serving configs, or another worker's files.
- Do not commit or push.
- Do not dispatch another worker.

## Output boundaries

- New worktree: `<L3MS_ROOT>-wt/nemochonk-decode-port`.
- Evidence: `<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/receipts/nemopin-build/`.
- If the worktree path exists, stop and report it. Do not overwrite it.
- Create the evidence directory. Set `TMPDIR`, `TEMP`, and `TMP` inside it.

## Required procedure

1. Read `performance-20261219/PLAN.md`, `THEORY.md`, and `best-config.json` under `.local/nemochonk-recovery/`.
2. Read `.local/nemochonk-recovery/nemopin/strata-decode-prefetch.md` and its patch.
3. Record the live source identity:
   - `vendor/strata-nemochonk-ab/src-pre` HEAD `545158e5bb1efe057a134a6117883744731b8b47`.
   - `git diff HEAD | sha256sum` must be `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`.
   - Save `git status --short` and `git diff HEAD` as `omni-v4.diff` in your evidence directory.
   - If untracked source files exist, stop and report them. Do not omit them silently.
4. Create the detached worktree at the path above from that HEAD.
5. Apply `omni-v4.diff` in the new worktree. Verify that its `git diff HEAD | sha256sum` matches the expected source diff hash.
6. Apply `<L3MS_ROOT>/.local/nemochonk-recovery/nemopin/strata-decode-prefetch.patch`.
7. Record the candidate diff hash and `git apply --stat` output.
8. Configure exactly for `sm_89`:
   - Source: `<worktree>/engine/src/nemochonk`.
   - Build: `<worktree>/build-decode`.
   - Generator: Ninja.
   - `CMAKE_BUILD_TYPE=Release`.
   - `CMAKE_CUDA_ARCHITECTURES=89`.
   - `CMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc`.
9. Build all targets with `ninja all -j6`. Save the complete log as `build.log`.
10. Verify that `build-decode/strata-nemochonk` and `build-decode/nc_unit_test` exist. Record their SHA-256 values and relevant symbols with `nm`.
11. Recheck that live `src-pre` still has the original status and diff hash. Record `df -hlT /home <DEV_ROOT>` before and after.

## Completion

Write `result.md` in your evidence directory with:

- Worktree and binary paths.
- Source, baseline-diff, and candidate-diff hashes.
- Exact configure and build commands with return codes.
- Binary and unit-test SHA-256 values.
- Warnings and disk state.
- Confirmation that live source and serving state were untouched.
- Explicit list of tests not run, including all engine and GPU tests.

Run `orcherd inbox`, then `orcherd done --result-file` with that report. End your turn.
