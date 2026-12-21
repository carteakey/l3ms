> Sanitized archive of `.local/nemochonk-recovery/next-20261219/quality/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk quality-gate semantic merge

Task `task-033`, dispatch `disp-014`.

## Result

One semantic script merge is ready for independent offline review at:

`<L3MS_ROOT>/.local/nemochonk-recovery/next-20261219/quality/kld-gate-merged.patch`

Patch SHA-256:

`ed8cc9acecc371a8a1a22eb2d68513091816488cd196477a822d2552f59e1cce`

The final fresh-apply and synthetic suite result is **118 PASS / 0 FAIL**. This is an isolated CPU-only result, not a model-quality or GPU promotion result. No tracked/live file was edited, no commit or push was created, and `llama-swap.service` remained `inactive`.

## Scope

The patch changes only these four scripts:

- `bench-models/nemochonk-kld.sh`
- `bench-models/qwen4-strata-kld.py`
- `logs/results/nemochonk-20261218/sweep/steady.py`
- `logs/results/nemochonk-20261218/sweep/summarize_sweep.py`

It contains no engine implementation, result-table, README, serving-config, or plan-document change. The two recovered patches were also actually applied in both orders on isolated copies: their shell sides conflict in both orders, their Python sides compose, and the merged patch applies cleanly to a fresh copy of the current live baseline.

## Merged behavior

### Legacy mode is the safe default

`GATE_KLD=0` is the default. It preserves the legacy `--score-out` / `compare --hashes` path and the metric `top1-only (window hashes)`. Baseline and merged synthetic runs produced byte-identical JSONL rows and byte-identical candidate hash files.

A top-1 row has no candidate `kld_mean`, `kld_p99`, `kld_max`, or `ppl`. Its generated README says `n/a (top-1 only; NOT a KLD pass)`, and a requested-mode/actual-metric mismatch refuses README generation.

The intentional operational safety changes are refusal of non-empty result directories, exclusive output creation, and mandatory private frozen profiles. Thus legacy metric parity is proven, but old overwrite/shared-profile behavior is deliberately not preserved.

### Strict mode is explicit and probed

`GATE_KLD=1` first runs the real candidate with `--help` and requires `--score-logits` to be advertised. Both engine source trees return from `--help` before model loading (`nc_main.cpp:575`). An unpatched binary is refused before reference or candidate scoring; it does not receive an unknown flag.

Strict mode then:

1. Writes `--score-out` hashes and `--score-logits` full-vocab fp32 logits.
2. Validates every dump's header, vocab, row count, and exact byte length.
3. Runs `qwen4-strata-kld.py seal` to write `strata-cN.tokens.json` sidecars binding the chunk index, base/chunk token digests, filename, byte count, and logits SHA-256.
4. Scores with `compare --follow --strict`, producing metric `llama-perplexity --kl-divergence` and actual KLD/top-1/PPL fields.

Synthetic strict KLD, top-1, and PPL matched an independent stdlib calculation from the fixture bytes, including the format's float32 reference rounding.

### Disk and overwrite guards

The strict guard uses local-only exact-byte `df`:

```bash
df -hlT -B1 -P -- <result-directory>
```

It requires all final logits chunks plus one transient `.tmp` chunk, plus optional `KLD_DISK_MARGIN_BYTES`. For the review shape (8 chunks, 511 rows, 262,144 fp32 vocab values):

- Per chunk including header: **535,822,344 bytes**.
- Eight final chunks: **4,286,578,752 bytes**.
- Finals plus one transient chunk: **4,822,401,096 bytes**.

The suite proved a real-`df` pass, an exact-boundary mocked pass, and a one-byte-short mocked refusal before any candidate launch. No large fixture was allocated.

Non-empty result directories, existing candidate finals/temp files, existing seal sidecars, existing compare outputs, and existing generated READMEs are refused. Compare append requires explicit `--append`.

### Frozen profiles and pairing

Every supplied expert profile is copied into the arm's own result directory and launched with `NC_EPROF_READONLY=1`. Full source/copy SHA-256 values are recorded before scoring, after every chunk, and at the end. Any write-back stops the arm before later chunks or compare. Shared/writable opt-outs are refused. The synthetic deliberate-write test stopped after chunk 0 and left the source byte-identical.

Pairing reads the last row of multi-row JSONL, accepts a pretty single JSON object, validates per-position 0/1 arrays and shape, and requires matching non-empty token digests. Malformed JSONL, missing/mismatched digests, and shape mismatches are refused.

### One steady validity mask

`steady.py` computes throughput and hit rate from the same accepted probe rows. Short probes, non-`length` finishes, missing/non-finite/non-positive rates, and malformed `predicted_n` are excluded from both while remaining visible in exclusion receipts.

`summarize_sweep.py` recomputes from `steady.jsonl`. It never falls back to short-prompt decode and never trusts published steady aggregates when the per-probe ledger is missing. Invalid-only rows and rows without `steady.jsonl` are not comparable.

## Files

- `kld-gate-merged.patch` — the single merged deliverable.
- `patch-stat.txt` — final `git apply --stat`.
- `baseline-manifest.tsv` — 103 recovered/live/copied input identities with size, SHA-256, and status.
- `script-hashes.tsv` — exact baseline/candidate sizes and SHA-256 for the four patched scripts.
- `baseline/l3ms/` — frozen isolated baseline copies.
- `work/l3ms/` — semantic-merge candidate copies; result documents remain at baseline.
- `apply/merged/l3ms/` — fresh actual application of the final patch.
- `apply/sequential/` — actual both-order composition and fresh-apply copies.
- `fixtures/run_tests.py` — automated synthetic suite; all writes are guarded to this output directory.
- `fixtures/generated/` — tiny synthetic bases, logits, hashes, sidecars, negative fixtures, and fake harness runs.
- `fixtures/commands.log` — every test subprocess, cwd, environment overrides, rc, stdout, and stderr.
- `fixtures/test-counts.json` — machine-readable final per-group counts.
- `fixtures/collect_evidence.py` — final artifact/live-state evidence collector for this exact patch.
- `fixtures/evidence-commands.log` and `fixtures/evidence.log` — evidence-collection commands and output.
- `verification.log` — authoritative final 118-check log plus artifact and live-state evidence.
- `live-status-after.txt` — pre-existing live dirty status; these changes were not made by this task.
- `result.md` — supervisor handoff with commands, hashes, counts, unrun items, and risks.

## Reproduce the final check

These commands recreate only the isolated `apply/merged`, `apply/sequential`, and `fixtures/generated` paths under the authorized output. The evidence collector is intentionally pinned to this patch SHA and the final 118-check count.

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

## Residual interface risks and unrun evidence

- The binary logits header has no intrinsic token/chunk ID. Sidecars detect stale, swapped, misnamed, or modified artifacts, but cannot prove which IDs a faulty or malicious engine actually read. That residual requires an engine format that records the scored-token digest inside the dump.
- The `--help` probe proves the advertised interface, not runtime logits correctness. No patched engine was built or executed.
- `NC_EPROF_READONLY=1` depends on engine support. The private copy and after-chunk hash detect write-back, but cannot prevent a non-compliant engine from writing its private copy before detection.
- Disk-full behavior was mocked at the script guard. Real engine `.tmp`/rename behavior, concurrent writers, and actual multi-GiB writes remain untested.
- No real model, GPU, inference, benchmark, engine build, service change, or quality promotion was performed. Actual candidate KLD/top-1/PPL and promotion decisions remain for a separately authorized GPU window and independent review.
