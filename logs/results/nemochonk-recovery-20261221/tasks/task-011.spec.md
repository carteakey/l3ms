> Sanitized archive of `.local/nemochonk-recovery/tasks/task-011.spec.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Seat nemoport, wave 8: stage the hybrid CPU+PCIe prefill arm (CPU-only, no GPU)

Repo: <L3MS_ROOT>. Do NOT touch `vendor/strata-nemochonk-ab/src-pre/` (a GPU gate run is
using the binary built from it) and never run anything on the GPU: the RTX 4070 is busy.

## Context

Prefill on this box is 237-247 t/s warm at chunk 512 (`logs/results/nemochonk-20261218/sweep/prefill-ab/README.md`,
all six measurements). Measurement 3 killed the all-or-nothing cold-expert PCIe->WMMA-TC lane (-66%).
The surviving idea is a SPLIT: send the busiest cold experts of each layer over PCIe to the tensor
cores while the CPU AVX2 pool computes the tail, so both lanes work at once, like Qwen3.8's
`STRATA_PREFILL_LEND_PCT=40`. You wrote a first cut of this in wave 7 (`NC_PREFILL_PCIE_FRAC`).

## Task

1. Find your wave-7 patch (check `/tmp/<WORK_DIR>/wave7/`, your own notes, and any
   `*.patch` in that tree) and rebase it onto the CURRENT `src-pre` as a standalone patch you own
   in a fresh worktree of your own (do not edit `src-pre`).
2. Make it exact and default-off, and follow the existing switch conventions in nc_engine.cu
   (`STRATA_PCIE_COLD_PREFILL`, `NC_DECODE_PCIE_FRAC` at nc_engine.cu:44, `nc_gdp_wy_min_t()`), including
   a one-line `[nc]` load receipt so the arm is identifiable in a log.
3. Compile it in your worktree and run `nc_unit_test` if the binary can build without the GPU being
   free (it can: it is a CPU build target). Report the tree diff sha.
4. Write the arms file for the next GPU window: chunk 512 and 2048, pp 512/2048, brackets
   `control, frac, control, frac`, `--repeats 3`, warm passes only, base env exactly as in
   `sweep/prefill-ab/ab-wy/run-wy.sh` plus `NC_CPU_THREADS_PREFILL=16`, and state which single number
   decides the verdict.

Deliverables: `/tmp/<WORK_DIR>/wave8/nemoport-prefill.patch`,
`nemoport-prefill-arms.txt`, `nemoport.result` (what changed, tree diff sha, unit-test receipt, the
exact run recipe, and what you expect the split to buy in t/s at chunk 512 given a 25 GB/s PCIe link
and a 17.7 GiB/s measured host stream).

