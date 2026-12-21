> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-counter-fix.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 engine fix: preserve prefill counters and receipt the arm configuration

Seat: `nemoprefill`  
Mode: targeted source fix and CPU rebuild only  
Blocking review: `.local/nemochonk-recovery/performance-20261219/review/prefill-direct-static.md`

## Authorized scope

- Edit only `<L3MS_ROOT>-wt/nemochonk-prefill-port` and write receipts under `.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-direct/`.
- Preserve the current fix2 + wave-10 direct-prefill implementation and all other worktrees.
- CPU build only. Do not run the unit binary, engine, model, probe, or any GPU executable. Do not change services, router, governor, live configs, commits, or push.

## Required source fixes

1. **B-1 counter reset:** the HTTP handler calls `eng.reset_stats()` between prefill and decode, wiping the four wave-10 counters before the request-end `[nc-prefill-direct-stats]` emission. Implement the smallest robust fix so prefill direct/fallback expert and byte counters survive that mid-request reset and the request-end receipt reports actual work. Preserving the four counters across only this mid-request reset is acceptable; emitting a correct snapshot at the prefill boundary is also acceptable. Choose one and explain it. Normal `NcStats::reset()` semantics elsewhere must remain unchanged.
2. Add a CPU test that exercises the actual reset/emission flow: increment prefill counters, perform the mid-request reset path, optionally increment decode counters, and verify the final receipt includes both rather than zero. Also verify an ordinary full reset still clears them. A test of `NcStats::reset()` in isolation is not sufficient.
3. Add `NC_DECODE_PCIE_FRAC` and `STRATA_PCIE_COLD_PREFILL` mode/value to the direct-armed load receipt so the arm configuration is machine-checkable. Intended model arms pin decode fraction to 0.
4. Ensure a failed direct converter launch is not counted as successful direct work. If making the request fail closed is not small and safe, at minimum fix the counter and document the remaining error-path risk for reviewer judgment. Do not silently count failed work.
5. Do not change the converter, arena layout, direct bounds, cold-stage force, stream/event logic, or allocator. B-2 is being resolved by the matched A2b′ arm specification, not by redesigning the engine in this pass.

## Documentation corrections

Append a fix report that corrects the earlier claims:

- Default-off per-request receipts are unchanged, but two load-abort strings were reworded; do not claim every load-time string is byte-identical.
- The original A2b control did not isolate direct reads. The required matched control is: same arena, `STRATA_PCIE_COLD_PREFILL=1`, `NC_GPU_RAW_CONVERT=1`, `NC_DECODE_PCIE_FRAC=0`, direct pin unset. Direct-on adds only `NC_PREFILL_DIRECT_PIN=1` to that matched environment.

## Delivery

- Rebuild with the existing Release sm_89 configuration; report exact command, pass/fail, targets, and warnings.
- Produce an increment relative to the previous wave-10 tree and a full increment relative to fix2, with SHA-256 hashes and apply checks.
- Record new engine and unit binary hashes. The previous native-test pass does not cover the new binary.
- Write `counter-fix-result.md` with changed files, test added but not run, build receipt, unresolved risks, and explicit confirmation that no GPU executable ran.
- No commit or push. Independent targeted review and supervisor native tests follow before any model arm.
