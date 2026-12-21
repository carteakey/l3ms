> Sanitized archive of `.local/nemochonk-recovery/nemocuda2/reopen.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Recovery follow-up: nemocuda2 (task-027)

Resume your existing candidate KLD/logits implementation from this chat. Do not redesign it. The reboot deleted `/tmp/<WORK_DIR>`; your original spec and completed report are archived at `.local/nemochonk-recovery/tasks/task-027.spec.md` and `.result.md` under `<L3MS_ROOT>`.

Recreate the exact delivered artifacts in `<L3MS_ROOT>/.local/nemochonk-recovery/nemocuda2/`:
- `nemocuda-logits.patch`
- `recovery.md` with the intended dirty `src-pre` baseline, artifact SHA-256, exact `git apply --check` command and result, CLI/file format, compile receipt if it survives, and anything you could not recover

Constraints: CPU-only recovery. No GPU, model launch, benchmark, commit, push, serving change, or heavy build while `llama-swap` is active. Do not edit shared `src-pre`, `src-v3`, the main l3ms checkout, or another seat's worktree. The older `nemocuda` seat is also being resumed for the same goal; recover and compare only, do not duplicate edits in a shared tree. Use your chat context and your own surviving worktree; ask the supervisor before creating a new worktree. Write only to the recovery directory above or your own persistent worktree, never `/tmp`.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/nemocuda2/recovery.md`.
