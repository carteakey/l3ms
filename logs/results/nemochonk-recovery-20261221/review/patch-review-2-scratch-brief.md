> Sanitized archive of `.local/nemochonk-recovery/review/patch-review-2-scratch-brief.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Independent re-review: revised NemoChonk compact/scratch and skew patches

Read-only CPU-only review. Do not edit source, patches, fixtures, shared checkouts, or services. No GPU, model launch, benchmark, heavy build, commit, or push. Write only `<L3MS_ROOT>/.local/nemochonk-recovery/review/patch-review-2-scratch.md`; never use `/tmp` for deliverables.

## Inputs

Original blocking review: `<L3MS_ROOT>/.local/nemochonk-recovery/review/patch-review-1.md`.
Author report: `<L3MS_ROOT>/.local/nemochonk-recovery/nemoscratch/fix-review-1-result.md`.
Revised patches:
- `.local/nemochonk-recovery/nemoscratch/strata-compact-scratch.patch`
- `.local/nemochonk-recovery/nemoscratch/strata-skew-slots.patch`
- `.local/nemochonk-recovery/nemoscratch/strata-scratch-skew-v2.patch`
Fixtures: `.local/nemochonk-recovery/nemoscratch/fixtures/skew_compact_fixtures.py` and `verification-log.txt`.
Exact baseline: `.local/nemochonk-recovery/src-pre-baseline.patch` and sidecars; live dirty tree is `vendor/strata-nemochonk-ab/src-pre`.

## Verify against actual C++, not only the author's model

1. Independently run `git apply --check` for each patch and both combined orders against the current dirty `src-pre`; verify the dirty diff hash remains `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`.
2. S1: prove final usage cannot exceed budget before installation/elastic allocation; inspect clamp arithmetic, zero-byte handling, MTP share, and fallback paths.
3. S2: determine whether non-multiple caps are actually rejected/restricted or merely warned and still applied. The author report says non-multiple caps still apply. Decide whether this satisfies the original required fix. Check cap<32 behavior, remainder geometry, WY/register and `chunk<=6` paths, and whether allocation capacity is still coupled to compute `max_chunk`.
4. Fix 4: inspect the actual `NC_SKEW_SLOTS` + `NC_MTP_VRAM_SLOTS` combination. Does it reject cleanly, honor the explicit MTP cap, or skip the cap while claiming rejection? Cite exact lines.
5. Fix 5: the original review required min/mean/max nonuniform reporting and eligible-expert/peer scope. The author report mentions only minimum plus a warning. Decide whether this is partial and cite exact lines.
6. Verify zero-gain/tie behavior, default-off inertness, scope gates, comments/arithmetic, and whether the two patches are truly separable (including shared helper hunks).
7. Run the offline fixture script only if lightweight, but distinguish model fixtures from proof of the actual C++ behavior. Do not run nvcc or a full build.

## Deliverable

Give a per-item verdict: fixed, partial, or still blocking, with exact patch/source lines and commands/results. Separate static correctness findings from items that still require full build/GPU A/B. End with a clear promote-to-build yes/no recommendation; do not promote to serving.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/review/patch-review-2-scratch.md`.
