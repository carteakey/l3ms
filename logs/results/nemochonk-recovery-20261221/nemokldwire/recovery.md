> Sanitized archive of `.local/nemochonk-recovery/nemokldwire/recovery.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Recovery result: nemokldwire

Task: `task-013`; recovery dispatch `disp-015`.
Recovery record: `2026-12-19T20:45:13Z`.
Outcome: **requested source artifacts restored and fresh CPU-only verification passed.** All three patches, the baseline manifest, and the original verification log match their original SHA-256 values exactly. Transient generated outputs were regenerated; limits are listed below.

Recovery root: `<L3MS_ROOT>/.local/nemochonk-recovery/nemokldwire/` (called `REC` below).

## Constraints and live-tree overlap

- No GPU, model launch, benchmark, commit, push, serving change, heavy build, or new worktree was used. The fresh run used only lightweight Python syntax compilation and synthetic executables.
- No tracked file in the live checkouts was edited. All recovery writes stayed under the authorized ignored `REC` directory; `TMPDIR`, `TEMP`, and `TMP` also pointed to `REC/tmp`.
- The current uncommitted live `bench-models/nemochonk-kld.sh` is the **original pre-delivery baseline**, SHA-256 `68545b65498e634d60212c0fb4a1b6b43c36c3235b4a217b4a3c6bdfd34871c1`. It still contains the old `PAIRED_TOOL` / `PAIREDEOF` merger and none of the delivered read-only or shared-mask changes. It was preserved and copied, not overwritten.
- The other nine relevant live files also matched their original baseline hashes. `recovery-live-hashes.before` records them; `sha256sum -c` reported 10/10 `OK` after the fresh run.
- Live HEAD at recovery: `dec3d57d8263395efc909723d853f8ea65045c7f`. `src-pre` and `src-v3` HEAD: `545158e5bb1efe057a134a6117883744731b8b47`.

## Intended baselines

- `kld-gate-wiring.patch`: the frozen original live-`l3ms` worktree snapshot in `baseline/l3ms/`, **not clean HEAD**. Its six input files and `l3ms-preexisting.diff` match the original manifest.
- `eprof-readonly.patch`: the frozen `src-v3` pre-logging snapshot in `baseline/src-v3/`. It contains the unload guard and clean `comp=`/`rate_n=` delta.
- `eprof-readonly-live-incremental.patch`: the frozen dirty `src-pre` snapshot in `baseline/src-pre/`, whose HTTP file already contains the logging split. This variant contains only the missing unload guard.
- `baseline/SHA256SUMS` covers all three baselines and all three pre-existing diff files. Its recovered hash is exactly the original `a167862e64b71e026875e13975819c9a7e4b6171f15ee6a4b1fe7c07ad68101e`.

## Recovered artifacts

| Path under `REC` | SHA-256 | Recovery status |
|---|---|---|
| `kld-gate-wiring.patch` | `d7f8cc1f4f85e3f7d479783868bedf84d26eae3a2be34b8902f008d43ba964af` | Exact original match; 738 lines, 42,878 bytes; 6 files, +259/-229 |
| `eprof-readonly.patch` | `0cf93e7b755f1d2e98064bf71150dac835214c6b4dab024c5c5644cb665dc58f` | Exact original match |
| `eprof-readonly-live-incremental.patch` | `e33599ff8aff0b4693879e09d099606319f1bf07a81af87e2b96eaf40593f622` | Exact original match |
| `baseline/SHA256SUMS` | `a167862e64b71e026875e13975819c9a7e4b6171f15ee6a4b1fe7c07ad68101e` | Exact original match |
| `offline-verification.log` | `5961e8b14cc5a78d964067729c834c72d2df3d6b9976cc483637e292a7995b52` | Exact original match; 4,531 bytes |
| `fixtures/` | see `recovery-fixtures.sha256` | Sixteen source/input files restored from chat context and exercised successfully |
| `recovery-verification.log` | `0cb3ff8a4b1a95d7ad8d4f036cac1ff6603250724c1f35ede4a1e4cb43e22618` | New fresh-run evidence, not an original artifact |
| `recovery-fixtures.sha256` | `6800e8d38ec70a1ec7cd2a1301e3cd11c4c499c6bb29f6a3aaabe2e1779b2603` | New manifest of recovered fixture bytes |

`recovery-artifacts.sha256` collects the primary hashes above. The original archived spec and result remain under `.local/nemochonk-recovery/tasks/task-013.{spec,result}.md`.

## Exact fresh verification command and result

The original command was not rerun because it wrote under `/tmp`. The recovered fixture scripts were left unchanged; only the environment and output log name were adapted:

```bash
REC=<L3MS_ROOT>/.local/nemochonk-recovery/nemokldwire
export TMPDIR="$REC/tmp" TEMP="$REC/tmp" TMP="$REC/tmp"
export GIT_CEILING_DIRECTORIES="$REC"
set -o pipefail
bash "$REC/fixtures/run_all_verification.sh" 2>&1 | tee "$REC/recovery-verification.log"
sha256sum -c "$REC/recovery-live-hashes.before"
```

`GIT_CEILING_DIRECTORIES` was probed first: Git reported `fatal: not a git repository` inside the recovery apply directory, proving that actual patch application could not discover the parent live checkout.

Fresh result: exit 0 and `ALL OFFLINE CHECKS PASSED` at `2026-12-19T20:44:45Z`.

- `bash -n` 1/1 and `py_compile` 3/3 passed.
- JSONL pairing: 6/6 groups passed, including multi-row input, pretty JSON, malformed input, and missing/mismatched digest refusal.
- Steady metrics: 11/11 groups passed; 8/8 archived arms recomputed and 32/32 invalid probes excluded.
- Production harness with synthetic executables: 4/4 expected scenarios and 8/8 receipt groups passed. Profile SHA-256 stayed `d944dc6b38f6c7de9554d3fe27060ba164997b3a04277a8e138ec6f2c83fb000`; 7/7 launches received `NC_EPROF_READONLY=1`; deliberate write-back was refused.
- Engine scope: 4/4 checks passed.
- `git apply --check`: 6/6 passed across frozen baselines and read-only live trees.
- Applied content: 9/9 files matched the reconstructed work copies byte-for-byte.
- Live preservation: 10/10 recorded live hashes remained `OK`. No fresh output under `fixtures/runs`, `fixtures/apply`, or `work` contains the old `/tmp/<WORK_DIR>` path.

## Not recovered byte-for-byte

- The reboot deleted the original generated `fixtures/runs/` and `fixtures/apply/` directories. Fresh equivalents now exist. `fixtures/runs/` contains new timestamps and recovery absolute paths, so those logs and JSONL files are **not** original bytes. `fixtures/apply/` again passed all nine content comparisons, but original directory metadata was not recovered.
- The archived report did not record per-fixture source hashes. Fixture scripts and small text inputs were restored from chat context, with original sizes checked where available and all scripts exercised successfully. `recovery-fixtures.sha256` documents the recovered bytes; it is not independent proof against an original per-file hash manifest.
- Original file timestamps and metadata were not recovered. Content and executable behavior were the recovery targets.
- No real model, GPU benchmark, engine build, or promotion gate was run. The recovery verifies artifact identity and offline behavior only; the promotion limitations in the original report remain unchanged.
