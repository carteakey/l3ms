> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/pin-fix1-static.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Pin-fix1 static review — NemoChonk decode miss-fetch candidate (fail-closed increment)

Reviewer seat: independent senior CUDA review (read-only) · Performed 2026-12-20 (UTC)
Object: `receipts/nemo-pin-fix1/nemo-pin-fix1-increment.patch` (SHA-256 `8bac620574146e59b66db97f1c7dbedd4f4cc10f6062516bc755b4b4a450b8ee`) + `receipts/nemo-pin-fix1/result.md` + `pre-fix-src/` + candidate worktree `<L3MS_ROOT>-wt/nemochonk-decode-port` (HEAD `545158e5…`, post-fix) + new binary `build-decode-fix1/strata-nemochonk` SHA-256 `cc20d126eafa94ed556a52128a023cb75e3b3d0f8c638666e9883ca648263e77` (hashed only, **not executed**)
Inputs read: `review/pin-failure-followup.md`, `review/static.md`, `briefs/nemo-pin-fix.md`, build log, symbol/hash receipts.
Constraints honored: read-only static review. No file edits (except this report), no builds, no execution of any binary, no GPU, no service/governor changes, no commits, no worker dispatch. **No runtime evidence exists; nothing below claims any.**
Citation convention: `E:L` = worktree `engine/src/nemochonk/nc_engine.cu` (post-fix), `H:L` = `nc_http_server.hpp`, `K:L` = `nc_kernels.cu`, `U:L` = `nc_unit_test.cpp`, `P:L` = `nc_engine.hpp`, `G:L` = `nc_gguf.hpp`, `M:L` = `nc_main.cpp`.

---

## 0. Verdict

| Activity (supervisor-run) | Verdict | Conditions |
|---|---|---|
| Native tests under GPU lock (incl. new fetch-parity test) | **GO** | None blocking; test overclaim R3 should be fixed before results are quoted |
| Forced map/alloc failure injection | **GO** | Abort → exit 1 → no listener verified statically (E:5548 → M:709-711) |
| Default-off teacher-forced parity on new binary | **GO** | Branch-by-branch inertness verified (§3); stderr differs only on 500 paths (brief-required) |
| A/C/B mechanism arms with `NC_HTTP_MISS_STATS=1` | **GO** | Apply parser rule R4; keep `--elastic` out of arms (R5); size map-mode budgets for ≥1 full layer in *address* order (§8) |

**Blocking defects: NONE found.** Every brief-required engine change is present and statically correct on the paths that matter for the four activities. Six non-blocking required changes (R1–R6, §7) and five coverage gaps (G1–G5, §9) are listed; R1–R3 gate **promotion**, R4 gates **trusting arm evidence**, R5 needs a **supervisor decision**, R6 is optional.

---

## 1. Integrity verification (all read-only, performed in this review)

| Check | Result |
|---|---|
| Increment patch SHA-256 | `8bac6205…` — matches task statement ✔ |
| Patch applies to `pre-fix-src/` | `patch -p1` rc=0 on all 4 files; result **byte-identical** (SHA-256 per file) to the worktree's post-fix `nc_engine.cu/.hpp`, `nc_http_server.hpp`, `nc_unit_test.cpp` ✔ |
| Worktree post-fix `git diff HEAD` SHA-256 | `868fe69c…` — matches `result.md` ✔ |
| New binary / new `nc_unit_test` SHA-256 | `cc20d126…` / `e7875a12…` — match task + `result.md` ✔ (hashed, not run) |
| Preserved `build-decode` binaries | `84981ec6…` / `880d7ee0…` — match `result.md` ✔ |
| Build log | 14/14 targets; only the 4 pre-existing third-party `stb_image.h` #550-D notes + diag-suppress remark; **no new warnings** ✔ |
| `release_pin_resources` pre vs post fix | **byte-identical** (builder deviation #7's repair claim verified) ✔ |
| Increment scope | exactly 4 files; the other 6 modified files are pre-fix-candidate only ✔ |

---

## 2. Fail-closed map/alloc errors and last-error draining — CORRECT on all brief-named paths; partial on secondary allocations

Brief item 1 named four call types; all four are implemented exactly as the followup §6.1–6.2 prescribed:

- **Map `cudaHostRegister`** (E:2801-2816): prints `cudaGetErrorString` + numeric code + address + size, drains `(void) cudaGetLastError()`, sets `err`, `return false` (was: print-without-code + `break` → returned true — the mech_c1 defect).
- **Alloc `cudaHostAlloc`** (E:2837-2846): same treatment.
- **Alloc-buffer `cudaHostGetDevicePointer`** (E:2852-2862): same + frees the buffer. **UVA mismatch** (`dev != buf`, call succeeded — not a CUDA error) now aborts with a clear `err` + free (E:2864-2871) instead of "staying on the CPU miss path" — correct, since the fetch kernel's bounds math would compare two address spaces.
- **Per-layer map-mode `cudaHostGetDevicePointer` w1/w2** (E:2918-2940): CUDA error → print identity + drain + `return false`; success-but-UVA-mismatch keeps layer-ineligible semantics, backstopped by the zero-eligibility guard — reasonable and brief-consistent.

**Load-failure propagation verified:** `setup_miss_fetch_resources` false → `load` false (E:5547-5549) → `main` prints `ERROR loading engine: <err>` and `return 1` (M:709-711) **before** any listener setup; `NcEngine eng` is stack-allocated (M:708) so the destructor runs `unload()` → `release_pin_resources()` (E:4337 → E:2649-2669), which **does** unregister ranges registered in earlier loop iterations. The followup's defect chain (fail-open + no identity + no drain + serving with zero eligibility + silent 500) is closed on every path that can serve traffic.

**Gap (R1, non-blocking):** brief item 1 also said "and related wave-9 setup calls". The secondary wave-9 allocations still abort **without** full identity/drain: `d_slot` `cudaMalloc` (E:2959-2963: plain `err`, no error string, no drain), `dev_alloc` pool allocations (E:538-548: error string in `err`, no numeric code, no drain), and the `NC_CUDA_CHECK`'d `cudaMallocHost` + 3 event creates (E:3009-3012; macro E:72-80 puts file:line + string in `err`, no code, no drain). All of these `return false` → load aborts → process exits, so the poisoned-last-error hazard (which required the load to *continue*) cannot materialize; the sole `load()` caller exits nonzero (M:709). This is a brief-compliance completeness gap, not a live safety hole. It does not block failure injection (the injection targets — map/alloc — are fully instrumented).

**Drain placement note (verified correct):** on every abort path the drain happens *after* the identity is captured from the return value (draining cannot clobber the already-read `cudaError_t`). The probe's drain (§6) is the load-bearing one, because the probe never fails the load.

---

## 3. Default-off inertness — VERIFIED branch by branch

| Change | Gate | Default-off behavior |
|---|---|---|
| Probe, fail-closed paths, inert guards | `setup_miss_fetch_resources` called only `if (pin_experts_gb > 0.0 \|\| decode_miss_overlap)` (E:5547) | unreachable |
| `gpus.size() == 1` in `miss_overlap_layer` (E:890) | after the `!decode_miss_overlap` early return (E:888) | unreached |
| `clear_miss_fetch_armed()` at forward entry (E:5987) and on `run_segment` error (E:6157-6159) | unconditional | writes `false` to flags that can only be `true` when overlap armed them; no output; no behavioral effect |
| Env clamps (E:4557-4573) | only when `NC_PIN_EXPERTS_GB` / `NC_PIN_RAM_FLOOR_GB` are set | unreached |
| `log_500()` (H:932-937) | only on the 5 HTTP-500 paths | normal responses byte-identical; 500 paths gain a stderr line (brief item 3, required) |
| `nc_http_end_request` (H:663-670) | `miss_stats_on` read once at server start (H:749) | absent env → exactly `nc_close_sock(cli)`; output/behavior byte-identical |
| Unit tests | additive, separate binary | n/a |

No new unconditional print exists anywhere in the increment. Default-off parity is statically sound; the supervisor should expect stderr to differ from the old binary **only** on HTTP-500 paths (which a parity run should never hit).

---

## 4. `clear_miss_fetch_armed` placement vs queue/sync pairing — COMPLETE

Arm sites (flag set, E:3363 inside `queue_moe_router`): called only from (a) the `pre_dispatch` lambda in `forward_input_impl` (E:6079) and (b) `run_mtp_batch` (E:4237, E:4247). Sync sites (flag consumed + cleared, E:3394-3395 inside `sync_and_dispatch_moe`): called from `forward_input_impl` (E:6166) and `run_mtp_batch` (E:4250). Verified:

- **Eager path:** between `pre_dispatch();` (E:6163) and `sync_and_dispatch_moe` (E:6166) there is **no error return** — the very next statement is the MOE check that syncs.
- **`run_mtp_batch` is `void`** (E:4216-4258): no error returns exist anywhere between arm and sync. The builder's claim verified.
- **seg_graphs path:** capture runs `body()` with `capturing=true` → `miss_arm = … && !capturing` is false → no arm (E:1191-1194, E:3304); replay never executes `body()`; the capture-failure fallback runs `body()` eagerly (can arm) but returns `true` → the paired sync consumes it; the only `false` return is `cudaGraphLaunch` failure (E:1207-1211), where no arm is possible in that call — the added clear (E:6157-6159) is defensive and harmless.
- **Entry clear** (E:5987) covers any residual stale flag; all forward entry points funnel through `forward_input_impl` (`forward_tokens` E:5866-5871, `forward_embeddings_bf16` E:5973-5978, `forward_and_sample` E:5874 → `forward_tokens`).
- Stream-ordering protection of the transient pool across an aborted forward is unaffected (copy_stream serializes fetches; pre-existing Q3 analysis in `static.md` stands — fix1 did not touch the kernel or the pairing).

No unpaired arm→error-return path exists. No blocking defect.

---

## 5. Zero-eligibility guards — CORRECT per brief; two pre-existing receipts now misleading

`nc_pin_setup_inert_reason` (P:88-95) implements brief item 2 exactly: `pin_requested && pinned_bytes == 0` → abort; `(pin_requested || overlap_requested) && eligible_layers <= 0` → abort; budget-limited **partial** coverage explicitly allowed. Integration verified: called after the eligibility loop, **before** any overlap pool allocation (E:2983-2992 vs E:2995+); the `lays.empty()` early return is fail-closed too (E:2734-2743). Edge cases traced statically:

- Tiny/negative-clamped-to-zero budget → `pinned_bytes == 0` → abort "zero bytes were pinned" ✔ (covers the followup §6.3 floor-clamped case).
- Overlap requested with `NC_PIN_EXPERTS_GB=0` → no registration → `eligible_layers == 0` → abort ✔.
- Overlap requested without `NC_RAW_MMAP_EXPERTS=1` → per-layer `raw_mmap_experts` is only set under the global flag (E:2468 → E:2515) → `lays` empty → abort ✔.
- Sub-one-layer budget (pins bytes, covers no full span) → abort "no full MoE layer is eligible" ✔ (brief-literal; deviation #4, §8).
- Eligible ≥ 1 implies `pinned_bytes > 0` in both modes (cover entries and `pinned_bytes` are updated together; alloc eligibility requires a full-span copy) — the two guard conditions are consistent.

**Defect (R2, non-blocking, diagnostic):** the two pre-existing env-parse receipts still print *"staying on the CPU miss path"* (E:4583-4592) for exactly the configurations that **now abort** at setup (overlap-without-raw-mmap; overlap-without-pin-budget). The abort behavior is correct and loud; the earlier receipt text is now false and will read as contradictory in logs (e.g. a zero-budget injection arm prints "staying on the CPU miss path" then "FAIL-CLOSED … no full MoE layer is eligible" and exits 1). Fix the text (or make those sites set `err`/return false directly).

---

## 6. Single-GPU check, device-attribute probe, env clamps — all CORRECT

- **Single-GPU:** `gpus.size() == 1` is now the first term of the `miss_overlap_layer` return conjunction (E:890); `!peer.active()` retained at the end (E:893). Default-off safe (after the early return).
- **Probe (brief item 5):** runs at the top of setup, i.e. only when pin setup is requested (E:2690-2708); prints `cudaDevAttrPageableMemoryAccessUsesHostPageTables` and `cudaDevAttrHostRegisterReadOnlySupported` as numeric values (initialized to −1 so a failed query is visible) plus each query's `cudaGetErrorString`; drains the thread last-error — **load-bearing**, since the probe never fails the load and a failed attribute query would otherwise poison the first request's launch check (the mech_c1 500 hypothesis); does **not** add `cudaHostRegisterReadOnly` (supervisor decides from the receipt, per brief). Matches the brief exactly.
- **Env clamps (brief item 6):** `nc_clamp_pin_gb_env` (P:80-84: negative/NaN/inf → 0, >1024 → 1024 GiB) applied to both `NC_PIN_EXPERTS_GB` and `NC_PIN_RAM_FLOOR_GB` **before** the double→u64 GiB conversion (E:4557-4573), with a loud receipt on clamp. The `1e30` UB is eliminated (max conversion is 1024·2³⁰, far inside u64). `atof(garbage) → 0.0` still silently disables pinning — pre-existing semantics, unchanged (N4). `NC_DECODE_GPU_MISS_MAX` clamp is pre-existing and untouched.

---

## 7. HTTP 500 logging, counter semantics/reset, health-poll lines — CORRECT with attribution wrinkles

- **500 logging (brief item 3):** all 5 `send_json_response(cli, 500, …)` sites have `log_500()` immediately before them (H:938/939, 958/959, 966/967, 994/995, 1001/1002 — verified by grep, no uncovered site). Normal responses and 500 bodies unchanged; the lambda prints `[nc-http] #N request error (HTTP 500): <err>` + fflush to stderr.
- **Counter semantics:** `NcStats::reset()` zeroes all six line counters (P:71-74). HTTP resets pre-prefill (H:944) and pre-decode (H:1030), so a successful chat request's end-of-request line reflects **decode-loop** counters — same semantics as the existing `hit%` tail, as the builder claimed. **Invariant verified in both plan paths** (T==1 E:3461-3541, T>1 E:3598-3630): each lookup increments `total_expert_lookups` and exactly one of `vram_expert_hits` / `peer_expert_hits` / `cpu_expert_misses` / `gpu_miss_fetches` (if/else-if chain, claim branch first) → **`lookups == vram_hits + peer_hits + cpu_misses + gpu_fetches`** at all times. This gives the supervisor a built-in consistency check on every counter line, and the C→B observable the followup §7.8 asked for: a claimed miss moves from `cpu_expert_misses` (arm C) to `gpu_miss_fetches` (arm B).
- **Emission sites:** 14 `nc_http_end_request` sites verified by grep (H:787, 804, 814, 823, 829, 837, 844, 917, 940, 960, 968, 996, 1003, 1328) — matches the builder's count; the connection-read-failure path (no parsed request, H:772-774) correctly does **not** emit.
- **Wrinkles (R4, non-blocking for running arms, required before evidence is trusted):** (a) OPTIONS/health/props/models/404/400 exits emit the same unmarked line format with whatever counters are current — mid-run health polls re-emit the previous chat request's decode counters, indistinguishable by format from a chat line; (b) the `reuse_prefix`-failure 500 path (H:937-941) emits **before** any reset in that request → the line shows the *previous* request's counters; (c) the line carries no request identity. Mitigation that exists today: each chat request prints its own tail receipt (pp_tps/tg_tps/hit%) immediately before the miss-stats line (H:1320-1328), which anchors attribution by log position. Required: either add `req_counter` (ideally + path) to the line, or document a strict parser rule (attribute by adjacent tail receipt; no mid-run health polls in mechanism arms).

---

## 8. Builder deviations — judged

| # | Deviation | Verdict |
|---|---|---|
| 1 | **Elastic + overlap remains a loud no-op** (receipt, `decode_miss_overlap` forced false at E:2746-2750, load continues) | **Non-blocking for all four activities** (no planned arm uses `--elastic`; native tests, injection, parity don't either). Policy-inconsistent with the other requested-inert conditions, which now abort — but brief item 2 targets *silently* inert setups and this one is loud, so it is brief-compliant as written. **R5: supervisor decision** — align to abort (recommended) or record explicit acceptance; keep `--elastic` out of mechanism arms regardless. Note the guard sees `overlap_requested=false` after the force, so overlap-only+elastic passes the inert guard with 0 eligible layers. |
| 2 | **`NC_HTTP_MISS_STATS` accepts any non-empty non-"0" value** | **Non-blocking.** Verified identical to the `NC_DEVICE_ROUTE` parsing convention (E:4550 vs H:641-644). Footgun: `NC_HTTP_MISS_STATS=false` *enables* it. Supervisor must set explicit `=1`/`=0` (N1). |
| 3 | **Counters emit on health/props/models/OPTIONS/errors** | **Non-blocking; brief-literal** ("one line after each HTTP request"). Consequences and required parser rule in §7 (R4). |
| 4 | **Sub-one-layer pin budgets now abort** | **Non-blocking; brief-literal** item 2 ("if no full layer is eligible"). The planned 2 GiB arm is unaffected in alloc mode (copy order = layer order; layer 0 w1+w2 ≈ 1.59 GiB < 2 GiB → 1 eligible, matching followup §5). **Arm-planning note:** in *map* mode, registration proceeds in **address** order over merged ranges, so a budget can pin bytes while covering no layer's *both* spans → the new guard aborts the load (pre-fix it continued inertly). Size map-mode budgets to cover ≥1 full layer in address order, or use alloc mode; the `X/Y eligible` receipt (E:3027-3032) is the check. Budgets below ~1.59 GiB (one full layer) will now abort by design (N2). |
| 5 | **GPU parity test uses anonymous RW map; misses byte-load fallback** | **Non-blocking coverage gaps** — see §9 G2/G3, plus one **overclaim** the builder should fix (R3): the test comment/print claims "exact span-end bounds (the aligned-window read path at the registered-range edge, where `win+32 == hi`)", but the claimed expert is id 2 of E=4 whose rows end exactly one expert-span (1,671,168 B) before `hi = reg_lo + raw_total`; **no fetched read approaches `hi` in either pass**, so both passes take the aligned path everywhere and the `win+32 == hi` boundary is not exercised. (Expert 3 cannot be claimed — `PIN_LIMIT=3` deliberately excludes it.) |
| 6 | **Earlier registered ranges not unregistered on abort** | **Non-blocking; no change required.** Verified mitigated: abort → `main` returns 1 → stack `NcEngine` destructor → `unload()` → `release_pin_resources()` unregisters every entry in `pin_registered_` (populated per successful registration, E:2817); process exit reclaims regardless. The builder's "moot" claim is correct and slightly understated. |

---

## 9. New unit tests — sound core, specific gaps

Registered in `main` (U:3462-3465); `sys/mman.h` present (U:22); build clean.

- **`test_nc_pin_env_clamp` / `test_nc_pin_inert_guard` / `test_http_miss_stats_line` (CPU):** correct pure-function tests; the clamp test includes the exact GiB→u64 conversion the setup performs; the inert-guard test's 7 cases match the policy table; the stats-line test pins the exact format incl. the all-zero line. **Gap G1:** they test the helpers, not the integration (setup calling the guard with correct arguments, `log_500` at all 5 sites, probe gating) — integration is verified statically in this review (§2, §5, §7), not by any test.
- **`test_gpu_miss_fetch_matches_load_convert` (GPU):** the byte-parity core is **sound** — verified statically in this review:
  - Reference calls are character-for-character the same calls `Impl::convert_raw_expert` makes at load (E:1136-1143; also E:2434-2439), with `I`=`expert_hidden_dim`, `L`=`expert_latent_dim` (U test vs E:1138-1142).
  - Slot layout `[w1 packed][w1 scale][w2 packed][w2 scale]` matches the kernel's writes (K:4763-4772) and the host converter's layout (G:720-737).
  - Nibble permutation host (G:730-736) vs kernel (K:4789-4800) proven **bitwise identical** by hand-expansion in this review.
  - Geometry L=768 / I=4096 is the real model shape: `eb.total()` = 3,342,336 B/expert and `w1_raw` = 1,671,168 B/expert match `static.md` Q7 and followup fact 8; same shape/seed as the pre-existing `test_gpu_raw_convert_matches_host` (U:3150-3165).
  - Claim contract matches `k_miss_claim` (K:4719-4727: writes only `out[0..n)` and `out[max_claims]`): tids {2,1,3,2}, slot {-1,0,-1,-1}, pin_limit 3 → claims=[2], count=1, `h_claim[1]` untouched — all three skips (resident, over-pin-limit, dedup) exercised. Unclaimed pool slot zero-check present. Both pin modes attempted.
  - **G2 (overclaim, R3):** the "span-end edge `win+32 == hi`" case is not exercised (deviation #5 above).
  - **G3 (acknowledged):** the plain byte-load fallback (window overhanging `hi`, K:4783-4786) is not exercised — this geometry's span ends are 16-aligned so the fallback is unreachable in the test. Verified safe by construction statically: the fallback reads `src[0..16]`, all inside the span ⊆ `[lo, hi)`. **G4 (acknowledged):** map mode registers an anonymous `PROT_READ|PROT_WRITE MAP_PRIVATE` mapping, not the real `PROT_READ MAP_SHARED` file-backed shard maps — i.e. it sidesteps the exact variable that failed in mech_c1. The real path is covered at runtime by the fail-closed load path + probe receipt + real arms, not by this test. **G5:** no test covers `clear_miss_fetch_armed` stale-flag behavior (verified statically in §4). Minor: the mode loop is fail-fast — if map mode fails, alloc mode is skipped (diagnostic limitation, not a defect).

---

## 10. Required changes (exact) — none block the supervisor window

- **R1 ( gates promotion; brief item 1 completeness):** extend the print-`cudaGetErrorString`+code + `cudaGetLastError()`-drain + `err` pattern to the remaining wave-9 setup allocations: `d_slot` `cudaMalloc` (E:2959-2963), the `dev_alloc` pool allocations (E:538-548 call sites E:3004-3006), and the `NC_CUDA_CHECK`'d `cudaMallocHost` + 3 `cudaEventCreateWithFlags` (E:3008-3012) — e.g. a draining variant of the macro for setup use.
- **R2 ( gates promotion; diagnostic correctness):** fix the two env-parse receipts at E:4583-4592 that still say "staying on the CPU miss path" for configurations that now abort the load; state the abort, or set `err`/return false at those sites.
- **R3 ( gates promotion; test honesty):** in `test_gpu_miss_fetch_matches_load_convert`, either exercise the real edge (claim the last expert with `hi` at its span end — requires `pin_limit` above that expert id) or correct the comment/print that claims the `win+32 == hi` boundary is covered.
- **R4 ( gates trusting arm evidence):** counter-line attribution — add `req_counter` (ideally + request path) to the `[nc-miss-stats]` line, or document the parser rule (attribute by the adjacent per-request tail receipt; no mid-run health/OPTIONS polls during mechanism arms; treat the `reuse_prefix`-500 line as the previous request's counters).
- **R5 ( supervisor decision):** elastic+overlap loud no-op — align to abort for consistency with the other requested-inert conditions, or record explicit acceptance; exclude `--elastic` from mechanism arms either way.
- **R6 (optional coverage):** add a byte-load-fallback case to the GPU test (non-16-aligned span end, e.g. offset the registered base by 1–15 bytes) and consider a `PROT_READ` file-backed map case mirroring the real shards.

**Notes requiring no change:** N1 `NC_HTTP_MISS_STATS` any-nonzero parsing (use explicit =1/=0). N2 sub-one-layer budgets abort by design. N3 unregister-on-abort mitigated by the destructor path (deviation #6). N4 `atof(garbage)`→0 silently disables pinning (pre-existing). N5 the harness `steady.py post()` now reads the HTTP error body into the raised `RuntimeError` (steady.py:55-57) — the followup's harness-receipt gap is additionally closed engine-side by `log_500`; persistence into `driver.log`/`ledger.jsonl` remains a supervisor-run concern. N6 map mode still has no MemAvailable floor (pre-existing `static.md` issue #1); the followup §7.3 MemAvailable before/after-setup/after-first-decode receipts are runbook items, not engine code.

---

## 11. Followup §7 requirement mapping

| Followup §7 item | Status after fix1 |
|---|---|
| 1. Error identity for wave-9 CUDA calls (map+alloc) | **Closed** for the four named call types; **partial** for secondary setup allocations (R1) |
| 2. Device-attribute probe | **Closed** (E:2690-2708); supervisor reads it in the GPU window |
| 3. Load receipt + MemAvailable before/after setup/after first decode | Load receipt pre-existing (E:3027-3032); MemAvailable receipts **open** — supervisor runbook (N6) |
| 4. First request succeeds; correctness 7/7; error bodies recorded | **Open** — supervisor run (engine side now self-logs 500s; harness reads bodies, N5) |
| 5. Default-off parity on patched binary + fresh arm A control | **Open** — supervisor run; statically cleared by §3 |
| 6. Arm ladder C−A, B−C (never B−A) | **Open** — supervisor run; counter invariant (§7) supports it |
| 7. Failure injection ⇒ abort nonzero + identity + no listener | **Statically closed** (§2); runtime confirmation open — supervisor run |
| 8. Fetch byte-parity unit test + `gpu_miss_fetches`/`cpu_expert_misses` arm observable | Test **added, not run** (§9); arm observable **verified in source** (§7 invariant) |

---

## 12. Explicitly not proven (no runtime evidence exists — do not quote any)

- Every new receipt and fail-closed path is **compile-verified only**; no binary, test, model, or server was executed in this review or (per `result.md`) by the builder.
- The exact `cudaError_t` behind the mech_c1 registration refusal; what the probe will report on this RTX 4070 / open kernel module 620.85.02; whether `cudaHostRegisterReadOnly` would succeed (the header-documented `cudaErrorNotSupported` trap stands — gate on the attribute, never add blindly).
- Fetch-kernel byte parity on GPU (test built, not run); default-off parity on the new binary; first-request success; any performance delta (C−A, B−C).
- That map mode is viable at all on this driver — the brief already anticipates it may fail cleanly; alloc mode is the primary path.

---

## 13. Bottom line

**GO** for the supervisor-run native tests, failure injection, default-off parity, and A/C/B mechanism arms on binary `cc20d126…`. The mech_c1 defect chain is closed on every path that can serve traffic; the fail-closed policy is implemented as briefed; default-off inertness and the arm/sync pairing are verified branch-by-branch; the new GPU parity test's core is sound (reference, layout, and permutation all verified identical to the load-time conversion). **No blocking defects.** R1–R3 must land before any promotion discussion; R4 before arm counter evidence is trusted; R5 needs an explicit supervisor decision; R6 is optional. All runtime confirmation remains with the supervisor's GPU window.
