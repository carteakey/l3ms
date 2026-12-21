> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-probe/fix-report.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 probe fix pass — builder completion report (seat nemoprefill-probe, dispatch disp-004)

## State
- Same authorized worktree `<L3MS_ROOT>-wt/nemochonk-prefill-probe`, detached HEAD `545158e5bb1efe057a134a6117883744731b8b47`; fix2 tracked diff still verified at SHA-256 `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552`.
- **Changes remain UNCOMMITTED** (dispatch: no commits/push). Auto-resolved `commit_sha` is the fix2 base, not the probe work. Post-fix increment preserved as `receipts/nemo-prefill-probe/nemo-prefill-probe-increment.patch` (SHA-256 `651dbaa0b7c565ede5265db2600b22d8767f444c6cd3c86c46be60e93bb138b0`, reverse-apply-checked OK).
- Diff stat vs fix2 (unchanged shape): `CMakeLists.txt` +15 (append-only), `nc_prefill_probe.cu` new (~970 lines post-fix), `nc_probe_sha256.hpp` new (154). Only `nc_prefill_probe.cu` changed in this pass; converter, timing design, size sweep, and engine code untouched.

## Fixes delivered (review `prefill-probe-static.md` blockers)
- **B1 fail-open early stop**: early stop now exits **9** with top-level `"pass": false` (defense-in-depth: pass requires `exit_code == 0 && !g_stopped_early`); zero-pair sizes emit `"summary": null` + `summary_note` (no zero-valued statistics) and per-size `measurement_complete` boolean added; CLI help and header comment list exit 9; partial receipts preserve `stopped_early`/`stop_reason`/`pairs_completed`/`stopped_mid_size`.
- **B2 RAM pre-check**: `used = n_experts * kPair` computed before the check; pre-check now requires `MemAvailable >= floor_b + arena_bytes + used` (arena + pageable source) with overflow-safe subtract-based arithmetic; post-allocation check kept; staging-ring accounting documented (allocated once in main before the sweep, already reflected in MemAvailable readings).

## Verification (CPU-only; no GPU executable started)
- Clean from-scratch rebuild via existing `run-build.sh` (Release, sm_89, nvcc 13.5, ninja all -j6): **PASS exit 0, 16/16** (`build.log`); zero warnings from probe TU (5 pre-existing stb_image.h notes only).
- `sha256_selftest`: **PASS** (FIPS vectors + incremental).
- `json_format_selftest` updated for B1, 6 cases vs `python3 json.loads`: **PASS** — incl. stopped+exit9 → pass=false, defense case stopped+exit0 → pass=false, zero-pairs → summary=null with no median keys, partial pairs → measurement_complete=false (`json-format-selftest.log`).
- `json-schema-example.json` regenerated (post-fix schema, synthetic labeled values).
- Old→new hashes in `fix-result.md` and `source-and-binary-sha256.txt`: probe source `da85e485…`→`1bafa11b…`; probe binary `c7bbea2b…`→`9e81aa03…`; patch `730f5468…`→`651dbaa0…`. Note: clean builds are not bit-reproducible (unchanged `nc_unit_test`/`strata-nemochonk` also re-hashed) — source/patch hashes are the stable identity.

## Not run (per dispatch)
`nc_prefill_probe`, `nc_unit_test`, `strata-nemochonk`, any model, any GPU executable. **GPU tests remain unrun.** No commits, push, live edits, service/governor changes, or other worktree edits.

## Deliverables
`receipts/nemo-prefill-probe/fix-result.md` (exact changes, build result, old/new hashes, CPU tests, unrun confirmation), regenerated `nemo-prefill-probe-increment.patch`, `source-and-binary-sha256.txt`, `build.log`, `json-format-selftest.log`, `json-schema-example.json`. Original `result.md` (incl. the supervisor GPU-window command) stands; the command now exits 9/pass=false on early stop.

## Remaining risks
1. Probe still compile-verified only; first GPU run may surface runtime issues (mitigated by stage-tagged fail-closed exit codes and partial receipts).
2. Supervisor must reject receipts with `stopped_early`, skipped sizes, or `measurement_complete: false` / `pairs_completed != pairs_requested` (now machine-checkable).
3. Synthetic source bytes limitation unchanged (labeled in receipt).
