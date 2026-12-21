> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/brief-helium-strata-dslot.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Task: Adapt & Verify `dslot-evict-fix.patch` for Local Strata NemoChonk Trees

You are a Helium worker (`--model gemini-helium-high`) in `<L3MS_ROOT>`.

## Goal
Prepare clean, zero-fuzz adapted patches of `.local/nemochonk-recovery/replay-20261221/neon-fix/dslot-evict-fix.patch` for both affected local Strata NemoChonk checkouts identified in the earlier audit:
- `vendor/strata-nemochonk-ab/src-pre`
- `vendor/strata-nemochonk-ab/src-v3`

## Steps
1. Read `.local/nemochonk-recovery/replay-20261221/neon-fix/dslot-evict-fix.patch` and `.local/nemochonk-recovery/replay-20261221/neon-fix/README.md`.
2. Dry-run `dslot-evict-fix.patch` against `vendor/strata-nemochonk-ab/src-pre` and `vendor/strata-nemochonk-ab/src-v3`.
3. For each tree, check all 5 sites (`nc_kernels.cuh` helpers, `sync_elastic_moe_slots`, `drain_elastic_gpu`, `commit_moe_promotions`, `finish_moe_routed`, `seg_graphs_on` key bit 26, plus `nc_unit_test.cpp` regression test `test_device_route_slot_reuse_and_elastic`).
4. Generate clean zero-fuzz patches (purely in memory from the untouched trees) under `.local/nemochonk-recovery/replay-20261221/strata-dslot-port/`:
   - `dslot-fix-src-pre.patch` (verified with `patch --dry-run -p1 -d vendor/strata-nemochonk-ab/src-pre`)
   - `dslot-fix-src-v3.patch` (verified with `patch --dry-run -p1 -d vendor/strata-nemochonk-ab/src-v3`)
   - `README.md` with exact apply/build/test commands and any differences vs `split-src`.

## Strict Guardrails
- Do NOT edit `vendor/` or any tracked repo file. Write ONLY under `.local/nemochonk-recovery/replay-20261221/strata-dslot-port/`.
- Do NOT run builds, GPU workloads, services, commits, or subagents.
- When done, write a compact factual report to `.local/nemochonk-recovery/replay-20261221/strata-dslot-port/status.md` and run `orcherd done --result-file .local/nemochonk-recovery/replay-20261221/strata-dslot-port/status.md`, then end your turn.
