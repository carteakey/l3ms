> Sanitized archive of `.local/nemochonk-recovery/nemo-review/reopen.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Recovery follow-up: nemo-review (task-020)

Resume your existing Wave-8 adversarial audit from this chat. Do not repeat the whole audit unless something is missing. The reboot deleted `/tmp/<WORK_DIR>` and `/tmp/<WORK_DIR>`; your original spec and completed report are archived at `.local/nemochonk-recovery/tasks/task-020.spec.md` and `.result.md` under `<L3MS_ROOT>`.

Recreate the exact saved artifacts in `<L3MS_ROOT>/.local/nemochonk-recovery/nemo-review/`:
- `recompute.py` and `recompute.txt`
- `mcnemar.txt`
- `chunk-check.txt`
- `evidence-sha256.txt`
- `recovery.md` listing what was recovered, what was not, and any corrections to the earlier handoff that remain valid

Constraints: CPU-only, read-only review of the live checkouts. No GPU, model launch, benchmark, commit, push, serving change, heavy build, or edits to shared source files. Use your chat context and the archived report; write only to the recovery directory above or your own persistent worktree, never `/tmp`.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/nemo-review/recovery.md`.
