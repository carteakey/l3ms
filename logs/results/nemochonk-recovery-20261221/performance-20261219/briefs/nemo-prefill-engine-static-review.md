> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-engine-static-review.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Independent static review: persistent direct-prefill engine branch

Seat: `nemoprefill-review`  
Mode: read-only independent code review  
Deliverable: `<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/review/prefill-direct-static.md`

## Object

- Actual worktree: `<L3MS_ROOT>-wt/nemochonk-prefill-port`
- Base for comparison: `<L3MS_ROOT>-wt/nemochonk-decode-port` (fix2)
- Increment: `.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-direct/nemo-prefill-direct-incremental.patch` SHA `a5762903fdea4872eafb44da528650b8d83309694e0fd30a66f7f32863fca26e`
- Builder report: `receipts/nemo-prefill-direct/result.md`
- Design review: `review/prefill-direct-design.md`
- Engine binary: `build-prefill-direct/strata-nemochonk` SHA `17c4925599c1e57c4d28213bfba8f75b70bf07a7e7422324ddcb4040ab93f44c`
- Unit binary: `build-prefill-direct/nc_unit_test` SHA `45c74b7e9d4149f09ba8633050b5cf32a6a56356fec9ee8ddbe66fa4964c781c`

## Constraints

Read only. No source edits, builds, binary execution, GPU, model, service/governor changes, commits, push, or dispatch. Write only the requested review report. Verify claims against actual source and diffs.

## Blocking questions

1. Default-off inertness: with `NC_PREFILL_DIRECT_PIN` unset, are control flow, allocations, receipts, stats, and existing decode/promotion behavior unchanged from fix2?
2. Direct correctness: per-expert bounds, arena offsets, source/destination layouts, device context, stream/event ordering, teardown, error checking/draining, and unsupported configurations. Can any uncovered expert take the direct path or any covered expert be skipped silently?
3. Forced cold stage: verify the `STRATA_PCIE_COLD_PREFILL=0` fix, fixed `cold_min_t`, setup ordering, zero-coverage guards, and rollback/abort on every allocation failure. Is there any path where the request succeeds but the mechanism is inert?
4. Isolation/confounding: the builder notes that direct-armed runs eagerly ensure the raw staging ring and may also switch the LRU-promotion path to GPU-converter bounce. Assess this explicitly. Does it violate one-change experiment design? Require decoupling or a concrete paired-arm control that removes the confound.
5. The direct branch is T-agnostic and can affect decode-T cold misses when `NC_DECODE_PCIE_FRAC>0`. Is this safely gated for the intended prefill-only experiment, or must it be restricted to prefill T?
6. Counters/HTTP: reset semantics, per-request emission, direct/fallback byte units, parser compatibility, and whether receipts prove actual direct work.
7. Tests: inspect `test_prefill_direct_config_guards`, `test_prefill_direct_stats_line`, and `test_prefill_direct_convert_matches_bounce` for uninitialized memory, false passes, missing boundary cases, and event/sync errors. No test has run yet.
8. Give **GO/NO-GO for supervisor native tests only**, and separately **GO/NO-GO for any future model arm**. List blocking defects with exact file/line citations and minimal fixes. The separate bounded probe gates any model bracket; do not recommend pp512 at 2 GiB.

Be adversarial. The goal is a measurable performance mechanism, not more infrastructure.
