---
name: adastrata-cherry-pick
description: Port and cherry-pick Ada sm_89 CUDA/CPU optimizations from PolyStrata, Strata, and llama.cpp into carteakey/adastrata (strata, strata-poly, strata-nemochonk). Use when porting upstream commits or kernels, resolving pruned-backend conflicts, auditing upstream default changes, or building and benchmarking candidate fork changes.
---

# adastrata Cherry-Pick & Source Porting Workflow

Selectively port Ada Lovelace (`sm_89`, RTX 4070 12 GB, Linux x86-64, 64 GB DDR5) improvements into `carteakey/adastrata` without pulling in Metal, SYCL, ROCm, or desktop-app churn.

Single sources of truth (consult rather than restate):
- Served binaries, versions, and lineage: [`docs/engine-map.md`](../../../docs/engine-map.md)
- Fork consolidation, branch/archive policy, and acceptance gates: [`docs/adastrata-consolidation.md`](../../../docs/adastrata-consolidation.md)
- Fork patch inventory and activation rules: `vendor/adastrata-integration/docs/ADA_FIXES.md`
- Fork maintenance plan and command ownership: `vendor/adastrata-integration/docs/ADA_MAINTENANCE.md`
- Runtime switches already evaluated: [`docs/strata-tuning-matrix.md`](../../../docs/strata-tuning-matrix.md)

Companion skills:
- `adastrata-upstream-audit` — sync, filter, and rank upstream commits before picking what to port.
- `strata-tuning` — test flags, env vars, profiles, and masks with no compile.
- `adastrata-qualify` — full private-router brackets, teacher-forced full-vocab KLD, and promotion.
- `strata-engine-refresh` — coordinate releases across both `adastrata` and packaged Strata engines (`qwen4`, `glimmer`).

## Intake Policy

Follow this order on every candidate:

1. **Runtime switch first:** test existing flags or `STRATA_*` / `NCX_*` env vars via `strata-tuning` before editing C++/CUDA.
2. **Isolated port second:** cherry-pick or port one focused CUDA/CPU change onto a short-lived candidate worktree off `develop` (or `polystrata-lean` for baseline fixes).
3. **Deliberate clean cut third:** re-slice only when upstream ships verified `sm_89` wins that cannot be cherry-picked cleanly.

Keep `vendor/strata-lean` (`v0.1.45`) untouched as archived fallback. Leave Qwen4 (`vendor/strata-q4-next`) and Glimmer (`vendor/strata-glimmer`) as external packages unless source compatibility (model, tokenizer, drafter, control) is verified.

## Quick Commands

```bash
# 1. Sync PolyStrata + Strata tracking refs, rank commits, and check fork patches
.agents/skills/adastrata-cherry-pick/scripts/audit_upstream.sh

# 2. Use an isolated checkout containing the change
export ADA_DIR=/path/to/candidate
# Build all three sm_89 targets (or set TARGET=strata|strata-poly|strata-nemochonk)
.agents/skills/adastrata-cherry-pick/scripts/build_ada.sh

# 3. Validate a profile and run a GPU-slotted benchmark arm (optional CANDIDATE_EXPERIMENT for opt-in trials)
PROFILE=qwen38 .agents/skills/adastrata-cherry-pick/scripts/bench_ada.sh
PROFILE=inkling .agents/skills/adastrata-cherry-pick/scripts/bench_ada.sh
DRY_RUN=1 PROFILE=nemochonk ADA_DIR=/path/to/cand CANDIDATE_EXPERIMENT=<exp> \
  .agents/skills/adastrata-cherry-pick/scripts/bench_ada.sh
```

## Workflow

### Step 1: Audit Upstream and Check Patch Overlap

Run `.agents/skills/adastrata-cherry-pick/scripts/audit_upstream.sh` (or follow `adastrata-upstream-audit`).

- Inspect `tools/check-patches.sh` output against `docs/ADA_FIXES.md`. Treat upstream overlap matches as hints only: confirm on an actual boot or probe before retiring any patch.
- Audit **changed defaults**, not only commits: diff default constants in `engine/src/` against `upstream/main` or `strata-upstream/main`. If an upstream default is already exposed as an env var or CLI flag, measure it via `strata-tuning` with zero code changes.
- Verify the target quant and regime match this box:
  - `strata` (Qwen3.8): `UD-IQ2_XS` + external NVMe `Q8_0` PLE (`--ple-gguf`, mmap), MTP `--spec 4`, 128K `k8v4` `--kv-grow`.
  - `strata-poly` (Inkling): `GSQ-RCO IQ3_S` + DFlash 2 `Q8_0`, `STRATA_FORCE_BLOCK_DRAFT=1`, `STRATA_POLY_ASYNC_RETURN=0`.
  - `strata-nemochonk` (NemoChonk): `GSQ-RCO IQ3_S` + DMTP-5 + vision, 128K `q8_0`, `NCX_SPEC_CPU=0`, `NCX_SPEC_SAMPLED=1`, paired `ncx` Python control.

**Done when:** You have one scoped candidate (commit, PR, or kernel idea), its target binary, expected mechanism, and confirmation it is neither already upstream nor previously rejected in `ADA_FIXES.md` / `docs/strata-tuning-matrix.md`.

### Step 2: Choose the Cheapest Port Shape

1. **Switch-only promote:** hand off to `strata-tuning`; no engine commit needed.
2. **Single-commit cherry-pick:** when the commit touches one kernel or policy file cleanly, run `git cherry-pick -x <sha>` so upstream provenance stays in the commit message. Drop hunks touching pruned `engine/metal/`, `engine/sycl/`, ROCm headers, or `app/`.
3. **Re-implement on rewrite:** when upstream reshaped the file, read the upstream intent and re-apply cleanly on the fork's structure, then verify the kernel/dispatch invariant actually fires (e.g., startup receipt, launch count, or CPU unit test).
4. **Deliberate clean cut:** branch off the target upstream tag, apply substantive patches first, apply the Metal/SYCL prune last so prune hunks never conflict, and run `tools/check-patches.sh`.
5. **Reject with evidence:** if a port fails speed, fit, or quality, revert it and record the measured result in `docs/ADA_FIXES.md` or the model's internal doc so nobody retries it.

**Done when:** The change is isolated on a candidate branch/worktree (`git -C vendor/adastrata-integration worktree add ...`), `vendor/polystrata-lean` is untouched, and any new behavior is **opt-in by default** (controlled by a CLI/env switch plus a named entry under `experiments` in `profiles/rtx4070-12gb/<model>.json`).

### Step 3: Build Lean `sm_89` Binaries and Verify Interfaces

```bash
# Build all three targets (default JOBS=4 avoids nvcc OOM while a model is resident)
.agents/skills/adastrata-cherry-pick/scripts/build_ada.sh

# Or build one target in a custom candidate checkout
ADA_DIR=/tmp/adastrata-cand TARGET=strata-nemochonk NCX_BUILD_TESTS=ON \
  .agents/skills/adastrata-cherry-pick/scripts/build_ada.sh
```

Keep build outputs separate from [pinned releases](../../../docs/adastrata-consolidation.md#deployment-and-repeatable-comparisons). Identical binaries fail a source comparison, even at different paths. Use a named switch-only experiment for a settings change on one build.

Verify immediately after compile:
- `cuobjdump --list-elf <binary>` contains only `sm_89` device code.
- `tools/check-patches.sh` reports every expected local patch `present`.
- For NemoChonk, run `build-ncx/ncx_cpu_expert_test` (1 and 8 threads) and `build-ncx/ncx_vision_test` when built with `NCX_BUILD_TESTS=ON`.
- Confirm `--help` parses every flag passed by the served config JSON and run `python3 tools/ada_profile.py <profile> <control_json>`.

**Done when:** Target binary compiles cleanly for `sm_89` only, passes unit tests and `ada_profile.py`, and leaves live serving binaries unmodified.

### Step 4: Benchmark and Qualify

Never promote on microbench or single-run speed alone. Hand off full verification to `adastrata-qualify`, or run a paired private-router screen via `bench_ada.sh`:

- Gate CPU governor (`maintenance/cpu-power-state.sh check`), idle host CPU (no concurrent compiles), and host RAM (`free -m` available >= 12 GiB, or >= 43 GiB for NemoChonk after stopping `llama-swap`).
- Validate first with `DRY_RUN=1 PROFILE=<p> ADA_DIR=<cand_wt> [CANDIDATE_EXPERIMENT=<exp>] OUT_DIR=<tmp> .agents/skills/adastrata-cherry-pick/scripts/bench_ada.sh` and confirm the printed `before` / `candidate` / `after` executables and env overrides.
- Serialize GPU access with `maintenance/gpu-slot.sh run --router-down --who NAME --why REASON -- ...` (`bench_ada.sh` wraps this automatically) and a private router on `127.0.0.1:18080` (engine on `127.0.0.1:18089`).
- Bracket every candidate (`live -> candidate -> live`), verify `PCIe probe >= 20 GB/s`, check `/proc/<pid>/io` for SSD spill, inspect response hash parity, and require teacher-forced full-vocabulary top-1/KLD + noise floor + individual ablations before promotion.

**Done when:** Either the candidate passes paired speed + full-vocab quality gates for `adastrata-qualify` promotion, or it is rejected with measured numbers recorded.

### Step 5: Closeout (Keep or Reject) and Preserve Rollback

1. **Preserve without branch sprawl:** keep GitHub at the two active branches (`polystrata-lean`, `develop`).
   - **Generate and verify the dated report:** scaffold `logs/results/<name>-<date>/README.md` (and copy `arms.jsonl`, `summary.jsonl`, `*.env`) via `python3 maintenance/experiment-report.py init logs/results/<name>-<date> --title "<title>" --model <model> --source-dir <run_dir> [--tag <tag>] --adastrata`, fill in Mechanism / Verdict & Revisit Condition / Serving Impact, link it from `docs/<model>-internal.md` and `docs/ADA_FIXES.md`, then pass `python3 maintenance/experiment-report.py check logs/results/<name>-<date> --model <model> --adastrata`.
   - **If accepted into `develop`:** merge/cherry-pick the opt-in commit onto `develop`, update `docs/ADA_FIXES.md` (commit hash, activation switch, verification check, measured limits), and remove the temporary worktree/branch.
   - **If rejected or deferred:** push a read-only tag (`cand/YYYY-MM-DD/<name>` or `archive/YYYY-MM-DD/<name>`) on `carteakey/adastrata`, record a `Rejected` or `Not carried` row in `docs/ADA_FIXES.md` and `docs/<model>-internal.md` (with exact numbers and revisit condition so nobody re-tests it), and delete the temporary worktree and local branch.
2. Keep `polystrata-lean` and `archive/2026-12-29/*` rollback tags intact; update `docs/ADA_MAINTENANCE.md` if workflow/baselines changed.
3. Never switch live `llama-swap.yaml` or `vendor/polystrata-lean` directly from this skill; promote one qualified model at a time via `adastrata-qualify` and `.agents/skills/finish-change/SKILL.md`.
