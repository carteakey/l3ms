> Sanitized archive of `.local/nemochonk-recovery/tasks/task-014.spec.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Seat nemodocs, wave 8: write the quality-gate record (CPU-only, no GPU)

Repo: <L3MS_ROOT>. Never launch a model; the RTX 4070 is busy with a serialized
benchmark. Everything you need is already on disk.

## Task

Write `logs/results/nemochonk-kld-20261218-omni4pre8/README.md` (and, if the directory exists, the
same for `-omni4pre/`) as the permanent record the TUI quality row points at. Read first:
  - `bench-models/nemochonk-kld.sh` header (what the gate can and cannot prove),
  - `logs/results/qwen4-kld-20261209/README.md` (the shape the Qwen4 gate used, for consistency of
    vocabulary and section order),
  - every `kld.jsonl`, `harness.txt`, `tokens.txt`, `ref-llama-f16.log`, `ref-rerun-floor.log` and
    `strata-c*.log` in those directories.

Required content:
  1. harness identity: model file + byte size, corpus + sha, reference binary and sha, chunks, n_ctx,
     scored positions, the exact candidate env and args, the profile file used;
  2. the rows: label, top-1 agreement, positions, mean reference probability of the pick, fraction of
     picks outside the reference top-5, and the reference/floor row;
  3. the paired McNemar table (A vs B = same-config noise band, A vs rawconv0, and the frozen-profile
     vs default-profile comparison), as counts of discordant positions with p, not as percentages only;
  4. an explicit statement of what is NOT proven: no candidate KLD exists (no full-vocab logits path),
     so this is a top-1 gate; MTP is not scored by the teacher-forced path at all;
  5. a short "how to re-run" block with the copy-pasteable command including CAND_SRC/CAND_BIN/LABEL
     and the frozen-profile rule (every arm rewrites the `--expert-profile` it is given, so copy a
     master per arm; see Measurement 7's gotcha in `sweep/prefill-ab/README.md`).

Style: terse, numbers first, no em dashes anywhere (house rule), no marketing adjectives, and never
claim a pass the data does not support. If the 8-chunk run is still producing rows when you start,
write the file from what exists and mark the 8-chunk section `pending` rather than guessing.

Deliverable: that README, plus `/tmp/<WORK_DIR>/wave8/nemodocs.result` listing the files you
wrote and every number you copied, with the file and line it came from.

