> Sanitized archive of `.local/nemochonk-recovery/next-20261219/wave2-briefs/nemoquant-bench.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 2 benchmark worker brief

Seat: `nemoquant`.
Task: build one declarative NemoChonk experiment and an offline replay adapter.
Authorization: CPU-only implementation on isolated copies. The user approved Wave 2 at 2026-12-19 22:38 UTC.

## Output boundary

Work from `<L3MS_ROOT>`.
Write only under `.local/nemochonk-recovery/next-20261219/bench/`.
That directory does not exist at dispatch. Create it.
If it exists when you start, use `bench-2/` or the next free suffix. Report the exact path.
Set `TMPDIR`, `TEMP`, and `TMP` to a directory inside your output directory.
Do not write deliverables to `/tmp`.

Do not edit any live tracked file.
Do not edit directories that belong to other workers.
Do not edit `NEXT-PLAN.md` or `WORKER-PLAN-20261219.md`.
The supervisor owns those files.

## Hard constraints

No builds.
No inference or benchmarks on a model.
No GPU work.
No model launch.
No service change.
No commit or push.
No new worktree.
No new worker dispatch.
Keep `llama-swap.service` inactive.

No branch or commit is authorized.
Any later apply, build, GPU run, or push needs separate written approval.

## Required reading

1. Read `logs/results/nemochonk-20261218/WORKER-PLAN-20261219.md`.
   Focus on the Wave 2 table and the first GPU window design.
2. Read `docs/inference-optimization-framework-20261219.md`.
3. Read `.local/nemochonk-recovery/next-20261219/review/nemollama-v2-supervisor-review.md`.
   Its authorization caveats are binding.
4. Read `logs/results/nemochonk-20261218/chonk-ab/run-chonk.py`.
   `run_chonk_lib.py` is a symlink to this file. Preserve both.
5. Read the run2 and run3 `summary.json` files and the relevant raw logs.
6. Inspect `maintenance/profile_resolver.py` near line 914.
   Reuse its actual profile fingerprint interface. Do not guess a function name.

## Source identities

Record these checks before implementation.
Stop and report drift before drawing conclusions.

- `vendor/llama.cpp-chonk` HEAD must be `e5d71b5898c758d9eb3f5a1ab464c41848afb9e7`.
- Its working diff SHA-256 must be `92767bf9480a2dd6dd9b0738b62b900cab4c2196b2da85969bbd9004d5125321`.
- `vendor/strata-nemochonk-ab/src-pre` HEAD must be `545158e5bb1efe057a134a6117883744731b8b47`.
- Its working diff SHA-256 must be `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`.

A diff hash excludes staged and untracked files.
Record `git status --short` as well.

## Deliverables

Create these items under your output directory:

1. `experiment.json` or one equivalent declarative experiment file.
2. A dry-run adapter for the existing harness.
3. An offline replay tool for the run2 and run3 summaries.
4. Synthetic fixtures and an automated test script.
5. `verification.log` with exact commands and results.
6. `README.md` with usage, format, limits, and a dry-run example.
7. `result.md` with the compact completion report described below.

Keep the implementation small enough to reuse on a second model.

## Experiment requirements

Represent the existing-binary S/A/B/C/D design from the governing plan.
Include adjacent control-candidate-control comparisons.
Do not run the experiment.

Capture these identities for every arm:

- Actual executable path and SHA-256.
- Effective environment after the launcher makes its decision.
- Model shard hashes.
- Workload hash.
- Load mode and cache mode.
- Profile fingerprint.
- Actual templated prompt token count.

Auto and pinned runs must have distinct runtime identities under the same profile.
Never collapse them into one identity.

Use six warmups and at least six measured decodes of 384 tokens in the definition.
Require an actual 4,096-token templated prompt for the pp4096 arm.
Record completion counts separately from timed counts.
Mark absent fields as `unknown` or `null`. Never convert them to zero.

## Offline replay requirements

Replay the existing run2 and run3 summaries without invoking inference.
Preserve the source summaries byte-for-byte.
Report which fields reproduce and which fields are not comparable.

Locate the recorded example with 4,325 actual tokens under a 4,096 label.
Add a regression fixture that rejects or flags this mismatch.
If you cannot locate the original example, say so.
Still add a synthetic 4,325-versus-4,096 fixture.

The adapter must refuse these cases:

- A mismatched workload hash.
- A mismatched actual prompt length.
- An output directory that already contains a run.
- An attempt to overwrite an existing result.
- An auto/pinned identity collision.

## Required tests

Test at least these cases with synthetic fixtures:

1. Valid run2 replay.
2. Valid run3 replay.
3. Auto and pinned arms with one profile but distinct runtime identities.
4. Missing fields remain unknown.
5. The 4,325-versus-4,096 mismatch is flagged.
6. A mismatched workload is refused.
7. An existing output is not overwritten.
8. The dry-run adapter emits the expected arm plan without executing it.

Use lightweight Python tests only.
Do not allocate model-sized fixtures.

## Completion report

Write `result.md` with facts only:

- Exact output path.
- Live HEAD and confirmation that no commit was created.
- Files created and their sizes or diff stat.
- Exact verification commands.
- Pass and fail counts for every test group.
- The dry-run command and its result.
- What you did not run.
- Remaining risks and unknown fields.

Before completion, run `orcherd inbox` and handle any supervisor message.
Then run:

`orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/next-20261219/bench/result.md`

Use the suffixed path if you had to choose one.
End your turn after `done`.
