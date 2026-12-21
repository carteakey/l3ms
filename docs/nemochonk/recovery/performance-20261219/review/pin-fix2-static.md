> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/pin-fix2-static.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Pin-fix2 static review — GPU parity test claim-readback fix + R3 edge fix (test-only increment)

Reviewer seat: independent senior CUDA review (read-only) · Performed 2026-12-20 (UTC)
Object: `receipts/nemo-pin-fix2/nemo-pin-fix2-increment.patch` (SHA-256 `12f514d6d51c4a963acd023151a6dcf2b50e90782daf564b39e1d3d24a54daca`) + `receipts/nemo-pin-fix2/result.md` + supervisor failure receipt `receipts/unit-tests-fix1.log` + current `nc_unit_test.cpp` in `<L3MS_ROOT>-wt/nemochonk-decode-port` + fix1 review `review/pin-fix1-static.md`
Constraints honored: read-only static review. No edits (except this report), no builds, no execution of any binary, no GPU, no service/governor changes, no commits, no worker dispatch. Binary inspection limited to hashing, `cmp`/`readelf`/`strings` (no execution). **No runtime evidence is claimed; the fix2 binaries remain unrun.**
Citation convention: `U:L` = worktree `engine/src/nemochonk/nc_unit_test.cpp` (post-fix2), `K:L` = `nc_kernels.cu`, `E:L` = `nc_engine.cu`, `F1:` = fix1 tree reconstructed in this review (HEAD + `nemo-pin-fix1.patch`).

---

## 0. Verdict

**GO** for the supervisor to rerun `build-decode-fix2/nc_unit_test` (SHA-256 `45b6a91707803b29e64c940c5c5bd888d6802d4c8d4bc0bcfb4b5892c796ab22`) under the GPU lock.

**No new blocking defect found.** The fix1 test failure root cause is proven (by code inspection, re-verified independently here) to be a **test bug — uninitialized device claim buffer** — not an engine bug. The fix2 changes are test-only, verified byte-exact against the patch, and every requested verification item (test logic, sentinel/count assertions, pin-limit exclusion, `win+32==hi` edge arithmetic, non-fail-fast modes, sync/error/value receipts) checks out. The engine source is proven unchanged and the fix2 engine binary's loadable code is proven byte-identical to fix1.

**Reviewer accountability note:** my fix1 review (`pin-fix1-static.md` §9) verified the claim kernel's write contract and the host-side sentinel but did **not** catch that the *device* claim buffer was never initialized — the supervisor's GPU run caught what my static pass missed. The builder's root-cause analysis is correct, and R3 (my finding) is correctly fixed. Credit to the supervisor run and the builder.

---

## 1. Integrity verification (all read-only, performed in this review)

| Check | Result |
|---|---|
| Increment patch SHA-256 | `12f514d6…` — matches task statement and `patch-sha256.txt` ✔ |
| Patch applies to `pre-fix2-src/nc_unit_test.cpp` | rc=0; result **byte-identical** to current worktree `nc_unit_test.cpp` ✔ |
| `pre-fix2-src/nc_unit_test.cpp` authenticity | byte-identical to the fix1-tree test file (reconstructed from HEAD + `nemo-pin-fix1.patch`) ✔ |
| Post-fix2 `git diff HEAD` SHA-256 | `da1adda3…` — matches `source-diff-sha256.txt` and standalone `nemo-pin-fix2.patch` ✔ |
| fix2 binaries | `strata-nemochonk` `8f045fbe…`, `nc_unit_test` `45b6a917…` — match `binary-sha256.txt` ✔ (hashed, not run) |
| Preserved binaries re-hashed | `build-decode` `84981ec6…`/`880d7ee0…`, `build-decode-fix1` `cc20d126…`/`e7875a12…` — unchanged ✔ |
| Build log | 14/14 targets, NINJA-EXIT=0; only the 4 pre-existing `stb_image.h` #550-D notes + remark; no new warnings ✔ |
| git status | same 10 modified files, 0 untracked ✔ |

## 2. Engine-unchanged and Build ID claims — VERIFIED, stronger than claimed

- **Tree diff:** reconstructed the fix1 tree (HEAD + `nemo-pin-fix1.patch`) and `diff -rq` against the worktree: **exactly one file differs — `engine/src/nemochonk/nc_unit_test.cpp`**. All engine sources (`nc_engine.cu/.hpp`, `nc_http_server.hpp`, `nc_kernels.cu/.cuh`, `nc_main.cpp`, `nc_cpu_mxfp4.*`) are byte-identical to fix1. The builder's "test-only scope" claim is proven, not just asserted.
- **Binary diff:** `cmp -l` over the full fix1 vs fix2 `strata-nemochonk` (both 7,577,440 B): **exactly 12 bytes differ**, in three 4-byte clusters, all inside nvcc random temp-file name strings — `tmpxft_000d7f78_…_nc_engine.cudafe1.cpp` (fix1) vs `tmpxft_000dade4_…` (fix2) — non-loadable `.strtab` symbol strings. GNU Build ID identical in both: `47c3a3666cab6cd853d690c5a1d3d13595bc1210`.
- Since the *only* differing bytes in the entire files are those 12 `.strtab` bytes, **all loadable sections are byte-identical by direct comparison** — stronger than the Build ID argument alone. The builder's explanation (hash differs only due to nvcc temp-name strings) is verified exactly. Either engine binary is equivalent for the remaining acceptance runs; using fix2 for consistency is reasonable.

## 3. Fix1 failure root cause — PROVEN (re-verified independently)

Supervisor receipt `unit-tests-fix1.log`: all tests PASS except `test_gpu_miss_fetch_matches_load_convert [map mode]: claim=FAIL fetch_bytes=bytewise equal (generous + span-end bounds)` → `[FAIL]` → `ALL UNIT TESTS: FAIL`. No `[alloc mode]` line — confirming fix1's fail-fast loop never reached alloc mode. The three fix1 CPU tests (env clamp, inert guard, miss-stats line) PASS.

Root cause, re-verified against the authentic fix1 test file (`F1:3294-3356`):
- `d_claim` is `cudaMalloc`'d (F1:3298) and **never initialized** — the only writes to it anywhere are by `k_miss_claim`.
- `k_miss_claim` (K:4719-4727, re-confirmed) writes only `out[0..n)` and `out[max_claims]`. With fix1's MAXC=2, n=1: `out[0]` and `out[2]` written; **`out[1]` never written**.
- The D2H `cudaMemcpy` overwrites the host vector (sentinel -7) with device memory → `h_claim[1]` = uninitialized `cudaMalloc` garbage (cudaMalloc does not zero; even zeroed memory reads 0 ≠ -7) → assertion `h_claim[1] == -7` fails.

**The builder's PROVEN claim #1 is correct.** The claim *assertion* was right; its *setup* was broken. Additionally confirmed: `fetch_bytes=bytewise equal` in the same run proves the `d_tids`/`d_slot` uploads and the fetch kernel's internal claim re-derivation (shared `__device__ nc_miss_claim_ids`) worked — isolating the failure to the separate claim-kernel readback. What the fix1 log does **not** prove is that the claim kernel itself launched cleanly (fix1 had no error check between launch and readback; the fetch kernel re-derives claims internally and never reads `d_claim`) — the builder correctly labels the sentinel-only explanation as **hypothesis**, not proven, and fix2's diagnostics are designed to settle it. Honest labeling verified.

Engine claim-readback synchronization (builder PROVEN #3) re-confirmed in current source, unchanged by fix2: `queue_moe_router` launches claim + D2H on `copy_stream` and records `ev_miss_claim` on `copy_stream` after them; `sync_and_dispatch_moe` does `cudaEventSynchronize(g.ev_miss_claim)` before reading `g.h_miss_claim` (E:3394-3399 region). Event-ordered, correct — no engine change needed, none made.

## 4. Fix2 change-by-change verification

### 4.1 Device sentinel init + `run_claim` helper (U:3321-3352) — CORRECT, assertion strength preserved
- Re-initializes the **device** `d_claim` to -7 via H2D `cudaMemcpy` before every claim run (`init_err` checked) — the "untouched entry keeps sentinel" assertion is now meaningful.
- Launch on legacy default stream `(cudaStream_t)0`, then `cudaDeviceSynchronize()` (`sync_err` checked — catches deferred launch/execution errors), then D2H readback (`cpy_err` checked). Ordering is sound: synchronous H2D init completes before the launch is enqueued on the same legacy stream; sync precedes readback.
- Assertions: `h_claim[MAXC] == expect_n` (count-at-`max_claims` contract); if `expect_n ≥ 1`, `h_claim[0] == expect_id0`; entries `[expect_n, MAXC)` keep -7. For the per-mode claim (expect_n=1, MAXC=2) all three buffer entries are asserted (`[0]==4`, `[1]==-7`, `[2]==1`) — **same strength as fix1's intent, now on initialized memory**, plus per-step error codes and printed actual values. Verified against `k_miss_claim`'s write contract.
- Nit (non-blocking): among *written* id entries only `[0]` is value-checked — complete for this configuration (expect_n ≤ 1); would be incomplete if expect_n > 1, which is unreachable here (tids yield at most 1 claim).

### 4.2 Pin-limit exclusion probe (U:3360-3363) — CORRECT, coverage preserved
`run_claim(CLAIMED=4, expect_n=0, expect_id0=-1, "pin_limit-exclusion")` with `pin_limit=4`, tids `{4,1,4}`, slot `{-1,0,-1,-1,-1}`, E=5. Traced through `nc_miss_claim_ids` (K:4701-4717): e=4 → `e >= pin_limit` → skip; e=1 → `slot[1]=0` resident → skip; e=4 → skip. n=0 → `k_miss_claim` writes only `out[2]=0`; entries `[0],[1]` keep the device sentinel. Expected `h_claim=[-7,-7,0]`; assertions check count 0 and both untouched entries. This **preserves fix1's `e >= pin_limit` coverage** (fix1 exercised it via tid 3 with PIN_LIMIT=3 inside the main claim) as a dedicated, mode-independent probe with all-sentinel assertions — arguably stronger. The id0 check is correctly skipped when expect_n=0.

### 4.3 Main per-mode claim (U:3412) — CORRECT
`run_claim(PIN_LIMIT=E=5, expect_n=1, expect_id0=4)`: e=4 < 5, `slot[4]=-1` → claimed; e=1 resident → skip; e=4 again → dedup skip. claims=[4], n=1 → expected `h_claim=[4,-7,1]`, matching the builder's expected output. Claim path, resident-skip, and dedup all exercised; `PIN_LIMIT=E` mirrors the engine's `miss_pin_limit = E`.

### 4.4 R3 edge fix — `win+32 == hi` arithmetic VERIFIED EXACTLY
Geometry: L=768, I=4096, E=5, CLAIMED=E-1=4 (last expert). `w1_raw = w2_raw = 1,671,168` (both 16-aligned and page-aligned: 4096·24·17 and 768·128·17); `raw_total = 5·3,342,336 = 16,711,680` (16- and page-aligned; = 4080 pages exactly); `reg_bytes = raw_total + 4096`.
- Claimed expert's last w1 block: `src = host + 4·w1_raw + (n1−1)·17 = host + E·w1_raw − 17 = w1_span_hi − 17` (w1 plane end). Last w2 block: `src = host + E·w1_raw + 4·w2_raw + (n2−1)·17 = host + raw_total − 17 = w2_span_hi − 17` (raw end). Both confirmed against the kernel's address math (K:4757-4761).
- With a 16-aligned base (`host&15=0` — true for both `mmap` page-aligned and `cudaHostAlloc` ≥256-byte-aligned bases): `src ≡ −17 ≡ 15 (mod 16)` → `off = 15`, `win = src−15`, **`win + 32 = src + 17 = span_end = hi` EXACTLY** → the kernel's `win + 32 <= reg_hi` check takes the **aligned-window path at the exact registered-range edge**, for **both w1 and w2** (pass 1 sets `w1_hi = w1_span_hi`, `w2_hi = w2_span_hi`, U:3426-3429). The window reads `[hi−32, hi)` — no over-read; the extraction consumes exactly `src[0..16]`, ending at `hi−1`.
- Earlier blocks verified to keep margin (for block m≥2 from the end, `win+32 ≤ hi` holds with room; only the last block sits at the boundary) — no spurious fallback in pass 1.
- With a non-16-aligned base (`k = host&15 ∈ 1..15`): `off = (k−1) mod 16 ≤ 14` → `win+32 − hi = 15 − off ≥ 1` → `win+32 > hi` → the **byte-load fallback** is taken at the same edge. The builder's comment states both cases honestly, and the mode line prints `host&15` so the supervisor can see which path ran. In practice both modes will print `host&15=0` → aligned edge exercised; the fallback remains unexercised (precisely stated now: with 16-aligned base and 16-aligned span lengths, `off` is always 15 at the span end).
- Pass 1's exact-span-end bounds are **stricter than production** (the engine's per-layer `miss_w*_hi` is the page-padded registered interval), which is appropriate for a boundary stress test; a real engine configuration can produce `hi == span end` when a span ends at the shard-mapping clamp, so the case is representative. R3 is **closed**.

### 4.5 Non-fail-fast mode loop — CORRECT
`for (int mode = 0; mode < 2; ++mode)` with per-mode `setup_ok`; `mode_ok[mode]` set only inside the `if (setup_ok)` body (stays false on setup failure → test fails, correctly); cleanup per mode (`if (registered) cudaHostUnregister` + `munmap` for map — the `registered` guard also avoids fix1's unregister-of-unregistered-range last-error; `cudaFreeHost` for alloc); final `pass = ok && probe_ok && mode_ok[0] && mode_ok[1]` — **both modes must pass**, so non-fail-fast adds diagnostics without masking. The fix1 log confirms the old fail-fast behavior (no alloc line).

### 4.6 Claim inputs / reference update — CORRECT
tids `{CLAIMED,1,CLAIMED}` = {4,1,4} (TK=3), slot 5 entries; reference conversion built from `w1_buf + CLAIMED*w1_raw` / `w2_buf + CLAIMED*w2_raw` (expert 4's rows — follows the new CLAIMED automatically); host buffer layout `[w1 plane E experts][w2 plane E experts]` matches the kernel's `raw_w1_dev`/`raw_w2_dev = dev + E*w1_raw` addressing; `raw_total ≤ reg_bytes` so the memcpys fit; scale-byte override every 17 B from buffer start hits every block's scale byte (expert boundaries are multiples of 17). Fetch passes re-derive claims from the same `d_tids`/`d_slot` → slot 0 written both passes, slot 1 zero-checked after each pass; `d_pool` memset once at shared setup is sufficient (slot 1 is never written by any pass).

## 5. New-defect scan — NONE FOUND

Checked specifically: lambda capture lifetimes (all by-reference captures outlive the lambda); `vals[160]` print buffer (MAXC=2 → ≤3 int32s ≈ 35 chars, no overflow reachable); cleanup paths on every partial-setup branch (mmap-failed / register-failed / GDP-failed / success — all free correctly, no double-free, no unregister-of-unregistered); stream ordering (legacy default stream serializes init→launch→sync→readback; fetch passes each end with `cudaDeviceSynchronize`); false-pass analysis (every component — shared setup, probe, both modes, both passes, unclaimed-slot zero check — gates the final `pass`; error codes checked at each step); false-fail analysis (map-mode anonymous-RW registration already proven to succeed on this driver by the fix1 run itself — it reached `fetch_bytes=bytewise equal`; a non-16-aligned `host` would route pass 1 to the fallback, which is still byte-parity-checked, not a spurious failure; alloc mode runs for the first time in fix2 — a 16.7 MB `cudaHostAlloc` failure would be real information, not a test bug). No new blocking or non-blocking defect introduced by fix2.

## 6. Remaining limitations (honest, non-blocking)

1. **Root-cause hypothesis pending:** whether fix1's `claim=FAIL` came solely from the uninitialized sentinel entry (hypothesis 1) or also involved a silent claim-launch/ordering issue (hypothesis 2) is **not yet proven** — the fix1 log lacks the per-entry values. Fix2's `init/sync/memcpy` codes + printed `h_claim=[...]` settle it on rerun: `[4,-7,1]` with all codes ok ⇒ hypothesis 1 confirmed; `sync=<error>` or garbage in entries 0/2 ⇒ new ordering information. The supervisor must read these lines, not just the PASS/FAIL.
2. **Byte-load fallback still unexercised** when `host&15=0` (expected for both mmap and cudaHostAlloc) — now precisely documented in the test comment; R6 (optional) remains the vehicle if fallback coverage is ever wanted (e.g., deliberately misaligned registered base).
3. **Anonymous RW map vs real PROT_READ file-backed shards** — unchanged from fix1, acknowledged in the comment; the real path is covered at runtime by the fail-closed load path + device-attribute probe + real arms, not by this unit test.
4. Fix2 binaries were **built but not executed** (builder's explicit statement); everything above is static verification.

## 7. Disposition of prior review items (kept separate, as requested)

| Item | Status after fix2 |
|---|---|
| **R3** (GPU test "span-end edge" overclaim) | **CLOSED** — real `win+32==hi` edge now exercised for w1 and w2; arithmetic verified in §4.4 |
| **R1** (engine: identity+drain on secondary wave-9 setup allocations — `d_slot` cudaMalloc E:2959, `dev_alloc` pool, `cudaMallocHost`/event creates E:3004-3012) | **OPEN — promotion-only.** Engine source proven byte-identical to fix1; R1 applies unchanged. Not blocked by, and not addressed by, this test-only increment. |
| **R2** (engine: misleading "staying on the CPU miss path" env-parse receipts E:4583-4592 for configurations that now abort) | **OPEN — promotion-only.** Same reasoning; engine untouched. |
| **R6** (optional: byte-load-fallback + PROT_READ file-backed test coverage) | **OPEN — optional, partially addressed.** The span-end edge is now genuinely reached and the fallback trigger condition is precisely documented; the fallback itself remains unexercised with 16-aligned bases. |
| R4 (counter-line attribution/parser rule), R5 (elastic+overlap policy decision) | **Unchanged** — HTTP/engine untouched by fix2; still open as recorded in `pin-fix1-static.md`. |

## 8. What the supervisor should verify on rerun

1. Run `build-decode-fix2/nc_unit_test` under the GPU lock; expect the new receipt lines: `claim[pin_limit-exclusion]: … h_claim=[-7,-7,0] … -> ok`, `claim[map]: … h_claim=[4,-7,1] … -> ok` (and `claim[alloc]`), `[map mode]: host&15=0 claim=ok fetch_bytes=bytewise equal (generous + exact span-end edge)` (and `alloc`), `[PASS/CHECK] GPU miss-fetch …`, `ALL UNIT TESTS: PASS`.
2. **Read the actual `h_claim=[...]` values and init/sync/memcpy codes** — they confirm or refute the uninitialized-sentinel root cause (§6.1). Do not record only the final PASS/FAIL.
3. Confirm `host&15=0` in both mode lines (validates the §4.4 edge arithmetic); a non-zero value means that mode's pass 1 exercised the byte-load fallback instead — still a valid edge test, note it when reading results.
4. All fix1 acceptance items remain queued behind this test passing (default-off teacher-forced parity, forced map/alloc failure abort, A/C/B arms with `NC_HTTP_MISS_STATS=1`, device-attribute probe). The fix1 engine changes are untouched, so those runs may use either engine binary (loadable code proven byte-identical, §2); fix2 for consistency.

## 9. Explicitly not proven

- Any runtime behavior of fix2 — both binaries are compile-verified only; the rewritten GPU test, the pin-limit probe, and all other tests remain unrun until the supervisor's GPU window.
- The sentinel-only root cause (hypothesis 1) — pending the rerun's printed `h_claim` values and error codes.
- Everything in `pin-fix1-static.md` §12 (probe results, `cudaHostRegisterReadOnly` viability, default-off parity, arm deltas) — unchanged by this test-only increment.

---

## Bottom line

**GO** for the supervisor rerun of `build-decode-fix2/nc_unit_test` under the GPU lock. The fix1 failure was a proven test bug (uninitialized device claim buffer), not an engine bug; fix2 is verified test-only, its sentinel/count assertions are at full strength on properly initialized memory, the pin-limit exclusion probe preserves and strengthens that coverage, the `win+32==hi` edge arithmetic is exact for both w1 and w2, both pin modes now run non-fail-fast with full per-step diagnostics, and the engine source plus loadable binary code are proven unchanged from fix1. **No new blocking defect.** R1/R2 remain open promotion-only engine items (untouched by fix2); R6 remains optional; R3 is closed. The one thing the rerun must still establish is the root-cause confirmation via the printed `h_claim` values and error codes (§6.1, §8.2).
