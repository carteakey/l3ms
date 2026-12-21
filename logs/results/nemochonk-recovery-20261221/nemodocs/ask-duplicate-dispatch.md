> Sanitized archive of `.local/nemochonk-recovery/nemodocs/ask-duplicate-dispatch.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

Wave 8 nemodocs is already finished and settled; this is a duplicate-dispatch report, not new work.

Status: `task-014` is `completed`, `completed_at 2026-12-19T20:45:26Z`, `submitted_by nemodocs`,
result body stored (11,132 B) from `.local/nemochonk-recovery/nemodocs/recovery.md`. Inbox is empty (0 unread).
Nothing is pending from this seat.

Why this gate exists: dispatch `disp-028` (retry of `disp-020`, created 2026-12-19T20:41:56Z)
is still `running`/`working` in `orcherd status` for the same task. It is the third delivery of the same wave-8
brief (`disp-020`, `disp-028`, `disp-017` all carried identical text). The task
settled on the first `orcherd done`, so the retry now has no task to settle:

```
$ orcherd done task-014 --result-file .local/nemochonk-recovery/nemodocs/recovery.md
{"error": "validation error: cannot `done` task 'task-014': status is already completed; use
 `orcherd ask` to message the supervisor, or have the supervisor run `orcherd task reopen
 task-014`", "ok": false}
```

Requested action: settle or cancel dispatch `disp-028` (and `disp-017` if it is still open)
as a duplicate, or tell this seat to hold. Do not reopen the task unless you want changes; the deliverable is on
disk and verified.

Delivered, both rewritten in place and committed to the worktree (uncommitted, no commit made per the brief):

- `logs/results/nemochonk-kld-20261218-omni4pre8/README.md` (179 lines): 8-chunk gate record. Top-1 91.609589%
  over 4,088 positions against a 99.976% floor (`ref-rerun-floor.log:56`), gap 8.366411 pp, one-sample SE
  0.433617 pp. Per-chunk 97.26 / 88.45 / 88.45 / 96.28 / 88.06 / 88.06 / 97.46 / 88.85 percent.
- `logs/results/nemochonk-kld-20261218-omni4pre/README.md` (167 lines): 2-chunk ladder. Rows 92.661448 (default),
  93.835616 (A), 93.346380 (B), 93.346380 (rawconv0) against a 100.000% floor.
- `.local/nemochonk-recovery/nemodocs/recovery.md`: report plus every number with file and line.
- McNemar as counts: A vs B 18/13 exact p 0.473130; A vs rawconv0 20/15 p 0.499560; B vs rawconv0 18/18
  p 1.000000; default vs frozen A 12/24 p 0.065245; default vs B 17/24 p 0.348889; default vs rawconv0 16/23
  p 0.336784; A vs omni4pre8 refused rc=1 (`position counts differ: 1022 vs 4088`).

Gate status recorded in both files, per the archived `nemo-review` report: top-1 only, no candidate KLD, unpaired
against the reference floor, no promotion verdict. No GPU job, no model launch, no build, no commit, no push, no
serving change, nothing written to `/tmp`.

Open items for the supervisor are listed at the end of `recovery.md` (candidate logits path for a real KLD gate, a
per-position reference-floor pairing, a same-config 8-chunk control repeat to test the default-versus-frozen
1.174168 pp gap, and dated master profiles per arm).
