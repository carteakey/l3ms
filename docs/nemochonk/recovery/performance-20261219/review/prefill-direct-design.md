> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/prefill-direct-design.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 design review: direct pinned prefill

Reviewer seat: `nemoprefill-design` (independent read-only design review) · Performed 2026-12-20 (UTC)
Deliverable: `review/prefill-direct-design.md`
Constraints honored: read-only. No source edits, no builds, no binary execution, no GPU, no service/governor changes, no commits, no push, no worker dispatch. Only this report was written.

## Citation convention

- `E:L` = fix2 worktree `nc_engine.cu` (`<L3MS_ROOT>-wt/nemochonk-decode-port/engine/src/nemochonk/nc_engine.cu`)
- `K:L` = fix2 worktree `nc_kernels.cu`
- `H:L` = fix2 worktree `nc_engine.hpp` / `nc_config.hpp`
- `P:` = rejected recovered patch `.local/nemochonk-recovery/nemoport2/strata-chonk-prefill.patch`
- `PS.md` = `review/prefill-ring-static.md`; `ADD.md` = `review/prefill-ring-addendum.md`
- `PLAN.md` = `performance-20261219/PLAN.md`; `THEORY.md` = `performance-20261219/THEORY.md`
- `UVA` = `receipts/uva-probe/summary.json`
- `RF#`/`V#`/`SC#` = runtime fact / verification / static conclusion as labeled in PS.md and ADD.md

## Model geometry (source-verified)

From GGUF metadata (`<MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf`) and engine load receipts:

| Parameter | Value | Source |
|---|---|---|
| Total blocks | 40 (32 GDP, 8 DSA, 28 MoE, 4 Dense) | `runs/20261219-185349/mech_c1/mech_c1.log:4` |
| MoE layers | 28 | same; THEORY.md |
| Experts per layer (E) | 512 | `nemochonk.expert_count` |
| Experts per token (K) | 10 | `nemochonk.expert_used_count` |
| Expert latent dim (L) | 768 | `nemochonk.moe_latent_size`; H:488 |
| Expert hidden dim (I) | 4096 | `nemochonk.expert_feed_forward_length`; PS.md §SC-Q1.3 |
| raw_w1 = raw_w2 per expert | 1,671,168 B (17 B per 32 weights) | PS.md §SC-Q1.3; `pin-fix2-static.md:67` |
| eb.total() per expert | 3,342,336 B | THEORY.md; PS.md §SC-Q1.3 |
| One layer's w1 span | 1,671,168 × 512 = 855,638,016 B (~815.6 MiB) | arithmetic on above |
| One layer (w1+w2 spans) | 1,711,276,032 B (~1.594 GiB) | THEORY.md "~1.59 GiB" |
| All 28 layers | ~44.6 GiB | THEORY.md "44.625 GiB" |

---

## Q1 — Is the minimal adaptation sound?

**Verdict: sound with conditions.** Reusing fix2's persistent alloc arena and per-layer device bases, then calling `nc_convert_mxfp4_raw_to_ocp_gpu` directly from arena addresses in the existing cold-stage loop, is architecturally correct. The following defects must be handled:

### What already exists and is proven

1. **Persistent arena with device-readable bases.** `setup_miss_fetch_resources` alloc-mode (E:2837-2880) allocates one `cudaHostAlloc(Mapped|Portable)` buffer, copies raw spans in layer order, enforces the MemAvailable floor clamp (E:2825-2832), asserts UVA identity fail-closed (E:2867-2880: `cudaHostGetDevicePointer` + `dev != buf` → abort), and stores per-layer device bases `m.miss_raw_w1_dev`/`m.miss_raw_w2_dev` (E:2957-2961). Engine-proven on the real model at decode level (ADD.md V6: runs 185349/193932/195735, exact outputs, real fetch counters).

2. **The converter kernel reads via generic byte loads.** `k_convert_mxfp4_raw_to_ocp` (K:4620-4665) reads source with plain `src[1+2*j]` / `src[0]` byte loads — no alignment requirement on the source pointer, no `__ldcs`, no registered-range bounds check. These are ordinary global loads that resolve through UVA for host-mapped memory. The sibling kernel `k_miss_fetch_convert` (K:4736-4830) already reads raw MXFP4 rows directly from pinned host addresses via `raw_w1 + e*stride + blk*17` (K:4759-4762) with `__ldcs` streaming loads and a registered-bounds fallback to plain byte loads (K:4779-4796) — this is the engine-level proof that direct kernel reads from pinned host memory work on this driver (ADD.md V6).

3. **Stream/event safety of the cold-stage loop.** The loop at E:4033-4100 runs entirely on `g.copy_stream`: per-batch `cudaEventSynchronize(g.ev_cold_compute[buf])` guards destination reuse (E:4042), all uploads and the converter enqueue on `copy_stream`, `cudaEventRecord(g.ev_cold_copy[buf], g.copy_stream)` fires after all writes (E:4091), and the compute stream waits on that event (E:4093). The direct path adds no new cross-stream dependency — it replaces the H2D `cudaMemcpyAsync` + converter-on-device-source with converter-on-host-source, both on the same stream.

4. **Teardown ordering is safe.** `unload()` calls `g.free_all()` (drains both streams, E:4337) before `release_pin_resources()` (E:4339), which `cudaFreeHost(pin_alloc_buf_)` (E:2654-2657). The arena is freed only after all GPU reads have drained. The arena is write-once at load (E:2876-2884: `std::memcpy` into the buffer during setup), so there is no host-rewrite-while-GPU-reads hazard — unlike the bounce path's `h_raw_stage` ring which needs per-slot event guards (E:1113-1115).

### Defects the implementation must handle

| # | Defect | Required handling |
|---|---|---|
| D1 | **Converter source space.** `upload_expert_raw_async` (E:1109-1145) first does H2D `cudaMemcpyAsync` into `d_raw_stage` (device memory), then calls the converter with device pointers. The direct path passes host addresses (arena device bases) as the converter source. The kernel itself is space-agnostic (generic loads, K:4636-4665), but the implementation must not assume the existing call site's device-pointer contract carries over silently. | Pass `m.miss_raw_w1_dev + e*m.raw_w1_bytes` and `m.miss_raw_w2_dev + e*m.raw_w2_bytes` as the converter's `d_raw_w1`/`d_raw_w2` arguments. Add a byte-exact parity test (direct-from-arena vs bounce-path output) before any speed arm. |
| D2 | **Bounds.** The alloc-mode eligibility check (E:2946-2948) requires both spans fully copied (`span_off[s1] != ~0ull && span_len[s1] == spans[s1].bytes`). The direct path must only be taken for experts where `e < m.miss_pin_limit` (which is E for fully-eligible layers, E:2957). | Gate the direct branch on `m.miss_pin_limit > e` (or equivalent per-expert check). Uncovered experts retain the existing `upload_expert_raw_async` bounce path. |
| D3 | **Device context.** The converter launch must occur with the correct CUDA device current. The cold-stage loop runs under the layer's GPU context, but the arena was allocated on whichever device was current during `setup_miss_fetch_resources`. | Verify `cudaSetDevice(g.dev_id)` is active at the direct-call site, or record the arena's allocating device and assert it matches the layer's GPU. Single-GPU (this box) makes this trivially satisfiable; multi-GPU must fail closed per the implementation brief item 8. |
| D4 | **Forced cold-stage rollback.** If the direct-prefill request forces `enable_cold_stage=true` (see Q2) but arena allocation or cold-stage allocation subsequently fails, the forced state must be rolled back. | On any failure after forcing, restore `enable_cold_stage=false`, `cold_min_t` to prior value, free partial allocations, emit a loud receipt, and fail closed (abort load) per the fix2 standard (E:2725-2733 pattern). |
| D5 | **Counters.** The existing code has no direct-vs-bounce counter for the cold-stage path. Without it, arms are uninterpretable (PS.md F9). | Add direct-vs-fallback expert and byte counters, covered layer count, arena bytes, allocator name, UVA identity result, and per-layer eligibility to the load/dispatch receipts (implementation brief item 9). |

---

## Q2 — Inertness interaction: `enable_cold_stage` with `STRATA_PCIE_COLD_PREFILL=0`

**Confirmed: with `STRATA_PCIE_COLD_PREFILL=0` and decode PCIe fraction zero, `enable_cold_stage` is false and the entire cold-stage path is inert.**

Trace through the source (E:5217-5295):

1. `pcie_cold_mode = 0` (env var set to "0", E:5217-5218)
2. `decode_pcie_frac = 0.0f` (env unset, E:42-52, E:5224)
3. `enable_cold_stage = (decode_pcie_frac > 0.0f)` → **false** (E:5225)
4. `cold_min_t = 32` (E:5226)
5. The `if (Tmax >= 32 && ...)` block (E:5227): `pcie_cold_mode > 0` is false; `pcie_cold_mode < 0` is false (0 is not < 0) → **neither branch executes** → `enable_cold_stage` stays false
6. `if (enable_cold_stage)` at E:5270 → **false** → no cold-stage buffers allocated → `g.cold_stage_slots` remains 0
7. At dispatch (E:3728-3731): `use_pcie_cold = (T >= g.cold_stage_min_t || ...) && g.cold_stage_slots > 0 && ...` → `cold_stage_slots == 0` → **false** → `plan.cold_pcie` stays empty → the cold-stage loop at E:4033 never executes

**An explicit direct-prefill request MUST force `enable_cold_stage=true` and set `cold_min_t`** (32 is appropriate for prefill; the auto-probe can raise it to 512 at 22-36 GB/s per E:5256-5261, but the direct-prefill arm should pin it explicitly to avoid probe-dependent behavior). **Rollback on failure**: if cold-stage buffer allocation fails after the force (E:5272-5289: `ok_cold=false` path), the implementation must restore the prior `enable_cold_stage`/`cold_min_t` values and emit a loud receipt — the recovered patch's F5 defect (PS.md: force without rollback) must not be replicated.

---

## Q3 — Allocator choice: `cudaMallocHost` vs `cudaHostAlloc(Mapped|Portable)`

**Smallest safe choice: keep `cudaHostAlloc(Mapped|Portable)` — do not switch.**

| Factor | `cudaMallocHost` | `cudaHostAlloc(Mapped\|Portable)` |
|---|---|---|
| UVA identity on this driver | Probe-proven (UVA: `malloc` arm pass=true) | Probe-proven (UVA: `alloc` arm pass=true) |
| Direct kernel reads | Probe-proven (UVA: `direct_read_values_ok=true`) | Probe-proven (UVA: `direct_read_values_ok=true`) |
| Already in fix2 codebase | No | **Yes** — E:2855, with UVA fail-closed check E:2867-2880 |
| Engine-proven on real model | No | **Yes** — ADD.md V6 (runs 185349/193932/195735) |
| chonk.cpp faithfulness | Yes — `ggml_cuda_host_malloc` C-ggml:177 | Functionally equivalent per UVA probe |

Both allocators are probe-proven UVA-identical with correct direct kernel reads on this exact GPU (UVA `summary.json`: both arms `pass:true`, `uva_identity_true:true`, `direct_read_values_ok:true`). The existing fix2 alloc mode already uses `cudaHostAlloc(Mapped|Portable)` with a fail-closed UVA identity check and is engine-proven at decode level. Switching to `cudaMallocHost` would require modifying the existing allocator, re-running the full native test suite, and re-proving engine-level behavior — for zero functional gain.

**Additional receipt required**: none beyond what fix2 already emits (arena bytes, UVA identity assertion, coverage count, MemAvailable clamp). The implementation brief's item 9 counters (direct-vs-fallback, per-layer eligibility) are the only additions needed.

**Bandwidth caveat (explicit)**: the UVA probe is a 4 KiB / 2-byte correctness probe (UVA `meaning` field: "it does not measure bandwidth"). No bandwidth claim can be made from it. The 24.7-25.0 GB/s H2D probe ceiling (PS.md RF6) is a `cudaMemcpyAsync` measurement, not a kernel-direct-read measurement. Direct-read bandwidth in the prefill regime remains the central unproven quantity.

---

## Q4 — Coverage arithmetic at 2 GiB budget

### Layer-ordered whole-span copying (current fix2 alloc mode)

Spans are copied in layer order: layer 0 w1, layer 0 w2, layer 1 w1, layer 1 w2, ... (E:2748-2753, E:2876-2884). Eligibility requires **both** spans of a layer fully copied (E:2946-2948).

```
Budget                          = 2 GiB = 2,147,483,648 B
One layer (w1+w2 spans)         = 1,711,276,032 B  (~1.594 GiB)

Layer 0: w1 (855,638,016) + w2 (855,638,016) = 1,711,276,032 B  → fits (cumulative: 1,711,276,032)
Layer 1: w1 needs 855,638,016 more           = 2,566,914,048 B  → exceeds budget → partial copy → layer 1 NOT eligible
```

**Result: 1 of 28 MoE layers eligible** (matches the actual receipt: `runs/20261219-185349/mech_c1/mech_c1.log:7` — `pinned=2.00 GiB in 1 range(s); 1/28 MoE layer(s) eligible`).

- Covered bytes: 1,711,276,032 B ≈ **1.59 GiB of 44.6 GiB total ≈ 3.6%**
- Covered experts: 512 of 14,336 total routed experts (28 layers × 512)

### Detectability at pp512

At pp512: 512 tokens × 10 experts/token = 5,120 expert lookups distributed across 28 MoE layers ≈ 183 lookups/layer average. Only layer 0's experts (512 of them) are direct-covered; the other 27 layers (13,824 experts) use the bounce path.

**Assumptions labeled**:
- (a) Router distribution is roughly uniform across layers (actual distribution depends on the prompt and routing weights; a real prompt may concentrate on fewer layers, but cannot concentrate on only layer 0).
- (b) Direct reads and bounce path have comparable per-expert latency (unproven — this is what the experiment would measure).
- (c) MoE expert transport is a fraction of total prefill time (attention, GDP/DSA recurrence, and dense layers also contribute).

**Verdict: detection likelihood is extremely low.** Even under the most optimistic assumption (direct reads are infinitely fast, zero cost), the maximum achievable speedup on the MoE-expert-transport component is bounded by the covered fraction: ~3.6% of expert traffic. Since expert transport is itself only one component of total prefill time, the end-to-end delta would be well under 3.6% — deep inside run-to-run drift (the decode brackets measured control-to-control drift of ±0.3-3 t/s on a ~52 t/s base, i.e. ~0.5-6%; PLAN.md runs 185349/195735). A pp512 bracket at 2 GiB cannot resolve this.

---

## Q5 — Smallest informative next gate (respecting MemAvailable >= 8 GiB)

2 GiB is underpowered (Q4). The options, in order of preference:

### Recommended: bounded direct-converter bandwidth/parity probe

A standalone probe (same pattern as `harness/uva_probe.cu` but at meaningful size) that:
1. Allocates a pinned arena (e.g., 256 MiB, well inside the 8 GiB floor)
2. Fills it with real model raw expert bytes
3. Times `nc_convert_mxfp4_raw_to_ocp_gpu` reading directly from arena addresses vs the bounce path (H2D `cudaMemcpyAsync` + converter from device memory)
4. Verifies byte-exact OCP output parity between the two paths
5. Sweeps arena sizes (4 MiB, 64 MiB, 256 MiB, 1 GiB) to find the bandwidth curve

This directly measures the central unproven quantity — direct-read bandwidth in the prefill access pattern — without requiring enough model coverage to move an end-to-end metric. Cost: one GPU window, one small binary, no model load. If direct reads match or beat the ~25 GB/s H2D ceiling (PS.md RF6), invest in a larger arena. If they don't, stop the line.

### Alternative: larger floor-bounded arena

At 8 GiB budget (MemAvailable ~49 GiB on this box, floor 8 GiB → ~41 GiB usable): 8 GiB / 1.594 GiB ≈ **5 of 28 layers ≈ 18% coverage**. Still likely underpowered for end-to-end detection (18% of one component of prefill time). At 16 GiB: ~10/28 ≈ 36%. The RAM cost scales linearly and the detectability improves slowly — poor trade.

### Alternative: different coverage layout (expert-interleaved)

Instead of layer-ordered whole-span copying, copy the first N experts of every layer (round-robin across layers). At 2 GiB: 2 GiB / 3,342,336 B/expert ≈ 642 experts spread across all 28 layers ≈ 23 experts/layer ≈ 4.5% per-layer coverage. Every layer gets some direct coverage, but each layer's coverage is sparse. For pp512 touching all layers, this gives ~4.5% direct fraction per layer instead of 100%/0% — marginally better for detection but still underpowered, and it complicates the eligibility bookkeeping.

**Do not recommend**: a full ~45 GiB pin (violates the 8 GiB MemAvailable floor on this 61.63 GiB box; historical chonk run had `min_ram_mib=1553` which would also violate today's constraint — ADD.md §4).

---

## Q6 — Arm sequence review: A1 → A2 → A3 → A4

**The proposed sequence is missing a critical control.** Without a pin-only/arena-on but direct-off arm, if A3 differs from A2, the difference cannot be attributed: it could be (a) the direct kernel reads skipping the H2D copy, or (b) the arena residency itself (pinned memory has different page-table/NUMA properties than the mmap'd GGUF pages, independent of how they're read).

### Minimal arm list (5 arms, not a large sweep)

| Arm | Config | Purpose |
|---|---|---|
| A1 | Reference binary, pp512 | Fresh control (historical labels unreliable per PLAN.md) |
| A2 | Candidate, all direct-prefill env unset | Default-off inertness pair vs A1 |
| A2b | Candidate + `NC_PIN_EXPERTS_GB=2` + `NC_PIN_MODE=alloc` + direct-prefill **off** | **Arena-residency control** — isolates the effect of pinned arena presence from direct kernel reads |
| A3 | Candidate + same arena + direct-prefill **on** | Full mechanism |
| A4 | Reference binary, pp512 | Drift bracket (A1–A4) |

A2b is the arm that separates arena residency from direct reads. Without it, A3−A2 conflates two variables. With it: A2b−A2 measures arena residency alone; A3−A2b measures direct reads alone.

**However**: per Q4/Q5, none of these arms at 2 GiB can detect a real difference above noise. The arm sequence is correct in design but should be gated on the Q5 bandwidth probe first. If the probe shows direct reads are bandwidth-competitive, then run this 5-arm sequence at a coverage level the probe informs (likely >8 GiB). If the probe shows they are not, skip the bracket entirely.

---

## Q7 — GO/NO-GO

### Verdict: **NO-GO for end-to-end pp512 prefill measurement at 2 GiB. GO for a bounded direct-converter bandwidth/parity probe as the immediate next gate.**

### Blocking requirements (must land before any GPU arm)

1. **B1 (Q2)**: Explicit direct-prefill request must force `enable_cold_stage=true` and set `cold_min_t`, with full rollback on any subsequent allocation failure. Never silently inert.
2. **B2 (Q1/D5)**: Direct-vs-fallback expert and byte counters, covered layer count, arena bytes, allocator name, UVA identity result in receipts. Arms without counters are uninterpretable.
3. **B3 (Q1/D1)**: Byte-exact OCP parity gate (direct-from-arena vs bounce path) passing in native tests before any speed arm.
4. **B4 (Q6)**: Arena-on/direct-off control arm (A2b) in any bracket sequence.
5. **B5 (Q4/Q5)**: Do not attempt end-to-end pp512 detection at 2 GiB (1/28 layers, ~3.6% coverage). Run the Q5 bounded bandwidth/parity probe first.
6. **B6 (Q1/D4)**: Fail-closed on zero coverage, allocation failure, UVA-identity failure, or invalid configuration — the fix2 standard (E:2725-2733, E:2985-2996), not the recovered patch's fail-open (PS.md B3).

### Optional follow-ups (non-blocking)

- Switch allocator to `cudaMallocHost` for chonk faithfulness (cosmetic; both probe-proven equivalent — Q3)
- `__ldcs` streaming-load variant of the converter (PS.md §Q4.4; only if the plain-load direct path underperforms)
- Expert-interleaved coverage layout (Q5 alternative; only if layer-ordered coverage proves insufficient after a larger-arena test)
- Larger floor-bounded arena (8-16 GiB) after the bandwidth probe informs the decision

### Explicitly not proven (honest limits)

- Direct kernel read **bandwidth** from pinned host memory in the prefill access pattern — the UVA probe is 4 KiB correctness-only; the 25 GB/s ceiling is a `cudaMemcpyAsync` measurement, not a kernel-read measurement
- Whether `nc_convert_mxfp4_raw_to_ocp_gpu`'s 17-byte-stride byte-load pattern achieves meaningful PCIe utilization when reading from host memory (the kernel does single-byte loads at K:4643-4644, which may be inefficient over PCIe compared to the `__ldcs` uint4 pattern in `k_miss_fetch_convert` at K:4782-4783)
- Any prefill-regime effect of pinned arenas — all engine-level alloc evidence (ADD.md V6) is decode miss-fetch at 2 GiB / 1 of 28 layers
- Multi-GPU behavior (this box is single-GPU; the implementation brief item 8 requires fail-closed for multi-GPU)

---

## Bottom line

The minimal adaptation (reuse fix2's alloc arena + per-layer device bases, call the existing converter directly from arena addresses in the cold-stage loop) is **architecturally sound** — the converter kernel uses generic byte loads that work through UVA, the stream/event ordering of the cold-stage loop already covers the direct path, and teardown ordering is safe. Five specific defects (D1-D5) must be handled, chief among them the forced-cold-stage rollback (B1) and direct-vs-fallback counters (B2).

The inertness trap is **confirmed real**: with `STRATA_PCIE_COLD_PREFILL=0` and decode PCIe fraction zero, `enable_cold_stage` is false and the cold-stage path never executes (Q2 trace, E:5217-5295 → E:3728 → E:4033).

Keep `cudaHostAlloc(Mapped|Portable)` — it is probe-proven UVA-identical to `cudaMallocHost`, already in the codebase, and engine-proven at decode level (Q3).

At 2 GiB, layer-ordered whole-span copying covers **1 of 28 MoE layers (~3.6% of expert bytes)** — far too little to detect an end-to-end pp512 difference above drift (Q4 arithmetic). The smallest informative next gate is a **bounded direct-converter bandwidth/parity probe** (Q5), not a larger bracket.

The proposed A1→A2→A3→A4 sequence needs an **arena-on/direct-off control (A2b)** inserted to separate arena residency from direct kernel reads (Q6).

**NO-GO for end-to-end measurement at 2 GiB. GO for the bandwidth probe, then re-evaluate.**
