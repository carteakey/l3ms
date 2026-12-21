> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-direct/bench-receipt-result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 bench prefill receipts — result (seat `nemoprefill`, dispatch disp-001)

Date: 2026-12-20 (UTC) · Mode: small targeted source change + CPU rebuild only · Worktree:
`<L3MS_ROOT>-wt/nemochonk-prefill-port` · **No binary, GPU test, model, or probe was
executed. No commit, no push, no live edits, no service/router/governor changes.**

## Verdict

Build **PASS** (rc=0, zero new warnings). The opt-in `--bench` prefill receipts are implemented on top
of the preserved counter-fix tree. **Supervisor native tests, independent review, and a real `--bench`
smoke are still required** — the new binary hashes below are not covered by any previous test pass,
and no `--bench` run has been executed by this seat.

## What was implemented (mapping to the dispatch)

1. **Emission point** — in the `do_bench` prefill repeat loop (nc_main.cpp), after `t1` and the
   `pp_tps` rate math, but **before** the post-prefill `eng.reset_stats()`: when
   `NC_HTTP_MISS_STATS=1`, emits (a) a marker `[nc-bench-prefill] pp_n=<exact> rep=<exact>` so
   repeated lines are unambiguous, (b) the existing `http_detail::nc_miss_stats_line(eng.stats())`
   for prefill lookups/hits/misses, and (c) when `eng.prefill_direct_armed()` is true, the existing
   `http_detail::nc_prefill_direct_stats_line(eng.stats())`. This captures the prefill-phase counters
   before the post-prefill reset clears them (the bench-mode analog of the HTTP B-1 fix, using the
   snapshot-at-boundary option the counter-fix dispatch also allowed).
2. **Timing/default behavior preserved** — the receipt I/O sits after `t1` (outside the measured
   `t0`→`t1` interval) and before `tg0` (outside the decode interval), so neither timing interval is
   affected. Prompt construction, `forward_tokens`, reset ordering, timing math, decode work, and
   default behavior are unchanged: with `NC_HTTP_MISS_STATS` unset the gate is false, the helper
   returns no lines, and nothing new is emitted (zero new I/O). Control arms with the direct pin
   unset do not emit the direct line (armed-gated inside the helper).
3. **Format reuse** — new CPU-testable helper `http_detail::nc_bench_prefill_receipt_lines(st,
   direct_armed, miss_stats_on, pp_n, rep)` (nc_http_server.hpp) builds the lines by calling the
   existing `nc_miss_stats_line` / `nc_prefill_direct_stats_line`; no second stats format exists. The
   HTTP request-end path (`nc_http_end_request`) is untouched. New CPU test
   `test_bench_prefill_receipt_lines` (nc_unit_test.cpp, registered in `main()`): verifies the env
   gate off → empty (nothing new emitted), gate on + not armed → marker + miss-stats only (no direct
   line), gate on + armed → marker + miss-stats + direct line, exact format equality with the
   existing line functions, and that the marker carries the exact pp_n/rep (distinct per repeat and
   per pp length). **Added but not run.**
4. **Preserved** — all counter-fix behavior (`reset_mid_request_preserving_prefill_direct`, the HTTP
   boundary call site, failed-launch counting, ARMED receipt arm-config fields) and all direct engine
   logic are untouched; the bench increment is purely additive (0 removed lines). No other
   optimization or refactor.

## Changed files (bench-receipt increment: counter-fix tree → current)

- `engine/src/nemochonk/nc_http_server.hpp` — `http_detail::nc_bench_prefill_receipt_lines()` helper
  (+19 lines, additive).
- `engine/src/nemochonk/nc_main.cpp` — `bench_miss_stats_on` gate (computed once from the existing
  `http_detail::nc_miss_stats_env_on()`) + the emission block in the prefill repeat loop (+18 lines,
  additive).
- `engine/src/nemochonk/nc_unit_test.cpp` — `test_bench_prefill_receipt_lines` + registration
  (+43 lines, additive).

## Build receipt

- Command: `cmake --build build-prefill-direct -- -k 0` (existing configure: `cmake -S
  engine/src/nemochonk -B build-prefill-direct -G Ninja -DCMAKE_BUILD_TYPE=Release
  -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc`, identical to
  `build-decode-fix2`).
- Result: **rc=0 (PASS)**, 4/4 incremental ninja edges (`nc_main.cpp.o`, `nc_unit_test.cpp.o`, both
  executables relinked; `nc_http_server.hpp` is header-only and recompiles through its includers).
- Warnings: **zero from the changed files**; only the 4 pre-existing third-party `stb_image.h`
  #550-D warnings (unchanged from all previous builds in this session).
- New binary SHA-256 (no previous test pass covers these):
  - `strata-nemochonk`: `36abc9cf61a9de1c6da205e2a97f54f35af43ac75c1aecb2bfe9a836b56d0f5a`
  - `nc_unit_test`: `815bef23a92c0454c5e0b198f96d6570490200f65598b474010106fd3d172097`
- Log: `bench-receipt-build.log` in this directory.

## Patches and apply checks (this directory)

- `wave10-bench-receipt-increment.patch` — counter-fix tree → current; 3 files, +80/−0 (purely
  additive). SHA-256 `9a2cff631b9fd8acc7fa8e90cb786d3c3f0a57eb316e76415247d2cd5630162b`.
- `wave10-bench-receipt-full-vs-fix2.patch` — fix2 → current; 5 files, +791/−25. SHA-256
  `dad0833db5a813fcaca31f33d7e14a6b6749699ff4873c52fc32b45377451293`.
- Apply checks performed: (1) bench increment reverse-applies cleanly against the current tree;
  (2) full-vs-fix2 reverse-applies cleanly against the current tree; (3) composition verified
  byte-for-byte: fix2 tree + `nemo-prefill-direct-incremental.patch` (wave 10, SHA `a5762903…`) +
  `wave10-counter-fix-increment.patch` (SHA `f82e401a…`) + `wave10-bench-receipt-increment.patch`
  reproduces the current tree exactly (`diff -r` empty).
- All previous delivery patch files are preserved unchanged.

## Tests added but not run

- `test_bench_prefill_receipt_lines` (CPU, new in this change) — described above.
- All previously added tests remain added-but-not-run on the new binary hashes (supervisor native
  suite must be re-run): `test_prefill_direct_config_guards`, `test_prefill_direct_stats_line`,
  `test_prefill_direct_counter_reset_flow`, `test_bench_prefill_receipt_lines` (CPU) and
  `test_prefill_direct_convert_matches_bounce` (GPU).

## Still required before any model arm (explicit)

1. **Supervisor native tests** on the new binary hashes above (CPU guards + stats-line + reset-flow +
   bench-receipt tests, then the GPU parity test under the GPU lock).
2. **Independent review** of the bench-receipt increment.
3. **A real `--bench` smoke** (e.g. `--bench --pp 512 --tg 128 --repeats 2` with
   `NC_HTTP_MISS_STATS=1`, direct pin unset vs set) to confirm the marker/miss-stats/direct lines
   appear at the prefill boundary with exact pp_n/rep, nothing appears with the env unset, and the
   direct line appears only when armed — plus a timing sanity check that pp/tg rates are unchanged
   with receipts on vs off.
4. The standing gates from the static review still apply: the bounded direct-converter
   bandwidth/parity probe gates any full-model bracket; any bracket uses the matched A2b′ control
   (`STRATA_PCIE_COLD_PREFILL=1 NC_GPU_RAW_CONVERT=1 NC_DECODE_PCIE_FRAC=0`, direct pin unset;
   direct-on adds only `NC_PREFILL_DIRECT_PIN=1`); NO-GO for end-to-end pp512 at 2 GiB stands.

## Unresolved risks / notes

1. The bench emission writes to stderr between the prefill and decode phases; it is outside both
   measured intervals, but a very slow stderr sink would add wall time between phases (not measured
   by pp_tps/tg_tps). The supervisor's `--bench` smoke should confirm rates are unchanged.
2. The bench path emits the prefill snapshot and then still performs its post-prefill full
   `eng.reset_stats()` (reset ordering unchanged per dispatch); decode-phase counters therefore
   behave exactly as before, and no bench-mode decode receipt is emitted (none was requested).
3. The marker format `[nc-bench-prefill] pp_n=%d rep=%d` is new (bench-only); the HTTP request-end
   stream formats are untouched.
4. The helper takes `miss_stats_on` as a parameter (the caller passes
   `http_detail::nc_miss_stats_env_on()`), keeping it pure and CPU-testable; the env read itself is
   the existing, previously reviewed helper.

## Explicit confirmations

- **No binary, GPU test, model, or probe ran** — CPU compile/link only.
- No commit, no push. No live edits; no service, router, or governor changes. Base worktree
  `nemochonk-decode-port` and all other worktrees untouched. Edits confined to
  `<L3MS_ROOT>-wt/nemochonk-prefill-port`; receipts confined to this directory.
- All counter-fix behavior and direct engine logic preserved (bench increment is purely additive).

## Orcherd provenance note

- The seat's registered cwd is `<L3MS_ROOT>` at
  `dec3d57d8263395efc909723d853f8ea65045c7f`; any automatically resolved commit field describes only
  that registered cwd, **not** the engine source (per gate resolution gate-c2e778bcca4d).
- Actual engine base: `545158e5bb1efe057a134a6117883744731b8b47` + fix2 diff SHA-256
  `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552` + wave-10 patch
  `a5762903fdea4872eafb44da528650b8d83309694e0fd30a66f7f32863fca26e` + counter-fix increment
  `f82e401a7c672a9fc34fc3696468df991c6555d7664d8817110ac8dadb95d397` + this bench-receipt increment
  `9a2cff631b9fd8acc7fa8e90cb786d3c3f0a57eb316e76415247d2cd5630162b`.
- Actual delivery: **uncommitted** changes in `<L3MS_ROOT>-wt/nemochonk-prefill-port`
  (intentional and authorized); engine binary SHA-256
  `36abc9cf61a9de1c6da205e2a97f54f35af43ac75c1aecb2bfe9a836b56d0f5a`; unit binary SHA-256
  `815bef23a92c0454c5e0b198f96d6570490200f65598b474010106fd3d172097`. This note is authoritative if
  Orcherd auto-fills the registered-cwd HEAD.
