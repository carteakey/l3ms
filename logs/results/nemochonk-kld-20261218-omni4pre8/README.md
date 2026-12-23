# NemoChonk Nano MXFP4 + OMNI-V4 quality gate, 8 chunks (2026-12-18)

Top-1 gate only. No candidate KLD exists. Not a promotion verdict.

Same weights, same token ids, teacher-forced on both sides. Candidate: Strata native `nemochonk` from
`vendor/strata-nemochonk-ab` at PR `545158e5b` plus the local spill patch. Reference: llama.cpp
`vendor/llama.cpp-master-next` at `e5d71b589`, f16 K/V, `llama-perplexity --kl-divergence-base`.

Rows: `kld.jsonl` (one row per arm; read by `src/quality_results.rs`), per-chunk raw argmaxes in
`strata-c0.hashes` .. `strata-c7.hashes`.

## 1. Harness identity

| Field | Value | Source |
|---|---|---|
| Model | `/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf`, 31,282,506,496 B (shard 1 of 2; shard 2 is 22,100,037,408 B) | `harness.txt` `model:`; `logs/results/nemochonk-20261218/THEORY.md:7-8` |
| Arch | `nemochonk`, `MXFP4_MOE` experts, 95.192 B parameters, 1,048 tensors | `logs/results/nemochonk-20261218/THEORY.md:3` |
| Corpus | `logs/results/qwen4-kld-20261209/corpus.txt`, sha256_16 `d37db21bfd3a0f56` | `harness.txt` `corpus:` |
| Chunks | 8 | `harness.txt` `chunks: 8`; `tokens.txt` |
| `n_ctx` | 1,024 | `tokens.txt` `n_ctx=1024` |
| Scored positions | 511 per chunk, positions 512..1022, 4,088 total | `tokens.txt` `scored/chunk=511`; `strata-c0.log` `score: 511 positions (512..1022)` |
| Token ids | sha256_16 `504e18d090a25570`, written by the reference and read back | `kld.jsonl` `tokens_sha256_16`; `ref-llama-f16.log` `saving all logits to .../ref-nemo-f16.kld` |
| Reference binary | `vendor/llama.cpp-master-next/build/bin/llama-perplexity`, sha256_16 `e09e89f3d40623d8` | `harness.txt` `reference_bin:` |
| Reference PPL | 4.7032 +/- 0.18798 over 8 chunks | `ref-llama-f16.log` |
| Candidate binary | `vendor/strata-nemochonk-ab/build-v3/strata-nemochonk`, sha256_16 `035dbdf0aa47933b` | `harness.txt` |
| Candidate source | `vendor/strata-nemochonk-ab/src-pre`, `nc_engine.cu` `db07627b331fcabc`, `nc_main.cpp` `dfab04eec0f80a25`, `nc_cpu_mxfp4_avx2.cpp` `34aa3272a02ae612` | `harness.txt` `src_sha256_16` |
| Candidate git | HEAD `545158e5bb1efe057a134a6117883744731b8b47`, dirty, 10 files, diff sha256_16 `5ffaa30a5116e465` | `harness.txt` |
| Spill patch | `logs/results/nemochonk-20261218/strata-spill.patch`, sha256_16 `c9bce2afef743d10` | `harness.txt` `patch_sha256_16` |
| Candidate env | `NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1` | `harness.txt` `cand_env:` |
| Candidate args | `--ctx 2048 --vram-reserve-gb 0.375 --cpu-threads 10 --cuda-graph 1 --expert-profile /mnt/dev/kld-tmp/nemochonk/eprof-arm8.eprof --promote 3` | `harness.txt` `cand_args:` |
| Scored profile | working copy `eprof-arm8.eprof`, launch sha256_16 `d9bde5dd77213ca7` | `harness.txt` `expert_profile` |
| Gate script | `bench-models/nemochonk-kld.sh`, sha256_16 `9319c473d50162b0` | `harness.txt` |
| Compare tool | `bench-models/qwen4-strata-kld.py`, sha256_16 `49e1fd38d5eea79e` | `harness.txt` |
| Placement | GPU experts 2,072 of 14,336 (14.5%), dense 4.56 GiB, K/V plus scratch 0.12 GiB, load 4.89 s, PCIe H2D probe 24.7 GB/s, `MTP=0` | `strata-c0.log` |

## 2. Rows

| Arm | Top-1 agree | Positions | Mean reference probability of the pick | Picks outside reference top 5 | Mean KLD | Gap to floor |
|---|---:|---:|---:|---:|---:|---:|
| llama.cpp f16, reference rerun (noise floor) | 99.976% | 4,088 | not recorded | not recorded | -0.000000 | 0 (self) |
| **omni4pre8** (OMNI-V4 champion, raw-mmap experts) | **91.609589%** | 4,088 | 0.705052 | 0.587084% | not available | 8.366411 pp |

Floor row comes from `ref-rerun-floor.log`: `Same top p: 99.976 +/- 0.024 %`, `Mean KLD: -0.000000 +/- 0.000000`,
and is stored as `floor: 0.99976` in `kld.jsonl`. The floor is a rerun of the reference against its own base,
so it is 99.976%, not 100.0%.

One-sample binomial standard error at 4,088 positions and p = 0.91610 is 0.433617 pp, so on this row alone a
gap smaller than about twice that is noise. That is the weakest statement available and it is not a paired
comparison against the floor.

### Per chunk

| Chunk | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Top-1 agree | 97.26% | 88.45% | 88.45% | 96.28% | 88.06% | 88.06% | 97.46% | 88.85% |
| Correct / 511 | 497 | 452 | 452 | 492 | 450 | 450 | 498 | 454 |

First two chunks: 949/1022 = 92.857143%. Last six chunks: 2796/3066 = 91.193738%. Descriptive difference
-1.663405 pp. Later chunks are lower on average but not uniformly harder: chunks 3 and 6 are high.

These first-two-chunk bits differ from the 2-chunk arms at 34 positions (A), 39 (B), 43 (rawconv0) and 46
(default). That is an array comparison for orientation only. The formal tool refuses the pair (section 3),
the row-level token digests differ (`504e18d090a25570` against `934f0b754f0e50f9`), and the 2-chunk rows carry
no per-chunk digests. **Therefore 92.857143% on the first two chunks is not a repeat of A's 93.835616%, and
this row does not confirm the 2-chunk screen.** Nor is the drop attributable to later-chunk difficulty rather
than the engine: the two shapes have no paired evidence.

## 3. Paired McNemar

All pairs are candidate against candidate over identical token ids and the same reference base. `b` = A
correct and B wrong, `c` = A wrong and B correct. Both the exact binomial p and the chi-square with
continuity correction are listed; `qwen4-strata-kld.py mcnemar` reports the exact p as `mcnemar_p` when
discordant pairs are few.

| Comparison | b | c | Discordant total | Exact p | Chi-square cc p | Reading |
|---|---:|---:|---:|---:|---:|---|
| A vs B (same config, repeat) | 18 | 13 | 31 | 0.473130 | 0.472498 | one observed repeat scatter of 31/1022; not a band |
| A vs rawconv0 | 20 | 15 | 35 | 0.499560 | 0.498962 | converter off changes 35 positions, no net direction detected |
| B vs rawconv0 | 18 | 18 | 36 | 1.000000 | 0.867632 | perfectly split |
| Default profile vs A (frozen copy) | 12 | 24 | 36 | 0.065245 | 0.066753 | 1.174168 pp lower for default; cause undetermined |
| Default profile vs B | 17 | 24 | 41 | 0.348889 | 0.348737 | not significant |
| Default profile vs rawconv0 | 16 | 23 | 39 | 0.336784 | 0.336668 | not significant |
| A vs omni4pre8 | refused | refused | n/a | rc=1 | n/a | cross-shape: 1022 against 4088 positions, different token digest |
| B vs omni4pre8 | n/a | n/a | n/a | not run | n/a | `tokens_sha256_16` differs at row level |
| rawconv0 vs omni4pre8 | n/a | n/a | n/a | not run | n/a | same refusal reason |
| omni4pre vs omni4pre8 | n/a | n/a | n/a | not run | n/a | same refusal reason |

Notes:

- The 31 discordant positions in A vs B are one same-config observation. A/rawconv0 has 35 and B/rawconv0 has
  36, so 31/1022 is not a validated same-config band and must not be used as an equivalence bound.
- The "converter changes no decision" reading is refuted: turning `NC_GPU_RAW_CONVERT` off moves 35 (A) and
  36 (B) positions. No net direction was detected, which is not the same as equivalence.
- The frozen-profile arm (A, working copy `/mnt/dev/kld-tmp/nemochonk/eprof-arm.eprof`) and the default-profile
  arm (`omni4pre`, master `logs/results/nemochonk-20261218/nemochonk-calibrated.eprof`) started from the same
  bytes: both harnesses record launch sha256_16 `d9bde5dd77213ca7`, and so do B, rawconv0 and omni4pre8.
  Their engine build, source hashes, dirty diff, env and token digest are identical too. The 1.174168 pp
  difference is therefore **not** explained by initial profile drift; the cause is undetermined and run state
  is a candidate explanation.
- Six pair tests are reported, so a single p of 0.0652 would not survive a Bonferroni threshold of
  0.05/6 = 0.00833. "All differences are noise" is also too strong a claim from six retrospective pairs.
- The retrospective pairs above are candidate-versus-candidate. They do not supply the missing
  candidate-versus-reference-floor pairing and must not be relabelled as floor evidence or as a passed gate.

## 4. What is not proven

1. **No candidate KLD.** The engine exposes no full-vocab logits dump on a path that survives batching, so
   `metric` is `top1-only (window hashes)` for the candidate and mean KLD exists only for the reference and
   the floor. This gate must never be reported as a candidate-KLD pass; the repository quality policy
   requires candidate KLD and that needs a logits path first.
2. **No paired comparison against the reference floor.** The rows are unpaired against the floor, so the
   8.366411 pp gap has no interval beyond the one-sample binomial above.
3. **MTP is not scored at all.** The scorer calls `forward_tokens` directly and never runs the speculative
   step (`nc_main.cpp:825,835` against `step_mtp_greedy` at `:477,925,1076`), so attaching the head would test
   loading and placement only, never draft acceptance or rollback. These rows ran `MTP=0` (`strata-c0.log`).
4. **Not a pass and not a fail.** No formal numeric threshold exists in the row or the script. The gate status
   is: top-1 only, unpaired, no candidate KLD, no promotion verdict.
5. **No exchangeability guarantee across arms.** Every arm rewrites the profile it is given
   (`strata-c0.log`: `eprof: flushed 28 x 512 hit counts`), so the archived working copies have since drifted:
   `eprof-arm.eprof` is now `b0daf1381047abff` and `eprof-arm8.eprof` is now `18c15724b26c7098`, while the
   frozen snapshot `nemochonk-calibrated-20261218-postwy.eprof` still has `d9bde5dd77213ca7` and the live
   master is `514a096453add719`. Initial exchangeability holds from the recorded launch hashes; final state
   does not.
6. **Script changed between shapes.** `omni4pre` and the A/B/rawconv0 arms ran gate script
   `d0a3559338c389da` at repo `07065ef` / `f4307b0`; this row ran `9319c473d50162b0`. A cross-shape
   comparison would also be a cross-script comparison.
7. **`tokens.txt` has no per-chunk digests.** It records `n_ctx=1024 n_vocab=262144 n_chunk=8
   scored/chunk=511` only. Per-chunk tokens live in the scratch dir, not in this directory.

## 5. How to re-run

Router stopped, exclusive GPU handoff, `free -m` available above 12 GB, `governor=performance`.

```bash
cd /home/kchauhan/repos/l3ms
D=logs/results/nemochonk-kld-$(date +%Y%m%d)-omni4pre8
CAND_SRC=$PWD/vendor/strata-nemochonk-ab/src-pre \
CAND_BIN=$PWD/vendor/strata-nemochonk-ab/build-v3/strata-nemochonk \
LABEL=omni4pre8 \
CAND_ENV='NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1' \
CAND_ARGS='--ctx 2048 --vram-reserve-gb 0.375 --cpu-threads 10 --cuda-graph 1 --expert-profile '"$D"'/eprof-frozen.eprof --promote 3' \
  bash bench-models/nemochonk-kld.sh 8
```

Frozen-profile rule: `cp logs/results/nemochonk-20261218/nemochonk-calibrated-20261218-postwy.eprof
$D/eprof-frozen.eprof` first, and give every arm its own copy. Each invocation rewrites the
`--expert-profile` it is handed, so one master shared by a ladder is silently re-calibrated by the arm
before it and no two arms then score with the same bytes (see Measurement 7's gotcha in
`logs/results/nemochonk-20261218/sweep/prefill-ab/README.md:212`). The current gate script copies the
profile into its own directory as `eprof-scored.eprof` and verifies the copy matches; `EPROF_INPLACE=1`
restores the unsafe behaviour.

Other arms, from the script header: one-switch-off arms are whole-variable replacements, and later arms take
`REUSE_FLOOR=<control D>` plus `PAIRED_WITH=<control D>` so the row carries `discordant_b`/`discordant_c`:

```bash
LABEL=rawconv0 CAND_ENV='NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1 NC_GPU_RAW_CONVERT=0' \
REUSE_FLOOR=logs/results/nemochonk-kld-20261218-omni4pre PAIRED_WITH=logs/results/nemochonk-kld-20261218-omni4pre \
  bash bench-models/nemochonk-kld.sh 2
```

Recompute the pairs in this file with the committed tool:

```bash
python3 bench-models/qwen4-strata-kld.py mcnemar logs/results/nemochonk-kld-20261218-omni4pre-A/kld.jsonl \
  logs/results/nemochonk-kld-20261218-omni4pre-B/kld.jsonl
```

The 8-chunk confirmation needs its own reference base (`CHUNKS=8` shares no floor with the 2-chunk shape);
a later 8-chunk arm passes `REUSE_FLOOR` only from an 8-chunk control.

## 6. Provenance

Written 2026-12-18 from the archived artifacts in this directory plus the 2-chunk ladder in
`../nemochonk-kld-20261218-omni4pre/` and the review at
`.local/nemochonk-recovery/tasks/task-6cfd98aeff87.result.md`. Every number above was recomputed from
`kld.jsonl`, `harness.txt`, `ref-llama-f16.log`, `ref-rerun-floor.log` and `strata-c*.log`; the McNemar
counts and exact p values were regenerated with `bench-models/qwen4-strata-kld.py mcnemar` (rc=0 for the
same-shape pairs, rc=1 `position counts differ: 1022 vs 4088` for the cross-shape pair).
