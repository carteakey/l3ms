> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/prefill-direct-static.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 static review: persistent direct-prefill branch (independent, read-only)

Reviewer seat: `nemoprefill-review` · Performed 2026-12-20 (UTC)
Deliverable: `review/prefill-direct-static.md`
Constraints honored: read-only. No source edits, no builds, no binary execution, no GPU, no model, no service/governor changes, no commits, no push, no dispatch. Only this report was written. All claims verified against actual source and diffs.

## Citation convention

- `E:L` = `<L3MS_ROOT>-wt/nemochonk-prefill-port/engine/src/nemochonk/nc_engine.cu` (fix2 + wave 10)
- `H:L` = same worktree `nc_engine.hpp`; `S:L` = `nc_http_server.hpp`; `K:L` = `nc_kernels.cu`; `T:L` = `nc_unit_test.cpp`
- `F2:L` = fix2 base worktree (`nemochonk-decode-port`) same file, where a comparison matters
- Line numbers verified in the actual worktree files on 2026-12-20.

## Provenance verification (independent)

- Incremental patch SHA-256 matches the dispatch: `a5762903fdea4872eafb44da528650b8d83309694e0fd30a66f7f32863fca26e`.
- The patch **reverse-applies cleanly** against the prefill-port worktree's 4 changed files and reproduces the fix2 base **byte-for-byte** (verified by reverse-apply + diff against `nemochonk-decode-port`). The worktree is exactly fix2 + this patch; the patch is an accurate description of the delta.
- The two worktrees' `engine/src` trees differ in exactly the 4 claimed files (`nc_engine.cu`, `nc_engine.hpp`, `nc_http_server.hpp`, `nc_unit_test.cpp`).
- Binary SHA-256 match the dispatch: `strata-nemochonk` `17c49255…f44c`, `nc_unit_test` `45c74b7e…c781c`. Binaries were hashed, not executed.
- Both worktrees at HEAD `545158e5`; all changes uncommitted, as claimed.

## Verdicts (question 8)

| Gate | Verdict |
|---|---|
| Supervisor native tests (CPU guards + stats-line + GPU parity test) | **GO** — no static defect makes the tests unsafe or invalid; the GPU parity test is the B3 gate and must pass before anything else |
| Any future model arm | **NO-GO** until blocking defects **B-1** (stats reset wipes the prefill counters before emission) and **B-2** (arm design does not isolate direct reads: forced cold stage + latched GPU-convert ring confound) are resolved |
| End-to-end pp512 at 2 GiB | **NO-GO**, re-affirmed (design review Q4/B5: 1/28 layers, ~3.6% of expert bytes, inside run-to-run drift). Not recommended here either; the bounded direct-converter bandwidth/parity probe gates any model bracket |

---

## Q1 — Default-off inertness (NC_PREFILL_DIRECT_PIN unset)

**Verdict: inert for control flow, allocations, stats, and decode/promotion behavior. Two load-time error-path receipt strings changed text in default-off runs — minor, but it contradicts result.md §9's "byte-identical receipt stream" claim.**

Verified line by line against the patch and both worktrees:

- `gpu_raw_convert_ensure` (E:1074-1131): `gpu_raw_convert = env_on || prefill_direct_pin` (E:1089) reduces to fix2's `env_on` when the pin is unset; both receipt branches and the alloc-failure branch preserve fix2's exact strings when `prefill_direct_pin == false` (E:1110-1129). The latched fast path (E:1077-1080) is untouched from fix2 (F2:1070-1073).
- Request validation (E:2740-2747) and coverage validation (E:3075-3083) return `nullptr` immediately when not requested (H:112, H:121) — zero behavior change.
- All new receipts (per-layer covered/NOT-covered E:3005-3061, D3 check E:3085-3108, eager ring ensure E:3110-3127, ARMED line E:3124-3131) are gated on `prefill_direct_pin`.
- `finish_moe_routed`: `direct_layer` (E:4210-4214) is a pure predicate that short-circuits on `armed == false`; the direct branch (E:4221) is unreachable; fallback counters are gated on `prefill_direct_armed` (E:4253, E:4259). Default-off runs execute byte-identical logic plus one extra pure predicate evaluation per cold batch.
- `load()`: env parse (E:4784-4790), cold-stage force (E:5452-5460), probe cap (E:5497-5503), and the rollback `else if` (E:5536-5545) are all gated on the pin; with it unset, the cold-alloc failure path falls through with no `else`, exactly as fix2 (fail-open, pre-existing). Setup call condition (E:5801-5803) reduces to fix2's; the new `tmax` parameter is unused when the pin is off.
- `NcStats` (H:72-83): four new zero-initialized fields; `reset()` clears them; no existing field touched. HTTP emission gated on `eng.prefill_direct_armed()` (S:683-686), false when off — per-request receipt stream byte-identical.
- `release_pin_resources` (E:2675-2694) additionally clears `prefill_direct_armed` (already false) — no-op.

**Deviation found (minor):** two fix2 error-path receipt strings changed text in default-off runs:
1. `lays.empty()` fail-closed message now reads "pin_experts/decode_miss_overlap/**prefill_direct_pin**: no raw-mmap…" (E:2767-2771 vs F2:~2725).
2. The alloc-mode `cudaHostAlloc` failure receipt now prints "**cudaHostAlloc(Mapped|Portable)** of %.2f GiB failed" instead of "cudaHostAlloc of %.2f GiB failed", and the `err` string changed likewise (E:2890-2897 vs F2:~2840).

Both fire only on load-abort paths, but any harness grep anchored on the old strings would miss. result.md §9's claim should be corrected to "per-request stream byte-identical; two load-abort receipt strings reworded".

## Q2 — Direct-path correctness

**Verdict: correct by construction on every axis checked. No path found where an uncovered expert takes the direct branch or a covered expert is silently skipped.**

- **Per-expert bounds.** Eligibility requires both spans fully copied (E:3005-3020); eligible layers get `m.miss_pin_limit = E` (E:3030) and `miss_raw_w1_dev = alloc_dev_base + span_off[s1]`, `miss_raw_w2_dev = alloc_dev_base + span_off[s2]` (E:3025-3028). Spans are copied contiguously in layer order (E:2927-2934: `memcpy(buf + off, spans[si].ptr, n)`), each span being `raw_w1_bytes * E` bytes with expert rows at stride `raw_w1_bytes` (E:2796-2800). So expert `e`'s rows sit at `miss_raw_w*_dev + e * raw_w*_bytes`, max offset `E * row_bytes` = span end — exact fit, no overread. The expert gate `e >= 0 && e < miss_pin_limit` (H:156-157) matches the covered range exactly; boundary unit-tested (e = -1/0/511/512/600 vs limit 512, T:3479-3523).
- **Source/destination layouts.** The direct call (E:4231-4238) passes destinations `(off, +w1_packed, +w1_packed+w1_scale, +w1_packed+w1_scale+w2_packed)` — identical to the group descriptors built immediately after (`dw1_p/dw1_s/dw2_p/dw2_s`, E:4265-4268) and to `upload_expert_raw_async`'s converter call (E:1147-1153). Dim args `(I, L, L, I)` match the wrapper signature `(w1_rows, w1_k, w2_rows, w2_k)` (K:4667-4673) and the bounce call exactly. Host-reference layout in the parity test matches `convert_raw_expert` (E:1167-1175).
- **Device context.** `forward_input_impl` does `cudaSetDevice(g.dev_id)` per GPU before that GPU's blocks (E:~6298, gi loop from E:6236); `finish_moe_routed` is called inside that GPU's block loop (E:6424). Multi-GPU fails closed in request validation (H:117); the D3 arming assertion additionally compares `pin_alloc_dev_id` (captured at `cudaHostAlloc`, E:2885-2886) against every eligible layer's GPU (E:3093-3103). Single-GPU contract holds.
- **Stream/event ordering.** Direct launch on `g.copy_stream` (E:4238) → metadata H2Ds on `copy_stream` → `cudaEventRecord(ev_cold_copy[buf], copy_stream)` (E:4289) → `cudaStreamWaitEvent(g.stream, ev_cold_copy)` (E:4291) → grouped kernel on `g.stream` → `ev_cold_compute` recorded (E:4319); destination reuse guarded by `cudaEventSynchronize(ev_cold_compute[buf])` at the loop top (E:4199). No new cross-stream dependency; identical chain to the bounce path.
- **Mixed-batch hazard — correctly excluded by construction.** The bulk H2D `d_cold_stage <- h_cold_stage` runs only `if (!cold_gpu_convert)` (E:4284-4287); `direct_layer` requires `cold_gpu_convert` (H:149-151), so direct-written device slots can never be clobbered by the bulk copy, and host-staged batches never mix with direct writes.
- **Teardown.** `unload()` drains copy streams, then `g.free_all()`, then `release_pin_resources()` frees the arena (E:4515-4547); `load()` calls `unload()` first (E:4708-4709), so reload cannot leave stale `miss_pin_limit`/device bases (cleared for all blocks + MTP at E:2685-2693) or a stale armed flag. Arena is write-once at load; never rewritten while the GPU reads it.
- **Unsupported configurations.** Request validation rejects zero budget, map mode, multi-GPU, peer, elastic before any registration/allocation (H:109-131, called E:2740). KQUANT / non-raw-mmap / non-MXFP4 layers are excluded twice: at eligibility (E:2759-2765) and again in the forward predicate (E:4210-4214). Per-expert slice fmt cannot vary within a raw-mmap layer (GGUF loader assigns fmt layer-uniformly, E:2429), so the `slices[0]` check in the predicate is sufficient.
- **One robustness note (non-blocking):** on a direct launch failure the code prints a receipt and continues (E:4240-4247) — the slot then holds garbage and the request produces wrong output, and `stats.prefill_direct_experts += 1` (E:4248) still increments. The existing bounce path checks nothing at all, so this is strictly better than fix2, but a fail-closed house standard would abort the request (or fall back for that expert) and not count the failed expert as direct work.

## Q3 — Forced cold stage (STRATA_PCIE_COLD_PREFILL=0 fix)

**Verdict: the inertness trap is fixed correctly; fail-closed on every allocation failure; no success-while-inert path found.**

- **Force.** With `STRATA_PCIE_COLD_PREFILL=0` (mode 0) and frac 0, fix2 leaves `enable_cold_stage=false` (E:5441-5442) and the cold loop unreachable — trap confirmed real, as the design review traced. The wave-10 force (E:5452-5460) sets `enable_cold_stage=true, cold_min_t=32` inside the `Tmax >= 32 && sm >= 80 && max_eb_total > 0 && !blocks.empty()` guard. If that guard fails, no force happens → `cold_stage_slots` stays 0 → coverage validation fails closed ("no cold-stage path allocated", H:122-123) — so the guard's failure cannot produce an inert success.
- **Fixed cold_min_t.** The cap (E:5497-5503) pins `cold_min_t` to 32 after the auto-probe, so a probe-raised 512 cannot route no chunk into the cold loop. Force/cap win over the probe deterministically; the probe receipt still prints (informational). Verified final states: mode 0 + pin → {true, 32}; mode 1 + pin → {true, 32}; auto + pin → {true, 32} (probe 512 capped); frac>0 + pin → {true, 1} (see Q5).
- **Setup ordering.** The per-GPU scratch loop (force + cold-buffer allocation, E:5445-5545) runs before `setup_miss_fetch_resources` (E:5803), which reads `g.cold_stage_slots`/`cold_stage_min_t` — correct order; the coverage check sees the real allocated state.
- **Zero-coverage guards.** `eligible_layers <= 0` fails closed (H:121); RAM-floor clamp-to-zero (huge `NC_PIN_RAM_FLOOR_GB`) → `want = 0` → no arena → zero eligible → fail-closed with the direct-specific message — the builder's injection arm is real in the code path (E:2873-2881, E:3075-3083).
- **Rollback/abort on every allocation failure.** Cold-stage alloc failure with the pin set: forced state rolled back, loud receipt, `err` set, load aborted (E:5536-5545); partial per-`bi` buffers are reclaimed by teardown (`unload()` → `g.free_all()` frees `h_cold_stage`/`d_cold_stage`/events, E:559-565 region; `load()` re-entry and the destructor both route through `unload()`). Arena alloc failure, UVA-identity failure, ring-ensure failure, coverage failure, and D3 mismatch all abort with `release_pin_resources()` where an arena exists (E:2899-2935, E:3087, E:3104, E:3121). No abort path leaks the arena.
- **Success-while-inert paths — none found**, with two vacuous edge cases that are receipt-visible, not silent: (a) a `pinned_mxfp4_no_host` layer can be counted eligible yet never routes cold (use_pcie_cold requires `!pinned_mxfp4_no_host`, E:3884) — but such layers have no host-side cold misses either, so no direct work is *owed*; (b) the MTP-head eligibility filter omits the `slices[0].fmt == MXFP4` check that trunk layers get (E:2770-2773 vs E:2762) — harmless for GGUF loads because fmt is layer-uniform and `is_kquant` is checked (E:2429), but the asymmetry is worth aligning. Neither can hide a real covered layer's direct work.

## Q4 — Isolation / confounding

**Verdict: as specified, the arm design VIOLATES one-change experiment design. Two confounds require a concrete paired-arm control; no code change is needed if the control is specified correctly.**

- **Confound 1 — the forced cold stage changes where cold experts COMPUTE, not just how covered bytes move.** In the intended arm (`STRATA_PCIE_COLD_PREFILL=0`, frac 0), a same-env-minus-direct-pin control has `cold_stage_slots == 0` → `use_pcie_cold` false (E:3881-3885) → every cold miss goes to `plan.cpu_groups` (CPU AVX2 compute, E:3931-3945). The direct-armed run forces the cold stage on → the same cold misses go to `plan.cold_pcie` (GPU compute after upload). A3−A2b therefore measures "GPU cold path + direct reads + ring" vs "CPU compute", not "direct kernel reads". The design review's Q6 claim ("A3−A2b isolates direct kernel reads") and result.md's repetition of it are incorrect unless the control also has the cold stage enabled at the same `cold_min_t`.
- **Confound 2 — the eager ring ensure latches `gpu_raw_convert` on** (E:1089 `env_on || prefill_direct_pin`; eager ensure E:3116). This switches (i) the uncovered-expert cold-loop fallback from CPU-stage + bulk H2D to the GPU bounce (E:4251 vs E:4257), and (ii) the **LRU-promotion path** — `commit_moe_promotions` calls `gpu_raw_convert_ensure(m)` and chooses `upload_expert_raw_async` over `stage_expert_bytes` (E:4393-4396) — and promotions are considered during prefill forwards too (promote_thresh logic in the dispatch, E:3651-3793; commit at E:3444 and E:6410). The builder discloses this (result.md risk 3) but the proposed arm list does not control for it.
- **Required paired-arm control (removes both confounds, no code change):** run the control as **A2b′ = `NC_RAW_MMAP_EXPERTS=1 NC_PIN_EXPERTS_GB=<same> NC_PIN_MODE=alloc STRATA_PCIE_COLD_PREFILL=1 NC_GPU_RAW_CONVERT=1`, direct pin UNSET**, and A3 = A2b′ + `NC_PREFILL_DIRECT_PIN=1`. Both arms then have: cold stage on at `cold_min_t=32` (A3 via the force, A2b′ via mode 1 — final state identical, E:5452-5464), the raw staging ring on, the arena resident, and the promotion path identical. A3−A2b′ then isolates exactly one variable: covered experts convert via direct arena reads vs the pinned-slot bounce. A2b′−A2 (default-off) still isolates arena residency + cold-stage + ring as a bundle, which must be labeled as such.
- If the intent is instead "full mechanism vs serving status quo" (cold OFF), that is a legitimate comparison but must be **relabeled** — it does not isolate direct reads, and the design review's B4 framing should be corrected.
- Additional requirement: pin `NC_DECODE_PCIE_FRAC=0` in every arm (see Q5) and print it in the ARMED receipt (currently not printed, E:3124-3131).

## Q5 — T-agnostic gating

**Verdict: safely gated for the intended prefill-only experiment IF the arm spec pins `NC_DECODE_PCIE_FRAC=0`; the code does not enforce this.**

- The direct branch is per-expert and T-agnostic by construction (E:4221 gates only on layer state and `e < miss_pin_limit`). With frac = 0, `use_pcie_cold` (E:3881-3882) requires `T >= cold_min_t` (32 in direct arms) — decode steps (T=1) never enter `plan.cold_pcie`, so the direct branch executes only for prefill chunks. Chunked prefill of follow-up turns during decode also takes it — that is prefill work, in scope.
- With frac > 0, `cold_min_t` initializes to 1 (E:5442) and the dispatch's fraction lane (`decode_pcie_frac > 0 && T < 32`, E:3860-3878, E:3881) routes decode-T cold misses into `plan.cold_pcie` → they convert directly from the arena. Correct by construction (same bytes, same converter, same destination layout) but unmeasured, and it changes decode-phase behavior and counters in a "prefill-only" arm.
- No request-validation rule rejects frac > 0 for direct arms (H:109-131), and the ARMED receipt does not print frac or `pcie_cold_mode`. **Required:** arm spec pins frac = 0. **Recommended (non-blocking):** add frac to the ARMED receipt, or fail closed on frac > 0 in `nc_prefill_direct_request_error` if any future decode-T arm is contemplated — such an arm needs its own parity and performance measurement first.

## Q6 — Counters / HTTP

**Verdict: BLOCKING defect B-1 — the per-request receipt structurally cannot prove direct prefill work. Counter units and parser gating are otherwise correct.**

- **B-1 (blocking): mid-request reset wipes the prefill counters before emission.** The HTTP handler resets stats after `reuse_prefix` (S:964), runs prefill (`forward_and_sample`/`forward_tokens`, t_pp0→t_pp1), then calls `eng.reset_stats()` **again** at S:1050 before the decode loop; `nc_http_end_request` emits `[nc-prefill-direct-stats]` only at request end (S:679-690). The direct counters increment during prefill (E:4248-4249, inside `finish_moe_routed`'s cold loop, reached from prefill chunks). The S:1050 reset therefore zeroes them before the receipt is printed: in the intended frac=0 arm, decode never enters the cold loop, so the emitted line reads `direct_experts=0` on every request even when thousands of direct conversions executed during prefill. This defeats blocking requirement B2 ("arms without counters are uninterpretable") — the counters exist but the wiring discards them. **Minimal fix (any one):** emit the direct-stats line at the pp boundary (after `pp_ms` is computed, before S:1050); or snapshot the four counters before S:1050 and emit the snapshot at request end; or exclude the wave-10 counters from the mid-request reset. No unit test catches this (the stats-line test exercises `NcStats::reset` in isolation, T:3525-3546).
- **Reset semantics of `NcStats::reset()` itself:** correct — clears all four wave-10 counters with the rest (H:80-83), unit-tested.
- **Byte units:** direct and raw-bounce fallback count raw row bytes (`raw_w1_bytes + raw_w2_bytes`); CPU-stage fallback counts `eb.total()` (E:4249, E:4254, E:4260). For MXFP4 these are numerically equal by construction (16 packed + 1 scale = 17 bytes per 32 weights, K:4636-4664), so the mixed counter is comparable in magnitude; the "bytes as transported" documentation (H:74-77) is accurate.
- **Parser compatibility:** the new line is emitted only when armed (S:683-686); the existing `[nc-miss-stats]` line is untouched; default-off per-request streams are byte-identical. (The two load-abort receipt rewordings from Q1 are the only default-off text changes.)
- **Do receipts prove actual direct work?** Load-time ARMED + per-layer covered receipts prove arming and coverage, not execution. The per-request line would prove execution but for B-1. Secondary nit: the direct counter increments even when the launch failed (E:4240-4248) — a failed expert is counted as direct work.

## Q7 — Tests (none have run; static inspection only)

- **`test_prefill_direct_config_guards` (T:3479-3523, CPU).** Sound. Every branch of both validators exercised, default-off returns verified, per-layer predicate conditions each individually falsified, pin-limit boundaries (-1/0/511/512/600 vs 512) covered. No uninitialized memory; the `ok &=` chain cannot false-pass. Missing cases are unreachable-in-practice ones (expert gate with limit 0 while layer_ok; negative eligible_layers). 
- **`test_prefill_direct_stats_line` (T:3525-3546, CPU).** Sound: exact-format equality plus `reset()` clearing. Does not and cannot catch B-1 (it never exercises the HTTP request flow).
- **`test_prefill_direct_convert_matches_bounce` (T:3548-3717, GPU, supervisor-run).** Carefully built; no false-pass structure found:
  - Scale-byte hygiene verified against the kernel: the scale is byte 0 of each 17-byte block (`srow[0] = src[0]`, K:4664; packed nibbles read from `src[1+2j]`, K:4643-4644), and the test initializes exactly those bytes to 120-129 (T:~3560-3562), avoiding NaN/Inf-scale divergence between host and GPU conversion.
  - Dim order `(I, L, L, I)` matches the wrapper signature (K:4669-4673), the engine's direct call (E:4236-4237), and the bounce call (E:1152-1153). Destination layout matches `dw1_p/dw1_s/dw2_p/dw2_s` (E:4265-4268). Host reference matches `convert_raw_expert` (E:1167-1175).
  - Sentinel-initialized destinations (0xAB) before every run → a no-op converter cannot false-pass; first AND last expert (exact span-end boundary); both allocators run with no fail-fast; `cudaFreeHost` correctly frees both allocator types; launch errors surface through the event-record + `cudaDeviceSynchronize` chain into `run_ok` (attribution is coarse but no silent pass); arena page-padding is uninitialized but never read (expert rows end at span end).
  - Limitations (not defects): proves the **call-pattern** parity, not the engine's actual arena addressing (`miss_raw_w*_dev + e*row_bytes` with real span offsets) — that wiring rests on the span-copy code shared with the engine-proven decode miss-fetch path plus load-time receipts; toy geometry E=5 vs real 512 (stride math identical); no test exercises the `finish_moe_routed` integration (predicate + counters + HTTP emission) end-to-end; B-1 is invisible to all three tests.

## Blocking defects (must fix before any model arm)

**B-1 — Prefill direct counters are reset before the receipt that should report them.**
- `S:1050` (`eng.reset_stats()` between prefill and decode) wipes counters incremented at `E:4248-4249`/`E:4253-4260` during prefill; the only emission point is request-end `S:679-690`. In the intended arm the emitted line always reads zero.
- Minimal fix: emit/snapshot at the pp boundary, or preserve wave-10 counters across the mid-request reset (one of the three options in Q6).

**B-2 — Arm design does not isolate direct reads (two confounds).**
- Forced cold stage moves all cold misses from CPU compute (`plan.cpu_groups`, E:3931-3945) to GPU compute (`plan.cold_pcie`) in A3 but not in a same-env control; eager ring ensure latches `gpu_raw_convert` on (E:1089, E:3116), switching the uncovered-expert fallback (E:4251 vs E:4257) and the LRU-promotion path (E:4393-4396, active during prefill too) to the GPU bounce.
- Minimal fix: adopt the paired control A2b′ specified in Q4 (cold stage on via `STRATA_PCIE_COLD_PREFILL=1`, `NC_GPU_RAW_CONVERT=1`, arena on, direct off; A3 = A2b′ + direct pin; frac pinned 0 in all arms), or relabel the comparison as mechanism-vs-status-quo and stop claiming isolation. Correct the Q6/B4 claims in `prefill-direct-design.md` and result.md accordingly.

## Non-blocking findings

1. Two default-off load-abort receipt strings reworded (Q1) — correct result.md §9's byte-identical claim.
2. Direct launch failure: receipt + continue + counter still increments (E:4240-4248) — consider aborting the request or falling back per-expert, and not counting failed launches.
3. ARMED receipt (E:3124-3131) does not print `decode_pcie_frac` / `pcie_cold_mode` — add so receipts prove the arm configuration (Q5).
4. MTP-head eligibility filter lacks the trunk's `slices[0].fmt == MXFP4` check (E:2770-2773 vs E:2762) — harmless for GGUF loads (fmt layer-uniform, E:2429); align for defense in depth.
5. `gpu_raw_convert_checked` latch is never reset across `unload()`/`load()` cycles while the ring is freed (E:1057, E:1081; unload frees the ring) — pre-existing fix2 quirk (F2:1050-1074), disclosed in result.md risk 4; wave 10 inherits it. A reload with changed env can silently lose GPU raw convert.
6. `pinned_mxfp4_no_host` layers can be counted eligible yet never route cold (E:3884) — vacuous in practice (no host-side misses), receipt-visible only.
7. The parity test proves call-pattern parity, not engine arena addressing end-to-end (Q7) — acceptable given the shared, engine-proven decode-path wiring, but the supervisor should not read the test as proving the full branch.

## Bottom line

The implementation is carefully built and fail-closed: default-off inertness holds (modulo two error-path receipt strings), the direct branch's bounds/layouts/streams/teardown are correct by construction, the inertness trap is genuinely fixed with rollback on every allocation failure, and the tests are honestly constructed with no false-pass structure. **GO for the supervisor native tests.**

Two defects block any model arm: **B-1** (the mid-request stats reset makes the per-request receipt structurally unable to report prefill direct work — the experiment's primary execution evidence) and **B-2** (the arm design as specified conflates direct reads with the forced cold-stage compute-location change and the latched GPU-convert ring; the paired control A2b′ in Q4 removes both without code changes). The design review's NO-GO for pp512 at 2 GiB stands independent of these fixes; the bounded direct-converter bandwidth/parity probe remains the gate for any full-model bracket.
