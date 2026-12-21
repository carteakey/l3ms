> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-model-bracket-design.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Design the smallest powered model bracket after the reproduced probe win

Seat: `nemoprefill-design`  
Mode: independent read-only experiment design  
Deliverable: `.local/nemochonk-recovery/performance-20261219/review/prefill-model-bracket-design.md`

## Evidence to read

- `receipts/nemo-prefill-probe/run1-validation.json` and `run2-validation.json`
- `receipts/nemo-prefill-probe/run1-console.log` and `run2-console.log`
- `review/prefill-probe-static.md` and `review/prefill-probe-fix-static.md`
- `review/prefill-direct-static.md`, especially Q4/B-2 and the A2b′ matched control
- `review/prefill-direct-design.md` for coverage arithmetic
- `PLAN.md` constraints and current engine state
- Actual fix2/wave-10 source only where needed for chunk, cold-stage, arena, and RAM behavior

## Constraints

Read only. No source edits except the report, no builds, no binary execution, no GPU/model, no service changes, no commits, no dispatch. Do not invent runtime numbers. Label estimates and assumptions.

## Questions

1. What exactly reproduced across the two probe runs? Treat 256 MiB and 1 GiB separately from the non-reproduced 64 MiB result and unstable tiny sizes. Does this justify a model bracket after the engine counter fix, and for which working-set regime?
2. Using actual layer geometry, compute coverage for 2, 8, and 16 GiB layer-ordered arenas: eligible layers, covered bytes, and percent of 28 layers. Show the arithmetic.
3. Recommend the smallest starting arena and exact prompt/chunk configuration likely to place enough work in the reproduced large-work regime without violating MemAvailable >= 8 GiB. Consider 8 GiB first versus 16 GiB, actual model-load timing of the arena allocation, mmap page-cache reclaimability, and required before/after/min RAM receipts. Do not recommend a full ~45 GiB pin. State what evidence would force a stop rather than guessing safely.
4. Specify the minimal arm list using the engine review's matched A2b′ control: same arena, `STRATA_PCIE_COLD_PREFILL=1`, `NC_GPU_RAW_CONVERT=1`, `NC_DECODE_PCIE_FRAC=0`, direct off; direct-on adds only `NC_PREFILL_DIRECT_PIN=1`. Include fresh controls on both sides and reference drift brackets. Decide whether a separate candidate default-off performance arm is necessary after the exact-hash teacher-forced gate, and keep the list minimal.
5. Define sample counts, exact token-count checks, output/parity gates, direct/fallback counter requirements, frozen profiles, CUDA-graph setting, and acceptance/repeat rules. Direct must beat both matched controls; a single surprising win is not enough.
6. Give GO/NO-GO for this design after the counter fix and independent review. List only blocking requirements and the first stop condition. No serving promotion is authorized regardless of outcome.

The goal is the smallest decisive performance experiment, not another large sweep or more infrastructure.
