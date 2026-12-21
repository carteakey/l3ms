> Sanitized archive of `.local/nemochonk-recovery/nemokldwire/reopen.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Recovery follow-up: nemokldwire (task-013)

Resume your existing KLD pairing, eprof-readonly, and steady-metric hygiene work from this chat. Do not redesign it. The reboot deleted `/tmp/<WORK_DIR>`; your original spec and completed report are archived at `.local/nemochonk-recovery/tasks/task-013.spec.md` and `.result.md` under `<L3MS_ROOT>`.

Recreate the exact delivered artifacts in `<L3MS_ROOT>/.local/nemochonk-recovery/nemokldwire/`:
- `kld-gate-wiring.patch`
- `eprof-readonly.patch` and `eprof-readonly-live-incremental.patch` if they were distinct deliverables
- `fixtures/` and `baseline/SHA256SUMS`
- `offline-verification.log`
- `recovery.md` with intended baselines, artifact SHA-256 values, exact verification commands/results, and anything you could not recover

Constraints: CPU-only recovery. No GPU, model launch, benchmark, commit, push, serving change, or heavy build while `llama-swap` is active. Do not edit the live checkouts; the current uncommitted `bench-models/nemochonk-kld.sh` may already contain related work, so preserve it and report overlap rather than overwriting it. Use your chat context and your own surviving worktree; ask the supervisor before creating a new worktree. Write only to the recovery directory above or your own persistent worktree, never `/tmp`.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/nemokldwire/recovery.md`.
