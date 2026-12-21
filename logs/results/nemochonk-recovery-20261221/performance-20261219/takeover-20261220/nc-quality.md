> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/nc-quality.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Implement exact-hash teacher-forced gates for the prefill bracket (CPU only)

Seat: `nc-quality`  
Deliverable directory: `.local/nemochonk-recovery/performance-20261219/harness/prefill_bench/`

## Authority

Implement the quality-gate portion of `review/prefill-bench-final-static.md` using the existing isolated `harness/teacher_forced.py` and `run_bracket.py` as reference. Do not change the live KLD scripts or serving configs.

## Scope

- Write only under `harness/prefill_bench/` and `receipts/nemo-prefill-quality/`.
- CPU-only code, synthetic comparison fixtures, and dry runs. Do not execute any engine, model, unit binary, probe, or GPU job. No router/governor/service/live-config/commit/push changes.
- Coordinate through the shared directory naming with the bracket harness worker; do not overwrite its files. Use `teacher_forced_prefill.py` and `quality_fixtures/` for your files.

## Required gates

Implement `teacher_forced_prefill.py` with two phases:

1. `default`: src-pre reference A, candidate default-off, src-pre reference B. Use the exact reference SHA `035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4` and candidate SHA `36abc9cf61a9de1c6da205e2a97f54f35af43ac75c1aecb2bfe9a836b56d0f5a` at preflight. Candidate default-off uses the common bracket env but no arena/direct pin: `NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1 NC_DECODE_PCIE_FRAC=0`.
2. `mechanism`: matched_pre, direct, matched_post using the exact bracket environments from `review/prefill-bench-final-static.md`: 8 GiB alloc arena, cold prefill=1, GPU raw convert=1, frac=0, miss stats=1; direct adds only `NC_PREFILL_DIRECT_PIN=1`.

Every arm:

- Use the existing combined 2,048 teacher-forced token IDs from `<DEV_ROOT>/kld-tmp/nemochonk/tok/chunk0.tok` and `chunk1.tok`, verifying exactly 2,048 IDs and recording their hash.
- Command shape follows the existing scorer but uses `--ctx 2176 --chunk 128 --cuda-graph 0 --vram-reserve-gb 0.375 --cpu-threads 10 --promote 3 --expert-profile <private-arm-copy> --score-tokens <combined> --score-out <arm>/top1.hashes`.
- No MTP flags and `NC_EPROF_SAVE` unset. Fresh private profile per arm; master hash must remain unchanged.
- RAM watchdog >=8 GiB, before/after/min receipts, process-group cleanup, exact binary/profile hashes, and no clamp for 8 GiB arena arms (require MemAvailable >=16 GiB at load).
- Require 1,023 scored positions per arm as in the existing harness, identical position sets, and record any direct-launch FAILED receipt as invalid.

## Comparisons

- Default phase: reference-repeat noise floor and candidate-off versus both references, using the existing binomial/noise-allowance method. Bind the pass receipt to the exact candidate binary SHA.
- Mechanism phase: matched_pre versus matched_post control floor and direct versus both matched controls. Pre-register and document the noise allowance; do not tune it after seeing results. Direct must be within the allowance to pass.
- Write machine-readable receipts with arm env/cmd, binary/profile/token hashes, RAM, scored counts, discordances, allowance, and pass/fail. A missing receipt or hash mismatch must make the bracket driver refuse to start.

## Tests and delivery

- Add synthetic fixtures for position-set mismatch, noise-floor/allowance math, exact candidate-hash binding, and mechanism control/direct comparisons. Run CPU tests and dry runs only.
- Write `receipts/nemo-prefill-quality/result.md` with files, test results, exact supervisor commands, and explicit confirmation that no GPU/model binary ran.
- Do not claim top-1/KLD results; no scorer has run. Candidate KLD remains unmeasured.
Read .local/nemochonk-recovery/performance-20261219/takeover-20261220/SUPERVISOR-HANDOFF.md first. No commits, services or GPU. Report via orcherd done with result file.
