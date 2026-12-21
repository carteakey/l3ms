> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/receipts/nemo-pin-fix1/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Nemo-pin-fix1 — fail-closed pin/alloc fix + observability receipts (build result)

Seat: senior CUDA engineer (builder) · Dispatch: brief `briefs/nemo-pin-fix.md` · Performed 2026-12-19/20 (UTC)
Object: candidate worktree `<L3MS_ROOT>-wt/nemochonk-decode-port` (detached HEAD `545158e5bb1efe057a134a6117883744731b8b47`),
pre-fix candidate diff SHA-256 `0c2e4c393767ed0d8edec233b71439c1e2cafe95d2e8ac8ab93b89ce3b752f61` (matches `receipts/nemopin-build/result.md`).
Constraints honored: work only in the candidate worktree + this evidence directory; no GPU executable, model, HTTP server, or engine binary was run;
CPU configure/build only, after the GPU gate ended; live repo, serving configs, router, governor, other worktrees, and commits untouched; no push.
Live repo re-verified after the build: HEAD `545158e5…`, `git diff HEAD` SHA `5ffaa30a5116e465…`, 10 modified / 0 untracked — identical to the pre-assignment record.

## What changed (increment over the pre-fix candidate; 4 files, +463/−60 in `nemo-pin-fix1-increment.patch`)

Brief item → implementation:

1. **Fail closed on every requested pin/alloc failure** (`nc_engine.cu`, `setup_miss_fetch_resources`):
   - map-mode `cudaHostRegister` failure: prints `cudaGetErrorString` + numeric code + address/size, drains the thread last-error with `cudaGetLastError()`, sets `err`, `return false` (was: print-without-code + `break` → setup returned true).
   - alloc-mode `cudaHostAlloc` failure and `cudaHostGetDevicePointer` failure: same treatment (buffer freed on the GDP-failure path). Alloc-mode UVA mismatch (`dev != buf`, call succeeded — not a CUDA error): aborts with a clear `err` instead of "staying on the CPU miss path".
   - per-layer map-mode `cudaHostGetDevicePointer` (w1/w2): CUDA error return → print identity + drain + `return false`; success-but-UVA-mismatch keeps the existing layer-ineligible semantics (the zero-eligibility guard below aborts if no layer qualifies).
2. **Reject silently inert setups**: new pure policy helper `nc_pin_setup_inert_reason()` (`nc_engine.hpp`) — aborts with a clear `err` when pinning was requested but zero bytes were pinned, or when pin/overlap was requested with zero full layers eligible. Budget-limited **partial** coverage (bytes pinned > 0 and ≥ 1 layer eligible) is explicitly NOT an error and keeps the normal receipt. The `lays.empty()` early return is now fail-closed too. Guard runs before any overlap pool allocation.
3. **HTTP 500 self-diagnosing** (`nc_http_server.hpp`): a `log_500()` lambda prints `[nc-http] #N request error (HTTP 500): <err>` to stderr before each of the 5 `send_json_response(cli, 500, …)` sites. Normal responses untouched.
4. **Opt-in counter receipts**: `NC_HTTP_MISS_STATS` (any present, non-empty, non-"0" value — same parsing convention as `NC_DEVICE_ROUTE`) enables one line after each parsed HTTP request, exact format `[nc-miss-stats] lookups=N vram_hits=N peer_hits=N cpu_misses=N gpu_fetches=N promotions=N` from the existing `NcStats` fields (`http_detail::nc_miss_stats_line`, unit-tested). Env absent → `nc_http_end_request` is a plain `nc_close_sock`: output/behavior byte-identical.
5. **Device-attribute probe receipt**: at the top of `setup_miss_fetch_resources` (runs only when pin setup is requested), prints `cudaDevAttrPageableMemoryAccessUsesHostPageTables` and `cudaDevAttrHostRegisterReadOnlySupported` numeric values plus each query's `cudaGetErrorString`, then drains last-error. Informational only — never fails the load. `cudaHostRegisterReadOnly` NOT added (supervisor decides from the probe).
6. **Low-risk static hardening carried forward**: explicit `gpus.size() == 1` in `miss_overlap_layer`; `nc_clamp_pin_gb_env()` sane clamp (negative/NaN/inf → 0, >1024 → 1024 GiB, with a loud receipt) applied to `NC_PIN_EXPERTS_GB` / `NC_PIN_RAM_FLOOR_GB` before the double→u64 conversion; `Impl::clear_miss_fetch_armed()` called at `forward_input_impl` entry and on the `run_segment` error path (the only identifiable arm→error return inside a forward; `run_mtp_batch` pairs arm+sync with no intervening error return).

**Unit coverage added** (`nc_unit_test.cpp`, registered in `main`): `test_nc_pin_env_clamp` (CPU), `test_nc_pin_inert_guard` (CPU), `test_http_miss_stats_line` (CPU, exact line format), `test_gpu_miss_fetch_matches_load_convert` (GPU: fetched transient-slot bytes == load-time `nc_dq::convert_mxfp4_blk_to_ocp` conversion for the claimed expert, in both pin modes, generous + exact span-end bounds; claim readback contract; unclaimed slot untouched). **None of them were run** (see Tests NOT run).

## Build (new directory; `build-decode` preserved)

- Configure (rc `CMAKE-EXIT=0`), identical settings to `receipts/nemopin-build/result.md` except the new `-B`:
  `cmake -S …/engine/src/nemochonk -B …/build-decode-fix1 -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc`
  (CUDA 13.5.79, host GCC 16.2.1; `TMPDIR`/`TEMP`/`TMP` → this directory's `tmp/`.)
- Build: `ninja -C …/build-decode-fix1 all -j6` → rc `NINJA-EXIT=0`, **14/14 targets** (complete log: `build.log`; reproduce script: `run-build.sh`).
- **Warnings: identical profile to the reference build** — 4 pre-existing third-party `stb_image.h` #550-D "set but never used" notes + the diag-suppress remark line (5 matching lines). **No new warnings from the changed code.**
- `build-decode` untouched: `strata-nemochonk` `84981ec6d7e9d0820290a62941bd3a422b5cd87dfaac71b890ee3263ec4d1fb9`, `nc_unit_test` `880d7ee0b54046d907c42e1c13071bf0c201685d3aa0a92e25258909f6d24c6b` (re-hashed after the build; see `build-decode-preserved-sha256.txt`).

## Hashes and paths

| Item | Value |
|---|---|
| New `strata-nemochonk` | `<L3MS_ROOT>-wt/nemochonk-decode-port/build-decode-fix1/strata-nemochonk` · SHA-256 `cc20d126eafa94ed556a52128a023cb75e3b3d0f8c638666e9883ca648263e77` · 7,577,440 B |
| New `nc_unit_test` | `<L3MS_ROOT>-wt/nemochonk-decode-port/build-decode-fix1/nc_unit_test` · SHA-256 `e7875a12171ac549361129013f243a121201dbc4dd856ae5f18b3629ca623c0e` · 6,564,944 B |
| Post-fix source diff SHA-256 (`git diff HEAD`) | `868fe69cb717a594d8428df8223479202fcbc6d22be7f787de3ac551f4d7d95f` |
| Standalone post-fix patch | `receipts/nemo-pin-fix1/nemo-pin-fix1.patch` (same SHA `868fe69c…`; verified `git apply --check` rc=0 on a fresh HEAD archive) |
| Increment patch (this fix only, vs pre-fix candidate) | `receipts/nemo-pin-fix1/nemo-pin-fix1-increment.patch` · SHA-256 `8bac620574146e59b66db97f1c7dbedd4f4cc10f6062516bc755b4b4a450b8ee` · 746 lines; verified: applies rc=0 on HEAD+pre-fix-candidate.diff and reproduces the post-fix tree byte-identically |
| Pre-fix candidate diff (reference) | `receipts/nemo-pin-fix1/pre-fix-candidate.diff` · SHA `0c2e4c39…` (matches nemopin-build) |
| Pre-fix sources of the 4 edited files | `receipts/nemo-pin-fix1/pre-fix-src/` |
| `git status` (post-build) | `receipts/nemo-pin-fix1/git-status.txt` — same 10 modified tracked files as the candidate, **0 untracked** |
| Binary hashes / patch hashes / symbols | `binary-sha256.txt`, `patch-sha256.txt`, `source-diff-sha256.txt`, `fix1-symbols.txt` |
| Disk before/after | `df-before.txt`, `df-after.txt` (`/home` 45G avail before and after; no concerning change) |

`nm` on the new binary confirms `nc_miss_claim_gpu`, `nc_miss_fetch_convert_gpu`, and `NcEngine::Impl::setup_miss_fetch_resources` are linked (`fix1-symbols.txt`); `clear_miss_fetch_armed` and the two `nc_engine.hpp` helpers are inlined at -O3 (expected, not standalone symbols).

## Default-off verification (source-level)

Every behavioral change is gated so that with all wave-9 envs absent the candidate behaves identically:
- `setup_miss_fetch_resources` is called only when `pin_experts_gb > 0 || decode_miss_overlap` (unchanged call site) → probe, fail-closed paths, and inert guards are unreachable by default.
- `miss_overlap_layer` returns at `!decode_miss_overlap` before the new `gpus.size() == 1` term.
- `clear_miss_fetch_armed()` writes `false` to flags that can only be `true` when overlap armed them (default off → always already false); no output.
- Env clamps run only when `NC_PIN_EXPERTS_GB` / `NC_PIN_RAM_FLOOR_GB` are set.
- HTTP: `log_500()` adds stderr output only on 500 error paths (required by brief item 3; normal responses unchanged); `nc_http_end_request` emits only when `NC_HTTP_MISS_STATS` is set, otherwise it is exactly `nc_close_sock(cli)`.
- Unit tests are additive. No other engine code was refactored.

## Tests NOT run (explicit)

- **`strata-nemochonk` and `nc_unit_test` were built but NOT executed** (hard limit: no GPU executable in this assignment). This includes the 4 new tests (3 CPU + 1 GPU fetch-parity) and all pre-existing tests.
- No model load, no inference, no HTTP listener, no benchmark, no teacher-forced/default-off parity, no forced map/alloc failure-injection arm, no mechanism arms A/C/B with `NC_HTTP_MISS_STATS=1`. All remain for the supervisor's GPU window per the brief's acceptance list.
- Runtime behavior of the new receipts (probe line, fail-closed abort messages, counter lines, 500 stderr logs) is **compile-verified only**.

## Deviations and judgment calls (for the reviewer)

1. **Elastic + overlap requested** still degrades to a *loud* no-op (receipt printed, `decode_miss_overlap` forced false) rather than aborting — the brief's three inert conditions were implemented as specified and elastic was not among them. If pinning is also requested, the pin guards still apply. Flag for review.
2. **`NC_HTTP_MISS_STATS` parsing**: any present/non-empty/non-"0" value enables (codebase convention), not strictly `="1"`.
3. **Counter line emission points**: emitted after every *parsed* HTTP request exit (14 sites: chat path end, all 400/404/500 exits, OPTIONS/health/props/models). The connection-read-failure path (no HTTP request parsed) does not emit. Consequence: harness `/health` startup polls emit all-zero counter lines when the env is on — parsers should key on chat-completion requests. Stats are reset per chat request (pre-prefill and pre-decode, unchanged), so a chat request's line reflects the decode-loop counters, same semantics as the existing `hit%` tail.
4. **Sub-one-layer pin budgets now abort** (pinned > 0 but 0 full layers eligible → "no full MoE layer is eligible"). This is brief item 2 ("if no full layer is eligible") applied literally; previously such a load continued with a receipt.
5. **Fetch-parity GPU test scope**: map mode registers an anonymous read/write mapping, not a `PROT_READ` file-backed map (driver acceptance of `PROT_READ` registration is covered by the probe receipt + the fail-closed load path, not by this test). The kernel's plain byte-load fallback (window overhanging `hi`) is not exercised with this 16-aligned expert geometry — the test covers the aligned-window path at generous and exact span-end bounds; the fallback remains covered by static review only.
6. **Map-mode abort-path cleanup**: ranges registered in earlier iterations before a later `cudaHostRegister` failure are not unregistered on the abort path (pre-existing cosmetic note from `static.md`); the process exits nonzero immediately on load failure, so this is moot.
7. One editing accident during the session (a dropped `for` line in `release_pin_resources`) was detected and repaired immediately; the repaired function was diff-verified byte-identical to the pre-fix original, and the final increment patch contains no change to `release_pin_resources`.

## Supervisor handoff

New binaries are ready at the paths above. Suggested GPU-window checks per the brief's acceptance list: native tests under the GPU lock (including the new fetch-byte-parity test), default-off teacher-forced parity on the new binary, forced map/alloc failure (load must abort nonzero with the printed error identity and no HTTP listener), mechanism A/C/B arms with `NC_HTTP_MISS_STATS=1` (counter lines only then; C−A and B−C with fresh controls), and the device-attribute probe receipt to decide map-mode viability / `cudaHostRegisterReadOnly` gating. Independent review of `nemo-pin-fix1-increment.patch` is required before any promotion discussion.
