> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/neon-slru/status.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Neon SLRU Optimization Worker Status (`neon-slru`)

- **Status:** `READY_FOR_TEST` (isolated patch + unit tests written and dry-run verified; no existing sources modified, no builds/GPU/services/commits/downloads/subagents run).
- **Target:** Single-GPU native MXFP4 Strata on `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/split-src/engine`.
- **Switch:** `NC_SLRU=1` (default **off**; optional knobs `NC_SLRU_PROT_PCT=75`, `NC_SLRU_PREFILL_GRAD=0`, `NC_EPROF_DECODE_ONLY=0`).

## Current Eviction Path Audit Findings

1. **Current eviction is flat LRU, NOT SLRU:** `finish_moe_routed` (`nc_engine.cu:3597-3619`) scans `0 .. vram_slots-1` for the single flat minimum `slot_last_use[sl] <= safe_ts_cap`.
2. **Three cold-miss failure modes found in flat LRU on 73–75 VRAM slots (14.6% residency):**
   - **Flat `.eprof` initialization (`nc_engine.hpp:410-415`):** All 75 seeded slots start with identical `slot_last_use[s] = 1`. Because the victim scan walks `sl = 0..74` with strict `<`, `slot 0` (the #1 hottest `.eprof` expert) is evicted **first** if untouched during the first few tokens.
   - **Prefill/burst scan thrashing:** Up to 6 promotions per prefill chunk (`MAX_PROMO_BATCH=6`) or transient decode bursts enter at fresh `lru_clock` and evict long-term hot decode experts whose last use was >40 hits (~4–5 tokens) ago.
   - **Prefill-polluted `.eprof` counts (`nc_engine.cu:3043`):** `m.profile_hits[e]++` counts both prefill (`T > 1`) and decode (`T == 1`), so saved `.eprof` profiles reflect prompt tokens rather than pure generation routing.
3. **Important correctness bug found in baseline `NC_DEVICE_ROUTE=1` eviction (`nc_engine.cu:3617-3619`):**
   - When `old_e` is evicted from `victim_slot`, `m.expert_to_slot[old_e] = -1` on the host, **but `m.d_slot[old_e]` on the GPU is never invalidated to `-1`** (and similarly in `sync_elastic_moe_slots` / `drain_elastic_gpu`). Under `NC_DEVICE_ROUTE=1` + `--promote > 0`, any subsequent `T == 1` lookup of an evicted expert runs `victim_slot` (now holding `cand`!) on the GPU *and* also computes `old_e` on the CPU (double-counting + wrong expert).
   - **Our patch fixes `d_slot` invalidation/sync when `NC_SLRU=1`** (keeping `NC_SLRU=0` untouched for clean off-mode inertness; recommend cherry-picking the 4-line `d_slot[old_e] = -1` fix to baseline separately!).
4. **Minor `T == 1` admission quirk (`nc_engine.cu:2997`):** Existing `NC_PROMOTE_ADMIT_ON_MISS=1` was only checked in `T > 1` (line 3072), not `T == 1`. When `NC_SLRU=1`, `T == 1` honors `NC_PROMOTE_ADMIT_ON_MISS=1` so 1st-miss probationary admission can be A/B tested cleanly without thrashing the protected segment.

## Deliverables (strictly under `.local/nemochonk-recovery/replay-20261221/neon-slru/`)

| File | SHA-256 (prefix) | Purpose |
|---|---|---|
| `slru-mxfp4.patch` | `8624b2a85c2fff64` | Isolated unified diff (`-p1` against `split-src`): `NcSlruState`, `NC_SLRU`/`NC_SLRU_PROT_PCT`/`NC_SLRU_PREFILL_GRAD`/`NC_EPROF_DECODE_ONLY`, `[nc-slru]` counters, `d_slot` eviction invalidation when SLRU active, and `test_slru_policy_and_miss_reduction` unit tests. |
| `README.md` | — | Full design rationale, exact counter & validation recipe, build/unit-test/ABBA/KLD commands, and baseline `d_slot` bug note. |
| `status.md` | — | This status summary. |

## Static Verification Performed
- `patch --dry-run -p1 -d .local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/split-src < slru-mxfp4.patch` — **PASS** (zero fuzz, zero offset across all 5 files).
- Verified SHA-256 of all 5 files in `split-src` unchanged before and after patch generation.
- **Not run (owned by supervisor `t14w`):** build, `nc_unit_test`, decode ABBA, KLD/top-1 gate.
