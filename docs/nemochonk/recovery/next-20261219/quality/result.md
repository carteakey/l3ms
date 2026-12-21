> Sanitized archive of `.local/nemochonk-recovery/next-20261219/quality/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 2 NemoChonk quality-script merge result

- Task: `task-033`
- Dispatch: `disp-014`
- Exact output path (no suffix needed): `<L3MS_ROOT>/.local/nemochonk-recovery/next-20261219/quality/`
- Verdict: **offline semantic merge and synthetic verification passed: 118 PASS / 0 FAIL**. Not promoted to serving and not a real-model quality result.
- Authoritative log: `<L3MS_ROOT>/.local/nemochonk-recovery/next-20261219/quality/verification.log`
- Details and reproduction notes: `<L3MS_ROOT>/.local/nemochonk-recovery/next-20261219/quality/README.md`

## Deliverable and live state

Merged patch:

`<L3MS_ROOT>/.local/nemochonk-recovery/next-20261219/quality/kld-gate-merged.patch`

SHA-256:

`ed8cc9acecc371a8a1a22eb2d68513091816488cd196477a822d2552f59e1cce`

Final `git apply --stat`:

```text
 bench-models/nemochonk-kld.sh                      |  472 ++++++++++++--------
 bench-models/qwen4-strata-kld.py                   |  275 ++++++++++--
 logs/results/nemochonk-20261218/sweep/steady.py    |  119 +++--
 .../nemochonk-20261218/sweep/summarize_sweep.py    |   55 ++
 4 files changed, 632 insertions(+), 289 deletions(-)
```

Only those four scripts are patched. There are no engine, result-document, serving-config, `NEXT-PLAN.md`, or `WORKER-PLAN-20261219.md` changes.

- Live HEAD remains `dec3d57d8263395efc909723d853f8ea65045c7f`; no commit or push was created.
- Live `bench-models/nemochonk-kld.sh` remains SHA-256 `68545b65498e634d60212c0fb4a1b6b43c36c3235b4a217b4a3c6bdfd34871c1`.
- Live `bench-models/qwen4-strata-kld.py` remains SHA-256 `49e1fd38d5eea79e3093f82363b51fbb4b4d5e7f6d09707fcaed327cad68612d`.
- `src-pre` HEAD remains `545158e5bb1efe057a134a6117883744731b8b47`; its dirty diff remains SHA-256 `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`.
- `systemctl --user is-active llama-swap.service` returned `inactive` before and after the work.
- The live tree had pre-existing dirty work. It was not edited; final status is saved in `live-status-after.txt`.
- No build, inference, benchmark, GPU job, model launch, service change, new worktree, or worker dispatch was performed.
- `TMPDIR`, `TEMP`, and `TMP` were set to `<L3MS_ROOT>/.local/nemochonk-recovery/next-20261219/quality/tmp`. No deliverable was written to `/tmp` or another worker's directory.

## Baseline and candidate hashes

Machine-readable form: `script-hashes.tsv`.

| Path | Baseline bytes | Baseline SHA-256 | Candidate bytes | Candidate SHA-256 |
|---|---:|---|---:|---|
| `bench-models/nemochonk-kld.sh` | 41,426 | `68545b65498e634d60212c0fb4a1b6b43c36c3235b4a217b4a3c6bdfd34871c1` | 48,571 | `4b942d189a5ab1881a3c51972db1e30fa9a195fa8f4a299bf78146ce60def122` |
| `bench-models/qwen4-strata-kld.py` | 14,130 | `49e1fd38d5eea79e3093f82363b51fbb4b4d5e7f6d09707fcaed327cad68612d` | 22,253 | `8de187fdaf05fd86ac7f45527d865db2a01d71322ab93ca6cdf3124b437a87e7` |
| `logs/results/nemochonk-20261218/sweep/steady.py` | 10,188 | `81e72fdd15d712cffbc6b9e125a7340144162fa7528075c1e54e37008c66a786` | 10,385 | `36b31dff64e35b44e1f0cbeeec623bc7673b45bf2a0b163ea893a7ce37ce5a1d` |
| `logs/results/nemochonk-20261218/sweep/summarize_sweep.py` | 7,587 | `925432d9ff6f1273199e2afb93008a1994bec9324b833282e28afd4599f10d76` | 9,537 | `5c4366c020520faf61b3d1f17ea5548613ebded980b1be62f2d9918dbbef72ee` |

`baseline-manifest.tsv` records 103 files recursively, including every recovered fixture and gate-work file, the recovered patches/log, all copied live files, and their status. Final reverification passed **103/103** sizes and SHA-256 values.

Key recovered input identities:

| Input | SHA-256 |
|---|---|
| `nemokldwire/kld-gate-wiring.patch` | `d7f8cc1f4f85e3f7d479783868bedf84d26eae3a2be34b8902f008d43ba964af` |
| `nemokldwire/recovery-verification.log` | `0cb3ff8a4b1a95d7ad8d4f036cac1ff6603250724c1f35ede4a1e4cb43e22618` |
| `nemocuda2/kld-gate-integration-v2.patch` | `85acede05689c68f7fe4876fec9c7dfb74be75533e8d0a7140ff167d9809e99e` |
| `nemocuda2/nemocuda-logits-v2.patch` | `cd597948ea4e67bd0f7c0ac27b7eee6fbd9ae7f7f0a5e63845d5e3f357c8722f` |

## Exact final commands

The following are the principal commands used for the final fresh apply, full synthetic suite, and evidence collection. The test script recreates only `fixtures/generated` and `apply/sequential` inside the authorized output.

```bash
set -euo pipefail
REPO=<L3MS_ROOT>
OUT="$REPO/.local/nemochonk-recovery/next-20261219/quality"
export TMPDIR="$OUT/tmp" TEMP="$OUT/tmp" TMP="$OUT/tmp" PYTHONDONTWRITEBYTECODE=1

rm -rf "$OUT/apply/merged"
mkdir -p "$OUT/apply/merged/l3ms"
cp -a "$OUT/baseline/l3ms/." "$OUT/apply/merged/l3ms/"
cd "$OUT/apply/merged/l3ms"
export GIT_CEILING_DIRECTORIES="$OUT/apply/merged"
git apply --check "$OUT/kld-gate-merged.patch"
git apply "$OUT/kld-gate-merged.patch"

for rel in \
  bench-models/nemochonk-kld.sh \
  bench-models/qwen4-strata-kld.py \
  logs/results/nemochonk-20261218/sweep/steady.py \
  logs/results/nemochonk-20261218/sweep/summarize_sweep.py
do
  cmp "$rel" "$OUT/work/l3ms/$rel"
done

cd "$REPO"
rm -f "$OUT/verification.log"
python3 "$OUT/fixtures/run_tests.py" \
  --out "$OUT" \
  --baseline "$OUT/baseline/l3ms" \
  --expected "$OUT/work/l3ms" \
  --applied "$OUT/apply/merged/l3ms" \
  --gate-patch "$OUT/../../nemocuda2/kld-gate-integration-v2.patch" \
  --wiring-patch "$OUT/../../nemokldwire/kld-gate-wiring.patch" \
  --merged-patch "$OUT/kld-gate-merged.patch" \
  2>&1 | tee "$OUT/verification.log"

python3 "$OUT/fixtures/collect_evidence.py" --repo "$REPO" --out "$OUT" \
  2>&1 | tee "$OUT/fixtures/evidence.log"
```

Every test subprocess and its cwd, environment overrides, rc, stdout, and stderr is recorded in `fixtures/commands.log`. Evidence-collection commands are in `fixtures/evidence-commands.log`.

## Final per-group counts

| Group | PASS | FAIL | Main evidence |
|---|---:|---:|---|
| `apply_sequential` | 25 | 0 | Actual gate-v2/wiring conflicts in both shell orders; Python composition in both orders; ceiling isolation; fresh merged apply and byte identity; syntax; unchanged documents |
| `legacy_compare` | 11 | 0 | Exact baseline/merged JSON and JSONL parity; top-1-only schema; no KLD/PPL fields; existing-output refusal; explicit append |
| `strict_compare` | 11 | 0 | Sealed sidecars; strict metric; exact counts; independent KLD/top-1/PPL calculations |
| `strict_negative` | 12 | 0 | Wrong IDs/order/tokens, stale content, missing/truncated/trailing chunks, wrong vocab/rows, missing/malformed sidecars, hashes/no-follow refusal |
| `pairing` | 11 | 0 | Multi-row and pretty JSON, last-row McNemar, malformed JSONL line reporting, missing/mismatched digest, invalid positions/shape refusal |
| `steady_mask` | 9 | 0 | Shared throughput/hit mask, short/finish/no-rate/NaN/malformed-row exclusion, ledger recomputation, no stats-only or short-prompt fallback |
| `harness_legacy` | 11 | 0 | Full fake-executable baseline/merged parity, default no `--score-logits`, read-only profile receipts, top-1 README cannot claim KLD pass, frozen hashes |
| `harness_strict_disk` | 13 | 0 | Strict end-to-end synthetic harness, real `df` pass, exact-boundary pass, one-byte-short refusal, review-scale byte formula |
| `harness_guards` | 15 | 0 | Repeated-label refusal without byte changes, unsupported strict binary, profile write-back/opt-out refusal, multi-row and mismatched harness pairing |
| **Total** | **118** | **0** | All final checks passed |

The strict disk formula was independently checked at the review scale: 535,822,344 bytes per chunk including header, 4,286,578,752 final bytes for eight chunks, and 4,822,401,096 bytes including one transient chunk. The guard uses local-only `df -hlT -B1 -P`; no large fixture was allocated.

## Unrun items

- No engine compile or patched-binary execution.
- No real `--score-logits` production run, real model inference, GPU benchmark, or actual candidate KLD/top-1/PPL measurement.
- No real multi-GiB disk-full, concurrent-writer, or engine `.tmp`/rename runtime test; disk insufficiency was mocked at the script guard.
- No real engine proof of `NC_EPROF_READONLY` support; synthetic write-back proved the script's detection/refusal path.
- No historical result-table/README regeneration; those documents are intentionally outside this script-only patch.
- No independent reviewer reproduction or GPU promotion window. Those remain separate Wave 2 review / later authorization steps.

## Residual interface risks

1. **Chunk identity is sealed externally, not intrinsic to the binary format.** Sidecars bind expected chunk/token digests and actual logits content hashes, catching stale, swapped, misnamed, truncated, and modified artifacts. They cannot prove which token IDs a faulty or malicious engine actually read. Closing that residual requires an engine format containing the scored-token digest; no engine change was made here.
2. **The strict preflight is an interface probe, not runtime proof.** Both source trees return from `--help` before model loading at `nc_main.cpp:575`, but advertising `--score-logits` does not prove correct logits.
3. **Profile write-back is detected after a chunk.** The private copy and full before/after hashes prevent a changed arm from continuing, but a non-compliant engine can modify its private copy before detection. The frozen source remained unchanged in the synthetic test.
4. **Strict sealing adds full-file SHA-256 reads.** This is intentional identity evidence, but its I/O cost on multi-GiB real dumps has not been benchmarked.
5. **Legacy parity is metric/artifact parity, not old unsafe behavior.** JSON rows and candidate hash files are byte-identical in the synthetic A/B. Existing-output and shared-writable-profile behavior is intentionally refused now.
