> Sanitized archive of `.local/nemochonk-recovery/nemoscratch/reopen.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Recovery follow-up: nemoscratch (task-006)

Resume your existing compact chunk-scratch and skew-aware slot-allocator work from this chat. Do not redesign it. The reboot deleted `/tmp/<WORK_DIR>`; your original spec and completed report are archived at `.local/nemochonk-recovery/tasks/task-006.spec.md` and `.result.md` under `<L3MS_ROOT>`.

Recreate the exact delivered artifacts in `<L3MS_ROOT>/.local/nemochonk-recovery/nemoscratch/`:
- `strata-scratch-skew.patch` (or the separate patches you originally delivered, with their original names)
- `recovery.md` with each intended baseline, artifact SHA-256, exact `git apply --check` command and result, and anything you could not recover
- any companion report or arms file you originally produced

Constraints: CPU-only recovery. No GPU, model launch, benchmark, commit, push, serving change, or heavy build while `llama-swap` is active. Do not edit shared `src-pre`, `src-v3`, the main l3ms checkout, or another seat's worktree. Use your chat context and your own surviving worktree; ask the supervisor before creating a new worktree. Write only to the recovery directory above or your own persistent worktree, never `/tmp`.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/nemoscratch/recovery.md`.
