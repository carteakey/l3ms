> Sanitized archive of `.local/nemochonk-recovery/next-20261219/briefs/nemoadastrata-wave1.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 1: nemoadastrata — trace the Strata paths that actually run

Authority: the human user explicitly approved Wave 1 in the latest message. This is a CPU-only, read-only audit using the existing seat and checkout.

## Scope and deliverable

Work from `<L3MS_ROOT>`. Read the binding shared instructions and worker-2 brief in `logs/results/nemochonk-20261218/WORKER-PLAN-20261219.md`.

Write only **`.local/nemochonk-recovery/next-20261219/strata/overlap.md`**. If it exists, use a fresh suffixed filename and report the path; never overwrite existing evidence.

Use `.local/nemochonk-recovery/upstream-pr-audit-20261219/ruben-strata.git`, local `vendor/strata-nemochonk-ab/src-pre`, and recovered `nemopin`, `nemoport`, `nemoport2` and `nemoscratch` patches. For every candidate, give the affected buffer, producer, consumer, execution condition, conflicting patches and verdict. Mark missing objects unverified.

## Required investigation

1. Check `f44ec65` against local loader `nc_engine.cu#L2313` and group sizing `nc_engine.cu#L3090`. Pure MXFP4 pairs select `is_kquant=false` and already support 64-token GPU groups; the upstream extension primarily targets k-quant. **Defer it unless you identify changed instructions reachable with our exact shards.** Establish reachability before recommending GPU time.
2. Compare `655888e`, `c1a08e4` and `37cad7f` against raw-mmap placement at `nc_engine.cu#L2399`. The local trunk skips allocating the converted host arena. Trace raw W1/W2, conversion, LRU promotion, fallback and cleanup. **Reject a port that silently pins zero bytes or restores a full duplicate arena.** The recovered local implementations may be more relevant than the upstream cherry-pick.
3. Evaluate `cc9a35f` separately. It maps CPU-expert **outputs** for short decode steps; the recovered decode patch fetches expert **weights**. Check ring lifetime, stream ordering, graph capture and whether CPU work remains on the critical path.
4. Triage `1f3cedc` against the actual 4,096-row shape, `89e6b4c` against scratch aliases, and `29a070a` against explicit chunk 512. Keep `f9dc280` and `7f95918` for MTP/lookup. Flag correctness risks without claiming they caused the 91.61% agreement result.
5. Limit PolyStrata to #872 cache preservation and #909 host cache/read-ahead. Estimate extra resident and transient bytes. Defer dense MMQ, vision, multi-GPU work and wholesale engine updates.

## Constraints and verified starting state

Only write the assigned report. Preserve the dirty checkout, vendor trees, recovered artifacts and other workers’ outputs. **No builds, inference, GPU work, service changes, commits, pushes, new worktrees or worker dispatch. Keep the router paused.**

At dispatch the router was `inactive`, MemAvailable was 48,461 MiB, and these identities matched the plan:
- `vendor/strata-nemochonk-ab/src-pre`: `545158e5bb1efe057a134a6117883744731b8b47`; working diff SHA-256 `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`.
- `vendor/llama.cpp-chonk`: `e5d71b5898c758d9eb3f5a1ab464c41848afb9e7`; working diff SHA-256 `92767bf9480a2dd6dd9b0738b62b900cab4c2196b2da85969bbd9004d5125321`.
- `bench-models/nemochonk-kld.sh`: SHA-256 `68545b65498e634d60212c0fb4a1b6b43c36c3235b4a217b4a3c6bdfd34871c1`.

Report any drift before drawing conclusions. Return paths, file/line evidence, uncertainties, and exactly one recommended next experiment or a reason to stop. Never use `/tmp` for deliverables. When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/next-20261219/strata/overlap.md` (or the reported suffixed report).
