> Sanitized archive of `.local/nemochonk-recovery/tasks/task-020.result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 8 result: nemo-review

Task: `task-020`
Scope: CPU-only inspection and recomputation. I launched no model or GPU job, changed no service, and edited no repository file. Artifacts are under `/tmp/<WORK_DIR>/`.

## Verdicts

| Claim | Verdict | Short answer |
|---|---|---|
| 1. WY threshold A/B | **overstated** | The warm-pass pooled arithmetic and the plumbing route reproduce. The direction at chunk 512 survives every control leave-one-out, but the exact 7.9%/5.9% and a general 6-8% upstream cost are not clean causal estimates: every arm rewrote one shared profile, arm scatter is material, the lock domain differs from bench-env, and the README's candidate range includes a cold pass. |
| 2. Quality gate | **overstated** | The top-1 and McNemar arithmetic mostly reproduces. The converter does change decisions (35 or 36 discordant positions), one A/B pair does not define a general 31-position band, and identical launch-time profile hashes contradict the stated profile-drift explanation. The completed 8-chunk row is 91.61%, not a confirmation of the 2-chunk 93.35-93.84% screen. |
| Promotion | **no** | The archived rows are top-1-only and explicitly unpaired against the reference floor. There is no candidate KLD. Their own READMEs say not to use them for a promotion verdict. New wiring in the concurrently edited live script does not retroactively change these rows. |

Evidence identity: every archived gate harness records row-era `nemochonk-kld.sh` `d0a3559338c389da` and compare tool `49e1fd38d5eea79e`. The candidate was HEAD `545158e5bb1efe057a134a6117883744731b8b47`, dirty diff `5ffaa30a5116e465`, engine build `545158e`. The live gate script was being edited during this review and was `af65b9a2dd100ef8` at the final hash pass; I did not use that newer script to reinterpret the archived rows. Exact evidence hashes are in `/tmp/<WORK_DIR>/evidence-sha256.txt`.

## Claim 1: WY recomputation

### Extraction and pooled results

I grouped rows by log and prompt, then used only passes 2 and 3 (`values[1:3]`). Every one of the 9 logs has three passes for each prompt. The first pass was excluded from every pooled mean, sd, range, and leave-one-out calculation below.

| chunk | pp | control mean (sd, n) | no-WY mean (sd, n) | delta |
|---|---:|---:|---:|---:|
| 512 | 512 | 192.725000 (7.534637, 6) | 177.435000 (18.565902, 4) | -7.933584% |
| 512 | 2048 | 210.988333 (4.759947, 6) | 198.525000 (11.183096, 4) | -5.907120% |
| 1024 | 2048 | 193.687500 (8.649437, 4) | 191.070000 (10.040916, 2) | -1.351404% |

These reproduce Measurement 7's rounded table. The warm decode columns also reproduce its descriptive machine-state numbers: 41.880000 -> 35.692500 t/s after pp512 and 44.010000 -> 41.787500 t/s after pp2048. Decode is not on the WY path.

### Per-arm scatter and leave-one-out

Per-arm means use that arm's two warm passes for the named prompt:

| shape | control arm means | control range | candidate arm means | candidate range |
|---|---|---:|---|---:|
| chunk 512, pp512 | ctl-a 186.555; ctl-b 200.465; ctl-c 191.155 | 13.910 | cand-a 186.355; cand-b 168.515 | 17.840 |
| chunk 512, pp2048 | ctl-a 207.830; ctl-b 210.875; ctl-c 214.260 | 6.430 | cand-a 194.595; cand-b 202.455 | 7.860 |
| chunk 1024, pp2048 | ctl-d 196.845; ctl-e 190.530 | 6.315 | cand-d 191.070 | n/a |

The control range is not larger than the pooled absolute effect at chunk 512, but it is material. Candidate pp512 scatter (17.84 t/s) exceeds the pooled effect (15.29 t/s).

Delta after omitting one arm, always candidate relative to the remaining control pool:

| shape | omitted arm | delta |
|---|---|---:|
| 512/512 | ctl-a | -9.384097% |
| 512/512 | ctl-b | -6.046967% |
| 512/512 | ctl-c | -8.307064% |
| 512/512 | cand-a | -12.561941% |
| 512/512 | cand-b | -3.305228% |
| 512/2048 | ctl-a | -6.606137% |
| 512/2048 | ctl-b | -5.932384% |
| 512/2048 | ctl-c | -5.171899% |
| 512/2048 | cand-a | -4.044457% |
| 512/2048 | cand-b | -7.769782% |
| 1024/2048 | ctl-d | **+0.283420%** |
| 1024/2048 | ctl-e | -2.933780% |

Thus the chunk-512 direction survives dropping each control, as the brief required, but its magnitude is not stable. Dropping a candidate changes pp512 from -3.31% to -12.56%. At chunk 1024 the sign itself flips when ctl-d is omitted; the -1.4% row is properly described as within noise, not as another confirmed regression.

### Plumbing control: confirmed by construction

`forward_input_impl()` uses `chunk = min(T - done, opts_.max_chunk)` in its loop (`src-pre/engine/src/nemochonk/nc_engine.cu`, around line 5346). With `max_chunk=512`, pp512 is one 512-token step and pp2048 is four 512-token steps. Threshold 512 selects WY for `T >= 512`; the unset/default threshold 32 also selects WY for every one of those steps. The `=512` arm therefore exercises the same route by construction, and its log prints the expected threshold receipt.

Its warm means are 195.350000 (sd 7.311484, n=2) at pp512 and 212.610000 (sd 3.549676, n=2) at pp2048, respectively +1.362044% and +0.768605% against the pooled controls and inside the observed control spread. This validates routing, not a precise equivalence bound; n=2 and profile state still differ.

### Error in the published warm range

Measurement 7 says the candidate pp512 per-step spread is 153.52-227.92. The warm-only range is **153.52-197.89**. The 227.92 value is cand-a's cold first pass. The control warm range 184.12-203.32 is correct. Candidate pooled sd is descriptively higher (18.57 vs 7.53 at pp512; 11.18 vs 4.76 at pp2048), but four candidate warm values and the confounds below do not establish a general noise law.

### Confounds and script findings

1. **Shared mutable profile:** all 9 logs say `eprof: flushed 28 x 512 hit counts` to the same `logs/results/nemochonk-20261218/nemochonk-calibrated.eprof`. `run-wy.sh` orders ctl-a, cand-a, ctl-b, cand-b, plumb, ctl-c, ctl-d, cand-d, ctl-e, so later arms inherit earlier write-back. Warm passes do not reset the initial profile. Measurement 7 acknowledges this at lines 212-217, but its headline and 6-8% generalization still read as a clean causal estimate.
2. **Lock domain:** `run-wy.sh` holds `/tmp/inference-hillclimb.lock` for the script lifetime. `bench-env.sh:371-384` uses `${L3MS_HEAVY_LOCK:-/tmp/l3ms-heavy-job.lock}` and also checks RAM/GPU ownership. The WY script does not source that gate. This does not prove a collision occurred; it proves this lock does not exclude jobs using the standard heavy-job domain.
3. **Failure masking:** `set -uo pipefail` lacks `-e`, and `arm()` ends with `grep | tail`, with no rc aggregation. An engine failure can therefore be hidden by a successful later grep/echo. All archived logs contain the expected three passes and a flush, so I found no actual failed arm; this is a rerun-script weakness.
4. **Environment order:** the optional WY assignment is appended after `base_env`, and there is only one WY assignment per arm. I found no env-order confound in `run-wy.sh`. In `gate-arms.sh`, rawconv0 similarly appends `NC_GPU_RAW_CONVERT=0` after `=1`, so the last value wins.
5. **Provenance:** `run-wy.sh` records no per-arm binary hash, source diff, or initial/final profile hash. The directory alone cannot prove that a moving `src-pre/build-pre` path and shared profile reproduced the same initial state across arms.

Keeping default 32 and not promoting the hook is a reasonable conservative decision. Publish this as an exploratory, directionally consistent chunk-512 result, not as a proven general 6-8% cost.

## Claim 2: gate rows and McNemar recomputation

### Archived rows

All rows have `metric = top1-only (window hashes)`; candidate Mean KLD is n/a. The four 2-chunk rows share token digest `934f0b754f0e50f9`. The 8-chunk row has digest `504e18d090a25570`.

| row | correct / positions | top-1 | reference floor | launch profile sha256_16 |
|---|---:|---:|---:|---|
| omni4pre | 947 / 1022 | 92.661448% | 100.000% | d9bde5dd77213ca7 |
| omni4pre-A | 959 / 1022 | 93.835616% | 100.000% | d9bde5dd77213ca7 |
| omni4pre-B | 954 / 1022 | 93.346380% | 100.000% | d9bde5dd77213ca7 |
| omni4pre-rawconv0 | 954 / 1022 | 93.346380% | 100.000% | d9bde5dd77213ca7 |
| omni4pre8 | 3745 / 4088 | 91.609589% | 99.976% | d9bde5dd77213ca7 |

Use 93.35-93.84% at two decimals for the A/B/rawconv0 screen, not 93.4-93.8%.

### Pairwise results

`b` means row A correct and row B wrong; `c` means row A wrong and row B correct. Exact p is the two-sided exact binomial. The tool's default `mcnemar_p` is chi-square with continuity correction for these discordance counts, so both are shown where useful.

| comparison | b | c | total | exact p | chi-square-cc p |
|---|---:|---:|---:|---:|---:|
| A vs B | 18 | 13 | 31 | 0.473130 | 0.472498 |
| A vs rawconv0 | 20 | 15 | 35 | 0.499560 | 0.498962 |
| B vs rawconv0 | 18 | 18 | 36 | 1.000000 | 0.867632 |
| default vs A | 12 | 24 | 36 | 0.065245 | 0.066753 |
| default vs B | 17 | 24 | 41 | 0.348889 | 0.348737 |
| default vs rawconv0 | 16 | 23 | 39 | 0.336784 | 0.336668 |
| A vs omni4pre8 | refused | refused | n/a | position counts 1022 vs 4088, rc=1 | n/a |

Consequences:

- **31/1022 is one observed A/B same-config discordance count, not a validated general band.** A/rawconv0 has 35 and B/rawconv0 has 36.
- **The converter-no-decision interpretation is refuted.** A/rawconv0 changes 35 positions and B/rawconv0 changes 36. Exact p=0.4996 for A/rawconv0 means no statistically detected net direction; it does not prove zero decisions changed or establish equivalence.
- **The 1.174168 pp default/A arithmetic reproduces, but the profile-drift cause does not.** Default/A is b=12, c=24, exact p=0.065245 (chi-square-cc p=0.066753, the handoff's approximately 0.067). This omitted marginal comparison must be shown. Six retrospective pairs also need a multiplicity statement; "all differences are noise" is too strong.
- The default/A engine build, source hashes, dirty diff, environment, token digest, and launch profile hash are identical. Their different profile pathnames and write-back behavior are not different starting bytes. Cache/run state remains a possible explanation; the cause is undetermined.

### The completed 8-chunk row does not confirm the screen

Within omni4pre8, per-chunk top-1 percentages for chunks 0 through 7 are:

`97.26, 88.45, 88.45, 96.28, 88.06, 88.06, 97.46, 88.85`.

The first two chunks total 949/1022 = **92.857143%**; the last six total 2796/3066 = **91.193738%**, a descriptive -1.663405 pp difference. Later chunks are lower on average, but not uniformly harder (chunks 3 and 6 are high).

The 8-chunk row's own first two chunks do not reproduce A's 93.835616%: their `positions_top1` bits differ at 34 positions. They also differ from default/B/rawconv0 at 46/39/43 positions. These are exploratory array comparisons only: the formal tool refuses the cross-shape pair, row-level digests cover different token sets, and earlier rows have no per-chunk digests. Therefore the handoff/commit claim that 93.84% was measured on the "same first two chunks" and that the drop is later-chunk difficulty "not the engine" is not established.

The archived `omni4pre8/tokens.txt` still contains only `n_ctx=1024 n_vocab=262144 n_chunk=8 scored/chunk=511`. Commit `0efc908` did not modify any `tokens.txt`, despite its message and the handoff saying per-chunk digests were appended. A newer live script may write them for future runs; that does not repair this archived row.

### Acceptance rule and promotion answer

Every archived gate README says:

> **Unpaired band.** This row carries no `discordant_b`/`discordant_c` ...
>
> Do not use this row for a promotion verdict until it does.

It also calls the one-sample binomial interval the weakest statement and not a paired comparison. The requested paired comparison is against the reference floor over identical token ids. Retrospective candidate-versus-candidate pairs above do not supply the missing per-position reference-floor comparison.

**93.35% (or the rounded 93.4%) is unjudgeable for promotion under that rule, and is not a pass.** The row defines no formal numeric fail threshold either. Descriptively it is adverse: B/rawconv0 is 6.653620 pp below the 100% floor with one-sample SE 0.779565 pp; omni4pre8 is 8.366411 pp below its 99.976% floor with SE 0.433617 pp. Those gaps are not evidence of quality preservation, but the formal gate remains unpaired and has no candidate KLD. The repository's mandatory quality policy also requires candidate KLD evidence; the gate script itself says this must never be reported as a candidate-KLD pass.

Nothing in this window justifies promoting an engine to serving. The handoff's explicit "Not proven, and must not be reported as a pass" warning is correct and should remain; the commit subject "Confirm the NemoChonk gate" and stronger causal prose should be revised to match it.

### Exchangeability

`gate-arms.sh` copies one frozen master to a working profile before each A/B/rawconv0 arm. The harness is written before the candidate logs and row (confirmed by timestamps), and every archived harness records the same launch hash `d9bde5dd77213ca7`. The frozen master still has that hash. The live default profile changed after its run, and the working A/rawconv0 and 8-chunk files now have different final hashes (`b0daf138…` and `18c15724…` at inspection), consistent with write-back after scoring.

Therefore:

- One master file **alone** is not enough. Each arm needs an independent working copy from that master, a verified identical initial hash, and preferably a recorded final hash or an engine-approved read-only/save design.
- The external copies plus pre-launch hashes support **initial-profile exchangeability** for these archived A/B/rawconv0 rows. They also show that default and A started from identical bytes, undermining the claimed initial-profile-drift explanation.
- The external script still uses `set -uo pipefail` without `-e`, reuses one working pathname, and does not record final hashes. A failed copy could leave stale state without stopping the ladder. Unique per-arm files, fail-fast copy/hash checks, and initial/final receipts are required for a stronger rerun.
- Initial-profile exchangeability does not make a 2-chunk screen sufficient for confirmation. Confirmation needs an 8-chunk same-config control/repeat on identical tokens, the intended paired reference-floor comparison, and candidate full-vocab KLD for the mandatory gate.

## Corrections before publication

1. **Measurement 7:** change candidate pp512 warm range from 153.52-227.92 to **153.52-197.89**; identify 227.92 as cold if it is mentioned at all.
2. **Measurement 7:** add the per-arm means and leave-one-out ranges above. Say the chunk-512 direction survives control omission but the estimate varies (-6.05% to -9.38% for control omission; -3.31% to -12.56% for candidate omission at pp512). State that chunk-1024 sign flips under control omission.
3. **Measurement 7/handoff:** replace the general "upstream sm_89 -> 2048 would cost 6-8%" statement with an exploratory chunk-512-specific observation. Move the shared-profile, lock-domain, and provenance limitations next to the verdict rather than leaving them as a late gotcha.
4. **Gate tables:** use exact or consistently rounded values (93.35-93.84%, not 93.4-93.8%) and show the 8-chunk floor as **99.976%**, not 100.0%.
5. **Handoff/gate prose:** replace "converter changes no decision outside the noise band" with "35 A/rawconv0 and 36 B/rawconv0 positions changed; no net direction was detected (A/rawconv0 exact p=0.4996), but equivalence was not established."
6. **Handoff/gate prose:** replace "the 1.17 pp gap is profile drift" with "cause undetermined; launch profile hashes and engine provenance are identical." Include default/A b=12, c=24, exact p=0.0652 and disclose all six comparisons/multiplicity.
7. **Handoff/gate prose:** call 31/1022 one A/B observation, not a general same-config band. Add same-config repeats before using it as an equivalence bound.
8. **8-chunk handoff/commit/row docs:** remove the proven "same first two chunks" and "not the engine" claims. Report the descriptive 92.86% first-two versus 91.19% last-six split and the formal cross-shape refusal. Correct the claim that per-chunk digests were appended to the archived `tokens.txt`.
9. **Gate status:** retain "top-1-only, no candidate KLD, unpaired against the reference floor, no promotion verdict." Do not relabel retrospective arm-arm McNemar tests as candidate-versus-floor evidence or as a passed mandatory gate.
10. **Next evidence:** archive per-arm binary/source/profile initial and final hashes; use private profile copies, the standard heavy-job lock, and fail-fast rc handling. Run the named 8-chunk control/repeat and produce candidate full-vocab logits before any promotion discussion.

## Commands and saved outputs

Main recomputation (warm passes, per-arm and leave-one-out statistics, independent pair counts, and chunk splits):

```bash
python3 /tmp/<WORK_DIR>/recompute.py > /tmp/<WORK_DIR>/recompute.txt
```

The exact McNemar commands were run from `<L3MS_ROOT>` as:

```bash
python3 bench-models/qwen4-strata-kld.py mcnemar logs/results/nemochonk-kld-20261218-omni4pre-A/kld.jsonl logs/results/nemochonk-kld-20261218-omni4pre-B/kld.jsonl
python3 bench-models/qwen4-strata-kld.py mcnemar logs/results/nemochonk-kld-20261218-omni4pre-A/kld.jsonl logs/results/nemochonk-kld-20261218-omni4pre-rawconv0/kld.jsonl
python3 bench-models/qwen4-strata-kld.py mcnemar logs/results/nemochonk-kld-20261218-omni4pre-B/kld.jsonl logs/results/nemochonk-kld-20261218-omni4pre-rawconv0/kld.jsonl
python3 bench-models/qwen4-strata-kld.py mcnemar logs/results/nemochonk-kld-20261218-omni4pre/kld.jsonl logs/results/nemochonk-kld-20261218-omni4pre-A/kld.jsonl
python3 bench-models/qwen4-strata-kld.py mcnemar logs/results/nemochonk-kld-20261218-omni4pre/kld.jsonl logs/results/nemochonk-kld-20261218-omni4pre-B/kld.jsonl
python3 bench-models/qwen4-strata-kld.py mcnemar logs/results/nemochonk-kld-20261218-omni4pre/kld.jsonl logs/results/nemochonk-kld-20261218-omni4pre-rawconv0/kld.jsonl
python3 bench-models/qwen4-strata-kld.py mcnemar logs/results/nemochonk-kld-20261218-omni4pre-A/kld.jsonl logs/results/nemochonk-kld-20261218-omni4pre8/kld.jsonl
```

Full outputs, including the final rc=1 refusal, are in `/tmp/<WORK_DIR>/mcnemar.txt`. Other useful verification commands:

```bash
sha256sum bench-models/nemochonk-kld.sh bench-models/qwen4-strata-kld.py \
  logs/results/nemochonk-kld-20261218-omni4pre*/kld.jsonl \
  logs/results/nemochonk-kld-20261218-omni4pre*/harness.txt
stat -c '%y %n' logs/results/nemochonk-kld-20261218-omni4pre*/{harness.txt,kld.jsonl,strata-c0.log}
sha256sum logs/results/nemochonk-20261218/nemochonk-calibrated.eprof \
  logs/results/nemochonk-20261218/nemochonk-calibrated-20261218-postwy.eprof \
  <DEV_ROOT>/kld-tmp/nemochonk/eprof-arm.eprof \
  <DEV_ROOT>/kld-tmp/nemochonk/eprof-arm8.eprof
grep -c 'eprof: flushed' logs/results/nemochonk-20261218/sweep/prefill-ab/ab-wy/*.log
grep -n -E 'flock|lock' bench-models/bench-env.sh \
  logs/results/nemochonk-20261218/sweep/prefill-ab/ab-wy/run-wy.sh
git show --name-only --format='' 0efc908 | grep -E 'tokens|kld|README|HANDOFF'
```

Saved artifacts:

- `/tmp/<WORK_DIR>/recompute.py` and `recompute.txt`
- `/tmp/<WORK_DIR>/mcnemar.txt`
- `/tmp/<WORK_DIR>/chunk-check.txt`
- `/tmp/<WORK_DIR>/evidence-sha256.txt`

