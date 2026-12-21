> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Result — decode miss-fetch patch static safety review (disp-021)

Seat: `nemoreview2` · Performed 2026-12-19 · Full findings: `static.md` (same directory)
Object: `nemopin/strata-decode-prefetch.patch` SHA-256 `4cff1e84…f0d2fce` (4 files, +764/−6); applies clean to the live `src-pre` dirty baseline (rc=0, re-verified; tree hash `5ffaa30a…` unchanged before/after). Read-only static review; no build, GPU, model, service, edit, commit, push, worktree, or worker dispatch. No t/s win estimated.

## Recommendation: CONDITIONAL GO for the first supervised GPU boot

No blocking defect found statically. The patch is default-off inert (verified branch-by-branch), fail-closed on elastic/peer/no-raw-mmap/zero-budget/CUDA-error paths, race-free in the planned `--cuda-graph 0` configuration (claim and fetch share one `__device__` claim function; all `d_tids`/`d_slot` writes are stream-ordered around the fetch — verified against live call sites E:2811, E:2788-2794, E:5499, E:5423-5509), packet bounds are safe (claims replace rather than add contributions; T==1 tasks ≤ K ≤ 16, T>1 tasks ≤ T·K ≤ 64), and the fetch kernel's nibble math is expression-identical to `k_convert_mxfp4_raw_to_ocp` (K:4620-4660), so fetched slots are bitwise identical to load-time conversions.

Go is conditional on the boots guards and arms below. Do not promote to serving; no GPU evidence exists yet.

## Safest informative pin mode and starting budget

- **Mode: `map`** (`NC_PIN_MODE` unset) — pins the existing read-only mmap ranges in place; spends no host RAM copy (alloc mode copies rows into a `cudaHostAlloc` buffer and needs the MemAvailable floor). Map mode's risk is non-reclaimable page cache, bounded by starting small.
- **Starting budget: `NC_PIN_EXPERTS_GB=2`** (≈ 1 eligible layer of 28 at ~1.59 GiB/layer) with **`NC_DECODE_GPU_MISS_MAX=1`** — the smallest configuration that still exercises UVA identity, claim, fetch, convert, plan, and stats on a real layer. Then sweep one change at a time: `MISS_MAX=2,3` and `PIN_GB=4,8,16` (design-note axes).
- **`--cuda-graph 0` and `NC_DEVICE_ROUTE=0`** for all mechanism arms (PLAN step 3; the overlap is inert under graph capture/replay by construction, and devroute is mutually exclusive per step).

## Required load receipts (abort if any is missing or contradictory)

1. `[nc] pin_experts: mode=… budget=… pinned=… in N range(s); X/Y MoE layer(s) eligible` — X must match the budget expectation (2 GiB → 1 layer; 8 GiB → ~5); abort if overlap is on but X = 0.
2. `[nc] decode_miss_overlap: up to K pinned raw miss(es)/layer … X layer(s) eligible on N GPU(s), … MiB transient pool`.
3. Per-layer UVA identity is implicit in eligibility (setup skips layers failing `cudaHostGetDevicePointer(p) == p`); any `cudaHostRegister`/`cudaHostAlloc` failure receipt = abort (feature silently off otherwise).
4. MemAvailable before setup, after setup, and after the first decode steps (map mode pins file-backed pages non-reclaimable; base env runs `NC_EVICT_DENSE_CACHE=1`) — abort below the PLAN's 8 GiB host-RAM available constraint.
5. `startup_s` (multi-GiB `cudaHostRegister` can stall load) and the engine stats line: `gpu_miss_fetches` must be > 0 only on eligible layers and `cpu_expert_misses` must drop correspondingly.

## Required arms (all `--cuda-graph 0`, `NC_DEVICE_ROUTE=0`, control-candidate-control brackets, ≥ 6 decode samples, medians + spread, exact token counts per PLAN)

1. **Default-off parity:** patched binary, all wave-9 flags unset → byte-identical output/receipts vs the control binary (proves Q1 inertness at runtime).
2. **Arm A control:** no pin, no overlap.
3. **Arm C pin-only:** `NC_PIN_EXPERTS_GB=2` (then 4/8/16), overlap off — isolates any pinning side effect (C−A).
4. **Arm B overlap:** pin + `NC_DECODE_GPU_MISS_OVERLAP=1` + `MISS_MAX=1` (then 2/3) — B−C is the mechanism effect; never report B−A (two changes).
5. Fresh paired control binary hash recorded before any delta claim (Q10; the historical 50.17 t/s artifact is unproven — current reference binary verified at `035dbdf0…` matching best-config.json, but that does not prove the historical row).

## Required native tests and quality evidence (before any promotion)

- `nc_unit_test` incl. `test_gpu_raw_convert_matches_host` (nc_unit_test.cpp:3151) **extended to the fetch kernel**: fetched transient-slot bytes must equal the load-time conversion for the same expert (the patch reuses the converter's expression; this test makes it evidence, not assertion).
- Default-off parity arm above; output checks on every arm (exact token counts; fetched-path output must match control exactly — anything else is a bug, not noise).
- Mandatory quality gate `bench-models/nemochonk-kld.sh` with the same env before any promotion discussion; mechanism acceptance per PLAN step 4 requires misses moving `cpu_expert_misses` → `gpu_miss_fetches` on eligible layers plus paired speed delta vs both neighbouring controls.

## Code fixes that must land before GPU execution

**None blocking.** Recommended before or with the first boot (all small, fail-closed direction): (1) first-boot MemAvailable receipts + abort below 8 GiB available (map mode has no RAM floor and the base env evicts page cache); (2) explicit `gpus.size() == 1` check in `miss_overlap_layer` (currently relies on `!peer.active()`); (3) clear `miss_fetch_armed` on forward-error paths (or assert the queue/sync pairing) so a skipped sync cannot leave a stale armed flag; (4) clamp `NC_PIN_EXPERTS_GB`/`NC_PIN_RAM_FLOOR_GB` to sane ranges (unclamped `atof` → double→u64 conversion is UB on absurd values). Items (2)-(4) may also land after the first boot but before any promotion.

## Not verified (requires the GPU window)

Runtime fetch/claim timing, pinning receipts on hardware, `cudaHostRegister` behavior on these exact mmap ranges, default-off runtime parity, all speed and quality numbers. Static conclusions are labeled as such in `static.md`.
