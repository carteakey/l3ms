# NemoChonk 24 vs 26 partial-pin experiment plan and log

## Target and constraints

- Compare the existing 24/28 CUDA_Host pin cap with 26/28 on the same MegaChonk `76a8362` binary and 128K serving shape.
- Keep q8_0 KV, batch 4096, ubatch 512, MoE cache 4608 MiB, reserve 6144 MiB, direct I/O off, and all other engine switches fixed.
- Require exact smoke answers, token-count parity, bracketed controls, at least 6144 MiB minimum MemAvailable, zero scoped swap, and teacher-forced quality evidence before any promotion.
- Isolated experiment only. Do not edit serving configuration or promote a winner without separate evidence and authorization.
- Existing memory theory: `.local/nemochonk-recovery/context-128k-20261221/THEORY.md`. No new roofline was calculated for this pin-config A/B; the experiment measures end-to-end residency and speed rather than attributing a kernel win.

## Chronology

1. **2026-12-21T18:57:38Z, handoff PASS.** Router stopped with user approval. GPU reached 75 MiB with only the 13 MiB kwin compositor remaining. Ardia was already closed. MemAvailable was 53,289 MiB. No unrelated process was killed. Repo and deployed server hashes matched.
2. **2026-12-21T18:59:03Z–19:07:27Z, initial 24 → 26 → 24 bracket COMPLETE, INCONCLUSIVE.** All arms returned 6/6 exact smoke answers, identical token counts, and zero swap. Candidate steady mean was 45.32 t/s versus 43.31/43.17 controls (+4.81% versus their mean), but post-load reads were 3.77/4.79/7.53 GB and control read drift was 66.44%. Warm probes were not residency-clean. See `analysis.md`.
3. **2026-12-21T19:07:39Z–19:14:46Z, six-warmup/six-probe repeat COMPLETE, HOLD.** Candidate measured mean was 46.48 t/s versus 43.31/45.44 controls: +7.30% versus A but only +2.28% versus B. Control speed drift was 4.80%; measured-read drift was 200%. Candidate measured reads were 79.8 MB versus 3.35 GB for A and zero for B. Five of six output hashes matched; the essay hash differed consistently between 26 and both 24 controls. See `warm-analysis.md`.
4. **2026-12-21T19:15:47Z–19:19:16Z, KLD diagnostic PASS, LIMITED SCOPE.** A fresh f16 floor reproduced KLD 0 and 100% top-1. Control 24 and candidate 26 both reported KLD 0.002889 ± 0.000155, max 0.361044, median 0.000555, and Same top p 98.290 ± 0.203%. Candidate-control delta was zero at reported precision. This fixed-corpus 4K result does not explain the greedy essay mismatch. See `kld-analysis.md` and `kld/reused-reference/README.md`.
5. **2026-12-21T19:20:38Z, prewarm-matched repeat ABORTED BEFORE MODEL LAUNCH.** The guard required at least 95% residency per GGUF shard after reading both into page cache. Only 15,897,423,872 of 53,382,543,904 bytes (29.78%) remained resident; shard ratios were 0.55% and 71.15%. No matched arm started. The failure trap restarted the router. See `matched/matched24-a/prewarm.json`.
6. **2026-12-21T19:21:20Z, restore PASS.** `nemochonk-95b-a7b` woke with HTTP 200 in 40.65 s. Smoke returned content `OK` with reasoning. Router is active and health is OK. Journal confirms 24/28 pinned layers (39,168 MiB), four mmap layers, and `n_ctx = 131072`. See `restore.txt`.

## Verdict and next evidence

**No promotion; keep 24 layers.** The candidate is promising but does not beat both warm controls by the required 3%, residency drift prevents a clean speed attribution, and the greedy output mismatch is unexplained.

Before another promotion attempt:

1. Capture full greedy outputs and the first divergent token for the exact essay prompt across repeated 24/26/24 processes. The warm bracket saved hashes only; the matched runner that would save full text never launched an arm.
2. Use a feasible residency control. Full 51 GB prewarm is not viable under current memory pressure. Reduce unrelated memory only with owner approval, use a smaller matched working set, or repeat alternating arms with residency explicitly modeled. Do not rerun the same confounded bracket unchanged.
3. Only after a stable win against both controls and an explained output mismatch, run exact 22K and near-130K retrieval and the full promotion gate. The 28-layer auto arm was not tested.
