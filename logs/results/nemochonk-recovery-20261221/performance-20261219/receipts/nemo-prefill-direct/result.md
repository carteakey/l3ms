> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-direct/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 result — persistent pinned direct-prefill branch (seat `nemoprefill`)

> **ERRATUM (2026-12-20):** see `counter-fix-result.md` in this directory for (1) the B-1 counter-reset
> fix (the mid-request reset used to wipe the wave-10 counters before emission), (2) the corrected
> receipt-string claim (two load-abort strings were reworded; per-request streams unchanged), and
> (3) the corrected matched control **A2b′** (`STRATA_PCIE_COLD_PREFILL=1 NC_GPU_RAW_CONVERT=1
> NC_DECODE_PCIE_FRAC=0`, direct pin unset; direct-on adds only `NC_PREFILL_DIRECT_PIN=1`), which
> supersedes the A2b description in this report. Binary hashes in this report are superseded by the
> ones in `counter-fix-result.md`.

Date: 2026-12-19/20 (UTC) · Mode: implementation + CPU build only · **No GPU executable was run. No GPU claim. No performance claim.**

## Verdict

Build **PASS** (rc=0, zero new warnings). The default-off direct-prefill branch is implemented,
fail-closed, and instrumented in `<L3MS_ROOT>-wt/nemochonk-prefill-port`, **incorporating
the independent design review** (`review/prefill-direct-design.md`) and the supervisor follow-up
message. All GPU gates (native tests incl. the new parity test, teacher-forced parity, any mechanism
arm) are for the supervisor after independent static review. Per the design review (Q7): **NO-GO for
end-to-end pp512 measurement at 2 GiB; the bounded direct-converter bandwidth/parity probe (separate
worker) gates any full-model bracket.**

## Base and provenance

- New detached worktree `<L3MS_ROOT>-wt/nemochonk-prefill-port` at HEAD
  `545158e5bb1efe057a134a6117883744731b8b47` (same as base), then the base worktree's tracked diff
  applied so the tree started **exactly at fix2**: verified `git diff HEAD | sha256sum` =
  `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552` (matches the dispatch).
- Base worktree `<L3MS_ROOT>-wt/nemochonk-decode-port` and all its build directories
  were only read, never written (re-verified after the build: HEAD and diff SHA unchanged). Live L3MS
  tree, `src-pre`, services, router, governor, serving configs: untouched. No commit, no push.
- The recovered `nemoport2/strata-chonk-prefill.patch` was **not** applied or built (runtime-dead
  PROT_READ registration path), per the dispatch.

## Final control names (requirement 1)

| Env | Meaning |
|---|---|
| `NC_PREFILL_DIRECT_PIN=1` | New explicit direct-prefill opt-in (default off). Request flag; validated fail-closed at load. |
| `NC_PIN_EXPERTS_GB=2` | Arena budget (existing). |
| `NC_PIN_MODE=alloc` | Required for direct prefill (persistent arena copied once at load); map mode + direct request fails closed. |
| `NC_PIN_RAM_FLOOR_GB=8` | MemAvailable floor (existing clamp reused, default 8.0). |
| `NC_HTTP_MISS_STATS=1` | Existing opt-in; when the direct path is armed it additionally emits the `[nc-prefill-direct-stats]` line after each request. |

Intended arm: `NC_RAW_MMAP_EXPERTS=1 NC_PIN_EXPERTS_GB=2 NC_PIN_MODE=alloc NC_PIN_RAM_FLOOR_GB=8
NC_PREFILL_DIRECT_PIN=1 STRATA_PCIE_COLD_PREFILL=0` (plus the harness's usual vars). `NC_GPU_RAW_CONVERT`
is **not** required: an armed direct run ensures the raw staging ring itself (it is the fallback bounce
path for uncovered experts); setting it too is harmless (byte-identical receipt line preserved).

## Allocator choice — design conflict reported and resolved (requirement 2)

**Conflict:** the implementation brief (revised R5) preferred a persistent `cudaMallocHost` arena
(chonk.cpp-faithful); my first build implemented that switch keyed on the direct-prefill opt-in. The
independent design review (Q3) and the supervisor follow-up then directed: **keep the existing
`cudaHostAlloc(Mapped|Portable)`** — probe-proven UVA-equivalent to `cudaMallocHost` on this driver,
already in the codebase with the fail-closed UVA check, and engine-proven at decode level (ADD.md V6);
switching adds risk without functional gain.

**Resolution (final state):** the arena allocator is `cudaHostAlloc(Mapped|Portable)` **unconditionally**
— identical to fix2 for every configuration, direct arms included. No `cudaHostRegister` and no
PROT_READ mmap registration anywhere on the new path. The new GPU parity test still exercises **both**
allocators as an equivalence check (supporting the review's Q3 equivalence claim), but the engine uses
only `cudaHostAlloc`. `cudaFreeHost` frees the arena at unload (existing `release_pin_resources`,
called after the copy stream drains). This supersedes the brief's allocator preference; reported here
per the follow-up's "report any design conflict" instruction rather than silently expanding scope.

## Design review D1–D5 handling (supervisor follow-up item 2)

| # | Defect (design review Q1) | Handling in this implementation |
|---|---|---|
| D1 | Converter source space: the direct path passes host-arena addresses where the existing call site passes device pointers. | The direct branch passes `m.miss_raw_w1_dev + e*m.raw_w1_bytes` / `m.miss_raw_w2_dev + e*m.raw_w2_bytes` as the converter's `d_raw_w1`/`d_raw_w2` (UVA device bases = host addresses under the asserted identity; the kernel is space-agnostic generic byte loads). Byte-exact parity test added (`test_prefill_direct_convert_matches_bounce`: direct-from-arena vs bounce vs load-time host conversion) — review blocking requirement B3. |
| D2 | Bounds: direct only for covered experts. | Per-expert gate `e < m.miss_pin_limit` via `nc_prefill_direct_expert_ok` (pin-limit boundaries unit-tested: `e=-1/0/511/512/600` against limit 512). Uncovered experts retain the existing bounce/conversion path. |
| D3 | Device context at the direct call site. | Multi-GPU fails closed in request validation. Additionally: the arena's allocating device is recorded (`pin_alloc_dev_id`, captured at `cudaHostAlloc`) and the arming check asserts it matches every eligible layer's GPU dev_id — fail closed with receipt on mismatch. The call site itself runs under the layer's GPU context (`forward_input_impl` does `cudaSetDevice(g.dev_id)` per GPU before that GPU's blocks — the same context the loop's existing H2D copies and converter launches rely on). |
| D4 | Forced cold-stage rollback. | Implemented (see requirement 7 below): on cold-stage allocation failure after the force, `enable_cold_stage`/`cold_min_t` are restored to prior values, a loud FAIL-CLOSED receipt with error identity is emitted, and the load aborts. Partial per-`bi` allocations are reclaimed by teardown (`unload()` → `free_all()`) on the abort path; the arena is freed via `release_pin_resources()` on the setup-side abort paths. |
| D5 | Counters. | Implemented (see requirement 9 below): direct-vs-fallback expert and byte counters, covered layer count, arena bytes, allocator name, UVA identity, RAM floor, per-layer eligibility receipts. |

## What was implemented (mapping to the 10 brief requirements)

1. **Reuse of fix2 machinery** — the direct branch reads the existing alloc-arena span copies,
   coverage bookkeeping, and per-layer device bases (`m.miss_raw_w1_dev` / `m.miss_raw_w2_dev`,
   expert rows at `base + e * row_bytes`, the same stride contract the decode miss-fetch kernel uses).
2. **Allocator** — see the conflict/resolution section above (final: `cudaHostAlloc(Mapped|Portable)`).
3. **Load-time copy + fail-closed** — existing alloc-mode span copy reused; new fail-closed guards:
   `nc_prefill_direct_request_error` (zero budget, map mode, multi-GPU, peer, elastic — checked
   before any registration/allocation) and `nc_prefill_direct_coverage_error` (zero covered layers,
   no cold-stage path, pre-sm_80, `cold_min_t > Tmax`, non-uniform eligible geometry — checked after
   the eligibility loop). Allocation failure and UVA-identity failure keep the existing fix2
   fail-closed aborts with error identity. `setup_miss_fetch_resources` now also runs when only
   `NC_PREFILL_DIRECT_PIN` is set (previously it was skipped when `NC_PIN_EXPERTS_GB=0`, which would
   have left the request silently inert). Review blocking requirement B6 satisfied.
4. **Direct branch in `finish_moe_routed`'s cold-PCIe loop** — for each arena-covered MXFP4 expert
   (`e < m.miss_pin_limit` on an eligible layer), the existing `nc_convert_mxfp4_raw_to_ocp_gpu` is
   called with sources `m.miss_raw_w1_dev + e*raw_w1_bytes` / `m.miss_raw_w2_dev + e*raw_w2_bytes`,
   writing directly to the existing `d_cold_stage` slot on `g.copy_stream`. No raw-byte H2D copy, no
   `h_raw_stage` memcpy for those experts. The new launch is checked + drained (`cudaGetLastError`
   with a loud receipt) per the fix2 pattern.
5. **Uncovered experts unchanged** — they keep the existing paths (`upload_expert_raw_async` bounce
   when the device-side batch exists, else CPU `stage_expert_bytes` + bulk H2D). No `__ldcs` variant
   (the review lists it as an optional follow-up only if the plain-load path underperforms), no new
   kernel, no CUDA graphs, no decode overlap, no elastic support added.
6. **Stream safety** — unchanged chain: `ev_cold_compute` sync before destination reuse; conversion
   and metadata ordered on `copy_stream`; `ev_cold_copy` recorded after all writes; main stream waits
   on it. The arena is written once at load and freed only after the copy stream drains at unload
   (`unload()` → `free_all()` → `release_pin_resources()`), so it is never rewritten while the GPU
   reads it (review Q1 item 4 confirmed safe). The direct branch requires the device-side batch
   (`cold_gpu_convert`): a mixed host-staged batch would let the bulk H2D overwrite direct-written
   device slots — the predicate makes that conflict impossible by construction, and an armed run
   eagerly ensures the raw staging ring **at load** (fail-closed there) so a lazy ring-allocation
   failure inside the first forward cannot leave the branch inert.
7. **Inertness trap (review Q2 confirmed real; blocking requirement B1)** — an explicit request forces
   `enable_cold_stage=true, cold_min_t=32` inside the existing guard even when
   `STRATA_PCIE_COLD_PREFILL=0` and the decode PCIe fraction is zero (the exact configuration where
   fix2 leaves `plan.cold_pcie` empty — confirmed real: the fix2 mech_c1 log shows
   `cold-expert GPU prefill OFF` with `chunk=128`). Auto-probe interaction, documented in code: the
   probe still runs and prints its bandwidth receipt (informational), but in a direct arm `cold_min_t`
   is pinned to 32 afterwards (capped if the probe raised it to 512) so behavior is not
   probe-dependent; decode routing is unchanged (the dispatch test reads `NC_DECODE_PCIE_FRAC` itself
   for T<32). Cold-stage allocation failure with a direct request rolls back the forced state, emits
   a loud FAIL-CLOSED receipt, and aborts the load (D4). Setup re-verifies executability
   (`cold_stage_slots>0`, `sm>=80`, `cold_min_t<=Tmax`) and fails closed otherwise.
8. **Unsupported cases fail closed** — multi-GPU, peer, elastic, map mode, zero budget (request
   validation); KQUANT / non-raw-mmap / non-MXFP4 layers (excluded from eligibility + predicate);
   partial-span layers (not eligible → fallback, with per-layer receipts making covered vs fallback
   unambiguous).
9. **Counters + receipts (blocking requirement B2)** — `NcStats` gains `prefill_direct_experts/bytes`
   and `prefill_fallback_experts/bytes` (bytes as transported: raw row bytes for the direct read and
   the raw bounce, `eb.total()` for the CPU-stage path; fallback counted only while armed, so
   default-off runs are untouched). Emitted as `[nc-prefill-direct-stats] direct_experts=N
   direct_bytes=N fallback_experts=N fallback_bytes=N` after each request under
   `NC_HTTP_MISS_STATS=1`, **only when the direct path is armed** — existing arms keep a
   byte-identical receipt stream (strict R4 parser unaffected). Load-time receipts: per-layer
   covered/NOT-covered lines with arena offsets, bytes, cold slots/min_t; an ARMED summary line with
   allocator, arena GiB, UVA identity, RAM floor, covered layer count; the existing
   `[nc] pin_experts: mode=...` line is byte-identical.
10. **Tests added (NOT run — no GPU execution authorized):**
    - `test_prefill_direct_config_guards` (CPU): every fail-closed branch of both validators,
      default-off inertness, per-layer predicate conditions, pin-limit boundaries.
    - `test_prefill_direct_stats_line` (CPU): exact receipt format + `NcStats::reset()` clearing.
    - `test_prefill_direct_convert_matches_bounce` (GPU, supervisor-run): direct arena-read converter
      vs the existing bounce (pinned slot → H2D → same converter) vs the load-time host conversion,
      bytewise, for the FIRST and LAST expert (last = exact span-end boundary), with BOTH arena
      allocators as an equivalence check, on a side stream with the cold loop's event chain. No
      fail-fast between allocator modes; sentinel-initialized destinations; every rc printed.
      Satisfies review blocking requirement B3 once run and passing.
    - Failure injection: the new fail-closed branches are CPU-tested via the validators; engine-level
      injection arms for the supervisor: huge `NC_PIN_RAM_FLOOR_GB` (clamp-to-zero → zero-coverage
      fail-closed, now with the direct-specific message) and any cold-stage allocation failure
      (fail-closed rollback path). A CUDA-level alloc-failure injection inside the unit test was not
      practical and is not claimed.

## Changed files (incremental vs fix2)

- `engine/src/nemochonk/nc_engine.cu` — Impl flags (+ `pin_alloc_dev_id` for D3),
  `gpu_raw_convert_ensure` direct-armed ensure, `setup_miss_fetch_resources` (signature `+ int tmax`,
  request/coverage validation, D3 device assertion, per-layer receipts, eager ring ensure, arming),
  `finish_moe_routed` direct branch + counters, `load()` env parse + cold-stage force/cap/rollback +
  setup call condition, `release_pin_resources` clears the armed flag,
  `NcEngine::prefill_direct_armed()` definition.
- `engine/src/nemochonk/nc_engine.hpp` — 4 `NcStats` counters + reset, 4 pure helpers
  (`nc_prefill_direct_request_error`, `nc_prefill_direct_coverage_error`,
  `nc_prefill_direct_layer_ok`, `nc_prefill_direct_expert_ok`), `prefill_direct_armed()` declaration.
- `engine/src/nemochonk/nc_http_server.hpp` — `nc_prefill_direct_stats_line` + armed-gated emission
  in `nc_http_end_request` (existing `[nc-miss-stats]` line untouched).
- `engine/src/nemochonk/nc_unit_test.cpp` — 3 new tests + registration in `main()`.

## Build

- Configure: `cmake -S engine/src/nemochonk -B build-prefill-direct -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc`
  (identical configuration to `build-decode-fix2`: Ninja, Release, sm_89, `/opt/cuda/bin/nvcc`, CUDA 13.5.79).
- Build: `cmake --build build-prefill-direct -- -k 0` → **rc=0, 14/14 edges** on the full build (same
  target count as the fix2 build): `libnemochonk_core.a`, `strata-nemochonk`, `nc_unit_test`;
  incremental rebuilds after the design-review changes also rc=0.
- New warnings: **none** from the changed files. The only warnings are 4 pre-existing
  `third_party/stb/stb_image.h` #550-D unused-variable warnings (untouched third-party code, present
  at this HEAD independent of this change).
- Final binary SHA-256: `strata-nemochonk`
  `17c4925599c1e57c4d28213bfba8f75b70bf07a7e7422324ddcb4040ab93f44c`;
  `nc_unit_test` `45c74b7e9d4149f09ba8633050b5cf32a6a56356fec9ee8ddbe66fa4964c781c`.
- Logs: `build-configure-and-full.log`, `build-incremental-final.log`,
  `build-final-design-review.log`, `build-receipt.txt` in this directory.

## Patches (both in this directory)

- `nemo-prefill-direct-incremental.patch` — incremental source diff **relative to the fix2 worktree**
  (4 files, +606/-24 per `git apply --numstat`; verified: reverse-applies cleanly against the final
  tree, and the two worktree source dirs differ in exactly these 4 files). SHA-256
  `a5762903fdea4872eafb44da528650b8d83309694e0fd30a66f7f32863fca26e`.
- `nemo-prefill-direct-full-tracked.patch` — full tracked diff vs upstream HEAD `545158e5` (fix2 +
  wave 10; 10 files). SHA-256
  `badabb25b15e1c6ec3433e9537aa45654fc8c8438669b06b568fccfe55eef685`.
- `fix2-base-tracked.patch` — the base fix2 diff applied to create the tree (SHA-256
  `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552`, matches the dispatch).

## Coverage at a 2 GiB budget — design review verdict: NO-GO for end-to-end pp512 (B5)

Geometry (source-verified by the design review from GGUF metadata + load receipts): 28 MoE layers,
512 experts/layer, K=10 experts/token, raw 3,342,336 B/expert (w1+w2 = 2 × 1,671,168 B), one layer's
w1+w2 spans = 1,711,276,032 B (~1.594 GiB), all 28 layers ~44.6 GiB, `chunk=128`, single RTX 4070.

- Layer-ordered whole-span copying at 2 GiB = 2,147,483,648 B → **layer 0 fully covered**
  (1,711,276,032 B) + 436,207,616 B into layer 1's w1 span (partial → layer 1 NOT eligible).
- **Eligible: 1 of 28 layers. Covered experts: 512 of 14,336. Covered bytes ≈ 1.59 GiB of 44.6 GiB
  ≈ 3.6% of expert traffic** (matches the fix2 receipt `1/28 MoE layer(s) eligible` at 2 GiB).
- pp512 would execute the path mechanically (4 chunks × T=128 ≥ forced `cold_min_t=32`), but per the
  design review Q4: even under the most optimistic assumption the end-to-end delta is bounded by the
  ~3.6% covered fraction of one component of prefill time — **deep inside run-to-run drift**
  (decode brackets measured ±0.3–3 t/s control drift on ~52 t/s, i.e. ~0.5–6%). **A pp512 bracket at
  2 GiB cannot resolve this. This report does not propose one** (supervisor follow-up item 4).
- **Next gate (review Q5/Q7, supervisor follow-up item 6):** the bounded direct-converter
  bandwidth/parity probe — a separate worker is implementing it; it measures direct-read vs bounce
  bandwidth at meaningful sizes (4 MiB–1 GiB sweep) with byte-exact parity, and **gates any
  full-model bracket**. If direct reads are bandwidth-competitive with the ~25 GB/s H2D ceiling,
  re-evaluate coverage then; if not, stop the line.
- **Any later full-model bracket must include the arena-on/direct-off control (A2b)** between
  default-off and direct-on (review Q6, blocking requirement B4; supervisor follow-up item 5):
  A2b−A2 isolates arena residency, A3−A2b isolates direct kernel reads. Without A2b, A3−A2 conflates
  two variables. Arm list per the review: A1 reference → A2 default-off → A2b arena-on/direct-off →
  A3 direct-on → A4 reference repeat, at a coverage level the probe informs (likely >8 GiB).

## Final worktree / path state

- Worktree: `<L3MS_ROOT>-wt/nemochonk-prefill-port`, detached HEAD `545158e5…`,
  working tree = fix2 + wave-10 uncommitted changes (10 modified tracked files; no untracked source
  files; `build-prefill-direct/` is the only new directory, untracked build output).
- Build dir: `<L3MS_ROOT>-wt/nemochonk-prefill-port/build-prefill-direct` (binaries
  above). Base worktree and its `build-decode*` dirs untouched (re-verified).
- Receipts: this directory
  `<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-direct/`.
- Not done (out of scope): no commit, no push, no GPU run, no service/config/governor change.

## Unresolved risks / notes for the reviewer

1. **Direct-read bandwidth is unproven** (the UVA probe is 4 KiB correctness-only; the 25 GB/s ceiling
   is a `cudaMemcpyAsync` measurement). The review additionally flags that the converter kernel's
   single-byte-load pattern (K:4643-4644) may utilize PCIe less efficiently than the `__ldcs` uint4
   pattern in `k_miss_fetch_convert` — the bounded probe measures exactly this; no `__ldcs` variant
   was added here (brief requirement 5; review lists it as optional follow-up only).
2. **Decode-T interaction**: with `NC_DECODE_PCIE_FRAC>0` and direct armed, decode-T cold misses that
   land in `plan.cold_pcie` via the fraction lane also convert directly from the arena (the branch is
   per-expert, T-agnostic). Correct by construction (same bytes, same converter) but unmeasured;
   mechanism arms so far use `NC_DECODE_PCIE_FRAC=0`.
3. **Direct-armed runs ensure the raw staging ring even without `NC_GPU_RAW_CONVERT`**, which also
   switches the LRU-promotion path to the GPU-converter bounce in those runs (existing path, opt-in
   arm only; default-off runs unchanged).
4. **`gpu_raw_convert_ensure` latches at load in direct arms** (eager ensure) instead of at first
   forward — equivalent for the single-load-per-process pattern; a hypothetical second `load()` with
   changed env would see the latched state (pre-existing latch semantics).
5. **Partial-allocation failure inside the cold-stage block** leaves earlier `bi` buffers allocated
   with `cold_stage_slots==0` (pre-existing fix2 behavior on its fail-open path); the direct
   fail-closed path aborts the load immediately after, and teardown frees them via `free_all` (D4).
6. The `[nc-prefill-direct-stats]` line is emitted only when armed; the supervisor's parser should
   treat it as optional and arm-specific.
7. Multi-GPU direct prefill is refused (fail-closed) rather than supported; the D3 arming assertion
   additionally fails closed if the arena's allocating device ever mismatches an eligible layer's GPU.
8. The allocator conflict (brief revised-R5 `cudaMallocHost` preference vs design review Q3
   `cudaHostAlloc`) is resolved in favor of the review + supervisor follow-up; reported here per
   instruction rather than silently expanded.

## Orcherd provenance note (added per supervisor gate resolution gate-c2e778bcca4d)

- The seat's registered cwd is `<L3MS_ROOT>` at `dec3d57d8263395efc909723d853f8ea65045c7f`;
  any automatically resolved commit field describes only that registered cwd, **not** the engine source.
- Actual engine base: `545158e5bb1efe057a134a6117883744731b8b47` plus fix2 diff SHA-256
  `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552`.
- Actual delivery: **uncommitted** changes in `<L3MS_ROOT>-wt/nemochonk-prefill-port`
  (intentional and authorized; no commit created, seat not repointed); incremental patch SHA-256
  `a5762903fdea4872eafb44da528650b8d83309694e0fd30a66f7f32863fca26e`; engine binary SHA-256
  `17c4925599c1e57c4d28213bfba8f75b70bf07a7e7422324ddcb4040ab93f44c`. This note is authoritative if
  Orcherd auto-fills the registered-cwd HEAD.
