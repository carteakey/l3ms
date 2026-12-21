> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-probe-fix-review.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Re-review: probe blocker fixes only

Seat: `nemoprefill-design`  
Mode: read-only targeted independent re-review  
Deliverable: `<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/review/prefill-probe-fix-static.md`

## Object

- Actual post-fix source: `<L3MS_ROOT>-wt/nemochonk-prefill-probe/engine/src/nemochonk/nc_prefill_probe.cu`
- Post-fix increment: `.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-probe/nemo-prefill-probe-increment.patch` SHA `651dbaa0b7c565ede5265db2600b22d8767f444c6cd3c86c46be60e93bb138b0`
- Fix receipt: `receipts/nemo-prefill-probe/fix-result.md`
- Post-fix binary: `<L3MS_ROOT>-wt/nemochonk-prefill-probe/build-prefill-probe/nc_prefill_probe` SHA `9e81aa0317f6404b4a8a17bfe6785539d7687bca109ffbba2410fd7fa1b4fb87`
- Original review: `review/prefill-probe-static.md`

## Constraints

Read only. No edits except the requested report, no builds, no binary execution, no GPU, no service changes, no commits, no dispatch.

## Required verification

1. Recompute the source, patch, and binary hashes and verify the increment applies cleanly to the preserved fix2 base.
2. B1: early stop must exit nonzero (9), top-level pass must be false, zero-pair sizes must not emit misleading zero statistics, and `measurement_complete` must accurately compare completed versus requested pairs. Check all exit paths, including skipped sizes and errors.
3. B2: the MemAvailable pre-check must reserve both arena and pageable source with overflow-safe arithmetic and correct staging-ring accounting. Check the actual allocation order.
4. Confirm the converter, paired timing design, parity logic, and size sweep were not altered by the fix.
5. Give **GO/NO-GO for one supervisor-run GPU probe**. List any remaining blocking defect with exact lines. Repeat the supervisor receipt requirements: no early stop, no skipped sizes, every size `measurement_complete=true`, parity and hashes valid.

Keep the addendum short; this is a targeted verification, not a new design review.
