> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-direct/counter-fix-result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 counter fix — result (seat `nemoprefill`, dispatch disp-002)

Date: 2026-12-20 (UTC) · Mode: targeted source fix + CPU rebuild only · Blocking review:
`review/prefill-direct-static.md` · **No GPU executable ran. No unit binary, engine, model, or probe
was executed. No commit, no push, no service/router/governor/config changes.**

## Verdict

Build **PASS** (rc=0, zero new warnings). All four required source fixes are implemented in
`<L3MS_ROOT>-wt/nemochonk-prefill-port` on top of the preserved fix2 + wave-10 tree.
B-2 is resolved by the matched A2b′ arm specification (below), not by engine redesign, per the
dispatch. Independent targeted review and supervisor native tests follow before any model arm; the
previous native-test pass does **not** cover the new binaries (hashes below).

## B-1 fix — counter reset (dispatch item 1): chosen option and why

**Chosen: preserve the four wave-10 counters across only the mid-request (prefill→decode) reset.**

The chat handler resets stats twice per request: at request start (after `reuse_prefix`,
`nc_http_server.hpp` ~line 964) and at the prefill→decode boundary (~line 1050, right after `pp_ms`
is computed, before the decode loop). The request-end `nc_http_end_request` emits
`[nc-prefill-direct-stats]` only once, at request end. The boundary reset therefore wiped the
prefill-incremented counters before emission — the receipt structurally always read zero in the
intended frac=0 arm (static review Q6/B-1).

Implementation (smallest robust form):
- `NcStats::reset_mid_request_preserving_prefill_direct()` (nc_engine.hpp): saves the four wave-10
  counters, calls the ordinary `reset()`, restores the four. Everything else resets exactly as before.
- `NcEngine::reset_stats_mid_request()` (inline, nc_engine.hpp): invokes that method on `stats_`.
- **Only** the handler's prefill→decode boundary call site changed to `eng.reset_stats_mid_request()`
  (nc_http_server.hpp ~line 1050, with an explanatory comment). The request-start reset and every
  other `reset_stats()` call site (bench/CLI paths in nc_main.cpp) keep full-reset semantics —
  `NcStats::reset()` itself is unchanged.

Why this over the snapshot-at-pp-boundary alternative: it changes one call site and adds one method;
no new emission point, no second receipt line, no parser-visible format change, and the request-end
receipt still reports one coherent per-request snapshot (prefill direct work plus any decode-phase
direct work if frac>0). The `[nc-miss-stats]` line keeps its pre-existing decode-phase-only semantics
(the boundary reset still clears lookups/hits/misses/fetches), so the strict R4 parser is unaffected.
Default-off runs never emit the wave-10 line at all (armed-gated), so their per-request receipt
stream is unchanged.

## Dispatch item 2 — flow-level CPU test (added, NOT run)

`test_prefill_direct_counter_reset_flow` (nc_unit_test.cpp, registered in `main()`): mirrors the
actual handler sequence — request-start full reset (also clears stale counters from a previous
request) → prefill increments (direct 7/7000, fallback 3/3000, lookups 5120) → the actual
mid-request reset method → decode increments (lookups 383, cpu_misses 40) → the actual emission
function `http_detail::nc_prefill_direct_stats_line()`. Verifies: the final receipt reads
`direct_experts=7 direct_bytes=7000 fallback_experts=3 fallback_bytes=3000` (not zeros); the
decode-phase counters still reset at the boundary; `[nc-miss-stats]` keeps decode-phase-only
semantics; and an ordinary full `reset()` still clears all four counters. The handler calls
`eng.reset_stats_mid_request()`, which invokes exactly the `NcStats` method exercised here, and emits
through exactly the emission function exercised here. **Not run** (no GPU executable authorized; the
supervisor runs the native suite).

## Dispatch item 3 — arm configuration in the ARMED receipt

The direct-armed load receipt now prints `NC_DECODE_PCIE_FRAC=<raw|unset> (parsed %.3f)` and
`STRATA_PCIE_COLD_PREFILL=<raw|unset> (mode %d; -1=auto 0=off 1=force)` alongside the existing
allocator/arena/UVA/floor/coverage/cold_slots/cold_min_t fields, so the arm configuration is
machine-checkable from the load log (static review Q5 non-blocking finding 3). Intended model arms
pin `NC_DECODE_PCIE_FRAC=0`. This line prints only when armed — no default-off impact.

## Dispatch item 4 — failed direct launch is no longer counted as direct work

The direct branch now increments `prefill_direct_experts/bytes` **only when `cudaGetLastError()`
after the converter launch reports success**. On launch failure it prints a loud FAILED receipt
(stating the expert is not counted and the slot content is undefined) and counts the expert as
neither direct nor fallback work. Making the request fail closed mid-forward was judged not small or
safe (it would require error propagation through `finish_moe_routed` → forward path → HTTP 500 and
touches stream/event logic, which dispatch item 5 forbids changing), so the minimum fix was taken.

**Remaining error-path risk (for reviewer judgment):** on a launch-time failure the request continues
with an undefined destination slot, so that expert's contribution to the request output may be wrong;
the loud receipt fires and the expert is excluded from both counters, but output correctness for that
request is not guaranteed. Async execution errors (post-launch) are not caught by this check — they
surface at the existing sync points, exactly as on the pre-existing bounce path (which checks
nothing). Launch-time coverage only; no silent counting remains.

## Dispatch item 5 — scope preservation

Confirmed unchanged in the fix increment: the converter kernel and wrapper, arena layout and span
copying, direct bounds/predicate, cold-stage force/cap/rollback, stream/event ordering, and the
`cudaHostAlloc(Mapped|Portable)` allocator. The fix increment touches only the four areas above
(counter reset wiring, flow test, ARMED receipt fields, failed-launch counting).

## Documentation corrections (correcting the earlier claims in `result.md`)

1. **Receipt-string claim corrected.** Default-off **per-request** receipt streams are unchanged
   (the `[nc-miss-stats]` line is untouched; `[nc-prefill-direct-stats]` is armed-gated). However,
   two **load-abort** error strings were reworded by the original wave-10 patch and fire in
   mechanism-requested runs (static review Q1): (a) the `lays.empty()` fail-closed message now reads
   `pin_experts/decode_miss_overlap/prefill_direct_pin: ...` (fix2: `pin_experts/decode_miss_overlap:
   ...`); (b) the alloc-mode allocation-failure receipt now prints `cudaHostAlloc(Mapped|Portable) of
   %.2f GiB failed` (fix2: `cudaHostAlloc of %.2f GiB failed`), with the `err` string changed
   likewise. Both fire only on load-abort paths; any harness grep anchored on the old strings would
   miss. The `[nc] pin_experts: mode=...` summary line is unchanged. Do not claim every load-time
   string is byte-identical.
2. **A2b control corrected (B-2).** The original A2b (same env minus the direct pin, cold stage off)
   did **not** isolate direct reads: the direct arm's forced cold stage moves cold misses from CPU
   compute to GPU compute, and the eager ring ensure latches the GPU-convert bounce (including the
   LRU-promotion path) — two confounds (static review Q4). The required matched control is
   **A2b′ = same arena (`NC_RAW_MMAP_EXPERTS=1 NC_PIN_EXPERTS_GB=<same> NC_PIN_MODE=alloc`)
   + `STRATA_PCIE_COLD_PREFILL=1` + `NC_GPU_RAW_CONVERT=1` + `NC_DECODE_PCIE_FRAC=0`, direct pin
   UNSET**; direct-on (A3) adds **only** `NC_PREFILL_DIRECT_PIN=1` to that matched environment. Both
   arms then share: cold stage on at `cold_min_t=32`, raw staging ring on, arena resident, identical
   promotion path — so A3−A2b′ isolates exactly one variable (covered experts: direct arena reads vs
   pinned-slot bounce). `NC_DECODE_PCIE_FRAC=0` is pinned in every arm. A2b′−A2 (default-off) still
   bundles arena residency + cold stage + ring and must be labeled as such. This supersedes the A2b
   description in `result.md` and the design review's Q6/B4 framing.

## Changed files (fix increment: previous wave-10 tree → current)

- `engine/src/nemochonk/nc_engine.hpp` — `NcStats::reset_mid_request_preserving_prefill_direct()`;
  `NcEngine::reset_stats_mid_request()`.
- `engine/src/nemochonk/nc_http_server.hpp` — prefill→decode boundary reset now calls
  `eng.reset_stats_mid_request()` (one call site; comment added).
- `engine/src/nemochonk/nc_engine.cu` — ARMED receipt prints frac/cold-mode arm configuration;
  failed direct launch no longer counted (loud FAILED receipt instead).
- `engine/src/nemochonk/nc_unit_test.cpp` — `test_prefill_direct_counter_reset_flow` added +
  registered in `main()`.

## Build receipt

- Command: `cmake --build build-prefill-direct -- -k 0` (existing configure: `cmake -S
  engine/src/nemochonk -B build-prefill-direct -G Ninja -DCMAKE_BUILD_TYPE=Release
  -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc`, identical to
  `build-decode-fix2`).
- Result: **rc=0 (PASS)**, 6/6 incremental ninja edges (full builds earlier in this session were
  14/14): `libnemochonk_core.a`, `strata-nemochonk`, `nc_unit_test`.
- Warnings: **zero from the changed files**; only the 4 pre-existing third-party
  `stb_image.h` #550-D warnings (unchanged from previous builds).
- New binary SHA-256 (the previous native-test pass does NOT cover these):
  - `strata-nemochonk`: `ac531967ab2eff2d960ca740dc820cff17d04e6a096825651973b141c96afcbe`
  - `nc_unit_test`: `23a50ace8ea280ac228845fefc7504f228acdfc156a8fe49b7b7b2f96ab5e4cf`
- Log: `counter-fix-build.log` in this directory.

## Patches and apply checks (this directory)

- `wave10-counter-fix-increment.patch` — previous wave-10 tree → current; 4 files, +112/−8 per
  `git apply --numstat`. SHA-256
  `f82e401a7c672a9fc34fc3696468df991c6555d7664d8817110ac8dadb95d397`.
- `wave10-counter-fix-full-vs-fix2.patch` — fix2 → current (full increment); 4 files, +711/−25.
  SHA-256 `8a97b89167b422fcc5880deace147efef5d58c235cc5c8247a9225be00827fce`.
- Apply checks performed: (1) fix increment reverse-applies cleanly against the current tree;
  (2) full-vs-fix2 reverse-applies cleanly against the current tree; (3) composition verified
  byte-for-byte: fix2 tree + previous delivery's `nemo-prefill-direct-incremental.patch`
  (SHA `a5762903…`, preserved unchanged) + `wave10-counter-fix-increment.patch` reproduces the
  current tree exactly (`diff -r` empty).
- Previous delivery's patch files (`nemo-prefill-direct-incremental.patch`,
  `nemo-prefill-direct-full-tracked.patch`) are preserved unchanged.

## Tests added but not run

- `test_prefill_direct_counter_reset_flow` (CPU, new in this fix) — described above.
- All previously added tests (`test_prefill_direct_config_guards`, `test_prefill_direct_stats_line`,
  `test_prefill_direct_convert_matches_bounce` GPU) remain added-but-not-run; the new binary hashes
  above mean the supervisor's native-test pass must be re-run on this binary.

## Unresolved risks

1. Failed-launch error path (dispatch item 4): request continues with an undefined slot for the
   failed expert; loud receipt fires; expert excluded from both counters; output correctness for
   that request not guaranteed. Launch-time errors only are caught; async errors surface at existing
   sync points (same as the bounce path).
2. The flow test exercises the `NcStats` method and emission function the handler invokes; the
   two-line handler→engine→stats wiring is verified by inspection and build, not by executing the
   handler (no server run authorized).
3. With `NC_DECODE_PCIE_FRAC>0` in a direct arm, decode-T cold misses also convert directly and now
   persist in the counters across the boundary reset (they are actual work); intended arms pin
   frac=0, and the ARMED receipt now prints the frac so misconfiguration is machine-visible.
4. Static review non-blocking findings not addressed in this pass (out of dispatch scope): MTP-head
   eligibility filter lacks the trunk's `slices[0].fmt == MXFP4` check (harmless for GGUF loads);
   `gpu_raw_convert_checked` latch not reset across unload/load cycles (pre-existing fix2 quirk);
   `pinned_mxfp4_no_host` eligibility vacuity.

## Explicit confirmations

- **No GPU executable ran**: no `strata-nemochonk`, no `nc_unit_test`, no model, no probe, no
  benchmark. CPU compile/link only.
- No commit, no push. No service, router, governor, or live-config changes. Base worktree
  `nemochonk-decode-port` and all other worktrees untouched. Edits confined to
  `<L3MS_ROOT>-wt/nemochonk-prefill-port`; receipts confined to this directory.

## Orcherd provenance note

- The seat's registered cwd is `<L3MS_ROOT>` at
  `dec3d57d8263395efc909723d853f8ea65045c7f`; any automatically resolved commit field describes only
  that registered cwd, **not** the engine source (per gate resolution gate-c2e778bcca4d).
- Actual engine base: `545158e5bb1efe057a134a6117883744731b8b47` + fix2 diff SHA-256
  `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552` + wave-10 patch SHA-256
  `a5762903fdea4872eafb44da528650b8d83309694e0fd30a66f7f32863fca26e` + this fix increment SHA-256
  `f82e401a7c672a9fc34fc3696468df991c6555d7664d8817110ac8dadb95d397`.
- Actual delivery: **uncommitted** changes in `<L3MS_ROOT>-wt/nemochonk-prefill-port`
  (intentional and authorized); engine binary SHA-256
  `ac531967ab2eff2d960ca740dc820cff17d04e6a096825651973b141c96afcbe`; unit binary SHA-256
  `23a50ace8ea280ac228845fefc7504f228acdfc156a8fe49b7b7b2f96ab5e4cf`. This note is authoritative if
  Orcherd auto-fills the registered-cwd HEAD.
