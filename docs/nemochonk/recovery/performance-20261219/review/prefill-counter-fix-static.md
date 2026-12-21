> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/prefill-counter-fix-static.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 counter fix — targeted static review (independent, read-only)

Reviewer seat: `nemoprefill-review` · Performed 2026-12-20 (UTC)
Deliverable: `review/prefill-counter-fix-static.md`
Constraints honored: read-only. No edits except this report, no builds, no binary execution, no GPU/model, no service changes, no commits, no dispatch. All claims verified against actual source and patches.

## Citation convention

- `E:L` = `<L3MS_ROOT>-wt/nemochonk-prefill-port/engine/src/nemochonk/nc_engine.cu` (post-fix)
- `H:L` = `nc_engine.hpp`; `S:L` = `nc_http_server.hpp`; `T:L` = `nc_unit_test.cpp` (same worktree, post-fix line numbers)

## Q1 — Hashes, composition, base integrity

**All verified independently. PASS.**

- Fix increment SHA-256 `f82e401a…d397` and full-vs-fix2 SHA-256 `8a97b891…fce` match the dispatch; new binary SHAs match (`strata-nemochonk` `ac531967…fcbe`, `nc_unit_test` `23a50ace…e4cf`). Binaries hashed, not executed.
- **Composition verified byte-for-byte, two independent ways** (in a scratch dir, not the worktrees): (a) fix2 base files + `nemo-prefill-direct-incremental.patch` (`a5762903…`) + `wave10-counter-fix-increment.patch` reproduces the current prefill-port tree exactly on all 4 files; (b) fix2 base files + `wave10-counter-fix-full-vs-fix2.patch` also reproduces it exactly. The two patches are consistent and complete.
- **Base worktree unchanged**: `nemochonk-decode-port` HEAD `545158e`, `git diff HEAD | sha256sum` = `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552` — identical to the original wave-10 dispatch value.
- The two worktrees' `engine/src` still differ in exactly the same 4 files; no new files touched.

## Q2 — B-1 reset fix

**Verdict: correct and complete. The four intended counters are preserved; everything else resets; only the boundary call site changed; no erasure path remains.**

- `NcStats::reset_mid_request_preserving_prefill_direct()` (H:95-102) saves exactly `prefill_direct_experts/bytes` + `prefill_fallback_experts/bytes`, calls the ordinary `reset()`, restores exactly those four. Every other counter resets exactly as before. `NcStats::reset()` itself is untouched.
- `NcEngine::reset_stats_mid_request()` (H:437) is a one-line forwarder to that method.
- **Only one call site changed**: the prefill→decode boundary at S:1055 (`eng.reset_stats()` → `eng.reset_stats_mid_request()`, with explanatory comment). Verified by grep over the whole tree: request-start reset at S:964 remains a full `eng.reset_stats()`; all six `nc_main.cpp` sites (394, 449, 823, 907, 918, 1060) remain full resets; no other HTTP handler resets stats.
- **No direct work can still be erased before emission**: request-start full reset (S:964) clears stale counters from any previous request (no cross-request accumulation) → prefill increments → boundary reset (S:1055) preserves the four → decode-phase and multi-turn-prefill increments add → single emission at request end via `nc_http_end_request` (S:679-690). No reset call site exists between prefill and emission.
- Semantics note (correct, builder-disclosed): with `NC_DECODE_PCIE_FRAC>0`, decode-phase direct work now also persists in the counters — it is actual work and correctly counted; intended arms pin frac=0, now machine-visible in the ARMED receipt (Q4). The `[nc-miss-stats]` line keeps its pre-existing decode-phase-only semantics (boundary reset still clears lookups/hits/misses/fetches), so the strict R4 parser is unaffected; default-off runs never emit the wave-10 line (armed-gated).

## Q3 — `test_prefill_direct_counter_reset_flow`

**Verdict: sound; no false-pass structure.** (T:3548-3600, registered at T:3827.)

- Exercises the **actual** method (`st.reset_mid_request_preserving_prefill_direct()`) and the **actual** emission functions (`http_detail::nc_prefill_direct_stats_line`, `http_detail::nc_miss_stats_line`) — not reimplementations.
- Meaningful nonzero values throughout: stale-99 request-start control (proves the full reset still clears wave-10 counters → no cross-request accumulation), prefill direct 7/7000 + fallback 3/3000 + lookups 5120, boundary reset, decode lookups 383 + cpu_misses 40, then exact full-string equality on the emitted receipt (`direct_experts=7 direct_bytes=7000 fallback_experts=3 fallback_bytes=3000` — not zeros), plus a final full-reset control proving all other call sites keep full-clear semantics.
- The expected `[nc-miss-stats]` string was checked character-by-character against the actual format string (S:659-670): field order `lookups/vram_hits/peer_hits/cpu_misses/gpu_fetches/promotions` and values `383/0/0/40/0/0` match exactly — the assertion is correct, not vacuous.
- `ok &=` chain of exact equalities on nonzero values and full-string comparisons; no tautology, no uninitialized read, no ignored return that could mask a failure.
- Caveat (builder-disclosed, accepted): the test invokes the `NcStats` method directly, not through `NcEngine::reset_stats_mid_request()`; that one-line forwarder and the S:1055 call site are verified by inspection and by the rc=0 build, not by executing the handler. Acceptable for a CPU unit test.

## Q4 — ARMED receipt arm-configuration fields

**Verdict: parsed and printed correctly; zero default-off effect.** (E:3127-3141.)

- Prints raw env plus parsed forms: `NC_DECODE_PCIE_FRAC=%s (parsed %.3f)` via `nc_decode_pcie_frac()` and `STRATA_PCIE_COLD_PREFILL=%s (mode %d; -1=auto 0=off 1=force)` via `std::atoi`.
- `nc_decode_pcie_frac()` (E:42-52) verified pure and deterministic: function-local `static const` initialized once from env, clamped to [0,1], 0.0 for unset/empty/non-positive — the same value used at load (E:5461) and at dispatch (E:3869), so the printed parsed form cannot disagree with engine behavior.
- The cold-mode parse (`cold_env ? std::atoi(cold_env) : -1`) is identical to load's `pcie_cold_mode` parse (E:5436), including the atoi-on-garbage edge (both would read 0) — consistent.
- Format string: 11 specifiers, 11 arguments, types correct (`%zu` with `lays.size()`, `%.3f` with an explicit `(double)` cast).
- Emitted only inside the `if (prefill_direct_pin)` post-arming block — default-off runs produce no new output.

## Q5 — Failed-launch counting and remaining output risk

**Verdict: counting is now accurate for launch-time errors. The undefined-slot output risk is real, pre-existing in kind, and must be covered by a harness guard.** (E:4252-4269.)

- The direct counters increment only in the success `else` branch (E:4266-4268); on failure a loud `FAILED` receipt fires stating the expert is not counted and the slot content is undefined (E:4261-4265). A failed expert is counted as neither direct nor fallback — accurate.
- Remaining risk (agreed with the builder's disclosure): the request continues with an undefined destination slot, so that expert's contribution to the request output may be wrong. `cudaGetLastError` catches launch-time errors only; async execution errors surface at the existing sync points — the same exposure as the pre-existing bounce path, which checks nothing at all (the cold loop's `cudaEventSynchronize` return codes are ignored engine-wide). This is a pre-existing engine pattern, not a wave-10 regression, but the direct path inherits it.
- **Minimum supervisor harness guard required for any model arm:** (1) abort the arm on any `[nc] prefill_direct_pin: direct converter launch FAILED` line in the engine log; (2) conservation check — `direct_experts + fallback_experts` must equal the cold-PCIe experts dispatched for the request (any shortfall means an uncounted failed launch → abort); (3) any output/parity mismatch vs the matched A2b′ control invalidates the arm.

## Q6 — Verdicts

| Gate | Verdict |
|---|---|
| Supervisor native tests on the new exact unit binary (`23a50ace…e4cf`) | **GO** — the fix is minimal and statically sound; the new flow test is well-built; run the full suite on this binary (new hashes; the previous pass does not cover it), including the GPU parity test (B3) |
| Model arms | **NO-GO until**: (a) the native suite passes on the new binaries; (b) the bounded direct-converter bandwidth/parity probe passes (design review B5 — still the gate for any full-model bracket); (c) the Q5 harness guard is in place; (d) arms pin `NC_DECODE_PCIE_FRAC=0` (now machine-checkable in the ARMED receipt) |

- B-1 is **fixed** by this increment (Q2), pending the native-test pass.
- B-2 is **resolved by arm specification**, not code: the builder's corrected matched control A2b′ (`STRATA_PCIE_COLD_PREFILL=1` + `NC_GPU_RAW_CONVERT=1` + same arena + frac=0, direct pin unset; A3 adds only `NC_PREFILL_DIRECT_PIN=1`) matches the paired-arm control required in my prior review (Q4). Per the dispatch, the separate bracket design itself is not reviewed or approved here.
- pp512 at 2 GiB remains **NO-GO** (design review Q4/B5: ~3.6% coverage, inside drift) — unchanged by this fix.
- Prior non-blocking findings not in this dispatch's scope remain open (MTP-head fmt filter asymmetry, `gpu_raw_convert_checked` latch across unload/load, `pinned_mxfp4_no_host` vacuity) — none blocks native tests.

## Bottom line

Provenance is exact (hashes, two-way byte-for-byte composition, untouched base). The B-1 fix is correct and minimal: exactly the four wave-10 counters survive only the prefill→decode boundary reset, all other resets keep full semantics, and no erasure path remains before the request-end emission. The new flow test exercises the real method and emission functions with meaningful nonzero values and full-reset controls, with no false-pass structure. The ARMED receipt's new fields are parsed consistently with load-time behavior and print only when armed. Failed-launch counting is now accurate; the residual undefined-slot output risk requires the Q5 harness guard. **GO for supervisor native tests on the new binary; model arms remain gated on the native pass, the bandwidth/parity probe, the harness guard, and frac=0 arm pinning.**
