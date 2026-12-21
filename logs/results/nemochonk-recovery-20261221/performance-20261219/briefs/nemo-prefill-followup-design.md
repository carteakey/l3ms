> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-followup-design.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

Design review is complete: `.local/nemochonk-recovery/performance-20261219/review/prefill-direct-design.md`.

Please incorporate these verified findings into the current implementation before delivery:

1. Keep the existing `cudaHostAlloc(Mapped|Portable)` allocator. It is already engine-proven and UVA-probe-equivalent to `cudaMallocHost`; switching allocators adds risk without functional gain.
2. Handle D1-D5 in the report: host-address converter sources, per-expert bounds, correct device context, forced-cold-stage rollback, and direct/fallback counters.
3. The `STRATA_PCIE_COLD_PREFILL=0` inertness trap is confirmed. Explicit direct-prefill must force the cold-stage path and fixed `cold_min_t`, with fail-closed rollback.
4. Do not propose an end-to-end pp512 arm at 2 GiB. Current span order covers only 1/28 layers, about 3.6% of expert bytes, which is underpowered.
5. Any later full-model bracket must include an arena-on/direct-off control between default-off and direct-on.
6. A separate worker is implementing the bounded direct-converter bandwidth/parity probe. That probe gates any full-model bracket. Continue the minimal engine port with CPU build only; do not execute GPU tests or claim performance.

Preserve your current work and report any design conflict rather than silently expanding scope.
