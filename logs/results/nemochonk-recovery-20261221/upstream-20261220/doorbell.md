> Sanitized archive of `.local/nemochonk-recovery/upstream-20261220/doorbell.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Orcherd stale supervisor doorbell report

- **Action:** Searched public `carteakey/orcherd` issues for `doorbell`, `supervisor terminal`, and `stale session`; reviewed likely matches #70, #74, #30, and #14. No exact duplicate was found, so I created a new public issue labeled `agent-feedback`.
- **Issue:** https://github.com/carteakey/orcherd/issues/87
- **Title:** Supervisor doorbells silently target a missing hc terminal after session turnover
- **Verification:** `gh issue create -R carteakey/orcherd --label agent-feedback --title 'Supervisor doorbells silently target a missing hc terminal after session turnover' --body-file <report-path>` passed. `gh issue view 87 -R carteakey/orcherd --json number,title,body,url,state,labels` passed (1/1), confirming the open issue, intended sanitized body, URL, and label.
- **Scope:** Only the authorized public issue was created. No code edits, commits, GPU or service operations, seat rebinds, or issue comments were made; pre-existing worktree changes were left untouched.
- **Branch/commit:** `main` at `dec3d57d8263395efc909723d853f8ea65045c7f`; no commit created. The pre-existing `git diff --stat` was 14 files changed, 1501 insertions(+), 71 deletions(-), none from this task.
- **Not run:** No root-cause investigation, recovery rebind, or software tests; this was an issue-reporting task only.
- **Remaining risk:** Root cause is undetermined. The issue records the observed behavior, manual workaround, and requested safeguards without speculating about cause.
