# NemoChonk Nano MXFP4 + OMNI-V4 quality gate, 2-chunk ladder (2026-12-18)

Top-1 gate only. No candidate KLD exists. Not a promotion verdict. 2-chunk screen, not a confirmation;
the 8-chunk row lives in `../nemochonk-kld-20261218-omni4pre8/`.

Same weights, same token ids, teacher-forced on both sides. Candidate: Strata native `nemochonk` from
`vendor/strata-nemochonk-ab` at PR `545158e5b` plus the local spill patch. Reference: llama.cpp
`vendor/llama.cpp-master-next` at `e5d71b589`, f16 K/V, `llama-perplexity --kl-divergence-base`.

Rows: one `kld.jsonl` per arm in this directory and in `-A`, `-B`, `-rawconv0`; per-chunk raw argmaxes in
`strata-c0.hashes`, `strata-c1.hashes` and the same pair in each sibling directory.

## 1. Harness identity

| Field | Value | Source |
|---|---|---|
| Model | `/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf`, 31,282,506,496 B (shard 1 of 2; shard 2 is 22,100,037,408 B) | `harness.txt` `model:`; `logs/results/nemochonk-20261218/THEORY.md:7-8` |
| Arch | `nemochonk`, `MXFP4_MOE` experts, 95.192 B parameters, 1,048 tensors | `logs/results/nemochonk-20261218/THEORY.md:3` |
| Corpus | `logs/results/qwen4-kld-20261209/corpus.txt`, sha256_16 `d37db21bfd3a0f56` | `harness.txt` `corpus:` |
| Chunks | 2 | `harness.txt` `chunks: 2`; `tokens.txt` |
| `n_ctx` | 1,024 | `tokens.txt` `n_ctx=1024` |
| Scored positions | 511 per chunk, positions 512..1022, 1,022 total | `tokens.txt` `scored/chunk=511`; `strata-c0.log` `score: 511 positions (512..1022)` |
| Token ids | sha256_16 `934f0b754f0e50f9`, shared by all four 2-chunk arms | `kld.jsonl` `tokens_sha256_16` |
| Reference binary | `vendor/llama.cpp-master-next/build/bin/llama-perplexity`, sha256_16 `e09e89f3d40623d8` | `harness.txt` `reference_bin:` |
| Reference PPL | 3.8409 +/- 0.28146 over 2 chunks | `ref-llama-f16.log` |
| Candidate binary | `vendor/strata-nemochonk-ab/build-v3/strata-nemochonk`, sha256_16 `035dbdf0aa47933b` | `harness.txt` |
| Candidate source | `vendor/strata-nemochonk-ab/src-pre`, `nc_engine.cu` `db07627b331fcabc`, `nc_main.cpp` `dfab04eec0f80a25`, `nc_cpu_mxfp4_avx2.cpp` `34aa3272a02ae612` | `harness.txt` `src_sha256_16` |
| Candidate git | HEAD `545158e5bb1efe057a134a6117883744731b8b47`, dirty | `harness.txt` |
| Spill patch | `logs/results/nemochonk-20261218/strata-spill.patch`, sha256_16 `c9bce2afef743d10` | `harness.txt` |
| Base env (all arms) | `NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1` | `harness.txt` `cand_env:` |
| Base args (all arms) | `--ctx 2048 --vram-reserve-gb 0.375 --cpu-threads 10 --cuda-graph 1 --expert-profile <path> --promote 3` | `harness.txt` `cand_args:` |
| Launch profile hash | `d9bde5dd77213ca7` in all four arms | `harness.txt` `expert_profile` |
| Gate script | `bench-models/nemochonk-kld.sh` sha256_16 `d0a3559338c389da` | `harness.txt` |
| Compare tool | `bench-models/qwen4-strata-kld.py` sha256_16 `49e1fd38d5eea79e` | `harness.txt` |

Per-arm profile paths, all starting from the same bytes `d9bde5dd77213ca7`:

| Arm | `--expert-profile` | Role |
|---|---|---|
| `omni4pre` | `logs/results/nemochonk-20261218/nemochonk-calibrated.eprof` | default profile, master rewritten in place by the run (`strata-c0.log`: `eprof: flushed 28 x 512 hit counts to .../nemochonk-calibrated.eprof`) |
| `omni4pre-A` | `/mnt/dev/kld-tmp/nemochonk/eprof-arm.eprof` | private working copy, frozen-profile arm |
| `omni4pre-B` | `/mnt/dev/kld-tmp/nemochonk/eprof-arm.eprof` | private working copy, same-config repeat |
| `omni4pre-rawconv0` | `/mnt/dev/kld-tmp/nemochonk/eprof-arm.eprof` | private working copy, `NC_GPU_RAW_CONVERT=0` appended to the base env |

## 2. Rows

| Arm | Top-1 agree | Positions | Mean reference probability of the pick | Picks outside reference top 5 | Mean KLD | Gap to floor |
|---|---:|---:|---:|---:|---:|---:|
| llama.cpp f16, reference rerun (noise floor) | 100.000% | 1,022 | not recorded | not recorded | -0.000000 | 0 (self) |
| `omni4pre` (default profile) | 92.661448% | 1,022 | 0.731853 | 0.489237% | not available | 7.338552 pp |
| **`omni4pre-A`** (frozen copy) | **93.835616%** | 1,022 | 0.732242 | 0.880626% | not available | 6.164384 pp |
| `omni4pre-B` (same-config repeat) | 93.346380% | 1,022 | 0.731957 | 0.587084% | not available | 6.653620 pp |
| `omni4pre-rawconv0` | 93.346380% | 1,022 | 0.731949 | 0.880626% | not available | 6.653620 pp |

Correct counts: 947, 959, 954 and 954 of 1,022. The floor row comes from `ref-rerun-floor.log`
(`Same top p: 100.000 +/- 0.000 %`, `Mean KLD: -0.000000 +/- 0.000000`) and is stored as `floor: 1.0`.
The 2-chunk floor has no discordant positions, so its 100.000% is exact for this shape.

One-sample binomial standard errors: 0.815698 pp (`omni4pre`), 0.752321 pp (A), 0.779565 pp (B and rawconv0).
On a single row, a gap smaller than about twice its SE is noise. That is the weakest statement available and
it is not a paired comparison against the floor.

## 3. Paired McNemar

Same token ids (`934f0b754f0e50f9`) and the same reference base in every pair below. `b` = first row correct
and second wrong, `c` = first wrong and second correct. Both the exact binomial p and the chi-square with
continuity correction are listed.

| Comparison | b | c | Discordant total | Exact p | Chi-square cc p | Reading |
|---|---:|---:|---:|---:|---:|---|
| A vs B (same config, repeat) | 18 | 13 | 31 | 0.473130 | 0.472498 | one observed repeat scatter of 31/1022; not a band |
| A vs rawconv0 | 20 | 15 | 35 | 0.499560 | 0.498962 | converter off changes 35 positions, no net direction detected |
| B vs rawconv0 | 18 | 18 | 36 | 1.000000 | 0.867632 | perfectly split |
| Default profile vs A (frozen copy) | 12 | 24 | 36 | 0.065245 | 0.066753 | 1.174168 pp lower for default; cause undetermined |
| Default profile vs B | 17 | 24 | 41 | 0.348889 | 0.348737 | not significant |
| Default profile vs rawconv0 | 16 | 23 | 39 | 0.336784 | 0.336668 | not significant |
| A vs omni4pre8 (8 chunks) | refused | refused | n/a | rc=1 | n/a | cross-shape: 1022 against 4088 positions, different token digest |

Notes:

- 31 discordant positions in A vs B is one same-config observation. A/rawconv0 has 35 and B/rawconv0 has 36, so
  31/1022 is not a validated same-config band and must not be used as an equivalence bound. Use
  93.35% to 93.84% at two decimals for this screen, not narrower.
- The "converter changes no decision" reading is refuted: `NC_GPU_RAW_CONVERT=0` moves 35 (A) and 36 (B)
  positions. Exact p 0.499560 means no net direction was detected, which is not equivalence.
- The frozen copy and the default profile started from identical bytes: all four harnesses record launch
  sha256_16 `d9bde5dd77213ca7`, and engine build, source hashes, dirty diff, env and token digest match. The
  1.174168 pp difference is **not** explained by initial profile drift. The cause is undetermined; run state
  is a candidate explanation.
- Six pair tests are reported here, so p = 0.065245 would not survive a Bonferroni threshold of 0.05/6 =
  0.00833. Neither "significant" nor "all differences are noise" is supported by six retrospective pairs.
- These pairs are candidate against candidate. They do not supply a candidate-versus-reference-floor pairing
  and must not be relabelled as floor evidence or as a passed gate.

## 4. What is not proven

1. **No candidate KLD.** The engine has no full-vocab logits dump on a path that survives batching, so
   `metric` is `top1-only (window hashes)`. Mean KLD exists for the reference and the floor only. This gate
   must never be reported as a candidate-KLD pass.
2. **No paired comparison against the reference floor.** The rows are unpaired against the floor.
3. **MTP is not scored at all.** The scorer calls `forward_tokens` directly and never runs the speculative
   step (`nc_main.cpp:825,835` against `step_mtp_greedy` at `:477,925,1076`); the rows ran `MTP=0`.
4. **A 2-chunk screen is not a confirmation.** The 8-chunk row is 91.609589% over 4,088 positions
   (`../nemochonk-kld-20261218-omni4pre8/README.md`). Its first two chunks are 92.857143%, which differs from
   A at 34 positions, but the tool refuses the cross-shape pair (rc=1), the row token digests differ
   (`504e18d090a25570` against `934f0b754f0e50f9`), and these 2-chunk rows carry no per-chunk digests. The
   screen is therefore neither confirmed nor refuted by that row.
5. **No formal threshold and no verdict.** The row defines no fail threshold. Status: top-1 only, unpaired,
   no candidate KLD, no promotion verdict.
6. **Profile files have drifted since the runs.** Every arm rewrites the profile it is given, so
   `eprof-arm.eprof` is now `b0daf1381047abff` and the live master `nemochonk-calibrated.eprof` is now
   `514a096453add719`, while the frozen snapshot `nemochonk-calibrated-20261218-postwy.eprof` still has
   `d9bde5dd77213ca7`. Initial exchangeability holds from the recorded launch hashes; final state does not.
7. **Run hygiene in this ladder.** `omni4pre` rewrote the master profile in place, the three later arms share
   one working pathname and do not record final hashes, and the archived `tokens.txt` holds only
   `n_ctx=1024 n_vocab=262144 n_chunk=2 scored/chunk=511`, with no per-chunk digests.

## 5. How to re-run

Router stopped, exclusive GPU handoff, `free -m` available above 12 GB, `governor=performance`.

```bash
cd /home/kchauhan/repos/l3ms
D=logs/results/nemochonk-kld-$(date +%Y%m%d)-omni4pre-A
mkdir -p $D
cp logs/results/nemochonk-20261218/nemochonk-calibrated-20261218-postwy.eprof $D/eprof-frozen.eprof
CAND_SRC=$PWD/vendor/strata-nemochonk-ab/src-pre \
CAND_BIN=$PWD/vendor/strata-nemochonk-ab/build-v3/strata-nemochonk \
LABEL=omni4pre-A \
CAND_ENV='NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1' \
CAND_ARGS='--ctx 2048 --vram-reserve-gb 0.375 --cpu-threads 10 --cuda-graph 1 --expert-profile '"$D"'/eprof-frozen.eprof --promote 3' \
  bash bench-models/nemochonk-kld.sh 2
```

Frozen-profile rule: copy the master once per arm and never share the scored file. Any run given
`--expert-profile` rewrites it on exit (`eprof: flushed 28 x 512 hit counts`), so one master reused across a
ladder is silently re-calibrated by the arm before it (gotcha in
`logs/results/nemochonk-20261218/sweep/prefill-ab/README.md:212`). The current gate script copies the profile
into its own directory as `eprof-scored.eprof` and verifies the copy; `EPROF_INPLACE=1` restores the unsafe
behaviour.

One-switch-off arms (whole-variable replacement, so spell the base out) and the floor/paring reuse:

```bash
LABEL=rawconv0 CAND_ENV='NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1 NC_GPU_RAW_CONVERT=0' \
REUSE_FLOOR=logs/results/nemochonk-kld-20261218-omni4pre PAIRED_WITH=logs/results/nemochonk-kld-20261218-omni4pre \
  bash bench-models/nemochonk-kld.sh 2
```

Recompute the pairs above with the committed tool:

```bash
python3 bench-models/qwen4-strata-kld.py mcnemar logs/results/nemochonk-kld-20261218-omni4pre-A/kld.jsonl \
  logs/results/nemochonk-kld-20261218-omni4pre-B/kld.jsonl
```

`REUSE_FLOOR` is accepted only from an arm with the same chunks, `n_ctx`, model identity, corpus hash and
reference binary, so this 2-chunk floor is never borrowed by an 8-chunk run. `CHUNKS=2` screens,
`CHUNKS=8` confirms, and the two shapes need their own reference base.

## 6. Provenance

Written 2026-12-18 from the archived artifacts in this directory and its three sibling arm directories, plus
the review at `.local/nemochonk-recovery/tasks/task-6cfd98aeff87.result.md`. Every number above was recomputed
from `kld.jsonl`, `harness.txt`, `ref-llama-f16.log`, `ref-rerun-floor.log` and `strata-c*.log`; the McNemar
counts and exact p values were regenerated with `bench-models/qwen4-strata-kld.py mcnemar` (rc=0 for the
same-shape pairs, rc=1 `position counts differ: 1022 vs 4088` for the cross-shape pair).
