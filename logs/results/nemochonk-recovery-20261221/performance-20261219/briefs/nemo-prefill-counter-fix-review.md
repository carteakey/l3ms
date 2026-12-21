> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-counter-fix-review.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Targeted independent review: wave-10 counter fix

Seat: `nemoprefill-review`  
Mode: read-only independent code review  
Deliverable: `.local/nemochonk-recovery/performance-20261219/review/prefill-counter-fix-static.md`

## Object

- Actual tree: `<L3MS_ROOT>-wt/nemochonk-prefill-port`
- Fix report: `.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-direct/counter-fix-result.md`
- Fix increment: `wave10-counter-fix-increment.patch` SHA `f82e401a7c672a9fc34fc3696468df991c6555d7664d8817110ac8dadb95d397`
- Full vs fix2: `wave10-counter-fix-full-vs-fix2.patch` SHA `8a97b89167b422fcc5880deace147efef5d58c235cc5c8247a9225be00827fce`
- New engine SHA `ac531967ab2eff2d960ca740dc820cff17d04e6a096825651973b141c96afcbe`
- New unit SHA `23a50ace8ea280ac228845fefc7504f228acdfc156a8fe49b7b7b2f96ab5e4cf`
- Prior blocking review: `review/prefill-direct-static.md`

## Constraints

Read only. No edits except the report, no builds, no binary execution, no GPU/model, no service changes, no commits, no dispatch. Verify actual source and patch composition.

## Questions

1. Verify hashes and that previous wave-10 increment plus this fix increment composes exactly to the current tree; confirm the base worktree was not changed.
2. B-1: does `reset_mid_request_preserving_prefill_direct()` preserve exactly the four intended counters while resetting everything else? Is only the prefill→decode handler call site changed? Are request-start and all other full resets unchanged? Could any direct work still be erased before emission?
3. Does `test_prefill_direct_counter_reset_flow` exercise the real method and emission function with meaningful nonzero values and full-reset controls, without false-pass structure?
4. Are the ARMED receipt's decode-fraction and cold-prefill fields parsed and printed correctly, with no default-off effect?
5. Is failed-launch counting now accurate? Assess the remaining undefined-slot/output risk and state the minimum supervisor harness guard required (for example abort on the FAILED receipt and any output/parity mismatch).
6. Give **GO/NO-GO for supervisor native tests on the new exact unit binary**, and separately state any remaining model-arm blockers. Do not review or approve the separate bracket design unless asked.

Keep the report concise and cite exact files/lines.
