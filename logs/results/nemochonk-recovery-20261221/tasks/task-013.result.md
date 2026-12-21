> Sanitized archive of `.local/nemochonk-recovery/tasks/task-013.result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 9 result: nemokldwire

Task: `task-013` / dispatch `disp-010`.
Outcome: **patch artifacts complete and offline-verified; no promotion or real-model gate run.** All work was CPU-only. No model was loaded and no GPU, router, lock, or serving service was touched.

## Deliverables

| Artifact | Target and content | Diff stat | SHA-256 |
|---|---|---:|---|
| `/tmp/<WORK_DIR>/wave9/kld-hygiene/kld-gate-wiring.patch` | Frozen live-`l3ms` snapshot: JSONL pairing, harness wiring, profile hashes, shared steady mask, raw table regeneration | 6 files, +259/-229 | `d7f8cc1f4f85e3f7d479783868bedf84d26eae3a2be34b8902f008d43ba964af` |
| `/tmp/<WORK_DIR>/wave9/kld-hygiene/eprof-readonly.patch` | Clean `src-v3` pre-logging baseline: `NC_EPROF_READONLY=1` unload guard plus only the `comp=`/`rate_n=` logging delta | 2 files, +14/-3 | `0cf93e7b755f1d2e98064bf71150dac835214c6b4dab024c5c5644cb665dc58f` |
| `/tmp/<WORK_DIR>/wave9/kld-hygiene-report.md` | This report | n/a | n/a |

Supporting artifacts:

- `/tmp/<WORK_DIR>/wave9/kld-hygiene/offline-verification.log`, SHA-256 `5961e8b14cc5a78d964067729c834c72d2df3d6b9976cc483637e292a7995b52`.
- `/tmp/<WORK_DIR>/wave9/kld-hygiene/eprof-readonly-live-incremental.patch`, SHA-256 `e33599ff8aff0b4693879e09d099606319f1bf07a81af87e2b96eaf40593f622`. This is needed because the shared live `src-pre` HTTP file already contains the logging split; the incremental contains only the missing unload guard (1 file, +7/-1). Use the clean patch when reconstructing the `src-pre` delta from `src-v3`, and this incremental on the current dirty `src-pre`.
- Frozen inputs and hashes: `/tmp/<WORK_DIR>/wave9/kld-hygiene/baseline/SHA256SUMS`. Fixtures and the repeat driver are under `/tmp/<WORK_DIR>/wave9/kld-hygiene/fixtures/`.

## Changes

- `qwen4-strata-kld.py` now reads the last object from multi-row `kld.jsonl`, retains pretty-printed single-object compatibility, reports malformed JSONL line numbers, and requires equal non-empty token digests on both rows. Missing or mismatched digests refuse pairing.
- `nemochonk-kld.sh` passes `--paired-with <control>/kld.jsonl` directly to `compare`; the temporary external merger was removed. It also makes a private profile copy per arm, launches with `NC_EPROF_READONLY=1`, records full source/copy SHA-256 before and after scoring and after every chunk, and refuses write-back in read-only mode.
- `steady.py` and `summarize_sweep.py` share one validity mask for throughput and hit rate: nonzero rate, `finish=length`, and `predicted_n >= TG_TOKENS`. Retrospective tables are recomputed from raw `steady.jsonl`; invalid arms cannot supply base deltas or fall back to short-prompt decode as a steady metric.
- All 32 archived `champ-v4` probes record `predicted_n=383` with `TG_TOKENS=384`. The corrected table therefore marks all eight arms `not comparable`, with no steady mean, hit rate, spread, or delta. The README withdraws the published 50.17 t/s championship instead of contradicting the table.
- The clean engine patch adds no `<csignal>` or autosave line. Its HTTP result is byte-identical to the existing `src-pre` logging split, and its default unload branch still calls `flush_expert_profile()`.

## Verification

Full repeat command, exit 0:

```bash
bash /tmp/<WORK_DIR>/wave9/kld-hygiene/fixtures/run_all_verification.sh 2>&1 | tee /tmp/<WORK_DIR>/wave9/kld-hygiene/offline-verification.log
```

| Check | Receipt |
|---|---|
| Syntax | `bash -n` 1/1; `py_compile` 3/3 files passed |
| JSONL pairing | 6/6 groups passed: multi-row attach, multi-row CLI, pretty JSON, mismatch refusal, missing-digest refusal, malformed-line refusal |
| Steady metrics | 11/11 groups passed; 8/8 archived arms recomputed; 32/32 invalid probes excluded; synthetic extreme invalid rows did not affect either metric |
| Real harness with synthetic executables | 4/4 scenarios produced the expected result and 8/8 receipt groups passed. The reference fixture uses the real binary base layout and the patched production compare tool; only the model executables are fake |
| Profile isolation | Control and arm source/copy SHA-256 stayed `d944dc6b38f6c7de9554d3fe27060ba164997b3a04277a8e138ec6f2c83fb000` before/after and after chunks 0/1; 7/7 fake candidate launches received `NC_EPROF_READONLY=1`; deliberate write-back was refused after chunk 0 |
| Harness pairing | Multi-row control vs arm produced b=1, c=0, n=6 with digest `8334b97b99c49618`; a changed digest was refused before README generation |
| Engine patch scope | 4/4 static checks passed; clean and live unload prefixes are identical and no autosave/`<csignal>` addition is present |
| `git apply --check` | 6/6 passed: three frozen-baseline checks and three read-only live-tree checks |
| Applied content | 9/9 patched files matched the tested work copies byte-for-byte |

The archived run IDs and PCIe column are preserved from the prior table because only arm 2's log survives in `champ-v4`; this is disclosed in both corrected documents. Every steady column, delta, and status is regenerated from raw JSONL.

## Repository state

- I created no branch or commit and made no edit in the live checkouts. All my writes are under `/tmp/<WORK_DIR>/wave9/`; existing dirty work was snapshotted rather than overwritten.
- Live `l3ms` HEAD at report time: `dec3d57d8263395efc909723d853f8ea65045c7f` (`main`, already dirty and moving during other seats' work).
- `src-pre` and `src-v3` HEAD: `545158e5bb1efe057a134a6117883744731b8b47` (both already dirty).
- The KLD patch's baseline is the frozen live-worktree snapshot, not clean `l3ms` HEAD. The clean engine patch's baseline is the frozen `src-v3` pre-logging snapshot. Exact file hashes are in `baseline/SHA256SUMS`.

## Not run and remaining risks

- No real Strata/llama.cpp executable, model weights, GPU benchmark, CUDA/HIP/SYCL build, full repository `tools/check`, or serving operation was run. The C++ engine edits received static scope and patch-application checks, not a compiler run.
- This wiring does not create the missing reference-floor per-position row or candidate full-vocab KLD. Real promotion remains blocked pending those data and a valid steady-state rerun.
- The read-only guard covers `unload()` as requested. Autosave/signal-write paths were intentionally not changed and still need separate review if they are enabled during a measurement arm.

