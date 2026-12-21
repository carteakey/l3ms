> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/neon-fix/status.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Status: `neon-fix` (`NC_DEVICE_ROUTE=1` Stale `d_slot` Fix)

- **State:** READY FOR SUPERVISOR BUILD & TEST (`t14w`)
- **Timestamp:** 2026-12-21
- **Deliverables (only under `.local/nemochonk-recovery/replay-20261221/neon-fix/`):**
  - `dslot-evict-fix.patch` — SHA-256 `9a613b4cddb20637ffa32e434db7be1f54613ad800c75bcf2dd86b0b0743ef1a` (`24,235` bytes)
  - `README.md` — root cause, stream/consumer/CUDA-graph ordering proof, SLRU combination guide, verification commands
  - `status.md` — this status summary
- **Patch dry-run:** `patch --dry-run -p1` against pristine `split-src` — **PASS (0 fuzz, 0 offset)** across `nc_kernels.cuh`, `nc_engine.cu`, `nc_unit_test.cpp`.
- **What is covered:**
  1. Unconditional `d_slot` invalidation on normal eviction (`finish_moe_routed`, both decode and prefill + `mtp.moe`) via `cudaMemsetAsync(..., 0xFF, 4, g.stream)`.
  2. Elastic VMM shrink `d_slot` invalidation (`sync_elastic_moe_slots`, with `cudaSetDevice(g.dev_id)`).
  3. Elastic VMM drain `d_slot` publication (`drain_elastic_gpu`) + unified bounds-checked `commit_moe_promotions`.
  4. `--cuda-graph` (`seg_graphs_on`) key bit 26 (`dev_r`) so elastic `vram_slots: 0 <-> >0` transitions cannot replay a mismatched graph.
  5. Targeted 5-phase GPU regression test `test_device_route_slot_reuse_and_elastic()` verifying actual GPU execution after eviction, in-flight overwrite, slot reuse, elastic drain/shrink, persistent CUDA graph replay without re-capture, and zero-host-sync FIFO stream ordering.
- **Combining with `neon-slru/slru-mxfp4.patch`:** Apply `dslot-evict-fix.patch` first and drop the 3 `d_slot` sub-blocks inside `slru.active` guards (`sync_elastic_moe_slots`, `drain_elastic_gpu`, `finish_moe_routed`) so there is zero double invalidation or double publication (and zero conflict in `nc_engine.hpp`).
- **Constraints honored:** Zero edits outside `.local/nemochonk-recovery/replay-20261221/neon-fix/`, no builds, no GPU execution, no service changes, no downloads, no commits, no subagents.
