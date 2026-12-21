> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/vanilla/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Unmodified upstream NemoChonk engines on RTX 4070 12 GB

December 20, 2026 (<LOCAL_TIMEZONE>). Same AtomicChat two-shard MXFP4_MOE GGUF. No MTP, temperature zero, context 6144, one user. Each timed arm gets three distinct 1776-token text prompts, an arithmetic smoke, six 384-token warm-ups and six 384-token decode probes. Prefill rates below are shown in order because cold reads vary. Load times are separate. The chat templates and KV defaults are engine-specific. This is a user-facing runtime comparison, not a model quality test.

## What stock means

- [Strata v0.2.36](https://github.com/Niko1221/Strata/releases/tag/v0.2.36) shipped a 0.1.88 hotfix package. Its ncx binary rejected the GGUF at file inspection (strata-info). Its published Ultra and Compact runs use other weight packs. No pack was downloaded. For the GGUF test, build the separate, unmodified strata-nemochonk target in the same release source at 498e83443241ed51e7054ce5c89dcd90406aa10f. Compiled Release for sm_89. Native unit tests passed.
- [chonk.cpp v1.2.2](https://github.com/V3sr/chonk.cpp/releases/tag/v1.2.2) is the published x64 CUDA binary with its Linux 12 GB launcher plan. See chonk.plan. The separate local kernel build is excluded.
- Both defaults crossed the RAM cutoff at 8 GiB and again at 6 GiB. The harness stopped them, without observing an engine OOM. With 6 GiB allowed the last available readings during default loads were 5835 MiB for Strata and 6044 MiB for chonk.cpp. The completed runs use runtime overrides.
- chonk-auto uses -lm auto in place of none, otherwise the launcher plan. CPU threads 10, ubatch 512, cache fit selected 3891 MiB. Its first, second and third prefill rates were 29.49, 71.29 and 134.79 tok/s. Six full probes averaged 21.20 tok/s. The last two columns of chonk-auto/io give cached bytes and completed request count. Read bytes (column 2) rose by 7.77 GiB during a 115-second sample of steady decode. No other model process was present. Direct comparison with historical fully pinned runs would conflate memory mode, cache and prompt size.
- Strata source, 6144 context with --promote 0 --chunk 256, 13 auto threads. Three runs produced prompt triples (111.46, 121.81, 121.61), (115.68, 122.53, 121.77), (97.39, 118.10, 120.98). Each later hit the RAM guard during decode warm-up. Median of all nine prompts 120.98 tok/s. Warm-up numbers excluded.
- Strata source decode-only fallback (strata-lean-decode), context 2048, --chunk 128 --cpu-threads 10 --vram-reserve-gb 0.25 --promote 0. Six warm-ups then six full probes averaged 42.49 tok/s, 40.67 to 44.01. Minimum available 7286 MiB. This is a different configuration from prefill. No apples-to-apples stock decode multiplier is implied.

Run python3 summary.py to read measured arms. See run.py, retry.py and decode.py for the launch details. Run-specific command, GPU preflight and binary hash are in each plan.json. No serving changes or additional weight downloads.

## Supervisor review of the two stock reports

Both reports are read-only. The final measured data supersede their early timing estimates.

1. Strata first. Compare a fresh private copy of the frozen NCEPROF1 profile against the completed strata-lean-decode configuration at 2048 context and chunk 128. Keep promotion off. The 6144 / 256 run never completed steady decode. Check eprof=1, hit rates, output quality and paired throughput before changing defaults.
2. For chonk.cpp 1.2.2 keep memory-mapped loading and test the existing L3MS recipe with batch and ubatch 4096, 4608 MiB MoE cache, CPU share zero. The stock test used ubatch 512 and a fitted 3891 MiB cache. The historical pinned result cannot predict this arm. No duplicate launcher change needed.

## Runtime follow-up on the same GGUF

The first calibrated-profile attempt passed three warm-ups, then the 6 GiB watchdog stopped it at 6127 MiB. A second attempt completed four warm-ups before stopping at 6139 MiB. The binary confirmed eprof=1 on each launch. The second attempt hit 19.0%, 26.7%, 33.1% and 27.6% in VRAM on the same first four warm-up prompts where the earlier no-profile run hit 15.1%, 14.7%, 14.0% and 13.8%. No sustained profile decode rate is available. See strata-lean-profile{,2}/engine.log and the RAM samples.

For chonk.cpp 1.2.2 use quickwins.py, a fresh localhost process per arm and -lm auto. The model, CPU threads, GGUF, context and greedy request sequence are unchanged. The manual recipe changed both the batch pair and cache size. This is a combined configuration test. No single-flag attribution. File residency varied between runs. The stock repeat follows a Strata load attempt, so its file cache is not matched to the manual arm. No change to serving or model weights.

| chonk.cpp 1.2.2 arm | Batch / ubatch | Cache MiB | Prefill tok/s in order | Mean decode tok/s | Probe reads |
|---|---|---:|---|---:|---:|
| chonk-auto | 512 / 512 | 3891 | 29.49, 71.29, 134.79 | 21.20 | partial sample only |
| chonk-auto-manual | 4096 / 4096 | 4608 | 147.21, 402.87, 442.68 | 29.89 | 41.78 MiB |
| chonk-auto-repeat | 512 / 512 | 3891 | 90.29, 184.30, 227.84 | 28.01 | 5.75 MiB |

All three arms completed six measured 384-token requests after six warm-ups. The manual arm averaged 6.7% above the later stock control. The control-to-control shift exceeded that gap. Treat prefill as promising and decode as inconclusive. All arms used the same release server hash. No upstream binary or config was promoted.
