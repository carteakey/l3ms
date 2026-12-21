> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-quality/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 prefill quality gates: CPU implementation result

Completed: 2026-12-20T19:19:42.593Z  
Seat: `nc-quality`  
Outcome: implementation and CPU-only verification complete. Real teacher-forced gates have **not** run.

## Git and scope

- Branch/HEAD: `main` at `dec3d57d8263395efc909723d853f8ea65045c7f`.
- Final `git diff --stat`: 14 tracked files, 1501 insertions, 71 deletions. These tracked modifications were already present; this seat did not edit them. Final `git status --short` matches the initial status.
- All deliverables are under the authorized ignored paths `harness/prefill_bench/` and `receipts/nemo-prefill-quality/`.
- No commit, push, router, governor, service, live-config, or serving change was made.

## Files

| File | SHA-256 |
|---|---|
| `harness/prefill_bench/teacher_forced_prefill.py` | `4d1340bdae26f2e4c5d2e2c83615d95d3c7704aed6dfe427d6a116e4a17d05bf` |
| `harness/prefill_bench/quality_fixtures/test_teacher_forced_prefill.py` | `08619b266264ddc6ed9376155c5f48faad65f0820faa56da4c6653bde659c940` |
| `harness/prefill_bench/quality_fixtures/cases.json` | `e68ce67ef67848ba6b76663215eb41356350a10d54da904dbca185c06c925eec` |
| `harness/prefill_bench/quality_fixtures/README.md` | `663edec261c8439d66db7e58456c9f4841b4da4ebbba37edd86a1b2d9c0af776` |
| `receipts/nemo-prefill-quality/cpu-tests.json` | Machine-readable verification receipt |
| `receipts/nemo-prefill-quality/cpu-tests.log` | 11-test output |
| `receipts/nemo-prefill-quality/dry-runs/{default,mechanism}/plan.json` | Final dry-run plans |
| `receipts/nemo-prefill-quality/validate-missing.log` | Expected real-directory refusal |

## Implemented

- `default`: `ref_a`, `cand_off`, `ref_b`; required reference SHA `035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4` and candidate SHA `36abc9cf61a9de1c6da205e2a97f54f35af43ac75c1aecb2bfe9a836b56d0f5a`.
- `mechanism`: `matched_pre`, `direct`, `matched_post`; 8 GiB alloc arena, cold prefill, GPU raw convert, frac=0, miss stats=1. Direct adds only `NC_PREFILL_DIRECT_PIN=1`.
- Exact command shape with `--ctx 2176 --chunk 128 --cuda-graph 0 --vram-reserve-gb 0.375 --cpu-threads 10 --promote 3`, private profile, combined tokens, and private top-1 output. No MTP/lookup flags; inherited managed overrides and `NC_EPROF_SAVE` are removed.
- Exactly 2,048 combined token IDs with per-chunk, combined-file, and canonical-ID hashes; exactly 1,023 scored positions and one identical position set across each phase.
- Fresh private profile per arm; initial/final private hashes and before/after master hashes. Exact binary hashes at preflight and after every arm.
- MemAvailable before/min/after receipts, 8 GiB watchdog, 16 GiB minimum before an 8 GiB arena load, separate stdout/stderr, process-group terminate/drain cleanup, full-arena/no-clamp checks, and direct-launch `FAILED` invalidation.
- Pre-registered allowance policy: `floor + 2*ceil(sqrt(floor+1)) + 2`. Default uses `ref_a` versus `ref_b` as its floor and compares candidate-off against both references. Mechanism uses `matched_pre` versus `matched_post` as its floor and compares direct against both controls.
- Fixed receipts are `receipts/nemo-prefill-quality/default.json` and `mechanism.json`. Execution first marks the relevant receipt `running/pass=false`; dry runs never create or replace pass receipts.
- The scorer path does not emit HTTP request-end counters. Counter lines are recorded if present, but their absence is not incorrectly treated as a scoring failure.

## CPU verification performed

Working directory for these commands: `<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219`.

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B harness/prefill_bench/quality_fixtures/test_teacher_forced_prefill.py -v
PYTHONDONTWRITEBYTECODE=1 python3 -B harness/prefill_bench/teacher_forced_prefill.py --phase default --dry-run --out receipts/nemo-prefill-quality/dry-runs/default
PYTHONDONTWRITEBYTECODE=1 python3 -B harness/prefill_bench/teacher_forced_prefill.py --phase mechanism --dry-run --out receipts/nemo-prefill-quality/dry-runs/mechanism
PYTHONDONTWRITEBYTECODE=1 python3 -B harness/prefill_bench/teacher_forced_prefill.py --validate-receipts
```

Results:

- AST syntax checks: PASS for implementation and tests.
- Synthetic CPU tests: **11 passed, 0 failed**. Coverage includes position-set mismatch/count, token count/hashes, noise math, default and mechanism comparisons, exact candidate-hash binding, missing receipts, tuned allowance/plan drift, dry-run refusal, env/command shape, clamp, and direct-launch failure.
- Dry-run plan assertions: PASS for arm order, exact expected hashes, formula, ctx=2176, no MTP, and direct's one-variable delta.
- Default plan SHA-256: `c46f152c59ee74296e339e64db54dbd0b5054d200cd32395a6bc64a120590791`.
- Mechanism plan SHA-256: `be7aeeef04f7fb490dd5025159fd098e8e566fe729f4c23ef780278c228914a5`.
- Real receipt validation: exit **2**, as required, because `default.json` is missing. Neither real pass receipt exists after testing.

## Bracket-driver fail-closed contract

`run_prefill_bracket.py` was absent and remains the bracket worker's file. Before its first arm, the bracket driver must import this module from the same `harness/prefill_bench/` directory and call:

```python
quality = validate_bracket_receipts(
    PERF / "receipts/nemo-prefill-quality",
    candidate_sha256=EXPECTED_CANDIDATE_SHA256,
    reference_sha256=EXPECTED_REFERENCE_SHA256,
)
```

`QualityGateError` must abort bracket preflight. The validator requires both passing execute receipts, exact arm order/env/cmd, exact candidate/reference hashes, private-profile and token identity, RAM floors, 1,023-position identity, the unchanged allowance formula, and the pre-registered plan hash. Missing, running, dry-run, aborted, malformed, stale, or wrong-hash evidence refuses startup.

## Supervisor commands only after separate GPU authorization

External prerequisites remain: approved GPU window, router inactive, GPU idle, performance governor, required native tests on the exact candidate, outer GPU lock, and the review's other bracket prerequisites.

```bash
cd <L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219
PYTHONDONTWRITEBYTECODE=1 python3 -B harness/prefill_bench/teacher_forced_prefill.py --phase default --execute
PYTHONDONTWRITEBYTECODE=1 python3 -B harness/prefill_bench/teacher_forced_prefill.py --phase mechanism --execute
PYTHONDONTWRITEBYTECODE=1 python3 -B harness/prefill_bench/teacher_forced_prefill.py --validate-receipts
```

## Not run and remaining risk

- No engine, model, unit binary, probe, scorer, or GPU job ran. Real preflight, live RAM/watchdog behavior, and process cleanup have not been exercised against a scorer.
- No top-1 or KLD measurement is claimed. Candidate KLD remains **unmeasured**.
- The bracket owner still needs to wire the exported validator into its driver; no bracket driver was present to modify within this seat's scope.
