> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/VIBE-REVIEW.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk Vibe worker review, December 20

**Use Vibe again for isolated ports, source checks and test fixtures.** The best measured contribution was the hybrid prefill port. The most important review finding was the missing CPU half of a proposed MXFP4 fix. The GPU supervisor still needs to verify the claims. A patch that applies cleanly can be inapplicable to our dispatch shape or lose against a simpler control.

Orcherd recorded 12 completed Vibe tasks in this takeover. The parser and manifest were two additional Codex tasks. No model benchmarks were delegated. Cross-check with `orcherd status` and the worker receipts below. All 14 completed worker terminals were closed to recover RAM. Their reports remain on disk.

| Vibe seats | Evidence and decision |
|---|---|
| nc-up-strata, nc-up-chonk | [Strata](../../../../../docs/nemochonk/recovery/upstream-20261220/strata.md) and [chonk.cpp](../../../../../docs/nemochonk/recovery/upstream-20261220/chonk.md) identified actionable commits. Their snapshot predates the evening releases. Use the [release receipts](upstream-wave/vanilla/README.md) for actual versions tested. |
| nc-quality, nc-driver | [Quality harness](../receipts/nemo-prefill-quality/result.md) and [driver](driver/result.md) passed 11 and 13 offline tests respectively. The driver targets the earlier direct-read experiment. Its gates do not qualify the split binary. |
| nc-doorbell | Filed [Orcherd #87](https://github.com/carteakey/orcherd/issues/87). The supervisor recovered notifications after explicit rebinding and daemon recovery. |
| nc-split | [Best result](upstream-wave/split/result.md). A 25% GPU share delivered 420.63 tok/s warm pp2048 vs 288.47 control midpoint. Confirmed a real split. Preliminary teacher-forced screen passed. Still needs reproduction, longer prompts and KLD. |
| nc-decode | [Routing copies](upstream-wave/decode/result.md) compiled and ran. Switch on 54.82 versus 54.66 and 51.16 off. No reliable benefit. Keep off. |
| nc-sampling | [Top-k port](upstream-wave/sampling/result.md). CPU fallback already sorts and trims candidates. The likely benefit is fewer transfers on sampled requests. No greedy claim. MTP hunks excluded from the staged subset. |
| nc-scale | [Scale audit](upstream-wave/scale/result.md) caught the CPU/GPU mismatch. Hold the GPU-only scale-255 patch. |
| nc-mmq | [Few-row MMQ](upstream-wave/mmq/result.md) compiled in the separate local build. Ordinary single-token decode and full prefill chunks miss the new path. Test only when the relevant small batches are present. |
| vanilla-strata | [Calibrated profile](../../../../../docs/nemochonk/recovery/performance-20261219/takeover-20261220/upstream-wave/vanilla/strata-review.md) raised early hit rates. Both trials stopped below the 6 GiB RAM floor. No sustained speed verdict. |
| vanilla-chonk | [Larger batch and cache recipe](../../../../../docs/nemochonk/recovery/performance-20261219/takeover-20261220/upstream-wave/vanilla/chonk-review.md) was already in our launcher. Upstream 1.2.2 improved prefill in the manual run. File residency and simultaneous setting changes limit attribution. |

## Next worker setup

- Give each worker one bounded question, one private output path, and one explicit return file. Start with two workers. Keep builds, service control and GPU tests with one supervisor.
- Check the live terminal against the supervisor address before dispatch. If stale, verify the current terminal and use `orcherd seat rebind super --terminal "$HC_TERMINAL_ID" --agent codex` from a Codex session. Check `orcherd daemon status`, then `orcherd inbox --peek`. Notifications wait for idle. Do not assume a missing notification means a missing report.
- Verify completion and save artifacts before closing idle terminals. They retained RAM and compressed swap. Cleanup alone did not make the stock configuration fit.
