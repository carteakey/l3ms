> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-design-review.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 design review: direct pinned prefill

Seat: `nemoprefill-design`  
Mode: independent read-only design review  
Deliverable: `<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/review/prefill-direct-design.md`

## Scope

Read only. Do not edit source, build, execute binaries, use GPU, change services/governor, commit, push, or dispatch other workers. You may write only the requested review report.

Read:

- `.local/nemochonk-recovery/performance-20261219/PLAN.md`
- `.local/nemochonk-recovery/performance-20261219/review/prefill-ring-static.md`
- `.local/nemochonk-recovery/performance-20261219/review/prefill-ring-addendum.md`
- `.local/nemochonk-recovery/performance-20261219/receipts/uva-probe/summary.json`
- Fix2 source in `<L3MS_ROOT>-wt/nemochonk-decode-port/engine/src/nemochonk/`, especially `setup_miss_fetch_resources`, `upload_expert_raw_async`, cold-stage setup, and `finish_moe_routed`.
- Recovered patch only as a rejected reference: `.local/nemochonk-recovery/nemoport2/strata-chonk-prefill.patch`.

## Questions to answer with source citations

1. Is the minimal adaptation sound: reuse fix2's persistent alloc arena and per-layer device bases, then call `nc_convert_mxfp4_raw_to_ocp_gpu` directly from arena addresses in the existing cold-stage loop, with uncovered experts retaining the bounce path? Identify any bounds, stream, event, device-context, or teardown defect that the implementation must handle.
2. Confirm the inertness interaction: with `STRATA_PCIE_COLD_PREFILL=0` and decode PCIe fraction zero, does current source leave `enable_cold_stage` false? Must an explicit direct-prefill request force cold-stage allocation and `cold_min_t`, and how should failure roll back?
3. Revised R5 prefers `cudaMallocHost`; existing fix2 alloc mode uses `cudaHostAlloc(Mapped|Portable)`. Both passed the small UVA correctness probe. What is the smallest safe allocator choice, and what additional receipt or test is required? Do not claim bandwidth from the 4 KiB probe.
4. At a 2 GiB budget with current layer-ordered whole-span copying and full-layer eligibility, estimate covered layers and expert bytes using the actual model geometry in source/configs. Across a pp512 request touching all MoE layers, is direct coverage likely large enough to detect a speed difference? Show the arithmetic and label assumptions.
5. If 2 GiB is underpowered, recommend the smallest informative next gate that respects MemAvailable >= 8 GiB: for example a bounded direct-converter bandwidth/parity probe, a different coverage layout, or a larger floor-bounded arena. Do not recommend a full approximately 45 GiB pin.
6. Review the proposed A1 reference -> A2 candidate default-off -> A3 direct-on -> A4 reference sequence. Should a pin-only/arena-on but direct-off control be inserted to separate arena residency from direct kernel reads? Give the minimal arm list, not a large sweep.
7. State GO/NO-GO for implementation and list only blocking requirements versus optional follow-ups.

The goal is a measurable prefill experiment, not more infrastructure. Keep the report concise and evidence-based.
