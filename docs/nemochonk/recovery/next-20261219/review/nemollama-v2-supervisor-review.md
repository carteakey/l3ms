> Sanitized archive of `.local/nemochonk-recovery/next-20261219/review/nemollama-v2-supervisor-review.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Supervisor review of `nemollama` correction round 2

Reviewed at 2026-12-19 22:38 UTC.
Verdict: **accept for Wave 1, with the binding caveats below**. No further correction round is needed before CPU-only Wave 2.

Inputs:

- `.local/nemochonk-recovery/upstream-chonk-20261219/review-2/port-audit-v2.md`
- `.local/nemochonk-recovery/upstream-chonk-20261219/review-2/candidate-arms-v2.md`
- `.local/nemochonk-recovery/upstream-chonk-20261219/review-2/correction-log.md`

The original round-1 files remain preserved and must not be used as current guidance.

## Requested corrections verified

- The local binary does emit human-readable cache statistics unconditionally. `src/llama-moe-cache.cpp:1726` calls `log_stats()`, and `:2875-2896` implements it. Run3 lines 1078-1081 contain the four reported lines. `LLAMA_MOE_CACHE_STATS` has no reader in the local source, so the driver variable is a no-op.
- Both GGUF shards contain 1,048 uniquely named tensors across 40 blocks, with 28 MoE layers and 56 MXFP4 expert matrices. This matches the independent checker and `gguf-verification.txt`.
- The revised MXFP4 pair estimate is 3.1875 MiB including the 17-byte per-32-weight data-plus-scale layout. The saved `prefill_head()` formula requires 322 head slots plus `2 * (512 + 1)`, or 1,348 slots, approximately 4,296.75 MiB. At a nominal 4,608 MiB, the estimate is about 1,445 slots and 419 head slots, approximately 1,335.56 MiB. These calculations reproduce the report's estimates.
- The actual run3 driver uses `--load-mode none --moe-cache-mib 4608 --moe-cache-cpu-share 0.00`, compact GDP3, and prefetch enabled. The report now uses those flags rather than the vendor receipt's flags.
- Source identities still match the governing plan. The saved core, broadening, and sniper patches still fail to apply to the local tree. Split-join and lookahead defaults, control drift, the `strike1_graph` regression, and unverified absent commits remain classified as before.

## Binding caveats

1. **No GPU window is authorized.** Phrases such as “Tier 0 — authorized now,” “Go (authorized),” and “Everything below is authorized” in the v2 files are overridden by `WORKER-PLAN-20261219.md`'s status line and this review. Wave 2 requires explicit approval. Wave 3 requires a separate explicit GPU approval even after Wave 2 passes.
2. **Streaming eligibility is not proven.** A GGUF header parse establishes tensor names, types, and shapes. It does not prove runtime `phys_il == il`, group host state, buffer placement, contiguity after loading, pool uniqueness, or actual `begin_prefill()` acceptance. Treat the statement “Our model passes 9-10” as unverified until an instrumented build or runtime counter proves it.
3. **The head-floor calculation is an estimate, not a streaming pass.** Actual slot allocation includes alignment and overhead; the existing log reports 1,444 source slots rather than the nominal 1,445. The estimate still clears the 1 GiB head threshold, but only a patched build with eligibility reasons can prove that streaming would activate.
4. **The final group layout needs explicit logging.** Existing evidence supports a 19-layer source group plus a 9-layer borrowed group after `borrow_create`, but the log does not print the final source-group size directly. Do not infer per-group coverage from the initial 28-layer line alone.
5. **One editorial contradiction is non-blocking.** Section 12 says nothing is backed by a run on this host, while section 7 quotes our run3 log. Read section 12 as saying that no v1.2 bundle build or run exists here.
6. **Current RAM does not admit a full-pin repeat.** At review time MemAvailable was 43,126 MiB. That is below the old driver's 47,000 MiB minimum and the estimated 56,676 MiB needed to repeat full pinning while retaining an 8 GiB target. If approval later arrives without more headroom, skip pinned arms B-D as the governing plan requires; never substitute auto results.

## Wave 2 boundary

Wave 2 may proceed only after explicit user approval and only on isolated copies with synthetic fixtures and offline tests:

- Benchmark worker: one declarative experiment, dry-run adapter, offline run2/run3 replay, workload-length validation, distinct auto/pinned runtime identities, and overwrite refusal.
- `nemokldwire`: one merged quality-script patch, legacy and strict modes, negative fixtures, disk guards, and frozen-profile checks.
- Independent reviewer: starts only after both patches arrive and reproduces results from fresh copies.

No shared-file edits by workers, builds, inference, GPU jobs, model launches, service changes, commits, pushes, or new worktrees are included in Wave 2.
