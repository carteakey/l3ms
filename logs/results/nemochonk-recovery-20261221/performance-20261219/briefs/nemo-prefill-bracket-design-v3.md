> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-bracket-design-v3.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Bracket design v3: use the engine's exact-token `--bench` path

Seat: `nemoprefill-design`  
Mode: independent read-only experiment design  
Deliverable: `review/prefill-model-bracket-design-v3.md`

## Supersedes

`review/prefill-model-bracket-design-v2.md` is not approved. Its control structure improved, but its cold-traffic forecast still multiplies lookups by an assumed miss rate without evidence, and its HTTP exact-token construction is unnecessary.

## New facts to use

- `nc_main.cpp` `do_bench` already builds exact token-ID prompts, calls `eng.reset_state()` and `eng.reset_stats()` per repeat, times `forward_tokens` directly, and supports `--pp CSV --tg N --repeats N`.
- A separate worker is adding an opt-in marker plus the existing miss/direct receipt lines after prefill timing and before the benchmark's post-prefill stats reset. Read the current source and `briefs/nemo-prefill-bench-receipt.md`.
- `reuse_prefix` and HTTP `prompt_n=delta_n` complications disappear in this path.
- `NcEngine::unload()` flushes profile hits to the active profile path. Use a private per-arm copy and protect the master frozen source; record initial/final private hashes rather than falsely requiring the private copy to remain byte-identical.

## Required design

1. Use `--bench` with one exact primary prompt length, `--tg 1`, and enough repeats for 2 discarded warmups plus at least 6 measured repeats (8 preferred). Choose pp512 or pp2048 from wall time and the PLAN context target; do not run both initially. Explain the choice without inventing cold-miss rates or a predicted percentage win.
2. Keep the corrected five-arm structure: src-pre reference start → matched A2b′ pre → direct A3 → matched A2b′ post → src-pre reference end. All arms `--cuda-graph 0`. A3 must beat both matched controls; reference arms are drift context only.
3. A2b′ environment: same 8 GiB arena, `NC_PIN_MODE=alloc`, `NC_PIN_RAM_FLOOR_GB=8`, `STRATA_PCIE_COLD_PREFILL=1`, `NC_GPU_RAW_CONVERT=1`, `NC_DECODE_PCIE_FRAC=0`, direct pin unset. A3 adds only `NC_PREFILL_DIRECT_PIN=1`. Use the other serving switches consistently and name them explicitly.
4. Name exact reference and candidate binary paths/hashes. Candidate hash will change after the bench-receipt patch; mark it for preflight verification rather than reusing `ac531967…` blindly. Reference is `vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk` SHA `035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4`.
5. Specify repeat parsing, median/spread, warmup discard, exact pp/rep markers, output/quality gates, and the native + exact-hash default-off and mechanism teacher-forced gates.
6. Counter rules: control arms have no direct line; A3 has nonzero direct work; abort on any direct-launch FAILED receipt. Evaluate conservation against the prefill miss counters using actual definitions, and say what mismatch invalidates the arm rather than assuming equality blindly.
7. Profile rules: master frozen source hash unchanged; private per-arm initial/final hashes recorded; no cross-arm profile sharing. RAM before/after/min >=8 GiB and `/proc/<pid>/io` receipts where applicable.
8. Stop rules: 8 GiB is a first measurement, not a guaranteed powered forecast. If A3 is within drift of both matched controls, allow one 16 GiB repetition only if RAM receipts are safe; if still within drift, stop. Any win repeats the full bracket fresh before expansion. No full ~45 GiB pin and no serving promotion.

Return a concise arm table, exact command shape, receipt/acceptance rules, and GO/NO-GO after the bench-receipt patch passes independent review and native tests. Do not produce another numeric traffic forecast without measured miss counters.
