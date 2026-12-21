> Sanitized archive of `.local/nemochonk-recovery/nemoport/recovery-note.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Supervisor recovery note: nemoport

Resume task `task-011` from this chat. The reboot deleted `/tmp/<WORK_DIR>`; the original spec is archived at `<L3MS_ROOT>/.local/nemochonk-recovery/tasks/task-011.spec.md`.

Continue the hybrid CPU+PCIe prefill rebase from your existing context. Recover your delta and arms into `<L3MS_ROOT>/.local/nemochonk-recovery/nemoport/`, including `recovery.md`, any patch, intended baseline, SHA-256, and exact verification receipts. Coordinate with `nemoport2`: its raw-expert H2D ring is a different patch, so do not overwrite or duplicate its files.

CPU-only: no GPU, model launch, benchmark, commit, push, serving change, or heavy build while `llama-swap` is active. Do not edit shared `src-pre`, `src-v3`, the main checkout, or another seat's worktree. Ask before creating a new worktree. Write only to your recovery directory or your own persistent worktree, never `/tmp`.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/nemoport/recovery.md`.
