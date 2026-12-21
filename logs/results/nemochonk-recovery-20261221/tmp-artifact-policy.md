> Sanitized archive of `.local/nemochonk-recovery/tmp-artifact-policy.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Orcherd task: make persistent artifact paths mandatory

## Learning to preserve

The 2026-12-19 reboot deleted `/tmp/<WORK_DIR>`, including Wave-8/9 specs, patches, compile receipts, and worktrees. `/tmp` is also RAM-backed tmpfs on this host, so using it for large builds contributes to the RAM pressure the user reported. Recovery required reconstructing artifacts from archived Orcherd reports, chat context, and git objects. One resumed worker also recreated a `/tmp` worktree and compiled while `llama-swap` was active, contrary to the recovery guardrail.

## Required change

Update the model-launch/Orcherd worker workflow so every future dispatch has explicit persistent deliverable paths and resource guardrails before work starts.

Acceptance criteria:
1. Update `.agents/skills/model-launch/SKILL.md` and the relevant worker-dispatch template or brief to state: deliverables, patches, reports, logs, and worktrees must live under an approved persistent root such as `l3ms/.local/<experiment>/` or `<L3MS_ROOT>-wt/`; `/tmp` is disposable scratch only and never the sole copy.
2. Require every worker spec to name its output directory, intended source baseline, no-shared-edit boundary, and whether builds/GPU work are allowed while `llama-swap` is active.
3. Add a lightweight preflight checklist or script that rejects a dispatch whose only deliverable path is under `/tmp`, and document how to archive specs/results before a reboot.
4. Include the 2026-12-19 NemoChonk recovery as a short evidence example, without private chat transcripts or secrets.
5. Run the relevant skill/documentation checks and report exact results. Do not run GPU jobs, restart services, commit, or push without separate supervisor approval.

## Evidence

- `<L3MS_ROOT>/.local/nemochonk-recovery/`
- `<L3MS_ROOT>/logs/results/nemochonk-20261218/NEXT-PLAN.md` (post-restart addendum)
- Recovered reports under `.local/nemochonk-recovery/*/recovery.md`

Deliverable: a small patch plus a verification report in a persistent supervisor-approved directory. This task is documentation/workflow hardening only.
