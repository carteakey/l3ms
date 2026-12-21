> Sanitized archive of `.local/nemochonk-recovery/nemoscratch/fix-review-1.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# nemoscratch fix round: independent review blockers S1-S2

Resume your existing chat and fix the recovered compact-scratch/skew-slot work. Read `<L3MS_ROOT>/.local/nemochonk-recovery/review/patch-review-1.md`, especially S1-S2 and the six required algorithm/reporting fixes. Verdict: block; not ready for experimental promotion.

## Required fixes

1. S1: clamp or reject infeasible minimums, fall back to uniform when initial usage exceeds budget, and assert final `used_b <= budget_b` before installing slots or elastic/physical allocation. Add uniform<minimum, minimum>uniform, zero-byte, and MTP-head budget fixtures.
2. S2: preferably separate scratch allocation capacity from compute `opts_.max_chunk`. If you cannot separate them cleanly, document the compute geometry change explicitly, restrict caps to validated geometries, and require teacher-forced top-1/KLD plus MTP A/B before calling the switch safe. Cover non-multiple/remainder caps, WY/register selection, `chunk<=6` paths, and MTP depth/cache boundaries. Do not describe the current switch as allocation-only.
3. Stop allocation on zero gain and define deterministic tie behavior; test flat, zero, and tied profiles.
4. Reject or correctly compose `NC_SKEW_SLOTS` with an explicit `NC_MTP_VRAM_SLOTS` cap instead of silently overriding it. Test MTP on/off and elastic on/off statically.
5. Restrict covered-hit claims to the eligible expert set or fall back for non-GGUF/peer configurations. Report min/mean/max slots and mark nonuniform allocation instead of printing the first layer as uniform.
6. Correct slot-gain arithmetic and comments. Exact current slot size is 3,342,336 bytes; the report's approximate 2.05->0.32 GiB reduction implies 19.85 slots/layer across 28 layers, not +24. Use measured `cudaMemGetInfo`/slot counts later, not unsupported claims. Describe greedy marginal hits-per-byte accurately, not "proportional" allocation.

Split compact scratch and skew allocation into separate patches if they can be separated cleanly, so each can be A/Bed independently. Preserve default-off inertness.

## Persistent baseline and allowed paths

- Exact engine baseline: `<L3MS_ROOT>/.local/nemochonk-recovery/src-pre-baseline.patch`, HEAD in `src-pre-baseline.head`, diff SHA-256 in `src-pre-baseline.sha256` (`5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`). There are no untracked baseline files.
- Original recovered patch: `.local/nemochonk-recovery/nemoscratch/strata-scratch-skew.patch`.
- You may create one detached engine worktree at `<L3MS_ROOT>-wt/nemoscratch-fix` from the saved HEAD, then apply the saved baseline and original patch. If that path exists, stop and ask; do not delete or reuse it blindly.
- Write deliverables only under `.local/nemochonk-recovery/nemoscratch/` or the approved worktree. Never use `/tmp` for deliverables.

## Verification and constraints

CPU-only static/Python fixture tests are allowed. No GPU, model launch, benchmark, router/service change, heavy build, commit, or push while NemoChonk is resident. Do not edit shared `src-pre`, another seat's worktree, or the live blog.

Deliver:
- revised compact and skew patches (separate if cleanly separable), plus a combined apply check;
- `fixtures/` and an offline verification log covering the review's arithmetic and geometry cases;
- `fix-review-1-result.md` with exact changes, intended baselines, SHA-256 values, `git apply --check` commands/results, tests run, and what still requires build/GPU.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/nemoscratch/fix-review-1-result.md`.
