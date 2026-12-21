> Sanitized archive of `.local/nemochonk-recovery/next-20261219/wave2-briefs/nemokldwire-quality.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 2 KLD worker brief

Seat: `nemokldwire`.
Task: merge the NemoChonk quality-gate wiring on isolated copies.
Authorization: CPU-only implementation on isolated copies. The user approved Wave 2 at 2026-12-19 22:38 UTC.

## Output boundary

Work from `<L3MS_ROOT>`.
Write only under `.local/nemochonk-recovery/next-20261219/quality/`.
That directory does not exist at dispatch. Create it.
If it exists when you start, use `quality-2/` or the next free suffix. Report the exact path.
Set `TMPDIR`, `TEMP`, and `TMP` to a directory inside your output directory.
Do not write deliverables to `/tmp`.

Do not edit any live tracked file.
Do not edit directories that belong to other workers.
Do not edit `NEXT-PLAN.md` or `WORKER-PLAN-20261219.md`.
The supervisor owns those files.

Leave the older blocked recovery task `task-013` unchanged.
This is a new merge task, not a recovery replay.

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
   Focus on the Wave 2 quality row and promotion gates.
2. Read `.local/nemochonk-recovery/review/patch-review-2-kld.md`.
3. Read `.local/nemochonk-recovery/next-20261219/review/nemollama-v2-supervisor-review.md`.
   Its authorization caveats are binding.
4. Read the live dirty `bench-models/nemochonk-kld.sh`.
5. Read the live `bench-models/qwen4-strata-kld.py` and the steady-metric code it calls.
6. Review the recovered artifacts listed below.

Recovered inputs:

- `.local/nemochonk-recovery/nemokldwire/kld-gate-wiring.patch`
- `.local/nemochonk-recovery/nemokldwire/fixtures/`
- `.local/nemochonk-recovery/nemokldwire/recovery-verification.log`
- `.local/nemochonk-recovery/nemocuda2/kld-gate-integration-v2.patch`
- `.local/nemochonk-recovery/nemocuda2/nemocuda-logits-v2.patch`
- `.local/nemochonk-recovery/nemocuda2/gate-work/`

Preserve every input byte-for-byte.
Record their SHA-256 values in a baseline manifest.

## Source identities

Record these checks before implementation.
Stop and report drift before drawing conclusions.

- Live `bench-models/nemochonk-kld.sh` SHA-256 must be `68545b65498e634d60212c0fb4a1b6b43c36c3235b4a217b4a3c6bdfd34871c1`.
- `vendor/strata-nemochonk-ab/src-pre` HEAD must be `545158e5bb1efe057a134a6117883744731b8b47`.
- Its working diff SHA-256 must be `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`.

Record the hashes and status of every other live file that you copy.
Do not assume that clean HEAD matches the dirty live files.

## Deliverables

Create these items under your output directory:

1. One merged script patch named `kld-gate-merged.patch`.
2. A baseline manifest with input SHA-256 values.
3. Isolated copies used for apply tests.
4. Synthetic fixtures and an automated test script.
5. `verification.log` with exact commands and results.
6. `README.md` with apply order, modes, limits, and risks.
7. `result.md` with the compact completion report described below.

Produce one semantically merged patch.
Do not concatenate conflicting patches.
Do not include engine implementation changes.
The patch may cover the required script files only.

## Engine interface

Use the recovered `nemocuda2` artifacts as the engine interface reference.
Coordinate with `nemocuda2` only if an interface question remains.
Use one bounded `orcherd send` message or `orcherd ask`.
Do not spawn or resume another seat.
Record any assumption that remains unverified.

## Required behavior

Preserve legacy top-1-only mode.
Keep its result label distinct from a KLD pass.
Add or preserve strict full-logit mode.
Refuse to call top-1-only output a KLD pass.

Support multi-row JSONL pairing.
Reject malformed input and mismatched digests.
Use the same validity mask for `hit_pct` and `tg_steady_mean`.

Freeze every expert profile used by an arm.
Record before and after SHA-256 values.
Use per-arm profile copies and `NC_EPROF_READONLY=1` where supported.
Refuse profile write-back.

Check disk space before strict logits work.
Budget about 4 GiB per Strata logits arm.
Use `df -hlT` for local filesystems only.
Use mocked disk responses for failure tests.
Do not allocate 4 GiB test fixtures.

## Required tests

Apply the candidate patch to fresh copies of the current dirty files.
Test any follow-up patch in the documented order.
Set `GIT_CEILING_DIRECTORIES` during apply tests when needed.
This prevents accidental discovery of the parent live checkout.

Test at least these cases:

1. Actual patch application on isolated copies.
2. Legacy top-1 mode against the baseline behavior.
3. Strict full-logit mode with synthetic logits.
4. Wrong token IDs are refused.
5. Missing chunks are refused.
6. Truncated chunks are refused.
7. Insufficient disk is refused through a mocked response.
8. Repeated labels are refused.
9. Multi-row JSONL pairing succeeds.
10. Malformed pairing input is refused.
11. Mismatched profile digests are refused.
12. Profile hashes remain unchanged after every test.
13. Invalid probes are excluded from both steady metrics.
14. Top-1-only output cannot produce a KLD-pass label.

Use lightweight synthetic executables and fixtures.
No real model or engine run is allowed.

## Completion report

Write `result.md` with facts only:

- Exact output path.
- Live HEAD and confirmation that no commit was created.
- Patch SHA-256 and `git apply --stat` output.
- Baseline and candidate file hashes.
- Exact verification commands.
- Pass and fail counts for every test group.
- What you did not run.
- Remaining interface risks and unknowns.

Before completion, run `orcherd inbox` and handle any supervisor message.
Then run:

`orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/next-20261219/quality/result.md`

Use the suffixed path if you had to choose one.
End your turn after `done`.
