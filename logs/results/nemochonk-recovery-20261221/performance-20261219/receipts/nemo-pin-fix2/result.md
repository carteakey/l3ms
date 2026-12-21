> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/receipts/nemo-pin-fix2/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Nemo-pin-fix2 — GPU parity test claim-readback fix + R3 edge fix (build result)

Seat: senior CUDA engineer (builder) · Follow-up to `receipts/nemo-pin-fix1/` after the supervisor's
GPU run (`receipts/unit-tests-fix1.log` lines 77-81: `claim=FAIL fetch_bytes=bytewise equal`,
`ALL UNIT TESTS: FAIL`) and independent review R3.
Object: same candidate worktree `<L3MS_ROOT>-wt/nemochonk-decode-port` (HEAD `545158e5…`).
**Scope: `nc_unit_test.cpp` only** — verified by reconstructing the fix1 tree from
`receipts/nemo-pin-fix1/nemo-pin-fix1.patch` and diffing: the ONLY differing file is
`engine/src/nemochonk/nc_unit_test.cpp`. All fix1 engine changes are preserved byte-for-byte.
Constraints honored: no GPU executable/model/HTTP server run; CPU configure/build only; new build
dir `build-decode-fix2`; `build-decode` and `build-decode-fix1` binaries re-hashed and unchanged
(`preserved-binaries-sha256.txt`); no live repo edits, commits, push, service/governor changes.

## Root-cause assessment

### PROVEN (by code inspection; no GPU run needed)

1. **The claim assertion read uninitialized device memory (test bug, not an engine bug).**
   `k_miss_claim` (nc_kernels.cu) writes only `out[0..n-1]` and `out[max_claims]`. The fix1 test
   `cudaMalloc`'d `d_claim` and **never initialized it**; the `-7` sentinel existed only in the
   host vector, which the D2H `cudaMemcpy` then overwrote with device garbage. The assertion
   `h_claim[1] == -7` therefore compared uninitialized cudaMalloc memory against -7 (cudaMalloc
   does not zero; even zero-filled fresh memory would read 0, not -7). With MAXC=2, n=1, entry
   `[1]` is exactly the never-written slot. The claim assertion itself was correct and is kept
   at full strength — only its setup was broken.
2. **R3 is correct: the fix1 "span-end edge" was never exercised.** fix1 claimed expert 2 of E=4
   (a middle expert). The fetch kernel reads only the claimed expert's rows, whose w2 span ends at
   `base + E*w1_raw + (CLAIMED+1)*w2_raw` ≈ base + 11.70 MB, while fix1's pass-2 `hi` was
   `reg_lo + raw_total` ≈ base + 13.37 MB (end of expert 3's rows). The last fetched block's
   32 B window ended ~1.67 MB short of `hi`, so the window-edge condition was never approached.
   The fix1 comment/print overclaimed.
3. **The engine's own claim readback is correctly synchronized — no engine change needed.**
   `queue_moe_router` launches the claim kernel + D2H on `g.copy_stream` and records
   `g.ev_miss_claim` on copy_stream after them; `sync_and_dispatch_moe` does
   `cudaEventSynchronize(g.ev_miss_claim)` before reading `g.h_miss_claim`. Event-ordered, correct.
4. **Fetch bytes were correct in the supervisor run**, which shows the d_tids/d_slot uploads and
   the fetch kernel's internal claim re-derivation (same `__device__ nc_miss_claim_ids`) worked;
   the failure was isolated to the separate claim-kernel readback assertion.

### HYPOTHESIS (to be confirmed by the supervisor's rerun with the new diagnostics)

- That the fix1 `claim=FAIL` came **solely** from the uninitialized sentinel entry — i.e. that
  `h_claim[0]==CLAIMED` and `h_claim[MAXC]==1` actually held and only `h_claim[1]` read garbage.
  Supporting evidence: the fetch (same inputs, same claim derivation) produced byte-correct
  output in the same run.
- Alternative hypothesis (less likely): the claim kernel launch/readback had an ordering issue,
  making all entries garbage. On the legacy default stream `(cudaStream_t)0`, a synchronous
  `cudaMemcpy` is implicitly ordered after prior legacy-stream work, so the fix1 readback was
  *probably* ordered — but fix1 had no error check between launch and readback, so a launch
  failure would have been silent. The fix2 diagnostics distinguish these cases definitively:
  - `claim[...]: init=ok sync=ok memcpy=ok h_claim=[4,-7,1] ... -> ok` ⇒ root cause was the
    sentinel init (hypothesis 1 confirmed).
  - `sync=<error>` or garbage in entries 0/2 ⇒ ordering/launch issue (hypothesis 2); the printed
    `cudaGetErrorString` identifies it.

## Exact changes (nc_unit_test.cpp only; `nemo-pin-fix2-increment.patch`, +165/−104)

1. **Device-side sentinel init**: `run_claim()` helper re-initializes `d_claim` to -7 via H2D
   `cudaMemcpy` before every claim run, so "untouched entry keeps sentinel" is a meaningful
   assertion. Assertion strength unchanged: count at `[MAXC]`, id at `[0]`, entries
   `[expect_n, MAXC)` keep -7.
2. **Explicit sync + full diagnostics**: `cudaDeviceSynchronize()` with error check between the
   claim launch and the D2H readback (matches the existing `test_gpu_raw_convert_matches_host`
   pattern); every step prints its return code with `cudaGetErrorString` on failure, plus the
   actual `h_claim[0..MAXC]` values and the expectations.
3. **R3 — real span-end edge**: the claimed expert is now the LAST expert (`CLAIMED = E-1`,
   E=5, `PIN_LIMIT = E` mirroring the engine's `miss_pin_limit = E`), and pass 2 bounds end
   exactly at each tensor span end (`w1_hi = reg_lo + E*w1_raw`, `w2_hi = reg_lo + raw_total`).
   The claimed expert's final 17 B block then starts at `span_end - 17`; with a 16-aligned base
   (printed per mode as `host&15`) and 16-aligned span lengths, `off = 15` and
   `win + 32 == hi` EXACTLY — the aligned-window path at the real registered-range edge, for
   both w1 and w2. With a non-16-aligned base the same block takes the byte-load fallback
   (`win + 32 > hi`) instead; the comment states both cases honestly. The byte-load fallback
   remains unexercised when the base is 16-aligned (geometry cannot produce `off < 15` at the
   span end) — unchanged from fix1, now stated precisely.
4. **Non-fail-fast mode loop**: both pin modes run even when the first fails (per-mode
   `setup_ok`; the supervisor's run never reached alloc mode in fix1).
5. **Pin-limit exclusion probe preserved**: a mode-independent claim-only probe
   (`pin_limit = CLAIMED` ⇒ last expert out of pin range, expert 1 resident ⇒ expect count 0,
   all entries keep sentinel) keeps the `e >= pin_limit` coverage fix1 had via its tids.
6. Claim inputs updated: `tids {4,1,4}` (dedup + resident-skip), `slot {-1,0,-1,-1,-1}`;
   reference conversion now built from expert 4's rows.

## Build (new dir `build-decode-fix2`; old dirs preserved)

- Configure rc `CMAKE-EXIT=0`, `ninja all -j6` rc `NINJA-EXIT=0`, **14/14 targets**; same
  Release sm_89 / CUDA 13.5.79 / GCC 16.2.1 settings as fix1 (`run-build.sh`, `build.log`).
- Warnings: identical profile to fix1/reference — 4 pre-existing `stb_image.h` #550-D notes +
  remark line. **No new warnings.**
- `build-decode` (`84981ec6…`/`880d7ee0…`) and `build-decode-fix1` (`cc20d126…`/`e7875a12…`)
  re-hashed after the build: unchanged (`preserved-binaries-sha256.txt`).

## Hashes and paths

| Item | Value |
|---|---|
| New `strata-nemochonk` | `…/build-decode-fix2/strata-nemochonk` · SHA-256 `8f045fbe933cfe4659f6d90cfaf7d3b8154777573563af1056e47406d4c34c94` · 7,577,440 B |
| New `nc_unit_test` | `…/build-decode-fix2/nc_unit_test` · SHA-256 `45b6a91707803b29e64c940c5c5bd888d6802d4c8d4bc0bcfb4b5892c796ab22` · 6,565,280 B |
| Post-fix2 source diff SHA-256 | `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552` |
| Standalone post-fix2 patch | `nemo-pin-fix2.patch` (same SHA `da1adda3…`) |
| Increment patch (fix1→fix2, nc_unit_test.cpp only) | `nemo-pin-fix2-increment.patch` · SHA-256 `12f514d6d51c4a963acd023151a6dcf2b50e90782daf564b39e1d3d24a54daca` · 313 lines; verified: applies rc=0 on the reconstructed fix1 tree and reproduces the current `nc_unit_test.cpp` byte-identically |
| Pre-fix2 test source | `pre-fix2-src/nc_unit_test.cpp` |
| `git status` | `git-status.txt` — same 10 modified files, 0 untracked |

**Note on the `strata-nemochonk` hash change vs fix1** (`cc20d126…` → `8f045fbe…`): engine sources
are byte-identical (tree diff vs the reconstructed fix1 tree shows only `nc_unit_test.cpp`).
The 12 differing bytes are nvcc random temp-file names (`tmpxft_000d7f78…` vs `tmpxft_000dade4…`)
embedded in `.strtab` (non-loadable symbol strings); the GNU Build ID is identical
(`47c3a3666cab6cd853d690c5a1d3d13595bc1210`) in both binaries, proving the loadable code is
byte-identical. The `nc_unit_test` hash change is expected (test source changed).

## Tests NOT run (explicit)

- Both fix2 binaries were built but **NOT executed** (no GPU executable in this assignment).
  The rewritten GPU parity test, the pin-limit probe, and all other tests remain unrun here.

## What the supervisor must rerun

1. `build-decode-fix2/nc_unit_test` under the GPU lock. Expected new output lines:
   - `claim[pin_limit-exclusion]: init=ok sync=ok memcpy=ok h_claim=[-7,-7,0] expect(n=0 id0=-1 untouched=-7) -> ok`
   - `claim[map]: ... h_claim=[4,-7,1] expect(n=1 id0=4 untouched=-7) -> ok` (and same for `alloc`)
   - `[map mode]: host&15=0 claim=ok fetch_bytes=bytewise equal (generous + exact span-end edge)` (and `alloc`)
   - `[PASS/CHECK] GPU miss-fetch transient slot == load-time host conversion (map + alloc pin modes)`
   - `ALL UNIT TESTS: PASS`
2. Read the printed `h_claim=[...]` values and `init/sync/memcpy` codes to confirm the root cause
   (see Hypothesis section): `[4,-7,1]` with all codes ok confirms the uninitialized-sentinel
   root cause; anything else is new information about stream ordering.
3. Confirm `host&15=0` in both mode lines (validates the `win + 32 == hi` edge arithmetic); if a
   mode prints a non-zero alignment, that mode's pass 2 exercised the byte-load fallback instead —
   still a valid edge test, but note it when reading results.
4. All fix1 acceptance items remain queued behind this test passing: default-off teacher-forced
   parity on the new binary, forced map/alloc failure abort, mechanism A/C/B arms with
   `NC_HTTP_MISS_STATS=1`, and the device-attribute probe receipt. The fix1 engine changes are
   untouched by fix2, so those runs can use either fix1 or fix2 engine binaries (identical
   loadable code); use fix2 for consistency.
