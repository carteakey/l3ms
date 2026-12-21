> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-bracket-design-corrections.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Corrections required before the model bracket design can be used

Seat: `nemoprefill-design`  
Mode: read-only revision of `review/prefill-model-bracket-design.md`  
Deliverable: `review/prefill-model-bracket-design-v2.md`

The first design is not runnable. Correct these specific issues with source/harness citations and revised arithmetic:

1. **MoE lookup math:** each token uses top-K experts at every one of the 28 MoE layers. Total expert-token lookups are `tokens × 28 × K`, not `tokens × K`. Also cap distinct experts at 512 per layer and account for resident VRAM slots and reuse across chunks. Recompute covered traffic for 8 and 16 GiB and reassess pp512 versus pp2048 instead of assuming pp2048 is better. Label all cold-miss/reuse assumptions.
2. **Matched controls on both sides:** the four-arm A1/A2b′/A3/A4 list has only one matched control and incorrectly calls A4 a matched control. Use at least reference-start → matched A2b′-pre → direct A3 → matched A2b′-post → reference-end. Acceptance for the mechanism is A3 against both matched A2b′ controls; reference arms are drift context only. Keep the list minimal but do not drop the post control.
3. **Control receipts:** with direct pin unset, A2b′ emits no `[nc-prefill-direct-stats]` line because emission is armed-gated. Require absence of that line plus matched load receipts, not a zero-valued line. A3 must emit nonzero direct work.
4. **CUDA graphs:** do not mix `--cuda-graph 1` reference arms with `--cuda-graph 0` mechanism arms in the same acceptance comparison. Use `--cuda-graph 0` consistently for every arm used in the matched comparison, or label a separate serving-baseline comparison that is not used for mechanism acceptance.
5. **Actual prefill metric and harness:** inspect the existing isolated harness and prior prefill scripts. Define exact templated prompt-token verification, the prefill/TTFT timing interval, fixed generation length, and `prompt_tokens / prefill_seconds`. Do not reuse the decode steady-state metric blindly or imply that long completion generation is required to measure prefill.
6. **Reference identity:** name the exact reference binary path and SHA-256. Distinguish the original `src-pre` reference from fix2 and from the wave-10 candidate; do not call fix2 simply “reference” without provenance.
7. **Stop rules:** retain 8 GiB as the possible first arena only if the corrected arithmetic supports it. Define when 16 GiB is allowed once, when the line stops, and the RAM/counter/parity abort conditions. No full ~45 GiB pin and no serving promotion.

Also preserve the valid parts: the reproduced large-work probe result, A2b′ environment, exact-hash gates, frozen profiles, and fresh-process repeat requirement. Return a concise corrected arm table and acceptance rule, not a broad new research plan.
