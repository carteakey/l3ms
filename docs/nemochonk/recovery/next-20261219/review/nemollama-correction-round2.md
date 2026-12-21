> Sanitized archive of `.local/nemochonk-recovery/next-20261219/review/nemollama-correction-round2.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Correction round 2: chonk.cpp audit facts

Reopen `task-016` on the same `nemollama` seat. This is a read-only, CPU-only correction review. Preserve the original reports and all existing evidence.

Write only a fresh review directory at `.local/nemochonk-recovery/upstream-chonk-20261219/review-2/` containing:
- `port-audit-v2.md`
- `candidate-arms-v2.md`
- `correction-log.md`

If that directory exists, use a fresh suffixed directory and report its path. Do not overwrite the original files. No builds, inference, GPU work, fetches, service changes, commits, pushes, new worktrees, or worker dispatch. Keep the router paused.

## Required corrections

1. **Correct the cache-stats claim.** The original `port-audit.md` section 3 says the local tree has no `LLAMA_MOE_CACHE_STATS`, no stats lines in the logs, and leaves us blind to hit accounting. Evidence in `.local/nemochonk-recovery/next-20261219/review/stats-verification.txt` shows:
   - `vendor/llama.cpp-chonk/src/llama-moe-cache.cpp:1726` calls `log_stats()` unconditionally from `~impl()`.
   - `vendor/llama.cpp-chonk/src/llama-moe-cache.cpp:2875-2896` implements text hit, miss, CPU-miss, hit-rate, uploaded-MiB, large-batch, direct-I/O, and compute-buffer stats.
   - `logs/results/nemochonk-20261218/chonk-ab/run3/chonk_pinned_ub4096/chonk_pinned_ub4096.log:1078-1079` contains those stats.
   - The run3 driver sets `LLAMA_MOE_CACHE_STATS=1`, but the current source has no corresponding env read in `src/` or `ggml/`.

   Distinguish the existing unconditional text stats from the newer JSON counters and eligibility-reason fields. Correct any claim that basic hit accounting is absent. Retain only the blind spots that the source and logs actually support, such as eligibility reasons, detailed group structure, and split-join effects.

2. **Correct the full-model geometry.** `candidate-arms.md` describes the model as 608 tensors with 16 MoE layers. Evidence in `.local/nemochonk-recovery/next-20261219/review/gguf-verification.txt` was produced by `verify_chonk_gguf.py` across both shards:
   - Shard 1: 608 tensors, 24 block indices, 16 MoE layers.
   - Shard 2: 440 tensors, 17 block indices, 12 MoE layers.
   - Combined: **1,048 unique tensor names, 40 blocks, 28 MoE layers, 56 expert matrices, zero duplicate tensor names**.
   - Shard-1 metadata also says `nemochonk.block_count = 40` and has 28 nonzero `expert_feed_forward_length` entries.

   Correct every full-model statement. Recalculate any layer-dependent arithmetic. State explicitly which head-floor or pool conclusions are per-group and unchanged, and which change with the full 28-layer geometry. Do not present the shard-1 count as the full-model count.

3. **Align the recommendation with current authorization.** The candidate prerequisites mention router stop/restart, and the recommended reason-counter arm needs a new bundle build. The governing plan currently requires the first GPU window to use the existing binary with the router paused. Mark the bundle build and reason-counter arm as an alternative that needs separate explicit approval. Do not present it as the automatic next step.

4. **Preserve valid findings.** Keep the patch-apply failures, default-on split-join and lookahead behavior, control-drift criticism, `strike1_graph` regression, and unverified-status of commits absent from the shallow clone unless new evidence disproves them.

## Completion

In `correction-log.md`, list each correction, the exact evidence, and any conclusion that changes. Return paths, file and line evidence, remaining uncertainties, and exactly one recommended next experiment that fits the governing plan, or a reason to stop. When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/upstream-chonk-20261219/review-2/correction-log.md` or the reported suffixed path.
