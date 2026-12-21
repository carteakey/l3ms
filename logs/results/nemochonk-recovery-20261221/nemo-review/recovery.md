> Sanitized archive of `.local/nemochonk-recovery/nemo-review/recovery.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave-8 recovery: nemo-review

Task: `task-020` (reopened recovery round)
Repository: `<L3MS_ROOT>`
Branch/HEAD at verification: `main` / `dec3d57d8263395efc909723d853f8ea65045c7f`
Scope: CPU-only recovery from the archived spec/result and this chat's captured outputs. No GPU, model launch, benchmark, build, serving change, commit, push, or shared-source edit was performed. Writes were limited to `.local/nemochonk-recovery/nemo-review/`.

## Recovered artifacts

| File | Bytes | SHA-256 | Recovery method |
|---|---:|---|---|
| `recompute.py` | 7,413 | `35c99d706526b533bfea5a164fbb865efaf11034178b9fc28cae14a78271f4b3` | Reconstructed the final script from the chat, including the one-candidate-arm leave-one-out fix. |
| `recompute.txt` | 12,028 | `f85b4004c409183843f7e7efeb3bf0311347e87da5e2a1165fca185bd6223b8a` | Regenerated from the unchanged 9 WY logs and 5 gate rows. |
| `mcnemar.txt` | 4,482 | `7feed9cc5c1df4c5697b307a3f37d119e2ca43f9d5f43694dfd08b0a8d56fc6e` | Regenerated with compare tool `49e1fd38d5eea79e` and the unchanged rows. |
| `chunk-check.txt` | 637 | `8d22ae02321c387828d5d15c30c1dd1dbdc0db42672838efce520246b9025a28` | Regenerated from the unchanged `positions_top1` arrays. |
| `evidence-sha256.txt` | 2,820 | `8fa7d1b31c934a64a924efdbedfe2f83a799656c5a4bbf9a51caa7df4d71e3a1` | Restored the original hash snapshot captured in chat; it intentionally records the old live-script hash `af65b9a2…`. |

The original spec and completed report remain intact at:

- `.local/nemochonk-recovery/tasks/task-020.spec.md`
- `.local/nemochonk-recovery/tasks/task-020.result.md`

## What was not recovered or cannot be proven

- The deleted `/tmp/<WORK_DIR>` and `/tmp/<WORK_DIR>` directories were not recreated; the dispatch forbids `/tmp` writes.
- Auxiliary, non-requested files such as the old inbox capture and result-verification script were not restored.
- Original checksums for the deleted `recompute.py`, `recompute.txt`, `mcnemar.txt`, and `chunk-check.txt` were not archived. Their content was reconstructed or regenerated and checked against the archived report, but byte-for-byte identity to the deleted files cannot be proven independently.
- Later commits now at HEAD, including the newer `chonk.cpp` work, were not reviewed. The original no-promotion conclusion below is scoped to the archived `omni4pre*` Wave-8 evidence, not those later results.

## Verification

| Check | Result |
|---|---|
| `python3 .local/nemochonk-recovery/nemo-review/recompute.py > .local/nemochonk-recovery/nemo-review/recompute.txt` | PASS, rc=0; 136 lines, 9 logs, no pass-count warnings. Pooled means, leave-one-out deltas, plumbing values, pairs, and chunk splits match the archived report. |
| Seven `python3 bench-models/qwen4-strata-kld.py mcnemar …` commands preserved in `mcnemar.txt` | 6 PASS with rc=0; 1 expected refusal with rc=1 (`1022 vs 4088`). All b/c/total/exact-p values independently asserted. |
| `chunk-check.txt` assertions | PASS; 13 lines covering 8 chunks, first-2/last-6 split, and 4 exploratory comparisons. |
| `sha256sum -c .local/nemochonk-recovery/nemo-review/evidence-sha256.txt` | 22 OK, 1 expected mismatch. Only `bench-models/nemochonk-kld.sh` differs: original snapshot `af65b9a2…`, live file `68545b65498e634d60212c0fb4a1b6b43c36c3235b4a217b4a3c6bdfd34871c1`. A wrapper asserting exactly this outcome returned rc=0. |
| `git diff --stat -- .local/nemochonk-recovery/nemo-review` | Empty; recovery files are under ignored `.local`. The pre-existing shared modification to `bench-models/nemochonk-kld.sh` was not touched. |

No unexpected verification failure remains.

## Corrections to the earlier handoff that remain valid

1. **WY/Measurement 7:** the candidate pp512 warm range is **153.52-197.89**, not 153.52-227.92; 227.92 is the cold first pass. Pooled means reproduce, but per-arm scatter, leave-one-out sensitivity, the shared mutable expert profile, and the nonstandard lock domain make the result exploratory rather than a clean general 6-8% causal estimate. Chunk-1024 changes sign when ctl-d is omitted.
2. **Gate arithmetic:** use 93.35-93.84% for A/B/rawconv0 and 99.976% for the 8-chunk reference floor. A/B has 31 discordant positions, but A/rawconv0 has 35 and B/rawconv0 has 36. Thus 31 is one same-config observation, not a general band, and rawconv0 does change decisions. Exact p=0.499560 for A/rawconv0 is not evidence of equivalence.
3. **Default/A and multiplicity:** default/A is b=12, c=24, exact p=0.065245 (chi-square-cc p=0.066753), a 1.174168 pp gap. Both harnesses record the same launch profile hash `d9bde5dd77213ca7` and the same engine provenance, so the handoff's profile-drift cause remains unsupported. All six comparisons and multiplicity must be disclosed; "all differences are noise" remains too strong.
4. **8-chunk interpretation:** omni4pre8 is 3745/4088 = **91.609589%**. Its first two chunks are 949/1022 = **92.857143%** and its last six are 2796/3066 = **91.193738%**. The first-two bits differ from A at 34 positions, and formal cross-shape pairing is refused. The archived `tokens.txt` still has only its header, so "same first two chunks" and "later chunks, not the engine" remain unproven.
5. **Acceptance/exchangeability:** the archived rows remain top-1-only, without candidate KLD or paired reference-floor counts, and their READMEs refuse a promotion verdict. Per-arm copies plus identical pre-launch hashes support initial-profile exchangeability, but a 2-chunk screen is insufficient for confirmation. No promotion is justified by this archived window.

## Post-report team update requiring a caveat

A newer peer message reports Holm-adjusted screening and digest-refusal improvements in live script `68545b…`. The smallest Holm adjustment is consistent with the recovered exact p-value: `6 × 0.06524533522315323 = 0.3914720113389194`, so no test survives that correction. This new script work is not part of the recovered original artifacts and was not re-reviewed here.

The same message labels the proposed confirmatory arm **`NC_DEVICE_ROUTE=0 (omni4pre-A)`**. That label conflicts with the archived harnesses: both `omni4pre` and `omni4pre-A` record `NC_DEVICE_ROUTE=1`, and A is the same-config repeat. Do not carry that arm identification into the handoff or a confirmatory plan without correcting it.
