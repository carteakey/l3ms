> Sanitized archive of `.local/nemochonk-recovery/next-20261219/bench/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Result: NemoChonk Wave 2 Benchmark Harness

## Recovery notice

This is a recovery session for `task-025` (dispatch `disp-013`).
The previous terminal `t13h` was released accidentally at 2026-12-19 22:46 UTC.
No `bench/` output directory had been created at that point, so no partial
deliverable was lost. This session created the output directory fresh and
completed all deliverables from the original brief.

## Output path

```
<L3MS_ROOT>/.local/nemochonk-recovery/next-20261219/bench/
```

The directory did not exist at dispatch. Created fresh. No suffix needed.

## Live HEAD and commit confirmation

- Live HEAD: `dec3d57d8263395efc909723d853f8ea65045c7f`
- **No commit was created.** No branch was created. No push was performed.
- All work is under `.local/` (git-ignored). No tracked file was modified.
- Pre-existing dirty state in the repo (modified tracked files, untracked
  files) was present before this session and was not touched.

## Source identity verification

All four identities match the governing plan:

| Tree | Expected HEAD | Actual HEAD | Expected diff SHA-256 | Actual diff SHA-256 | Match |
|---|---|---|---|---|---|
| `vendor/llama.cpp-chonk` | `e5d71b58...` | `e5d71b58...` | `92767bf9...` | `92767bf9...` | ✓ |
| `vendor/strata-nemochonk-ab/src-pre` | `545158e5...` | `545158e5...` | `5ffaa30a...` | `5ffaa30a...` | ✓ |

Full `git status --short` output for both trees is in `verification.log`.

## Files created

| File | Size (bytes) |
|---|---|
| `experiment.json` | 7,329 |
| `dryrun_adapter.py` | 8,552 |
| `replay_offline.py` | 8,447 |
| `make_fixtures.py` | 8,623 |
| `run_tests.py` | 10,513 |
| `README.md` | 6,472 |
| `verification.log` | 8,013 |
| `result.md` | (this file) |
| `fixtures/` (8 files) | 455 – 3,149 each |
| `tmp/` | (empty, TMPDIR redirect) |

Total: 7 deliverable files + 8 fixture files + 1 empty tmp directory.

## Verification commands and results

### Test suite

```
$ TMPDIR=$PWD/tmp TEMP=$PWD/tmp TMP=$PWD/tmp python3 run_tests.py
Results: 17/17 passed, 0 failed
```

Per-group breakdown:

| Group | Passed | Failed | Status |
|---|---|---|---|
| 1-valid-run2-replay | 2 | 0 | PASS |
| 2-valid-run3-replay | 2 | 0 | PASS |
| 3-auto-pinned-distinct | 1 | 0 | PASS |
| 4-missing-fields-unknown | 2 | 0 | PASS |
| 5-4325-vs-4096-flagged | 2 | 0 | PASS |
| 6-mismatched-workload-refused | 1 | 0 | PASS |
| 7-existing-output-refused | 2 | 0 | PASS |
| 8-dryrun-emits-plan | 3 | 0 | PASS |
| 9-identity-collision-refused | 1 | 0 | PASS |
| 10-bad-prompt-length-refused | 1 | 0 | PASS |

### Dry-run on real experiment.json

```
$ python3 dryrun_adapter.py experiment.json
Exit code: 0 (valid)
```

Emits 5-arm plan (S/A/B/C/D) with distinct runtime identities:
- S: `auto:gdp3-compact:prefetch-1:graph-default`
- A: `auto:gdp3-compact:prefetch-0:graph-0`
- B: `pinned:gdp3-compact:prefetch-0:graph-0`
- C: `pinned:gdp3-compact:prefetch-0:graph-1`
- D: `pinned:gdp3-compact:prefetch-1:graph-1`

Runtime-only fields (executable SHA-256, model shards, profile fingerprint,
actual prompt tokens) are `"unknown"` as required.

### Offline replay on real run2/run3

```
$ python3 replay_offline.py --run2 .../run2/summary.json --run3 .../run3/summary.json
```

- run2: 4 arms, source SHA-256 `3950f501...`, preserved byte-for-byte
- run3: 3 arms, source SHA-256 `cc925a57...`, preserved byte-for-byte
- **4325-vs-4096 flags found in both runs** (6 occurrences in run2, 6 in run3
  for pp4096 alone; additional flags for pp2048=2191 and pp512=509 drift)
- Reproducible fields: `arm`, `startup_s`, `peak_vram_mib`, `min_ram_mib`,
  `exact`, `short_tg_med`, `steady_tg`, `steady_mean`
- Not comparable: `pp` (prompt_n), `executable_sha256`, `effective_env`,
  `model_shard_hashes`, `workload_hash`, `profile_fingerprint`, `load_mode`,
  `cache_mode`

### Located 4,325-token original examples

Found in both run2 and run3:
- `run2/summary.json` — `chonk_nomtp_ub4096` → pp4096: `prompt_n: 4325`
- `run3/summary.json` — `chonk_cpushare25_ub4096` → pp4096: `prompt_n: 4325`
- `run3/summary.json` — `chonk_pinned_ub4096` → pp4096: `prompt_n: 4325`
- Raw log confirmation: `run2/chonk_nomtp_ub4096/chonk_nomtp_ub4096.log:191`

Synthetic regression fixture `fixtures/run_4325_mismatch.json` also included.

## What was not run

- No builds.
- No inference or benchmarks on a model.
- No GPU work.
- No model launch.
- No service change. `llama-swap.service` was not touched.
- No commit, push, branch, or worktree.
- No new worker dispatch.
- No edits to any live tracked file.
- No edits to `NEXT-PLAN.md` or `WORKER-PLAN-20261219.md`.

## Remaining risks and unknown fields

1. **Runtime identity fields are `unknown` in the dry-run.** The actual
   executable path/SHA-256, effective environment after launcher decision,
   model shard hashes, and profile fingerprint must be captured by the
   launcher at runtime. The dry-run adapter marks them `"unknown"` and the
   experiment definition lists them as required identity fields.

2. **Legacy summaries lack structured identity.** run2/run3 do not record
   load mode, cache mode, workload hash, or executable identity as structured
   fields. Load mode is inferred from arm name (heuristic). Cross-run
   comparison of these fields is not possible from the summaries alone.

3. **Prompt length drift is systemic.** All three pp labels (512, 2048, 4096)
   show drift in historical data (509, 2191, 4325 actual). The experiment
   definition sets `prompt_length_tolerance: 0` and requires exact matches.
   The first real GPU window must verify actual templated token counts before
   accepting any pp-labeled result.

4. **Profile fingerprint interface not called.** The brief says to reuse
   `maintenance/profile_resolver.py`'s fingerprint interface near line 914
   (`build_experiment_fingerprint`). This was inspected and understood but
   not called, because doing so would require resolving a live profile from
   `llama-swap.yaml`, which is a serving-config read. The experiment definition
   includes `profile_fingerprint` as a required per-arm identity field to be
   captured at runtime.

5. **`LLAMA_MOE_CACHE_IN_GRAPH` default is unverified.** The S arm uses
   `null` (unset) for this variable, rendered as `graph-default` in the
   runtime identity. The actual default value in the binary is not confirmed
   by this CPU-only work.
