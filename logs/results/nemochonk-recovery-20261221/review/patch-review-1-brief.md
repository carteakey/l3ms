> Sanitized archive of `.local/nemochonk-recovery/review/patch-review-1-brief.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Independent review: recovered NemoChonk KLD and scratch patches

Repo: `<L3MS_ROOT>`. This is a new read-only review task, not a continuation of artifact recovery.

Review these two recovered patches:
1. `<L3MS_ROOT>/.local/nemochonk-recovery/nemocuda2/nemocuda-logits.patch`
2. `<L3MS_ROOT>/.local/nemochonk-recovery/nemoscratch/strata-scratch-skew.patch`

Read their `recovery.md` reports and the current source in `vendor/strata-nemochonk-ab/src-pre/`. Also read `bench-models/qwen4-strata-kld.py`, especially `read_dump()`, `compare --follow`, and position indexing.

Verify independently:
- Both patches apply independently and together with `git apply --check` against the current dirty `src-pre`; use absolute patch paths.
- KLD: header layout, actual versus declared row count, vocab-size assumptions, `score_first` bounds, write-failure behavior, default-off inertness, `--follow` position mapping, and output disk budget for 2 and 8 chunks.
- Scratch/skew: whether capping `Tmax` changes more than allocation (including `opts_.max_chunk` and recurrence geometry), default-off inertness, slot-byte budget and arithmetic, MTP-head handling, `NC_MTP_VRAM_SLOTS` interaction, and any inaccurate comments or unsupported claims.
- Identify blocking correctness issues separately from items that merely need build/GPU A/B verification. Cite exact files and lines. Do not edit any source or patch.

Constraints: CPU-only and read-only. No GPU, model launch, benchmark, heavy build, commit, push, serving change, or shared-tree edits. Write only `<L3MS_ROOT>/.local/nemochonk-recovery/review/patch-review-1.md` with verdicts per patch, blocking issues, required fixes, and exact verification commands/results. Never use `/tmp`.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/review/patch-review-1.md`.
