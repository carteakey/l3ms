> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-bench-receipt.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Add opt-in prefill receipts to the existing exact-token `--bench` path

Seat: `nemoprefill`  
Mode: small targeted source change and CPU rebuild only  
Worktree: `<L3MS_ROOT>-wt/nemochonk-prefill-port`

## Why

`nc_main.cpp` already implements `--bench --pp CSV --tg N --repeats N`: it constructs exact token-ID prompts, calls `eng.reset_state()` and `eng.reset_stats()` before each repeat, times `forward_tokens` directly, and avoids HTTP prefix-cache reuse. Immediately after prefill it calls `eng.reset_stats()` again before decode, so the current wave-10 counters are not emitted in this mode.

Use this existing path for the model bracket instead of building an HTTP exact-token harness.

## Required change

1. In the `do_bench` prefill repeat loop, after `t1` and the prefill rate have been recorded, but **before** the post-prefill `eng.reset_stats()`, emit the existing opt-in receipts when `NC_HTTP_MISS_STATS=1`:
   - A marker containing exact `pp_n` and `rep` so repeated lines are unambiguous.
   - The existing `http_detail::nc_miss_stats_line(eng.stats())` for prefill lookups/hits/misses.
   - When `eng.prefill_direct_armed()` is true, the existing `http_detail::nc_prefill_direct_stats_line(eng.stats())`.
2. Keep receipt I/O outside the measured `t0`→`t1` interval. Do not change prompt construction, `forward_tokens`, reset ordering, timing math, decode work, or default behavior. With `NC_HTTP_MISS_STATS` unset, emit nothing new. Control arms with direct pin unset must not emit the direct line.
3. Reuse the existing receipt functions rather than duplicating their formats. Add a small CPU-testable helper if that keeps the change clean; do not add a second stats format.
4. Preserve all counter-fix behavior and direct engine logic. No other optimization or refactor.

## Delivery

- CPU rebuild only with the existing Release sm_89 configuration. Do not run any binary, GPU test, model, or probe.
- Produce an increment relative to the current counter-fix tree and a full increment relative to fix2, with apply checks and SHA-256 hashes.
- Record new engine/unit binary hashes and exact build results in `receipts/nemo-prefill-direct/bench-receipt-result.md`.
- State explicitly that supervisor native tests, independent review, and a real `--bench` smoke are still required. No commits, push, live edits, or service/governor changes.
