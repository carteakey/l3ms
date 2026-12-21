> Sanitized archive of `.local/nemochonk-recovery/nemoport2/reopen.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Recovery follow-up: nemoport2 (task-026)

Resume your existing NemoChonk GPU prefill port from this chat. Do not redesign it. The reboot deleted `/tmp/<WORK_DIR>`; your original spec and completed report are archived at `.local/nemochonk-recovery/tasks/task-026.spec.md` and `.result.md` under `<L3MS_ROOT>`.

Recreate the exact delivered artifacts in `<L3MS_ROOT>/.local/nemochonk-recovery/nemoport2/`:
- `strata-chonk-prefill.patch` (the new delta only; never reapply the pre-existing dirty-baseline patch)
- `recovery.md` with the intended dirty `src-pre` baseline, artifact SHA-256, exact `git apply --check` command and result, and anything you could not recover
- any small companion report or arms file you originally produced

Constraints: CPU-only recovery. No GPU, model launch, benchmark, commit, push, serving change, or heavy build while `llama-swap` is active. Do not edit shared `src-pre`, `src-v3`, the main l3ms checkout, or another seat's worktree. Use your chat context and your own surviving worktree; ask the supervisor before creating a new worktree. `/tmp` is volatile, so write only to the recovery directory above or your own persistent worktree.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/nemoport2/recovery.md`.
