> Sanitized archive of `.local/nemochonk-recovery/nemopin/reopen.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Recovery follow-up: nemopin (task-032)

Resume your existing pinned-host and overlapped GPU decode-miss-fetch work from this chat. Do not redesign it. The reboot deleted `/tmp/<WORK_DIR>`; your original spec and completed report are archived at `.local/nemochonk-recovery/tasks/task-032.spec.md` and `.result.md` under `<L3MS_ROOT>`.

Recreate the exact delivered artifacts in `<L3MS_ROOT>/.local/nemochonk-recovery/nemopin/`:
- `strata-decode-prefetch.patch`
- `recovery.md` with the intended baseline, artifact SHA-256, exact `git apply --check` command and result, and anything you could not recover
- any companion report or arms file you originally produced

Constraints: CPU-only recovery. No GPU, model launch, benchmark, commit, push, serving change, or heavy build while `llama-swap` is active. Do not edit shared `src-pre`, `src-v3`, the main l3ms checkout, or another seat's worktree. Use your chat context and your own surviving worktree; ask the supervisor before creating a new worktree. Write only to the recovery directory above or your own persistent worktree, never `/tmp`.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/nemopin/recovery.md`.
