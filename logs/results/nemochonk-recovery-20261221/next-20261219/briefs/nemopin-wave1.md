> Sanitized archive of `.local/nemochonk-recovery/next-20261219/briefs/nemopin-wave1.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 1: nemopin — design the smallest useful partial-pinning experiment

Authority: the human user explicitly approved Wave 1 in the latest message. This is a CPU-only, read-only design audit using the existing seat and checkout.

## Scope and deliverable

Work from `<L3MS_ROOT>`. Read the binding shared instructions and worker-3 brief in `logs/results/nemochonk-20261218/WORKER-PLAN-20261219.md`.

Write only **`.local/nemochonk-recovery/next-20261219/pinning/design.md`**. If it exists, use a fresh suffixed filename and report the path; never overwrite existing evidence.

Focus on the current chonk.cpp binary and `logs/results/nemochonk-20261218/chonk-ab/run3/chonk_pinned_ub4096/chonk_pinned_ub4096.log#L177`. Leave upstream streaming compatibility to nemollama and Strata transport to nemoadastrata.

## Required investigation

1. Trace Linux registration defaults at `vendor/llama.cpp-chonk/ggml/src/ggml-cuda/ggml-cuda.cu#L189`, whole-group eligibility at `src/llama-moe-cache.cpp#L2101`, prefetch at `src/llama-moe-cache.cpp#L2944`, and borrowed compute-buffer groups. Separate requested switches, initialized groups and actual execution. Treat the launcher’s 61% pinning comment as unverified. **Do not force registration on this host.**
2. Compare bounded staging with pinning complete layers in separate groups. Account for page alignment, both matrices, pinned bytes, pageable fallback, duplicated pages, allocation failure, teardown and prompt-cache growth. A fully pinned layer costs **1,632 MiB before overhead**. Give feasible whole-layer budgets and a way to select layers by measured miss bytes.
3. Propose observable counters and a RAM admission rule. The old run started at 50,037 MiB available and fell to 1,553 MiB. That observed drop plus an 8 GiB target suggests **56,676 MiB** available before a repeat under similar conditions. This is an estimate, not a guarantee. Distinguish a diagnostic full-pin run from an everyday configuration. **Never weaken existing checks to make an arm run.**
4. Design for preserving GPU-side expert caching while recovering host RAM. Return the smallest useful experiment, its expected memory/performance trade-off, and the counters that would prove the intended path executed.

## Constraints and verified starting state

Only write the assigned report. Preserve the dirty checkout, vendor trees, recovered artifacts and other workers’ outputs. **No builds, inference, GPU work, service changes, commits, pushes, new worktrees or worker dispatch. Keep the router paused.**

At dispatch the router was `inactive`, MemAvailable was 48,461 MiB, and these identities matched the plan:
- `vendor/llama.cpp-chonk`: `e5d71b5898c758d9eb3f5a1ab464c41848afb9e7`; working diff SHA-256 `92767bf9480a2dd6dd9b0738b62b900cab4c2196b2da85969bbd9004d5125321`.
- `vendor/strata-nemochonk-ab/src-pre`: `545158e5bb1efe057a134a6117883744731b8b47`; working diff SHA-256 `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`.
- `bench-models/nemochonk-kld.sh`: SHA-256 `68545b65498e634d60212c0fb4a1b6b43c36c3235b4a217b4a3c6bdfd34871c1`.

Report any drift before drawing conclusions. Return paths, file/line evidence, uncertainties, and exactly one recommended next experiment or a reason to stop. Never use `/tmp` for deliverables. When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/next-20261219/pinning/design.md` (or the reported suffixed report).
