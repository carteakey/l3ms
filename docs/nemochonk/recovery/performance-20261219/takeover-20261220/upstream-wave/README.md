> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Dec 20 NemoChonk upstream experiments

Local base is the modified OMNI-V4 source in vendor/strata-nemochonk-ab/src-pre. See base.txt, base.diff.sha256 and the measured binary hashes. All changes below are isolated. No serving promotion.

## Decode on the existing reference

Six warm-ups followed by six 384-token requests per fresh process, greedy, no MTP, fresh calibrated profile. See paired.py, paired.log and paired/*.result.json.

| Chunk | Mean tok/s | Median | Read at load (GB) | Correct |
|---|---:|---:|---:|---:|
| 128 before | 45.37 | 44.39 | 14.51 | 7/7 |
| 256 | 50.47 | 49.70 | 6.42 | 7/7 |
| 128 after | 53.38 | 53.44 | 6.08 | 7/7 |

Decode is inconclusive. The controls differ by 8.01 tok/s. Greedy continuations differ even between controls. No teacher-forced or KLD clearance.

## Isolated upstream ports

- [Routing copies](../../../../../../logs/results/nemochonk-recovery-20261221/performance-20261219/takeover-20261220/upstream-wave/decode/result.md) from 693deb08f0b1. Test a single binary with STRATA_NC_KCOPY off, on, off.
- [Split prefill](../../../../../../logs/results/nemochonk-recovery-20261221/performance-20261219/takeover-20261220/upstream-wave/split/result.md) from f83f8efc821f and 549b51775f34. Applied with -p4 to split-src. Needs compilation and opt-in validation.
- [Sampling](../../../../../../logs/results/nemochonk-recovery-20261221/performance-20261219/takeover-20261220/upstream-wave/sampling/result.md) from e431c81d2f05. Only sampling-only.patch is applied in staging. It excludes MTP hunks. Local CPU sorting already truncates top-k, so test for reduced overflow transfers with nonzero temperature.
- [MXFP4 scale](../../../../../../logs/results/nemochonk-recovery-20261221/performance-20261219/takeover-20261220/upstream-wave/scale/result.md) from 7a89b57843a2. Hold scale-src until CPU parity is understood.
- [llama.cpp MMQ](../../../../../../logs/results/nemochonk-recovery-20261221/performance-20261219/takeover-20261220/upstream-wave/mmq/result.md) from fc811bad2d1c. Applied to a private copy of the affected source file in mmq-src. Requires a full isolated build and dispatch verification.

For exact pp2048 use pp.py and pp.log, five passes each. Compare medians after two warm-ups. Control drift over 5% blocks a speed verdict.

## Prefill on the existing reference

Exact pp2048, tg1, graph off. The last three of five repeats yield medians 236.87 / 298.18 / 235.17 tok/s (128 / 256 / 128). Chunk 256 gains 26.3% versus the midpoint. Controls differ by 0.72%. The candidate's warm range was 255.93 to 302.17. Its slowest measured repeat beat the fastest measured control (240.20). Same engine, standard CPU expert prefill, ten threads. Validate quality and longer contexts before promotion. Do not extrapolate to decode.

## Routing-copy decision

The isolated 693deb08f0b1 port compiled for sm_89. Native GPU suite passed with STRATA_NC_KCOPY=1. See decode-src/build.log and decode-src/unit.log. Same binary 4e1482ba0303cbb10408b14d13d000d48ce0c016ec46d253172db326e809186d, chunk 128, graph on, no MTP. The switch banner appeared only when enabled.

| Switch | Mean decode | Median | Measured reads (MiB) |
|---|---:|---:|---:|
| Off before | 54.66 | 55.38 | 137.46 |
| On | 54.82 | 54.77 | 65.62 |
| Off after | 51.16 | 52.16 | 1029.28 |

All arms passed 7/7. Greedy continuations differed between both controls and on. Leave off. The enabled mean beat the faster control by 0.29%, and its median was lower. The reference chunk experiment also varied in measured reads (1190.45 / 466.38 / 215.61 MiB). These totals sum the six probe read_bytes fields in each steady.jsonl, excluding warm-ups. Repeat under matched file residency before further attribution. No change to serving. Router restored and health OK.

## Hybrid prefill and unmodified upstream follow-up

In the isolated split build the warm medians for exact pp2048 at chunk 256 were 294.97 / 379.31 / 420.63 / 281.97 tok/s (CPU before, 10%, 25%, CPU after). The controls differed by 4.5%. At 25% the cold pass ran at 113.85. Warm median gain was 45.8% versus the midpoint. See hybrid.log, hybrid.py and split-src/unit.log. The instrumented binary logged 88 GPU and 264 CPU experts at the first split. This was an internal model benchmark. It is distinct from the HTTP stock runs below.

In score25/result.json the teacher-forced 25% arm disagreed at 73 and 77 of 1023 positions versus 85 between controls (limit 107). Next-token hits were 632 / 631 / 630. This is a top-1 screen only. No KLD or promotion. See [upstream comparison](../../../../../../logs/results/nemochonk-recovery-20261221/performance-20261219/takeover-20261220/upstream-wave/vanilla/README.md).

## Build and runtime follow-up, December 20 evening

The [local chonk.cpp build](../../../../../../logs/results/nemochonk-recovery-20261221/performance-20261219/takeover-20261220/upstream-wave/chonk-mmq/README.md) completed. The [runtime trials](../../../../../../logs/results/nemochonk-recovery-20261221/performance-20261219/takeover-20261220/upstream-wave/vanilla/README.md) use unmodified upstream binaries and the existing MXFP4 GGUF. Keep the two evidence sets separate.
