> Sanitized archive of `.local/nemochonk-recovery/nemocuda2/fix-review-1-result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Fix review 1 result: K1-K4 blockers addressed

**Seat:** nemocuda2
**Task:** task-027 (reopened, review round 0)
**Review:** `.local/nemochonk-recovery/review/patch-review-1.md`
**Date:** 2026-12-19
**Constraints honored:** CPU-only, no GPU, no model launch, no benchmark, no router/service change, no heavy build, no push, no edits to shared trees. All writes under `.local/nemochonk-recovery/nemocuda2/` or the approved worktree `<L3MS_ROOT>-wt/nemocuda2-fix`.

## Deliverables

| Artifact | SHA-256 | Size |
|---|---|---|
| `nemocuda-logits-v2.patch` (engine) | `cd597948ea4e67bd0f7c0ac27b7eee6fbd9ae7f7f0a5e63845d5e3f357c8722f` | 10,174 bytes, 185 lines |
| `kld-gate-integration-v2.patch` (gate scripts) | `85acede05689c68f7fe4876fec9c7dfb74be75533e8d0a7140ff167d9809e99e` | 16,244 bytes, 266 lines |
| `fixtures/run_fixtures.py` | `22befc8ef530d3c6140183578fd31e292430d504bed4aa582e0439cbbb116406` | 10,455 bytes |
| `fixtures/offline-verification.log` | `d2a65da5c14dfa6ff0d1df7f9004ea3283c8a9d42a3d32cf9f7bb11ae3393c9f` | 3,323 bytes |

## K1: Final write integrity (engine, `nc_main.cpp`)

**Problem:** Final `lfs.flush()` unchecked, no checked `close()`, no row-count/byte-size assertion, partial files left on failure.

**Fix:**
- Write to `PATH.tmp` sibling, atomically `std::rename()` to final path only after flush + close + size verification all succeed
- `cleanup_logits_tmp()` lambda called on every failure path (prefill error, step error, emit error, row-count mismatch, flush failure, close failure, size mismatch, rename failure)
- Final `rows != n_score_rows` assertion before flush
- Per-row `v != header_vocab` consistency check inside `score_emit`
- Post-close file size verification: `actual_bytes == 8 + n_score_rows * header_vocab * 4`
- Checked `lfs.flush()` (returns error status), checked `lfs.close()` (via `lfs.fail()`)
- Header write failure also removes the temp file

**Source:** `nc_main.cpp` lines ~815-960 in the worktree at commit `5ccc521`.

## K2: Strict comparison and `read_dump()` hardening (`qwen4-strata-kld.py`)

**Problem:** `read_dump()` trusted declared header shape without checking actual file size; compare accepted fewer than `n_chunk` files; no row-count validation.

**Fix in `read_dump()`:**
- New `expected_rows=None` parameter
- `os.path.getsize()` checked against `8 + rows * vocab * 4` before memmapping — rejects truncated files, extra trailing data, and declared-size lies
- `expected_rows` check rejects wrong row counts

**Fix in compare:**
- New `--strict` flag: requires exactly `n_chunk` dump files (was: only rejected `> n_chunk`)
- In strict mode, passes `expected_rows=n_scored` to `read_dump()`
- Non-strict mode preserves backward compatibility (missing files still accepted)

## K3: Non-default `score_first` refusal (engine, `nc_main.cpp`)

**Problem:** Binary header stores only `[vocab, rows]`; `compare --follow` always uses reference `n_ctx//2`. A non-default engine `score_first` would silently misalign rows.

**Fix:** When `--score-logits` is active and `first != n_sid/2`, exit with code 2 and a clear error message explaining the restriction. The text `--score-out` path is unaffected. Chosen over store-and-pass because it requires zero format changes and zero compare-tool changes.

**Source:** `nc_main.cpp` lines ~790-800 in the worktree.

## K4: End-to-end gate integration (`nemochonk-kld.sh` + `qwen4-strata-kld.py`)

**Problem:** Gate still invoked `--score-out` + `compare --hashes`; full-logits result had no top-level `metric`.

**Fix in `qwen4-strata-kld.py`:**
- Added top-level `"metric": "llama-perplexity --kl-divergence"` to the full-logits result object (was only in fingerprint metadata)

**Fix in `nemochonk-kld.sh`:**
- New `GATE_KLD` env var (default `1`): when `1`, candidate invocation adds `--score-logits $D/strata-c$c.logits` alongside `--score-out`, and compare uses `--follow --strict` instead of `--hashes`
- When `GATE_KLD=0`, legacy top-1-only path preserved (opt-out for engines without the patch)
- Dry-run output reflects both modes
- Paired-comparison fallback glob is mode-aware (`.logits` vs `.hashes`)
- README generation is mode-aware: KLD mode shows actual `kld_mean`/`kld_p99`/`kld_max`/`ppl` in the table and explanatory text; hashes mode preserves existing behavior
- Header comment updated to document both modes
- `score_flags_in_binary` check now includes `score-logits`

## Intended baselines

### Engine patch (`nemocuda-logits-v2.patch`)
- **Baseline:** src-pre dirty state = `545158e5bb1efe057a134a6117883744731b8b47` + `src-pre-baseline.patch` (SHA-256 `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`)
- **This patch replaces** the original `nemocuda-logits.patch` (SHA-256 `c93b95f4480c60d713fdb0998c8e3e231398a7a2b2bdd0a45f08f8bcd6c910ef`) — it includes the original feature plus K1+K3 fixes as a single patch
- **Worktree:** `<L3MS_ROOT>-wt/nemocuda2-fix` at commit `5ccc521`

### Gate patch (`kld-gate-integration-v2.patch`)
- **Baseline:** current live main-checkout state of both files:
  - `nemochonk-kld.sh` SHA-256 `68545b65498e634d60212c0fb4a1b6b43c36c3235b4a217b4a3c6bdfd34871c1` (has uncommitted changes vs HEAD `37b5f6e8...`)
  - `qwen4-strata-kld.py` SHA-256 `49e1fd38d5eea79e3093f82363b51fbb4b4d5e7f6d09707fcaed327cad68612d` (matches HEAD, unmodified)
- **Working copies:** `gate-work/` directory with `.baseline` files preserved

## `git apply --check` verification

### Engine v2 patch
```bash
# Extract clean HEAD, apply baseline, check v2 patch
mkdir -p verify && cd verify
git -C <DEV_ROOT>/nemochonk-builds.q3ANvlPZ/strata-nemochonk-cand archive 545158e | tar -x -C .
git apply <L3MS_ROOT>/.local/nemochonk-recovery/src-pre-baseline.patch
git apply --check <L3MS_ROOT>/.local/nemochonk-recovery/nemocuda2/nemocuda-logits-v2.patch
# Result: rc=0, V2 PATCH APPLIES CLEAN
```

### Gate integration patch
```bash
# Init temp repo with baseline files, check patch
mkdir -p verify-gate/bench-models && cd verify-gate
cp <baseline files> bench-models/
git init -q . && git add -A && git commit -q -m baseline
git apply --check <L3MS_ROOT>/.local/nemochonk-recovery/nemocuda2/kld-gate-integration-v2.patch
# Result: rc=0, GATE PATCH APPLIES CLEAN
# Also verified: git apply produces byte-identical content to working copies
```

## Tests run (offline, CPU-only)

**Fixture suite:** `fixtures/run_fixtures.py` — 24 checks, all passing against modified code.

| Category | Tests | Result vs modified | Result vs baseline |
|---|---|---|---|
| K2: file size verification | valid size, short file, extra data, wrong vocab, declared-size lie | 5/5 PASS | 3/5 PASS (extra data + declared-size lie not caught) |
| K2: strict mode | exact count, missing file, extra file, wrong rows, non-strict backward compat | 5/5 PASS | 2/5 PASS (missing file + wrong rows not caught) |
| K4: metric field | top-level metric present, correct value, kld_mean, ppl | 4/4 PASS | not tested (baseline lacks metric) |
| K3: engine source | refusal message present, exit code 2 | 2/2 PASS | n/a (engine source) |
| K1: engine source | .tmp pattern, rename, cleanup, byte verify, row assert, vocab check, flush check, close check | 8/8 PASS | n/a (engine source) |

**Key differentiator:** the baseline `qwen4-strata-kld.py` fails 3 tests that the modified version passes (extra data rejection, strict missing-file rejection, strict wrong-row-count rejection), confirming the fixtures detect the K2 gaps.

**Syntax checks:**
- `python3 -m py_compile qwen4-strata-kld.py` — PASS
- `bash -n nemochonk-kld.sh` — PASS
- `g++ -fsyntax-only -std=c++20` on `nc_main.cpp` — PASS (exit 0)

**Full log:** `fixtures/offline-verification.log`

## Overlap with nemokldwire's `kld-gate-wiring.patch`

The nemokldwire patch (SHA-256 `d7f8cc1f4f85e3f7d479783868bedf84d26eae3a2be34b8902f008d43ba964af`) touches the same two files but for **different features**:

| File | nemokldwire changes | My changes (this patch) | Overlap |
|---|---|---|---|
| `qwen4-strata-kld.py` | `_load_last_compare_row()`, stricter `_pair_positions()` token identity, `--paired-with` help text | `read_dump()` hardening, `--strict` flag, top-level `metric` | None — different functions/sections |
| `nemochonk-kld.sh` | eprof readonly (`NC_EPROF_READONLY=1`), model_ident improvements, floor reuse hardening | `GATE_KLD` mode, `--score-logits` wiring, `--follow --strict` compare, README mode-awareness | None — different sections |

**No content overlap.** Both patches modify the same files but disjoint sections. They should apply cleanly in either order (not verified — would need a merge test when GPU is free). The current dirty `nemochonk-kld.sh` in the main checkout (SHA-256 `68545b65...`) contains yet another set of changes (model_ident, eprof isolation, PAIRED_WITH) that are the baseline for my patch.

**Recommendation:** apply nemokldwire's patch first (it targets the frozen pre-delivery baseline), then apply my gate patch on top. If conflicts arise, they will be in `nemochonk-kld.sh` header comments only.

## What still requires build/GPU

1. **Engine compile:** full CMake/Ninja build of the patched engine (only `g++ -fsyntax-only` was run)
2. **Engine runtime:** actual `--score-logits` execution, temp-file/rename behavior, disk-full handling
3. **End-to-end gate:** full `nemochonk-kld.sh` run with GATE_KLD=1 against the reference base
4. **KLD number:** actual candidate KLD/top-1/PPL vs the reference floor (no GPU evidence claimed)
5. **Disk budget:** 8-chunk fp32 output is ~4.0 GiB per arm; use `/home` not `<DEV_ROOT>` or `<MEDIA_ROOT>`
6. **Patch stacking:** verify nemokldwire + my gate patch apply cleanly together
7. **Default-off A/B:** confirm the patched binary produces byte-identical `--score-out` output when `--score-logits` is absent

## Disk budget note

Per the review's arithmetic: 8-chunk fp32 output = 4,286,578,752 bytes (~4.0 GiB) per arm. Eight independent arms = ~34.3 GB. The gate script writes to `$D` (under `logs/results/`) by default; operators should ensure `$D` is on a filesystem with sufficient space (e.g., `/home` rather than the nearly-full `<DEV_ROOT>` or `<MEDIA_ROOT>`).
