> Sanitized archive of `.local/nemochonk-recovery/nemoreview2/recovery-note.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Supervisor recovery note: nemoreview2

Your earlier seat never got past quota errors, so start task `task-029` fresh from the archived original spec at `<L3MS_ROOT>/.local/nemochonk-recovery/tasks/task-029.spec.md`.

Perform the read-only quality-gap audit and write `quality-gap-audit.md` plus `recovery.md` to `<L3MS_ROOT>/.local/nemochonk-recovery/nemoreview2/` instead of `/tmp`. Use the committed run4 evidence: chonk.cpp mean KLD 0.003345 and 97.994% top-1 versus Strata's 91.61% top-1-only result. Also read the archived Wave-8 audit at `.local/nemochonk-recovery/tasks/task-020.result.md`; do not repeat its already-closed measurement defects unless new evidence requires it.

CPU-only, read-only review: no GPU, model launch, benchmark, commit, push, serving change, heavy build, or source edits. Distinguish static analysis from measured facts and do not claim a candidate KLD pass for Strata. Never write deliverables to `/tmp`.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/nemoreview2/recovery.md`.
