> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-bracket-harness.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Implement the reviewed exact-bench bracket harness (CPU only)

Seat: `nemoprefill-harness`  
Deliverable directory: `.local/nemochonk-recovery/performance-20261219/harness/prefill_bench/`

## Authority

Implement `review/prefill-bench-final-static.md`, especially its Harness addendum. That review supersedes design v3 where they differ. Do not invent another design.

## Scope

- Write only under `harness/prefill_bench/` and `receipts/nemo-prefill-harness/`.
- CPU-only implementation, synthetic parser fixtures, and dry runs. Do not execute `strata-nemochonk`, `nc_unit_test`, any model, probe, or GPU binary. Do not change router, governor, services, live configs, other worktrees, commits, or push.
- The supervisor will handle the GPU lock and actual runs after independent review and router confirmation.

## Driver requirements

Implement `run_prefill_bracket.py` with five fresh-process arms in this order:

1. `ref_start`: `vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk`, expected SHA `035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4`.
2. `matched_pre`: candidate `<L3MS_ROOT>-wt/nemochonk-prefill-port/build-prefill-direct/strata-nemochonk`, current expected SHA `36abc9cf61a9de1c6da205e2a97f54f35af43ac75c1aecb2bfe9a836b56d0f5a`, direct pin unset.
3. `direct`: same candidate and environment as matched_pre plus only `NC_PREFILL_DIRECT_PIN=1`.
4. `matched_post`: identical to matched_pre.
5. `ref_end`: identical to ref_start.

Every arm:

- `--model <MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf --bench --pp 2048 --tg 1 --repeats 10 --ctx 2176 --chunk 128 --cuda-graph 0 --vram-reserve-gb 0.375 --cpu-threads 10 --promote 3 --expert-profile <arm_dir>/profile.eprof`
- No MTP/lookup flags. `NC_EPROF_SAVE` unset.
- Common env: `NC_RAW_MMAP_EXPERTS=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1 NC_DECODE_PCIE_FRAC=0`.
- Matched/direct additionally: `NC_PIN_EXPERTS_GB=8 NC_PIN_MODE=alloc NC_PIN_RAM_FLOOR_GB=8 STRATA_PCIE_COLD_PREFILL=1 NC_GPU_RAW_CONVERT=1 NC_HTTP_MISS_STATS=1`.
- Reference arms: `NC_HTTP_MISS_STATS` unset.
- Fresh private profile copy per arm from the frozen master. Record initial/final private hashes; require the master hash to remain unchanged. Never pass the master itself to an arm.

## Parsing and validation

- Capture stdout and stderr separately. Table rows are stdout; receipts are stderr.
- Actual marker regex: `^\[nc-bench-prefill\] pp_n=(\d+) rep=(\d+)$`, rep 0-based. Followed by one `[nc-miss-stats]` line and, only in direct, one `[nc-prefill-direct-stats]` line.
- Associate table rows positionally within the pp block: row r = rep r. Require exactly 10 rows. Discard reps 0 and 1; measure reps 2–9. Reference arms have no markers and use positional rows only.
- Report per-repeat pp_tps and median/min/max/spread for the eight measured repeats. Never use table VRAM Hit%/Promotes for prefill counters; those are decode-phase values.
- Candidate arms require exactly one correct marker per repeat and the expected receipt sequence. Missing/duplicate markers or rows invalidate the arm.
- Direct arm: nonzero `direct_experts` and `direct_bytes` in every measured repeat; `direct_experts + fallback_experts <= cpu_expert_misses`; no direct-launch FAILED receipt. Control arms: no direct-stats line anywhere.
- Record `cpu_expert_misses` for matched_pre/direct/matched_post and compute routing divergence. Pre-register a documented noise threshold before any run; do not tune it after seeing results. At 8 GiB, flag `direct_experts >= fallback_experts` for attribution investigation.
- Load receipts: verify requested 8.00 GiB arena with no `alloc mode clamped` line, expected 5/28 eligible layers, UVA identity, frac=0/cold mode=1 in direct ARMED receipt. Require MemAvailable >=16 GiB before an 8 GiB arena load and >=8 GiB at every sample. Abort on any clamp, RAM-floor violation, unexpected GPU client, binary/profile hash drift, or router active.
- Watch MemAvailable every 0.5 s and record before load, after load, minimum, and after arm. Record `/proc/<pid>/io read_bytes` and peak VRAM where practical. Use process-group cleanup with drain/timeout; no force-kill mid-batch unless the RAM guard fires.
- Acceptance output: direct median pp_tps must exceed both matched medians; matched pre/post drift must be within a pre-registered documented threshold; all counter/routing/profile/RAM checks green. Reference arms are drift context only. Write a clear invalid/inconclusive result rather than forcing pass/fail when evidence is insufficient.

## Tests and delivery

- Add synthetic fixtures for marker/receipt parsing, positional row association, warmup discard, missing/duplicate markers, direct-line presence/absence, conservation bounds, clamp detection, and control-drift calculations. Run only those CPU tests and a driver dry run that prints commands without starting binaries.
- Write `README.md` with exact commands, thresholds and rationale, required supervisor preflight, and output schema.
- Write `receipts/nemo-prefill-harness/result.md` with files, CPU test results, dry-run receipt, and explicit confirmation that no GPU/model binary ran.
