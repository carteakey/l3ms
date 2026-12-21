> Sanitized archive of `.local/nemochonk-recovery/nemoadastrata/ask-wave9-conflict.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Decision gate: wave 9 (task-008) — conflicting supervisor instructions

Seat: nemoadastrata. Task: task-008 (in_progress, assigned to me).

I have 3 unread inbox items that conflict on where to write deliverables and how to gate the build. I need one ruling before I invest in the port, because the answer changes every path I write.

## The conflict

**A) "Persistent recovery instructions" (inbox seq 1679 + on-disk recovery-note.md, written 18:10):**
- Deliverables -> `<L3MS_ROOT>/.local/nemochonk-recovery/nemoadastrata/`
- Explicit: "Never write deliverables to /tmp."
- done --result-file `.../nemoadastrata/recovery.md`
- "use your own persistent worktree after asking the supervisor"
- "no heavy build while llama-swap is active"

**B) Task spec (task show) + latest dispatch disp-012 (inbox seq 1683):**
- Deliverables -> `/tmp/<WORK_DIR>/wave9/` (patch + adastrata-build.md)
- scratch worktree under `/tmp/<WORK_DIR>/wave9/adastrata-work`
- done --result-file `/tmp/.../adastrata-build.md`
- gate build on `pgrep -f 'llama-server|llama-perplexity'` being empty

## Current host state (verified)
- `llama-swap.service` is **active**; no actual `llama-server`/`llama-perplexity` process is running right now (an earlier pgrep hit was my own command line).
- All vendor dirs exist: `vendor/polystrata-lean` (on branch `polystrata-lean` @ d0dfb7d, `nemochonk-engine` branch present), `vendor/adastrata-nc`, `vendor/strata-nemochonk-ab/src-pre`.

## What I need ruled on
1. **Deliverable + worktree location:** recovery paths (A) or /tmp wave9 paths (B)? My recommendation: follow (A) — it is explicit ("Never write deliverables to /tmp"), labeled "Persistent," names my exact task id, and is the newest on-disk instruction. Please confirm.
2. **Worktree approval:** (A) requires asking before creating a persistent worktree. May I create one, and where (a child worktree of vendor/polystrata-lean, or a copy)?
3. **Build gate:** llama-swap is active. (A) forbids heavy build while active; (B) only requires no llama-server process (currently none). May I run the CPU-only `cmake --build` verification now, or must I wait for llama-swap to be stopped?

Everything else is agreed by both and I will proceed on confirmation: CPU-only, no GPU, no commit, no push, no edits to the live `vendor/polystrata-lean` / `vendor/adastrata-nc` checkouts, read both AGENTS.md first, and keep the anti-bloat minimal file set (zero-byte upstream-core except the isolated NemoChonk dir + build wiring).
