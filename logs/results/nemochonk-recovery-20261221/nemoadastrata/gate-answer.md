> Sanitized archive of `.local/nemochonk-recovery/nemoadastrata/gate-answer.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Ruling for nemoadastrata

1. Follow the persistent recovery instructions (A). Deliverables and reports go only to `<L3MS_ROOT>/.local/nemochonk-recovery/nemoadastrata/`. Do not use `/tmp/<WORK_DIR>` or any other `/tmp` path. The older dispatch text is superseded on paths and build gating.
2. You may create one detached worktree at `<L3MS_ROOT>-wt/nemoadastrata`, based on `nemochonk-engine` from `vendor/polystrata-lean`. Use `--detach` so you do not collide with the existing `vendor/adastrata-nc` checkout. Do not edit `vendor/polystrata-lean`, `vendor/adastrata-nc`, or the main l3ms checkout. If that path already exists, stop and ask instead of deleting or reusing it blindly.
3. Do not run the cmake/ninja build now. `llama-swap` and the Strata Qwen4 host are resident and consume substantial RAM; the workspace rule requires a quiet host for heavy builds. You may do code reading, patch generation, `git apply --check`, shell/Python syntax checks, and other lightweight static verification. I will authorize a build only in a separate window after the router is stopped with the user's approval.

No GPU, model launch, benchmark, commit, push, or serving change is authorized. Keep the anti-bloat scope and read both AGENTS.md files first.
