> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/driver/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Offline five-arm driver integration result

- Dispatch: `disp-007`
- Task: `task-022`
- Outcome: **complete for the authorized offline scope**. No live bracket was run.
- Branch/HEAD: `main` at `dec3d57d8263395efc909723d853f8ea65045c7f`
- Commit/push: none

## Scope and deliverables

All task writes are confined to
`.local/nemochonk-recovery/performance-20261219/takeover-20261220/driver/`.
No cache directories or temporary fixtures remain in the driver, manifest,
parser, or quality-component directories.

| File | SHA-256 / purpose |
|---|---|
| `run_prefill_bracket.py` | `080816b85b2e70cb4529ef6fc92dccea975c074d8159c6fa23f642e325887101` |
| `test_driver.py` | `79481542beafce62830281bfadb0ecafd9b8b8dbf886f0eadc210a7f0bf4c160` |
| `README.md` | `34a80e3b0ccadeeecc171fa555e703e22b76fe424a976bbfead682f545c005ee`; commands, thresholds, gates, output schema, and live risks |
| `test-results.log` | Final 13-test result |
| `dry-run.json`, `dry-run.log` | Final non-launching five-arm plan and printed commands |
| `memory-before.txt`, `memory-after.txt` | Host memory around final verification |
| `quality-refusal.log` | Expected refusal because the real default quality receipt is absent |

The final tracked diff stat is 14 files, 1501 insertions, 71 deletions, and the
tracked/untracked status matches the initial shared-worktree state. Those changes
were already present; this task edited no tracked file and no file outside the
authorized driver directory.

## Implemented

- Imports the existing `manifest.py`, `bench_parser.py`, and
  `teacher_forced_prefill.py` without modifying them.
- Runs the required fresh-process order `ref_start -> matched_pre -> direct ->
  matched_post -> ref_end`, with exact command/environment identity and distinct
  private profiles.
- Adapts driver/parser arm names and adds the missing 5/28 coverage, UVA,
  `frac=0`, and `cold mode=1` receipt checks to the delivered parser.
- Preserves positional row association, reps 2–9 measurement, separate streams,
  direct/control receipt rules, conservation inequality, attribution investigation,
  clamp/FAILED rejection, and cross-arm routing checks.
- Calls `validate_bracket_receipts()` before the first arm and layers the dispatch
  RAM policy on those receipts. Supervisor evidence binds review, native, smoke,
  probe/waiver, and GPU-window approval to the exact candidate SHA.
- Enforces **12,288 MiB MemAvailable at every guard sample** and **16,384 MiB
  immediately before each pinned load**. Failed samples are retained in the RAM
  receipt and included in the recorded minimum.
- Records binary/master/private-profile hashes, separate stdout/stderr, RAM before
  and after load/minimum/after arm, `/proc/<pid>/io` where available, and peak GPU
  memory where sampling works. Output paths are confined to new descendants of the
  driver directory; existing paths and symlinks are rejected.
- Pre-registers routing and matched-control drift thresholds in hashed `plan.json`.
  Defaults are exact match (`0` count and `0.0%`) because the authorities supplied
  no numerical allowances. Overrides are accepted only while building the plan.
- Produces `pass`, `fail`, `inconclusive`, or `invalid` evaluations. A pass still
  requires a fresh full-bracket reproduction and never authorizes promotion.
- Marks interrupted arms invalid and writes `ABORTED.json` before releasing the
  outer lock. A read-only independent review found no blocking issue; its interrupt
  receipt finding was fixed and added to the synthetic suite.

## Verification

Working directory for every command:
`.local/nemochonk-recovery/performance-20261219/takeover-20261220/driver/`.

| Check | Result |
|---|---|
| `PYTHONDONTWRITEBYTECODE=1 python3 -B -c 'import ast, pathlib; [ast.parse(pathlib.Path(name).read_text(), filename=name) for name in ("run_prefill_bracket.py", "test_driver.py")]; print("AST syntax: PASS")'` | PASS for both files |
| `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v test_driver.py` | **13 passed, 0 failed** in 0.093 s |
| `PYTHONDONTWRITEBYTECODE=1 python3 -B run_prefill_bracket.py --dry-run --out dry-run-plan > dry-run.json 2> dry-run.log` | PASS; independent JSON assertions confirmed arm order, 12/16 GiB requirements, and no `dry-run-plan` directory |
| `PYTHONDONTWRITEBYTECODE=1 python3 -B -c 'import run_prefill_bracket as d; d.validate_quality_receipts(d.quality.RECEIPT_DIR)'` | Expected nonzero refusal: real `default.json` is missing; recorded in `quality-refusal.log` |

The dry-run unit test mocks `Popen`, live preflight, and quality validation to
prove none is called. Synthetic coverage includes command/env identity, parser
failures, counter bounds, load receipts, routing/drift, exact quality hashes,
supervisor evidence, output confinement, RAM boundaries, and interrupt receipts.

Final host MemAvailable was **50,471 MiB before** and **50,437 MiB after** the
test/dry-run command; a later sample was 50,872 MiB. Every synthetic test also
checked actual MemAvailable before and after itself. All observed values exceeded
12,288 MiB. No actual pinned load occurred; the 16,384 MiB boundary was tested
synthetically.

## Not run and remaining risks

- No engine, model, unit binary, probe, scorer, GPU job, router/service operation,
  governor change, benchmark lock acquisition, commit, or push was performed.
- Live preflight, process monitoring, after-load sampling, and cleanup remain
  untested. On a non-RAM abort, a failed SIGTERM drain is recorded as
  `cleanup_incomplete` without SIGKILL, as required; the supervisor must check for
  an orphaned engine before rerunning or restarting the router.
- The 16 GiB pinned-load minimum does not guarantee the continuing 12 GiB floor
  after an 8 GiB allocation. Roughly 20 GiB practical pre-load headroom is needed
  to avoid an immediate post-pin abort.
- Exact zero-noise defaults can make a real bracket inconclusive. Any numerical
  override must be reviewed and recorded before execution, never tuned from results.
- Real default/mechanism quality receipts are absent, so execution currently
  refuses startup. No throughput, top-1, or KLD result is claimed.
