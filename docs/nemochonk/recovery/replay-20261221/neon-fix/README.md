> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/neon-fix/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Isolated `NC_DEVICE_ROUTE=1` Stale `d_slot` Correctness Fix

- **Patch:** dslot-evict-fix.patch (local-only evidence: `.local/nemochonk-recovery/replay-20261221/neon-fix/dslot-evict-fix.patch`)
- **Target tree:** `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/split-src` (pristine, untouched)
- **Patch SHA-256:** `9a613b4cddb20637ffa32e434db7be1f54613ad800c75bcf2dd86b0b0743ef1a`
- **Touched files (in patch):**
  - `engine/src/nemochonk/nc_kernels.cuh`
  - `engine/src/nemochonk/nc_engine.cu`
  - `engine/src/nemochonk/nc_unit_test.cpp`

## 1. Root Cause & Bugs Fixed

With `NC_DEVICE_ROUTE=1`, small-`T` (`1 <= T <= NC_DEVROUTE_MAX_T`) MoE steps execute resident MXFP4 experts directly on the GPU via `nc_mxfp4_experts_gpu_devroute`, which looks up slot indices from `m.d_slot[e]`. Host `sync_and_dispatch_moe` skips resident experts (`if (dev_routed) continue;`) and runs only misses (`m.expert_to_slot[e] < 0`) on CPU. Correctness requires the invariant `m.d_slot[e] == m.expert_to_slot[e]` at every `k_devroute_pick_slots` launch.

Pristine `split-src` violated this invariant in three places and had a fourth CUDA-graph mismatch under `--elastic`:

1. **Normal eviction (`nc_engine.cu` `finish_moe_routed`):** cleared `m.expert_to_slot[old_e] = -1` and immediately launched `g.copy_stream` to overwrite `victim_slot` with `cand`, but **never invalidated `m.d_slot[old_e]`**. On subsequent `T <= NC_DEVROUTE_MAX_T` steps (including the first decode token after prefill promotions), the GPU still saw `m.d_slot[old_e] == victim_slot` and executed `cand`'s (or partially overwritten) weights while the host also ran `old_e` on CPU (wrong weights + double contribution).
2. **Elastic VMM shrink (`nc_engine.cu` `sync_elastic_moe_slots`):** cleared `mp->expert_to_slot[e] = -1` for unmapped tail slots `[new_sl, vram_slots)`, but **never invalidated `mp->d_slot[e]`**. A subsequent device-routed lookup for `e` would dereference an unmapped VMM slot address in `d_expert_pool` (illegal memory access / CUDA fault).
3. **Elastic VMM drain (`nc_engine.cu` `drain_elastic_gpu`):** synchronized `g.stream` and `g.copy_stream` and committed in-flight promotions to host `mp->expert_to_slot[c] = sl`, but **never published `mp->d_slot[c] = sl`**. The host would treat `c` as resident (skipping CPU) while the GPU saw `d_slot[c] == -1` (skipping GPU), silently dropping expert `c`.
4. **CUDA graph key vs elastic `vram_slots: 0 <-> >0` (`nc_engine.cu` `seg_graphs_on`):** `device_route_layer(m, T, K)` depends on `m.vram_slots > 0`. If a GDP block's `--cuda-graph` segment were first captured while `m.vram_slots == 0` (no `devroute` kernel inside the graph) and `shrink_kv_to_init` later restored `vram_slots > 0`, replaying the old graph would omit `nc_mxfp4_experts_gpu_devroute` while `sync_and_dispatch_moe` saw `dev_routed == true` and skipped resident experts on CPU/GPU. Folding `dev_r` into bit 26 of the `seg_graphs` key prevents graph/host disagreement without re-capturing during normal slot churn.

## 2. Implementation Summary

- Added two inline helpers in `nc_kernels.cuh` right beneath `nc_mxfp4_experts_gpu_devroute`:
  - `nc_devroute_invalidate_slot(d_slot, E, expert_id, stream)`: writes `-1` (`0xFFFFFFFF`) via `cudaMemsetAsync(d_slot + expert_id, 0xFF, sizeof(int32_t), stream)`. Using `cudaMemsetAsync` avoids any host pointer lifetime or pageable-H2D staging sync risk while `g.stream` is active.
  - `nc_devroute_publish_slot(d_slot, E, expert_id, slot, vram_slots, stream)`: bounds-checks `expert_id` and `slot < vram_slots` and writes `sl32` via `cudaMemcpyAsync(..., cudaMemcpyHostToDevice, stream)`.
- Wired all four `d_slot` mutation sites in `nc_engine.cu` through these two helpers:
  - `finish_moe_routed`: calls `nc_devroute_invalidate_slot` unconditionally when `old_e >= 0` (covers both decode and prefill evictions, plus `mtp.moe`).
  - `sync_elastic_moe_slots`: sets `cudaSetDevice(g.dev_id)` when `mp->d_slot != nullptr` and calls `nc_devroute_invalidate_slot` for every evicted tail slot `s in [new_sl, mp->vram_slots)`.
  - `drain_elastic_gpu`: calls `nc_devroute_publish_slot` for every drained in-flight promotion.
  - `commit_moe_promotions`: adds the matching bounds check and delegates to `nc_devroute_publish_slot`.
- Updated `seg_graphs_on` (`nc_engine.cu:5562`): calls `commit_moe_promotions` first, then folds `dev_r` (`device_route_layer`) into bit 26 of `key`.

## 3. Stream, Consumer & Next-Graph Ordering Review

### A. Relative to current step $N$ consumers on `g.stream`
1. In step $N$, `sync_and_dispatch_moe` executes `cudaEventSynchronize(g.ev_router)`. Because `g.ev_router` was recorded on `g.stream` in step $N$'s `queue_moe_router`, **all kernels from steps $< N$ (and blocks $< b$ of step $N$) have already retired on the GPU** before `finish_moe_routed` runs.
2. Only step $N$ post-`ev_router` ops for block `b` may still be executing on `g.stream` (`nc_mxfp4_experts_gpu_devroute` when `dev_routed`, or host-planned `gpu_grouped`/`_batched` when `!dev_routed`, plus mixer, shared FFN, `nc_add_f32`, `up_proj`).
3. Every resident slot used by step $N$ received `m.slot_last_use[slot] = ++m.lru_clock > plan.pre_chunk_lru`. Victim selection requires either an empty slot or `m.slot_last_use[victim_slot] <= safe_ts_cap <= plan.pre_chunk_lru`. Therefore **no in-flight kernel on `g.stream` reads `victim_slot`**, so `g.copy_stream` can immediately overwrite `d_expert_pool[victim_slot]` with zero cross-stream wait/stall.
4. `nc_devroute_invalidate_slot(..., old_e, g.stream)` is enqueued on `g.stream` **after** step $N$'s `k_devroute_pick_slots` (FIFO stream order), so it cannot perturb step $N$ even if step $N$'s graph is still running.

### B. Relative to `g.copy_stream` overwrite and in-flight window (steps $N+1 \dots N+k-1$)
- `finish_moe_routed` invalidates `d_slot[old_e] = -1` on `g.stream` before step $N+1$ begins.
- `d_slot[cand]` remains `-1` until `commit_moe_promotions` observes `cudaEventQuery(m.promo_ev) == cudaSuccess` (proving `g.copy_stream` finished writing `cand`'s weights into `victim_slot`).
- Throughout the in-flight window, both `old_e` and `cand` are `-1` in both `expert_to_slot` and `d_slot`: the GPU skips both (never reading `victim_slot` mid-copy), and the host executes whichever is routed on CPU.

### C. Relative to next step and next CUDA graph (`--cuda-graph` / `NC_DECODE_GRAPHS`)
- **`--cuda-graph` (`seg_graphs_on`):** `run_segment` captures `m.d_slot` **by device pointer**, not by value. Out-of-graph `d_slot` updates enqueued on `g.stream` (`nc_devroute_invalidate_slot` at the end of step $N$'s `finish_moe_routed`, and `nc_devroute_publish_slot` inside step $N+k$'s `commit_moe_promotions` immediately before `run_segment`) execute strictly before `cudaGraphLaunch(..., g.stream)` in FIFO stream order. No graph re-capture is needed for evictions or promotions.
- **`NC_DECODE_GRAPHS=1` (`decode_graphs_on`):** captures only `gdp_mixer_graphs`, `dense_ffn_graphs`, and `lm_head_graph`; `queue_moe_router` runs eagerly on `g.stream`, so FIFO ordering holds directly.
- **DSA blocks & `mtp.moe`:** run eagerly on `g.stream`/`gl.stream` using the same `commit_moe_promotions` / `finish_moe_routed` / `elastic_moes` paths.
- **Elastic `vram_slots: 0 <-> >0` under `--cuda-graph`:** bit 26 (`dev_r`) in the `seg_graphs` key separates graphs with and without `nc_mxfp4_experts_gpu_devroute`, preventing silent drops after `shrink_kv_to_init` restores slots.

### D. Relative to elastic VMM paths (`ensure_kv_mapped`, `shrink_kv_to_init`)
- Both paths call `drain_elastic_gpu(g)` first, which syncs both `g.stream` and `g.copy_stream` (GPU completely idle), commits in-flight promotions to host, and calls `nc_devroute_publish_slot` on `g.stream`.
- If `borrow_expert_chunk` immediately unmaps tail chunks containing a just-committed slot `sl`, `sync_elastic_moe_slots(g)` follows on the same `g.stream` with `nc_devroute_invalidate_slot(..., c, g.stream)`, so the final device value is `-1` before any next-step kernel launches. Because `d_slot` lives in `cudaMalloc` memory (outside `elastic_exp_vmm`), writing `d_slot` after VMM `unmap` is always valid.

## 4. Combining with `neon-slru/slru-mxfp4.patch` (No Double Invalidation)

Apply `dslot-evict-fix.patch` **first** so baseline owns all `d_slot` synchronization unconditionally, and strip the three `if (m.slru.active)` / `if (mp->slru.active)` `d_slot` sub-blocks from `.local/nemochonk-recovery/replay-20261221/neon-slru/slru-mxfp4.patch` when rebasing it on top:

1. **`sync_elastic_moe_slots` (`nc_engine.cu`, SLRU patch hunk ~line 1252):** drop the 5-line `if (mp->slru.active && mp->d_slot != nullptr) { ... cudaMemcpyAsync ... }` block; keep only `mp->slru.on_shrink(...)` after the loop (and `const int old_sl = mp->vram_slots;`).
2. **`drain_elastic_gpu` (`nc_engine.cu`, SLRU patch hunk ~line 1348):** drop the inner `if (mp->d_slot != nullptr) { ... cudaMemcpyAsync ... }` block; keep only `mp->slru.on_commit(...)` vs `++mp->lru_clock`, leaving the unconditional `nc_devroute_publish_slot(...)` from `dslot-evict-fix.patch` intact.
3. **`finish_moe_routed` (`nc_engine.cu`, SLRU patch hunk ~line 3679):** drop the inner `if (m.d_slot != nullptr && old_e >= 0) { ... cudaMemcpyAsync ... }` block; keep only `if (m.slru.active) m.slru.on_evict(victim_slot);`, leaving the unconditional `nc_devroute_invalidate_slot(...)` from `dslot-evict-fix.patch` intact.

Additional merge notes:
- `dslot-evict-fix.patch` places its helpers in `nc_kernels.cuh` (not `nc_engine.hpp`), so `NcSlruState` in `nc_engine.hpp` has **zero conflict**.
- In `nc_unit_test.cpp`, both patches add a test function near `test_raw_mxfp4_cpu_equals_converted()` and wire it into `main()` — keep both calls (`test_device_route_slot_reuse_and_elastic()` and `test_slru_policy_and_miss_reduction()`).

## 5. Regression Test & Verification Recipe (Owned by Supervisor)

`test_device_route_slot_reuse_and_elastic()` in `nc_unit_test.cpp` executes `nc_mxfp4_experts_gpu_devroute`, `nc_devroute_invalidate_slot`, and `nc_devroute_publish_slot` on real GPU memory across five phases using a non-blocking `compute_stream`, a separate `copy_stream`, and a single persistent captured `cudaGraphExec_t` replayed without re-capture:

1. `init`: initial placement (`1 -> slot 0`, `5 -> slot 1`, `7 -> slot 2`) via captured graph matches `nc_mxfp4_experts_gpu_batched` reference bitwise (single) / within `1e-5` (mixed).
2. `inflight`: invalidate `old_e=1`, overwrite `slot 0` on `copy_stream` with distinct `cand=3` weights, do NOT commit yet -> routing `{1, 3, 2}` returns `+0.0f` bitwise on both eager and replayed graph (would immediately fail on baseline with `cand=3`'s weights!).
3. `reuse`: publish `cand=3 -> slot 0` -> replaying the **same** captured graph gives `+0.0f` for `{1}`, bitwise `ref_e3` (`!= ref_e0`) for `{3}`, and `ref_e3 + ref_e1` for `{1, 3, 5}`.
4. `elastic`: `drain_elastic_gpu` publish (`4 -> slot 1`) matches `ref_e0` bitwise; shrinking `vram_slots 3 -> 1` invalidates tail experts `4, 7`, poisons slots `1..2` with `0x7F`, rejects out-of-range publish `slot=1 >= vram_slots=1`, and verifies `{4, 7, 6}` is `+0.0f` bitwise while `{3}` remains `ref_e3` bitwise.
5. `fifo`: back-to-back on `compute_stream` with **no host sync**: `cudaGraphLaunch` (step $N$) -> D2D snapshot -> `nc_devroute_invalidate_slot(3)` -> `cudaGraphLaunch` (step $N+1$) -> step $N$ equals `ref_e3` bitwise and step $N+1$ equals `+0.0f` bitwise.

Suggested commands on a clean copy of `split-src`:
```bash
patch -p1 -d <work-copy> < .local/nemochonk-recovery/replay-20261221/neon-fix/dslot-evict-fix.patch
cmake --build <build-dir> --target nc_unit_test strata -j
<build-dir>/nc_unit_test | grep -E 'test_device_route|ALL UNIT TESTS'
# End-to-end greedy parity check after prefill promotions + decode:
# Compare NC_DEVICE_ROUTE=0 vs NC_DEVICE_ROUTE=1 (both with --cuda-graph and with --elastic --promote-thresh 3)
```
