# NemoChonk partial-pin 24 vs 26 experiment (2026-12-21)

## Verdict

**NO PROMOTION. The existing 24/28 pin profile remains deployed.**

Candidate 26 is promising: it cleared the 6 GiB RAM floor and matched the 24-layer control exactly on the fixed-corpus 4K KLD diagnostic. It did not produce a trustworthy speed win, however, and one greedy essay output hash differed repeatably from both 24-layer controls. The reason for that generation difference is still unknown.

## Fixed recipe and provenance

- Engine: `carteakey/megachonk@76a83626ab2398bd6254b1deda8966ebfb08fe6c`.
- Server SHA-256: `6ebf9fa71ad0359eb3e4ea61edb7d982b22903ef37152152be7654f8b903803a` (repo and deployed copies matched before testing).
- Shape: 131,072 context, batch 4096, ubatch 512, q8_0 K/V, MoE cache 4608 MiB, `--cache-ram 0`.
- Memory policy: `--load-mode auto`, reserve 6144 MiB, direct I/O off; only `LLAMA_MOE_PIN_LAYERS` changed between 24 and 26.
- CPU governor and EPP were `performance`; `min_perf_pct=17` was recorded. Every timed arm used a `MemorySwapMax=0` scope and reported zero swap peak.
- No serving YAML or launcher edits were made for this experiment.

## Initial 24 → 26 → 24 bracket

| Arm | Steady mean t/s | pp4096 median t/s | Post-load reads | Min RAM MiB | Smoke | Swap |
|---|---:|---:|---:|---:|---:|---:|
| Control 24 A | 43.31 | 312.49 | 3.77 GB | 12,880 | 6/6 | 0 |
| Candidate 26 | 45.32 | 314.43 | 4.79 GB | 9,359 | 6/6 | 0 |
| Control 24 B | 43.17 | 307.28 | 7.53 GB | 13,368 | 6/6 | 0 |

- Candidate steady delta: **+4.81%** versus the control mean; pp4096 delta: **+1.47%**.
- Token counts matched on every probe and control speed drift was small.
- **Inconclusive:** control post-load read drift was **66.44%**, and the last warm probes still read 5.3/43.6/90.9 MB on their fourth steady request. See `analysis.md` and per-arm `probes.jsonl`.

## Six-warmup, six-measured-probe repeat

| Arm | Measured mean t/s | Measured median t/s | Measured reads | Min RAM MiB | Essay output hash prefix |
|---|---:|---:|---:|---:|---|
| Control 24 A | 43.31 | 44.60 | 3.35 GB | 12,342 | `b3e829c4c64a` |
| Candidate 26 | 46.48 | 47.21 | 79.8 MB | 10,137 | `a7cefba52837` |
| Control 24 B | 45.44 | 45.60 | 0 | 11,384 | `b3e829c4c64a` |

- Candidate delta was **+7.30% versus A**, but only **+2.28% versus B**, below the 3% acceptance threshold. Control mean drift was 4.80%.
- Control measured-read drift was **200%**. Candidate 26 reduced reads dramatically versus A, but B was already fully resident, so residency history remains a confound.
- Five of six greedy output hashes matched across all arms. The essay hash differed between 26 and both 24 controls and was stable across warmup and measured repetitions within each arm.
- **Limitation:** this bracket saved hashes, not full output text. The later runner that would save full text never launched an arm, so no first-divergence token is available.

See `warm-analysis.md`, `warm/*/summary.json`, and `warm/*/probes.jsonl`.

## Teacher-forced KLD diagnostic

The pinned f16 reference base was verified against model metadata, corpus hash `d37db21bfd3a0f56`, shape, and reference binary hash before reuse. A fresh floor was run before the new control and candidate.

| Arm | Mean KLD | Max KLD | Median KLD | Same top p | Return code | Swap |
|---|---:|---:|---:|---:|---:|---:|
| Fresh f16 floor | 0.000000 ± 0.000000 | 0.000070 | 0.000000 | 100.000 ± 0.000% | 0 | 0 |
| Control 24 | 0.002889 ± 0.000155 | 0.361044 | 0.000555 | 98.290 ± 0.203% | 0 | 0 |
| Candidate 26 | 0.002889 ± 0.000155 | 0.361044 | 0.000555 | 98.290 ± 0.203% | 0 | 0 |

Candidate-minus-control delta is zero at reported precision for KLD, PPL, and Same top p. **This is a diagnostic pass on the fixed 4K corpus, not proof that the greedy essay difference is harmless and not a serving promotion gate by itself.** See `kld-analysis.md` and `kld/reused-reference/README.md`.

## Prewarm-matched repeat attempt

A final repeat was designed to read both GGUF shards into page cache before each arm, require at least 95% residency per shard, and save full output text. It **aborted before model launch**:

- Total GGUF size: 53,382,543,904 bytes.
- Resident after reading both: 15,897,423,872 bytes (**29.78%**).
- Shard residency: **0.55%** and **71.15%**, both below the 95% guard.
- No matched benchmark arm ran. The failure trap restarted the router.

Full prewarm is therefore not a viable control under current host memory pressure. See `matched/matched24-a/prewarm.json` and `matched-status.txt`.

## What is still required

1. Capture full greedy outputs and the first divergent token for the exact essay prompt across repeated 24/26/24 processes. Determine whether same-pin controls also diverge across boots and whether the difference is tied to pin count or cache history.
2. Establish a feasible residency control: owner-approved memory reduction, a smaller matched working set, or alternating repeats with residency modeled explicitly. Do not rerun the same confounded bracket unchanged.
3. Only after a stable win against both controls and an explained output difference, run exact 22K and near-130K retrieval and the complete promotion gate. The 28-layer auto arm was not tested.

## Restoration and files

At `2026-12-21T19:21:20Z`, `nemochonk-95b-a7b` woke with HTTP 200 in 40.65 s. Smoke returned content `OK` with reasoning; the router is active and health is OK. Journal evidence confirms 24/28 pinned layers (39,168 MiB), four mmap layers, and `n_ctx = 131072`. See `restore.txt`.

Start with `PLAN.md` for chronology, `ledger.jsonl` for machine-readable rows, and `best-config.json` for the retained configuration. All background processes are terminal; no experiment server was left running.
