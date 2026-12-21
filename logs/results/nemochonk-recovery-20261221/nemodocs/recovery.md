> Sanitized archive of `.local/nemochonk-recovery/nemodocs/recovery.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 8 nemodocs: quality-gate record (recovered)

Task `task-014`, seat nemodocs. CPU-only: no GPU job, no model launch, no build, no commit, no push,
no serving change. Nothing written to `/tmp`. Existing uncommitted l3ms and carteakey.dev edits untouched.

## Files written

| Path | Bytes | Role |
|---|---:|---|
| `logs/results/nemochonk-kld-20261218-omni4pre8/README.md` | 12,896 B, 179 lines | permanent 8-chunk gate record (TUI quality row target) |
| `logs/results/nemochonk-kld-20261218-omni4pre/README.md` | 12,009 B, 167 lines | permanent 2-chunk ladder record |
| `.local/nemochonk-recovery/nemodocs/recovery.md` | 11,085 B, 177 lines | this file: report, provenance, open items |

Both READMEs were rewritten in place from the archived artifacts, not stubs: each replaces the older
auto-written file at the same path. No other repository file was modified.

`/tmp/<WORK_DIR>` no longer exists, so the wave-8 deliverable path in the original spec is
unreachable. Per the supervisor recovery note, the report lives here and the deliverables live in the repo.

## Content against the spec

1. Harness identity: model file and byte size, arch, corpus and sha, reference binary and sha, chunks,
   `n_ctx`, scored positions, candidate env and args, profile file and launch hash, gate script and compare
   tool hashes, candidate source hashes and dirty diff, placement. Both READMEs.
2. Rows: label, top-1, positions, mean reference probability of the pick, picks outside reference top-5,
   mean KLD, gap to floor, plus the reference/floor row. 5 rows in the 2-chunk ladder, 1 in the 8-chunk run.
3. Paired McNemar: A vs B, A vs rawconv0, B vs rawconv0, default vs A (frozen profile), default vs B,
   default vs rawconv0, as `b`/`c` counts with exact p and chi-square-cc p, and A vs omni4pre8 as the formal
   cross-shape refusal (rc=1).
4. What is not proven: no candidate KLD (top-1 gate), no paired comparison against the reference floor, MTP
   never scored, no formal pass threshold, profile write-back drift, script changed between shapes.
5. How to re-run: copy-pasteable block with `CAND_SRC`, `CAND_BIN`, `LABEL`, `CAND_ENV`, `CAND_ARGS`, the
   frozen-profile rule and the `REUSE_FLOOR`/`PAIRED_WITH` pairing, citing
   `logs/results/nemochonk-20261218/sweep/prefill-ab/README.md:212`.

The 8-chunk run was complete before this task started (8 `strata-c*.hashes`, 8 rows worth of positions), so
nothing is marked `pending`.

## Every number in the READMEs, with its source

Recomputed values come from my own scripts over the committed evidence; tool values come from
`bench-models/qwen4-strata-kld.py mcnemar`. `kld.jsonl` holds one JSON row per directory, so every row value
is `kld.jsonl:1`.

### Rows

| Number | Value | Source |
|---|---|---|
| `omni4pre` top-1 | 0.92661448 / 947 correct of 1,022 | `logs/results/nemochonk-kld-20261218-omni4pre/kld.jsonl:1` (`top1_agree`, `positions_top1`) |
| `omni4pre` p_ref of pick | 0.73185289 | same file (`p_ref_of_pick_mean`) |
| `omni4pre` outside ref top-5 | 0.48923679% | same file (`pick_outside_ref_top5`) |
| A top-1 | 0.93835616 / 959 of 1,022 | `.../nemochonk-kld-20261218-omni4pre-A/kld.jsonl:1` |
| A p_ref of pick | 0.73224167 | same |
| A outside ref top-5 | 0.88062622% | same |
| B top-1 | 0.93346380 / 954 of 1,022 | `.../nemochonk-kld-20261218-omni4pre-B/kld.jsonl:1` |
| B p_ref of pick | 0.73195730 | same |
| B outside ref top-5 | 0.58708415% | same |
| rawconv0 top-1 | 0.93346380 / 954 of 1,022 | `.../nemochonk-kld-20261218-omni4pre-rawconv0/kld.jsonl:1` |
| rawconv0 p_ref of pick | 0.73194915 | same |
| rawconv0 outside ref top-5 | 0.88062622% | same |
| omni4pre8 top-1 | 0.91609589 / 3,745 of 4,088 | `.../nemochonk-kld-20261218-omni4pre8/kld.jsonl:1` |
| omni4pre8 p_ref of pick | 0.70505213 | same |
| omni4pre8 outside ref top-5 | 0.58708415% | same |
| 2-chunk floor | 1.0 (100.000%) | `...-omni4pre/kld.jsonl:1` `floor`; `.../ref-rerun-floor.log:50` `Same top p: 100.000 ± 0.000 %` |
| 8-chunk floor | 0.99976 (99.976%) | `...-omni4pre8/kld.jsonl:1` `floor`; `.../ref-rerun-floor.log:56` `Same top p: 99.976 ± 0.024 %` |
| Reference mean KLD, 2 chunks | -0.000000 | `...-omni4pre/ref-rerun-floor.log:21` |
| Reference mean KLD, 8 chunks | -0.000000 | `...-omni4pre8/ref-rerun-floor.log:27` |
| Reference PPL, 2 chunks | 3.8409 +/- 0.28146 | `...-omni4pre/ref-llama-f16.log:11` |
| Reference PPL, 8 chunks | 4.7032 +/- 0.18798 | `...-omni4pre8/ref-llama-f16.log:11` |
| Token digest, 2 chunks | `934f0b754f0e50f9` | all four 2-chunk `kld.jsonl:1` (`tokens_sha256_16`) |
| Token digest, 8 chunks | `504e18d090a25570` | `...-omni4pre8/kld.jsonl:1` |
| Model bytes | 31,282,506,496 (shard 1) | `.../harness.txt:11`; shard 2 22,100,037,408 at `logs/results/nemochonk-20261218/THEORY.md:8` |
| Params | 95.192 B, 1,048 tensors | `logs/results/nemochonk-20261218/THEORY.md:3` |

### Standard errors and gaps (my arithmetic on the rows above)

`SE = sqrt(p(1-p)/n)`; gap = floor minus top-1.

| Row | SE | Gap to floor |
|---|---:|---:|
| `omni4pre` | 0.815698 pp | 7.338552 pp |
| A | 0.752321 pp | 6.164384 pp |
| B | 0.779565 pp | 6.653620 pp |
| rawconv0 | 0.779565 pp | 6.653620 pp |
| omni4pre8 | 0.433617 pp | 8.366411 pp |

### Per-chunk top-1 for omni4pre8 (511 scored positions per chunk)

`97.26, 88.45, 88.45, 96.28, 88.06, 88.06, 97.46, 88.85` percent, i.e. 497, 452, 452, 492, 450, 450, 498,
454 correct, total 3,745. Source: `positions_top1` slice `[i*511:(i+1)*511]` in
`...-omni4pre8/kld.jsonl:1`; the 511-per-chunk shape is in `...-omni4pre8/tokens.txt:1` and
`...-omni4pre8/strata-c0.log:14` (`score: 511 positions (512..1022)`).

First two chunks 949/1022 = 92.857143%; last six 2,796/3,066 = 91.193738%; difference -1.663405 pp.

First-two-chunk bit differences from the 2-chunk arms: A 34, B 39, rawconv0 43, `omni4pre` 46 positions.

### Paired McNemar

Reproduced both by `bench-models/qwen4-strata-kld.py mcnemar` and by an independent counter over
`positions_top1`.

| Pair | b | c | total | exact p | chi-square cc p |
|---|---:|---:|---:|---:|---:|
| A vs B | 18 | 13 | 31 | 0.473130 | 0.472498 |
| A vs rawconv0 | 20 | 15 | 35 | 0.499560 | 0.498962 |
| B vs rawconv0 | 18 | 18 | 36 | 1.000000 | 0.867632 |
| omni4pre (default) vs A | 12 | 24 | 36 | 0.065245 | 0.066753 |
| omni4pre vs B | 17 | 24 | 41 | 0.348889 | 0.348737 |
| omni4pre vs rawconv0 | 16 | 23 | 39 | 0.336784 | 0.336668 |
| A vs omni4pre8 | refused | refused | n/a | rc=1 | n/a |

`A vs omni4pre8` refusal text: `position counts differ: 1022 vs 4088`. Bonferroni threshold quoted for six
tests: `0.05/6 = 0.008333`.

### Harness identity

| Number | Value | Source |
|---|---|---|
| Gate script hash | `d0a3559338c389da` (2-chunk arms), `9319c473d50162b0` (8-chunk) | `.../harness.txt:5` and `...-omni4pre8/harness.txt:5` |
| Compare tool hash | `49e1fd38d5eea79e` | `.../harness.txt:6` |
| Reference binary hash | `e09e89f3d40623d8` | `.../harness.txt:7` |
| Candidate binary hash | `035dbdf0aa47933b` | `.../harness.txt:8` |
| chunks / n_ctx | `2 n_ctx: 1024` and `8 n_ctx: 1024` | `.../harness.txt:9`, `...-omni4pre8/harness.txt:9` |
| Corpus hash | `d37db21bfd3a0f56` | `.../harness.txt:12` |
| Reference args | `llama-perplexity --kl-divergence-base` | `bench-models/nemochonk-kld.sh:9-12` |
| Candidate env | the five `NC_*` switches | `.../harness.txt:15`, `...-omni4pre8/harness.txt:15` |
| Candidate args | `--ctx 2048 --vram-reserve-gb 0.375 --cpu-threads 10 --cuda-graph 1 --expert-profile <copy> --promote 3` | `.../harness.txt:14`, `...-omni4pre8/harness.txt:14` |
| Launch profile hash | `d9bde5dd77213ca7` in all five arms | `.../harness.txt:27`, `...-A/harness.txt:27`, `...-B/harness.txt:27`, `...-rawconv0/harness.txt:27`, `...-omni4pre8/harness.txt:27` |
| Source hashes | `db07627b331fcabc`, `dfab04eec0f80a25`, `34aa3272a02ae612` | `.../harness.txt:16-18` |
| Dirty diff | `5ffaa30a5116e465`, 10 files | `...-omni4pre8/harness.txt:25-26` |
| Candidate git HEAD | `545158e5bb1efe057a134a6117883744731b8b47` | `.../harness.txt:23` |
| Placement, 8 chunks | 2,072 of 14,336 experts (14.5%), dense 4.56 GiB, K/V 0.12 GiB, load 4.89 s, PCIe 24.7 GB/s, `MTP=0` | `...-omni4pre8/strata-c0.log:7-11` |
| Placement, 2 chunks | 2,072 of 14,336 (14.5%), load 10.35 s, PCIe 24.7 GB/s, `MTP=0` | `...-omni4pre/strata-c0.log:7-11` |
| Profile write-back | `eprof: flushed 28 x 512 hit counts` | `...-omni4pre8/strata-c0.log:15`; `...-omni4pre/strata-c0.log:15` (to the master path) |

### Current profile hashes (measured now, `sha256sum | cut -c1-16`)

| File | Hash |
|---|---|
| `logs/results/nemochonk-20261218/nemochonk-calibrated.eprof` | `514a096453add719` |
| `logs/results/nemochonk-20261218/nemochonk-calibrated-20261218-postwy.eprof` | `d9bde5dd77213ca7` |
| `<DEV_ROOT>/kld-tmp/nemochonk/eprof-arm.eprof` | `b0daf1381047abff` |
| `<DEV_ROOT>/kld-tmp/nemochonk/eprof-arm8.eprof` | `18c15724b26c7098` |

All four are 114,704 bytes.

## Cross-checks performed

- `python3 summarize`-style recompute of every row from `positions_top1`: top-1, correct counts and mean
  reference probability all match the row fields to 6 decimals.
- `python3 bench-models/qwen4-strata-kld.py mcnemar` on A/B: `discordant_b 18`, `discordant_c 13`,
  `mcnemar_p_exact 0.47312965989112854`, `mcnemar_p_chi2_cc 0.4724976140006885`, rc=0. On A/omni4pre8:
  `position counts differ: 1022 vs 4088`, rc=1.
- Independent permutation-free exact McNemar over `positions_top1` reproduces all six p values.
- Non-ASCII bytes in both READMEs: 0 (no em dashes, no math arrows). Table column counts consistent in all
  8 table blocks across the two files.

## Corrections carried over from the archived nemo-review report

`.local/nemochonk-recovery/tasks/task-020.result.md` (wave-8 `nemo-review`, verdict "overstated /
no promotion") was applied in full. The earlier row READMEs claimed a 100.0% floor on the 8-chunk row, said
the pair to run was a floor comparison, and (in the handoff and commit prose it repeated) treated the drop as
later-chunk difficulty rather than the engine. Both READMEs now state 99.976%, state that the retrospective
pairs are candidate-versus-candidate and are not floor evidence, and report the 92.857143% / 91.193738%
split with the formal cross-shape refusal instead of a causal story.

## Open items for the supervisor

1. Candidate full-vocab logits path is still the blocker for a real KLD gate. This row can never become a
   candidate-KLD pass without it (`bench-models/nemochonk-kld.sh:18-21`).
2. A paired candidate-versus-reference-floor comparison still does not exist. It needs per-position reference
   decisions alongside the candidate bits, not more candidate-versus-candidate pairs.
3. The default-vs-frozen 1.174168 pp difference (exact p 0.065245) has no established cause. A same-config
   8-chunk repeat of the control before any ladder would settle whether run state alone explains it.
4. `omni4pre` rewrote `nemochonk-calibrated.eprof` in place. Freeze a dated master, keep the per-arm copy
   behaviour the current script now enforces, and record initial plus final hashes per arm.
