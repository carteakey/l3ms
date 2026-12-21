> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemoreview2-static.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Independent decode-candidate safety review

Seat: `nemoreview2`.
Goal: decide whether the recovered decode miss-fetch patch is safe and informative enough for a first supervised GPU boot.
Authorization: read-only static review. The user approved later GPU testing, but this assignment has no build or GPU work.

## Hard limits

- No builds.
- No engine or CUDA executable.
- No model or GPU work.
- No service or CPU-governor changes.
- No source edits, commits, pushes, worktrees, or worker dispatch.

## Output boundary

Write only under `.local/nemochonk-recovery/performance-20261219/review/`.
Use `static.md` for findings and `result.md` for the compact completion report.
Set temporary directories inside that review directory.

## Required reading

1. `.local/nemochonk-recovery/performance-20261219/PLAN.md`.
2. `.local/nemochonk-recovery/performance-20261219/THEORY.md`.
3. `.local/nemochonk-recovery/performance-20261219/best-config.json`.
4. `.local/nemochonk-recovery/nemopin/strata-decode-prefetch.md`.
5. `.local/nemochonk-recovery/nemopin/strata-decode-prefetch.patch`.
6. The corresponding current files in `vendor/strata-nemochonk-ab/src-pre`.
7. `logs/results/nemochonk-20261218/sweep/champ-v4/README.md`.

## Review questions

- Is every new branch inert when the feature flags are off?
- Are claim and fetch lists guaranteed to match?
- Are stream waits, event reuse, transient buffers, and promotion updates race-free?
- Can host and device slot-table divergence execute an expert twice or drop it?
- Are `map` and `alloc` pinning bounds, alignment, overflow checks, and cleanup correct?
- What Linux read-only mmap registration risks need a first-boot guard?
- Does layer eligibility match the 28-layer geometry and pinning budget?
- Are CUDA graph, elastic placement, peer GPU, and `NC_DEVICE_ROUTE` interactions fail-closed?
- Are the proposed controls actually one-change comparisons?
- Is a fresh baseline required because the historical binary provenance is incomplete?

## Required recommendation

Give a clear go/no-go for the first supervised GPU boot. Include:

- The safest informative pin mode and starting budget.
- Required load receipts and abort conditions.
- Required default-off, pin-only, and overlap arms.
- Required native tests and quality evidence.
- Any code fix that must land before GPU execution.

Do not estimate a t/s win. Focus on correctness and measurable mechanism evidence.

Run `orcherd inbox`, then `orcherd done --result-file` with `review/result.md`. End your turn.
