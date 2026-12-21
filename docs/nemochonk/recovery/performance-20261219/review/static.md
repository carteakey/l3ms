> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/static.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Static safety review — recovered decode miss-fetch patch (wave 9, nemopin)

Reviewer seat: `nemoreview2` · Dispatch: `disp-021` · Performed 2026-12-19
Object: `.local/nemochonk-recovery/nemopin/strata-decode-prefetch.patch` (SHA-256 `4cff1e844799dadb848782f0513f6a49ffdaebe664677ffeb1c558d65b0d2fce`, 974 lines, 4 files, +764/−6) + `strata-decode-prefetch.md` design note.
Constraints honored: read-only static review. No builds, no engine/CUDA executable, no model/GPU work, no service or governor changes, no source edits, commits, pushes, worktrees, or worker dispatch. Live tree verified unchanged: `git -C vendor/strata-nemochonk-ab/src-pre diff | sha256sum` = `5ffaa30a5116e465…` before and after; `git apply --check` on the patch = **rc=0** (re-verified in this review; PLAN.md recorded the same at 23:10 UTC).
Citation convention: `patch:L` = line in `strata-decode-prefetch.patch`; `E:L` = live `vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk/nc_engine.cu`; `K:L` = live `nc_kernels.cu`.

## Verdict summary

| # | Question | Verdict |
|---|---|---|
| 1 | Inert when flags off? | **Yes** — every runtime branch is gated on flags that default off; verified branch-by-branch |
| 2 | Claim/fetch lists guaranteed to match? | **Yes in the planned configuration** (`--cuda-graph 0`); both kernels call one shared `__device__` function and all `d_slot`/`d_tids` writes are stream-ordered around the fetch — verified against live call sites |
| 3 | Streams/events/buffers/promotions race-free? | **Yes**, with one soft spot (stale `miss_fetch_armed` if an error path ever skips the paired sync) |
| 4 | Host/device slot-table divergence → double-execute or drop? | **No** — the plan's if/else-if chain gives the claim branch precedence, so each (token,k) contribution executes exactly once with fetched ground-truth bytes |
| 5 | `map`/`alloc` bounds, alignment, overflow, cleanup? | **Correct**, with two robustness notes (unclamped `atof` → double→u64 conversion; load-failure leak of registered ranges until process exit) |
| 6 | Linux read-only mmap registration risks? | Managed, but **map mode has no RAM floor** and pinned file-backed pages become non-reclaimable — first-boot MemAvailable receipt required (interacts with `NC_EVICT_DENSE_CACHE=1` in the base env) |
| 7 | Layer eligibility vs 28-layer geometry/budget? | **Exact whole-layer coverage**; ~1.59 GiB/layer → 8 GiB ≈ 5 of 28 layers; load receipt prints X/Y — first boot must check it |
| 8 | Graph/elastic/peer/devroute fail-closed? | **Yes** — `!capturing` guard, queue_moe_router is inside the captured `pre_dispatch` lambda (no host arming on replay), elastic refused at load, peer excluded, devroute mutually exclusive per step |
| 9 | Controls one-change? | **Yes as a ladder** (C−A isolates pinning, B−C isolates overlap), but all arms differ from the OMNI-V4 champion config → fresh paired control required |
| 10 | Fresh baseline required? | **Yes** — PLAN/best-config already mandate it; current reference binary hash verified present (`035dbdf0…` matches best-config.json) but the historical 50.17 t/s artifact is unproven |

**No blocking code defect found statically.** Recommendation: **conditional GO** for a first supervised GPU boot — details and required guards in `result.md`.

---

## Q1 — Inert when the feature flags are off: YES

All state is opt-in: `pin_experts_gb = 0.0`, `decode_miss_overlap = false` (patch:L312-318); env parsing only sets them when the variables are present (patch:L926-953). `setup_miss_fetch_resources` is called only `if (pin_experts_gb > 0.0 || decode_miss_overlap)` (patch:L963-970). At runtime:
- `miss_arm = miss_overlap_layer(...) && !capturing` (patch:L696); `miss_overlap_layer` requires `decode_miss_overlap` (patch:L337-346) → false when off → no event record, no claim/fetch launch, and the devroute condition `device_route_layer(m,T,K) && !miss_arm` (patch:L701-712) reduces to the pre-existing expression.
- `sync_and_dispatch_moe` consumes only `if (m.miss_fetch_armed)` (patch:L755), which is only set inside the armed block (patch:L740); `plan.miss_claim_count = 0` otherwise, so every claim lookup loop is empty and `dev_routed = device_route_layer(...) && !miss_overlap_active` (patch:L768-770) reduces to the original.
- The plan loops' claim branches are inside if/else-if chains whose first condition is false when count = 0 (patch:L789, L839) → original branches execute unchanged; the claimed-emission loop runs 0 times; `finish_moe_routed`'s fetch wait is skipped when count = 0 (patch:L899-913 region).
- Teardown is null-safe when off: `free_host(h_miss_claim)` on nullptr, event destroys guarded (patch:L286-307), `release_pin_resources()` iterates empty vectors and clears already-zero fields (patch:L385-406, called unconditionally at patch:L917).
- Always-present but behavior-neutral additions: `miss_buckets.resize(NC_MISS_MAX_CLAIMS)` at load (patch:L959) and the empty claim-search loops. `NcStats::reset` includes the new counter (patch:L240).

## Q2 — Claim and fetch lists guaranteed to match: YES in the planned configuration

Both kernels call the same `__device__ nc_miss_claim_ids` (patch:L56-71) with identical arguments — the claim kernel (patch:L74-82) and every thread of the fetch kernel (patch:L84-96) — so the lists agree **provided `d_tids` and `d_slot` are stable between the two kernels** (they run back-to-back on `copy_stream`, patch:L722-740). Verified against live source:
- **`d_tids` stability:** written only by `nc_moe_router_topk` on `g.stream` (E:2818-2820). The next write is the next layer-step's top-k, which is enqueued on `g.stream` only after `finish_moe_routed(N)`, and `finish(N)` enqueues `cudaStreamWaitEvent(g.stream, ev_miss_fetch(N))` before its expert kernels (patch:L899-913 region; call order E:5506-5509, E:3637-3638). So `g.stream` cannot reach top-k(N+1) before fetch(N) completes.
- **`d_slot` stability:** the only post-seed writers are `commit_moe_promotions`'s `cudaMemcpyAsync(m.d_slot + c, …, g.stream)` (E:2788-2794), called from (a) the top of `queue_moe_router` (E:2811, before top-k and before `ev_miss_router` is recorded — patch:L696 records after top-k) and (b) the main-loop seg-graphs branch (E:5499). In the planned `--cuda-graph 0` configuration only call site (a) exists, and it runs at the top of `queue_moe_router(N+1)` — host program order after `finish(N)`, whose g.stream wait on `ev_miss_fetch(N)` precedes it → the publish cannot land mid-fetch(N), and claim(N+1) (which waits `ev_miss_router(N+1)`, recorded after the publish on g.stream) sees it. Call site (b) executes only inside the seg-graphs branch where `pre_dispatch` (containing `queue_moe_router`, E:5413-5423) is passed to `run_segment` — during capture `capturing=true` blocks arming (patch:L696), during replay the host does not execute `pre_dispatch` → no fetch is ever armed in that branch, so (b) cannot race an armed fetch.
- **Divergence direction is fail-safe even if a publish were missed:** `d_slot` is only ever written with slot ≥ 0 after seeding (E:2532 seed, E:2793 publish; eviction clears only the host array per the design note and the live code has no d_slot clear). Host-says-miss/device-says-resident → claim skips → CPU path executes it (no drop). Host-says-resident/device-says-miss → claim fetches and the plan executes the transient slot instead (correct bytes, once).
- **Consequence if the lists ever did disagree:** the host plan trusts the claim-kernel readback (patch:L755-766) while the fetch kernel wrote slots per its own re-derivation → wrong bytes in a slot. The ordering above is what prevents this; it is configuration-dependent, which is why the first boot must stay at `--cuda-graph 0` (PLAN step 3 already mandates this).

## Q3 — Stream waits, event reuse, transient buffers, promotion updates: race-free, one soft spot

- **One fetch in flight per GPU:** `copy_stream` serializes; fetch(N+1) waits `ev_miss_router(N+1)`, recorded on `g.stream` after `finish(N)` (which waits `ev_miss_fetch(N)`) — host call order E:5423→5506→5509 per block and E:3624-3638 / E:3634-3638 in `run_mtp_batch` confirm the pairing per layer-step. The shared transient pool (`d_miss_ocp`, patch:L267-285) is therefore not overwritten mid-fetch.
- **Event reuse:** each event is recorded then waited in host program order (record in `queue_moe_router`, wait in `sync_and_dispatch_moe`/`finish_moe_routed` of the same step); `cudaStreamWaitEvent` snapshots at enqueue time, so next-step re-records cannot retroactively affect an enqueued wait. `ev_miss_claim` is recorded after the claim D2H on `copy_stream` (patch:L722-732), so the host sync (patch:L755-758) guarantees the readback landed; the fetch kernel may still be running — intended, and `h_miss_claim` is not rewritten until the next armed step, which the host enqueues only after consuming the current readback.
- **Claim buffer sizing:** `d_miss_claim`/`h_miss_claim` are `miss_max_claims + 1` int32 (patch:L646-652 region) matching the kernel's count-at-`[max_claims]` convention (patch:L80-81); the host clamps the read count to `[0, miss_max_claims]` (patch:L759-762).
- **Promotion updates:** claimed misses keep CPU-miss bookkeeping — T==1 pushes `promote_candidates` under the same conditions (patch:L789-817); T>1 increments `m.expert_hits[e]` under exactly the CPU-miss branch's condition (patch:L839-848 vs live E:3063-3067) ✓ parity verified; the admission loop admits claimed misses (`claimed_miss`, patch:L850-867) only when the host slot is still < 0.
- **Soft spot:** `m.miss_fetch_armed` (per-layer, patch:L262) is set in `queue_moe_router` and cleared in `sync_and_dispatch_moe`. Normal flow pairs them per layer-step (E:5423→5506, E:3634-3638); an error path that skipped the sync would leave it set and a later step could consume a stale readback. No such path was found in the normal flow (errors abort the forward), but a clear-on-error or assert is cheap hardening (see result.md).

## Q4 — Host/device slot-table divergence: no double-execution, no drop

The plan loops use an if/else-if chain with the claim branch first (patch:L789 `if (claim >= 0) … else if (slot >= 0)`, patch:L839 same for T>1): each (token,k) contribution executes **exactly once** — from the transient slot when claimed, else resident/peer/CPU as before. Because claims replace rather than add, packet bounds hold: T==1 tasks ≤ K ≤ `GpuTaskPacket::MAX_K` = 16 (E:324-331); T>1 GPU tasks ≤ T·K ≤ 64 = `GpuGroupPacket::MAX_TASKS` (E:333-338) and groups ≤ tasks (each group carries ≥ 1 task; `base_gpu_g` = 8 for this model, E:3092-3094). The arm guard's `T*K + miss_max_claims <= MAX_TASKS` (patch:L337-346) is over-conservative in the safe direction. Devroute is mutually exclusive per step on both sides (patch:L701-712 launch skip; patch:L768-770 plan flag), so a diverged id is never executed by both the devroute launch and the plan. Zero-claim armed steps degrade to the normal packet path (devroute launch skipped, `dev_routed=false`) — slower but correct, no drop.

## Q5 — `map`/`alloc` pinning bounds, alignment, overflow, cleanup: correct, two robustness notes

- **map mode** (patch:L484-516): spans page-rounded and padded one page each side, clamped to the containing shard mapping (`raw_maps_`/`raw_map_bytes_`); sorted + merged (abutting ranges merge); registered in address order with a page-granular partial last range clamped to the budget; `cudaHostRegister` failure breaks with a loud receipt (fail-closed). Per-layer eligibility requires both w1 and w2 spans **fully inside one registered interval each** (`covered_by`, patch:L578-592) plus per-layer UVA identity (`cudaHostGetDevicePointer(p) == p`, patch:L594-595) — exact, no partial-layer eligibility.
- **alloc mode** (patch:L518-566): one `cudaHostAlloc` buffer of `min(budget, total)` clamped by the `/proc/meminfo` MemAvailable floor (patch:L365-383, L521-531; unknown MemAvailable → no clamp, documented), page-rounded down; UVA checked (`dev != buf` → free + receipt, patch:L538-560); spans memcpy'd in order with `off < want` loop guard (no overflow); eligibility requires `span_len == full span bytes` (patch:L585-588) — partial copies make the layer ineligible.
- **Fetch-kernel bounds:** claim enforces `e < pin_limit` (= E for eligible layers) and block index < span blocks by construction; the aligned 32 B window is used only when `[win, win+32)` lies inside the registered bounds, else byte loads that never over-read (patch:L84-160 region, window check at the `reg_lo/reg_hi` comparison); `win` is 16-B aligned as `uint4` requires; the window covers `src[0..16]` because `off ∈ 0..15`. Slot writes stay within `c * eb_total + eb_total` with `c < n ≤ max_claims` and pool sized `miss_max_claims × max eb.total()` per GPU (patch:L646-660 region); the plan reads slots at the same per-layer `m.eb.total()` stride the fetch wrote (patch:L789-817, L867-899) — consistent.
- **Cleanup:** `release_pin_resources()` is idempotent (patch:L385-406) and called from `unload()` after `GpuCtx::free_all` drained the GPUs (patch:L913-921) — unregister-after-drain is the correct order; per-layer fields cleared; events destroyed in `free_all` (patch:L286-307).
- **Robustness notes (non-blocking):** (1) `std::atof` results are converted to `unsigned long long` without an upper sanity clamp (patch:L926-935) — an absurd value like `1e30` makes the double→u64 conversion undefined; negatives are clamped to 0. (2) If load fails after setup succeeded, registered ranges leak until process exit (no unload on the load-failure path) — harmless at process granularity but worth a receipt.

## Q6 — Linux read-only mmap registration risks and first-boot guards

- `cudaHostRegister` on PROT_READ file-backed mmap ranges is permitted (pinning does not require write access), page-alignment is satisfied by construction, and already-registered ranges fail loudly (break + receipt, patch:L505-516). UVA identity is verified per layer (patch:L594-595) and for the alloc buffer (patch:L538).
- **Risks that need first-boot guards:** (a) pinning multi-GiB ranges stalls load (page pinning) — watch `startup_s`; (b) pinned file-backed pages become **non-reclaimable**, and the base env carries `NC_EVICT_DENSE_CACHE=1` (best-config.json), whose page-cache eviction advice can conflict with pinned ranges — **map mode has no MemAvailable floor** (the floor exists only for alloc mode, patch:L521-531), so record MemAvailable before/after setup and after the first decode steps, and abort below the PLAN's 8 GiB host-RAM constraint; (c) CUDA registered memory is not fork-safe — no fork may occur after pinning (the engine does not fork; wrappers must not); (d) the windowed byte extraction assumes little-endian host memory (true on this x86-64 box; same class of assumption as the format's native-endian header).

## Q7 — Layer eligibility vs the 28-layer geometry and pinning budget

Eligible layers are raw-mmap MXFP4 MoE layers (trunk blocks with `ffn == MOE` plus the MTP head when loaded) whose **both** raw spans are fully covered (patch:L413-435, L578-600) — whole-layer granularity, `miss_pin_limit = E` (patch:L598). One layer costs w1 + w2 ≈ 2 × 815.6 MiB ≈ 1.59 GiB (THEORY.md geometry; matches `eb.total()` = 3,342,336 B/expert × 512). So `NC_PIN_EXPERTS_GB=8` pins ≈ 5 of 28 layers (map-mode merged ranges may pin slightly more than the strict per-layer sum because padding/merging is counted in `pinned_bytes`). The load receipt prints `X/Y MoE layer(s) eligible` (patch:L666-674 region) — **first boot must verify X matches the budget expectation and that `gpu_miss_fetches` moves only on those layers.** Finer per-expert prefix eligibility is explicitly deferred by the author (design note §7).

## Q8 — CUDA graph, elastic, peer, NC_DEVICE_ROUTE interactions: fail-closed

- **CUDA graphs:** `miss_arm` requires `!capturing` (patch:L696). `queue_moe_router` lives inside the `pre_dispatch` lambda (E:5413-5423) that `run_segment` captures/replays (E:5497-5504), so on replay steps the host never executes it → no arm; on capture steps `capturing=true` → no arm. Eager steps (else branch) can arm, which is the intended mechanism path. The PLAN mandates `--cuda-graph 0` for mechanism arms (step 3) — keep it; graph+overlap compatibility remains follow-up work.
- **Elastic:** refused at load with a receipt, `decode_miss_overlap` forced false (patch:L446-452) — the slot table can be revoked under the fetch.
- **Peer GPU:** `miss_overlap_layer` requires `!peer.active()` (patch:L337-346). Note it does not explicitly check `gpus.size() == 1`; on this single-GPU box that is equivalent, but an explicit check would be cheaper to reason about (recommended hardening).
- **NC_DEVICE_ROUTE:** mutually exclusive per step on both sides — launch skipped when armed (patch:L701-712), plan flag forced false when a claim was consumed (patch:L768-770) — so two device-side consumers of `d_slot` never both claim an id, and resident contributions fall back to the normal packet exactly once (Q4).
- **Prerequisite refusals with receipts:** no raw-mmap MXFP4 layer, budget 0, overlap without `NC_RAW_MMAP_EXPERTS=1` (patch:L946-953), elastic (above). `NC_CUDA_CHECK` failures in setup set `err` and return false → load aborts (E:72-78 macro; patch:L969) — fail-closed.

## Q9 — Are the proposed controls one-change comparisons? Yes as a ladder, with one caveat

The design note's arms: A (control: no pin, no overlap, `NC_DEVICE_ROUTE=0`, `--cuda-graph 0`), C (pin only, overlap off), B (pin + overlap, max 3). C−A isolates pinning; B−C isolates the overlap fetch; the `NC_DECODE_GPU_MISS_MAX=1,2,3,4` and `NC_PIN_EXPERTS_GB=4,8,16` sweeps are one-change axes. Caveat: every arm differs from the OMNI-V4 champion configuration (`--cuda-graph 1`, `NC_DEVICE_ROUTE=1`, best-config.json), so none of these rows is directly comparable to the historical 50.17 t/s — which is exactly why Q10's fresh paired control is required. B−A is a two-change comparison and must not be reported as the mechanism's effect; report B−C and C−A.

## Q10 — Fresh baseline required? Yes

PLAN.md and best-config.json both state the historical 50.17 t/s artifact is not fully proven and mandate a fresh paired control (`role: reference_only_requires_fresh_paired_control`). Verified in this review: the current reference binary exists and hashes to `035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4`, matching best-config.json — but that pin proves the *current* binary, not the artifact behind the historical row. A fresh control-candidate-control bracket under the performance governor (PLAN constraints) is required before any delta claim.

---

## Issues found (ranked)

1. **[Non-blocking, fix before promotion] Map mode has no RAM floor.** Pinned file-backed pages become non-reclaimable and the base env runs `NC_EVICT_DENSE_CACHE=1`; an 8 GiB map-mode pin can silently remove up to 8 GiB from reclaimable page cache. Guard at first boot (MemAvailable receipts + abort below the PLAN's 8 GiB available), or add a floor to map mode mirroring alloc mode.
2. **[Non-blocking, cheap hardening]** `miss_overlap_layer` relies on `!peer.active()` rather than an explicit single-GPU check (patch:L337-346); add `gpus.size() == 1` for auditability.
3. **[Non-blocking, cheap hardening]** Clear `miss_fetch_armed` on forward-error paths (or assert the queue/sync pairing) so a skipped sync can never leave a stale armed flag (patch:L740, L755).
4. **[Robustness]** Clamp `NC_PIN_EXPERTS_GB` / `NC_PIN_RAM_FLOOR_GB` to sane ranges before the double→u64 conversion (patch:L926-935) — absurd env values are currently UB, not an error.
5. **[Cosmetic]** Load-failure after successful setup leaks registered ranges until process exit; add a receipt.

No issue found that blocks a supervised first boot at `--cuda-graph 0` with a small map-mode budget.
