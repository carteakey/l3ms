> Sanitized archive of `.local/nemochonk-recovery/tasks/task-027.spec.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Seat nemocuda, wave 8: give the quality gate a candidate KLD path (CPU-only, no GPU)

Repo: <L3MS_ROOT>. Engine tree you may EDIT: a fresh worktree of your own (create it),
never <L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre while you work - a GPU gate run is
using the binary built from it. Nothing you do in this task may run on the GPU: the RTX 4070 is busy
with a serialized benchmark. Do all work by code reading, compilation, and algorithm reasoning.

## Why

`bench-models/nemochonk-kld.sh` (read it first, plus its header comment) currently CANNOT report KLD
for the candidate. It reports top-1 agreement only, because the engine's `--score-tokens/--score-out`
path emits window hashes (`<k> <position> 1 0 <argmax>`) instead of full-vocab distributions. The
gate therefore cannot be reported as a KLD pass, only a top-1 pass with a McNemar band. That is the
single blocker on promoting anything.

## Task

Design and implement, as a unified patch against the engine tree, one of these (pick the one you can
defend with the least new memory pressure, and say why in your report):

  A. add a full-vocab logits/probability dump to the teacher-forced scorer path, streamed per scored
     position (vocab is 262,144; 1,022 positions in the 2-chunk gate shape, 4,088 at 8 chunks, so
     fp16 rows are ~0.5 MiB each and can be appended sequentially to a file, no in-RAM matrix), or
  B. add a `--kl-base FILE` mode that reads llama.cpp's `--kl-divergence-base` file and computes the
     KLD incrementally on device or on host, never materialising the whole matrix.

Constraints:
  - exact, not approximated: same logits the argmax already comes from (find where the scorer reads
    them, e.g. nc_engine.cu `score:` path and nc_main.cpp's `--score-tokens` wiring);
  - opt-in and default-off, so no existing run changes;
  - no new VRAM allocation beyond a single position row;
  - must not perturb the argmax it already writes (`strata-c*.hashes`) or the token accounting.

## Deliverables

1. `/tmp/<WORK_DIR>/wave8/nemocuda-logits.patch` - applies with
   `git -C <your worktree> apply --check`, cites the source lines it changes;
2. `/tmp/<WORK_DIR>/wave8/nemocuda.md.result` - what you changed, the exact CLI shape the gate
   script would call, the file format, expected bytes/position, what you could NOT verify without the
   GPU, and how a 1-line diff of the emitted KLD against the reference floor should read;
3. the compile receipt (build command + tail of its output) in the same result file.

Reference numbers you are matching: `logs/results/nemochonk-kld-20261218-omni4pre8/ref-llama-f16.log`
(llama.cpp f16 PPL 4.7032 +/- 0.18798) and `ref-rerun-floor.log`.

