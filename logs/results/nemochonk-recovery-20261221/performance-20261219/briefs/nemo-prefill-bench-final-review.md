> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-bench-final-review.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Final independent review: bench receipts and exact-bench bracket

Seat: `nemoprefill-review`  
Mode: read-only independent code and experiment review  
Deliverable: `review/prefill-bench-final-static.md`

## Objects

- Actual candidate tree: `<L3MS_ROOT>-wt/nemochonk-prefill-port`
- Bench receipt report: `receipts/nemo-prefill-direct/bench-receipt-result.md`
- Bench increment: `wave10-bench-receipt-increment.patch` SHA `9a2cff631b9fd8acc7fa8e90cb786d3c3f0a57eb316e76415247d2cd5630162b`
- Full vs fix2: `wave10-bench-receipt-full-vs-fix2.patch` SHA `dad0833db5a813fcaca31f33d7e14a6b6749699ff4873c52fc32b45377451293`
- New engine SHA `36abc9cf61a9de1c6da205e2a97f54f35af43ac75c1aecb2bfe9a836b56d0f5a`
- New unit SHA `815bef23a92c0454c5e0b198f96d6570490200f65598b474010106fd3d172097`
- Design v3: `review/prefill-model-bracket-design-v3.md`
- Prior reviews: `review/prefill-direct-static.md`, `review/prefill-counter-fix-static.md`

## Constraints

Read only. No edits except the report, no builds, no binary execution, no GPU/model, no service changes, no commits, no dispatch. Verify actual source.

## Required checks

1. Verify hashes and three-patch composition to the current tree. Review the bench helper, emission point, exact marker format, env gating, and CPU test. Confirm receipt I/O is outside both measured intervals and default-off behavior is unchanged.
2. Audit design v3's actual command against `do_bench`: **pp2048 + tg1 is skipped when `--ctx 2048` because `pp_n + bench_tg > max_ctx`.** Specify the minimum corrected context and recommend a concrete value with any VRAM/comparability tradeoff labeled.
3. The implemented marker is `[nc-bench-prefill] pp_n=<n> rep=<r>`, not the `[nc-bench]` spelling in parts of v3. Give the exact parsing rule and repeat-to-table-row association, including reference arms with receipts off.
4. Re-derive counter conservation from actual dispatch code in the matched configuration (`STRATA_PCIE_COLD_PREFILL=1`, `NC_GPU_RAW_CONVERT=1`, frac=0, T=128). V3 says uncovered layers use CPU AVX2; verify or reject that claim. Determine the strongest valid relationship among `cpu_expert_misses`, cold-PCIe experts, and `direct_experts + fallback_experts`, including any layer exclusions. Specify what the harness must check and what requires investigation rather than blind equality.
5. Review warmup/repeat parsing, private profile flush rules, reference/candidate identity, RAM guards, and acceptance against matched pre/post controls. Identify any remaining issue that would invalidate the bracket.
6. Give **GO/NO-GO for supervisor native tests on the new unit binary** and **GO/NO-GO for bracket implementation** after your listed corrections. Provide a short final addendum with exact command context, marker spelling, and counter rules that a harness worker can implement without another design round.

Do not run the model or produce performance claims.
