> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-probe-fix.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 probe fix pass: two review blockers

Seat: `nemoprefill-probe`  
Mode: targeted source fix and CPU rebuild only  
Review: `.local/nemochonk-recovery/performance-20261219/review/prefill-probe-static.md`

## Required fixes

1. **B1 fail-open early stop:** when `g_stopped_early` is true, do not exit 0 or emit top-level `"pass": true`. Use a distinct exit code (9 recommended), set top-level `"pass": false`, update the CLI exit-code help, and preserve partial receipts with `stopped_early`, `stop_reason`, and per-size `pairs_completed`. Also ensure a size stopped before completing any pairs cannot look like a valid zero-valued measurement.
2. **B2 RAM pre-check:** compute `used = n_experts * kPair` before the MemAvailable check and reserve both the pinned arena and pageable source: require `MemAvailable >= floor_b + arena_bytes + used` with overflow-safe arithmetic. Keep the post-allocation floor check. The fixed staging ring already exists before the per-size check; document that accounting.

Do not change the converter, timing design, size sweep, or engine serving code. Do not add new optimizations.

## Verification and delivery

- Rebuild in the same authorized worktree/build directory with the existing `run-build.sh`; CPU build only.
- Do not run the probe, unit binary, engine, model, or any GPU executable.
- Update the JSON format self-test to cover early-stop exit/pass behavior and rerun only the CPU self-tests.
- Regenerate the incremental patch and `source-and-binary-sha256.txt`.
- Append a fix receipt to `receipts/nemo-prefill-probe/result.md` or write `fix-result.md` with exact changes, build result, old/new binary and patch SHA-256 hashes, CPU tests run, and explicit confirmation that GPU tests remain unrun.
- No commits, push, live edits, service/governor changes, or other worktree edits.

The independent reviewer will re-check the actual increment before the supervisor runs the probe. The supervisor will additionally reject any receipt with early stop, skipped sizes, or `pairs_completed != pairs_requested`.
