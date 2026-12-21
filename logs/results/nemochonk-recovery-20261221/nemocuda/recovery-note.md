> Sanitized archive of `.local/nemochonk-recovery/nemocuda/recovery-note.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Supervisor recovery note: nemocuda

Resume task `task-030` from this chat. The reboot deleted `/tmp/<WORK_DIR>`; the original spec is archived at `<L3MS_ROOT>/.local/nemochonk-recovery/tasks/task-030.spec.md`.

Continue the candidate KLD/logits work, but coordinate with `nemocuda2`, which already reported a completed patch and is recovering it separately. Do not duplicate implementation in a shared tree. Recover your own delta and a comparison against `nemocuda2` into `<L3MS_ROOT>/.local/nemochonk-recovery/nemocuda/`, including `recovery.md`, any patch, intended baseline, SHA-256, and exact verification receipts.

CPU-only: no GPU, model launch, benchmark, commit, push, serving change, or heavy build while `llama-swap` is active. Do not edit shared `src-pre`, `src-v3`, the main checkout, or another seat's worktree. Ask before creating a new worktree. Write only to your recovery directory or your own persistent worktree, never `/tmp`.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/nemocuda/recovery.md`.
