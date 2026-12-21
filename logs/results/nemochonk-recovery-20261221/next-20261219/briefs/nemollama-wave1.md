> Sanitized archive of `.local/nemochonk-recovery/next-20261219/briefs/nemollama-wave1.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 1: nemollama — isolate chonk.cpp changes

Authority: the human user explicitly approved Wave 1 in the latest message. Resume the existing paused assignment; this is a CPU-only, read-only audit.

## Scope and existing task

Work from `<L3MS_ROOT>`. Continue existing task **`task-016`**; do not create a duplicate task. Read its original brief at `.local/nemochonk-recovery/upstream-chonk-20261219/port-audit-task.md` and the binding shared instructions plus worker-1 brief in `logs/results/nemochonk-20261218/WORKER-PLAN-20261219.md`.

Write only:
- `.local/nemochonk-recovery/upstream-chonk-20261219/port-audit.md`
- `.local/nemochonk-recovery/upstream-chonk-20261219/candidate-arms.md`

If a destination already exists, use a fresh suffixed directory under the same parent and report it; never overwrite existing evidence.

## Required investigation

1. Compare the local six patches with saved core, broadening and sniper patches. Map every useful change to its actual NemoChonk call site, dependencies and a runtime signal proving execution. Keep the two newer llama.cpp commits separate.
2. Verify defaults in `chonk-v2-sniper-strikes.patch`: split-join defaults on when unset; lookahead defaults on only after both streaming and selective streaming are enabled. Design an explicit all-off control. Check stream selection and bookkeeping even with split-join disabled.
3. Inspect the prefill pool constraint at `chonk-v1.1.patch#L3049`: the patch rejects a second non-borrowed cache pool. Explain whether splitting pinned and pageable groups silently disables streaming, and propose a fallback counter that detects it.
4. Return the smallest independently testable change. For lookahead, compare selective streaming with lookahead explicitly off against the identical setup with it on. Count prestage hits and fallback batches; do not attribute the whole streaming stack to lookahead.
5. Read the saved RTX 3090 and RTX 3060 receipts critically. Their noise, hardware, RAM, context and MTP configurations are not our RTX 4070 12 GB no-MTP configuration. Do not start with `strike1_graph`.
6. State the promotion gates: full sm_89 build, default-off/exact-output checks, paired bracketed speed controls, teacher-forced top-1/KLD plus reference noise floor, frozen profiles, RAM/disk guards, and no serving promotion on speed alone.

## Constraints and verified starting state

Only write the assigned report files. Preserve the dirty checkout, vendor trees, recovered artifacts and other workers’ outputs. **No builds, inference, GPU work, service changes, commits, pushes, new worktrees or worker dispatch. Keep the router paused.** Do not fetch or create a staging tree.

At dispatch the router was `inactive`, MemAvailable was 48,461 MiB, and these identities matched the plan:
- `vendor/llama.cpp-chonk`: `e5d71b5898c758d9eb3f5a1ab464c41848afb9e7`; working diff SHA-256 `92767bf9480a2dd6dd9b0738b62b900cab4c2196b2da85969bbd9004d5125321`.
- `vendor/strata-nemochonk-ab/src-pre`: `545158e5bb1efe057a134a6117883744731b8b47`; working diff SHA-256 `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`.
- `bench-models/nemochonk-kld.sh`: SHA-256 `68545b65498e634d60212c0fb4a1b6b43c36c3235b4a217b4a3c6bdfd34871c1`.

Report any drift before drawing conclusions. Return paths, file/line evidence, uncertainties, and exactly one recommended next experiment or a reason to stop. Never use `/tmp` for deliverables. When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/upstream-chonk-20261219/port-audit.md` (or the reported suffixed primary report).
