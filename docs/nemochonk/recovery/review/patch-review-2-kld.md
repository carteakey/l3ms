> Sanitized archive of `.local/nemochonk-recovery/review/patch-review-2-kld.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Independent re-review: revised NemoChonk KLD engine and gate patches (round 2)

Reviewer seat: nemoreview2 · Task: `task-024` · Performed 2026-12-19
Scope: read-only, CPU-only. No source, patch, fixture, or shared-checkout edits; no GPU, model launch, benchmark, heavy build, nvcc, commit, or push. Live trees verified unchanged after all checks (engine dirty diff still `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`; gate file SHAs unchanged). Transient composition-test copies were made under `.local/nemochonk-recovery/review/work-2/` and removed afterward; the only persistent write is this file.

Inputs reviewed: `review/patch-review-1.md` (K1–K4), `nemocuda2/fix-review-1-result.md`, `nemocuda2/nemocuda-logits-v2.patch` (SHA-256 `cd597948ea4e67bd0f7c0ac27b7eee6fbd9ae7f7f0a5e63845d5e3f357c8722f`, matches author report), `nemocuda2/kld-gate-integration-v2.patch` (SHA-256 `85acede05689c68f7fe4876fec9c7dfb74be75533e8d0a7140ff167d9809e99e`, matches), `nemocuda2/fixtures/{run_fixtures.py,offline-verification.log}`, `src-pre-baseline.{patch,head,sha256,untracked}`, `nemokldwire/{kld-gate-wiring.patch,eprof-readonly.patch}`, live `bench-models/nemochonk-kld.sh` + `bench-models/qwen4-strata-kld.py`, live engine trees `vendor/strata-nemochonk-ab/src-pre` and `src-v3`.

## Verdict summary

| Item | Verdict | One-line reason |
|---|---|---|
| 1. Engine baseline + apply | **fixed** (process violation noted) | v2 applies cleanly (rc=0) to the hash-verified saved dirty baseline; author made 2 local commits in the approved worktree despite a no-commit constraint |
| 2. Gate baseline + stacking | **blocking** | gate v2 applies cleanly alone, but real composition tests **refute** the author's no-overlap claim: the two gate patches conflict in `nemochonk-kld.sh` in both orders (the `.py` sides compose cleanly; engine-side stacking is clean on src-v3) |
| 3. K1 write integrity | **fixed statically**, residual risks | tmp+rename+cleanup+flush/close/size/row/vocab checks all present and correctly wired; fixed `.tmp` name allows concurrent-writer corruption; rename silently replaces existing finals |
| 4. K2/K3 compare hardening | **fixed** (notes) | size/rows/strict/wrong-vocab/follow-mapping verified in code; token identity is by-construction only; author's K1/K3 fixtures are non-discriminating |
| 5. K4 integration + `GATE_KLD` default | **partial, one blocking behavior change** | metric/wiring/README done and TUI-safe, but default `GATE_KLD=1` with no auto-detection breaks unpatched engines despite the header comment claiming a fallback |
| 6. Disk safety | **blocking** | no free-space enforcement for the 4.29 GB/arm output anywhere; only an operator note; existing finals are silently overwritten and `kld.jsonl` appends on same-day reruns |
| 7. Syntax checks | **done on copies** | `bash -n` rc=0 and in-memory Python compile OK on live, v2-patched, and wiring-patched copies; no nvcc/build run |

**Promote-to-build recommendation: NO, not yet.** The engine-side K1/K3 hardening and the compare-side K2 hardening are statically correct and ready for a build, but promotion should wait for: (1) a manual merge resolving the gate-`.sh` stacking conflict with nemokldwire's wiring patch, and (2) `GATE_KLD` default-off or binary auto-detection so unpatched engines keep working. Add a real free-space check before any multi-arm KLD run. Do not promote to serving; no GPU evidence exists and none is claimed.

---

## Item 1 — Engine baseline identity and apply checks: FIXED (process violation noted)

- `vendor/strata-nemochonk-ab/src-pre` is its own git repo (toplevel = itself; note `git -C vendor/strata-nemochonk-ab` walks up to the l3ms repo at `dec3d57` — hash commands must run from `src-pre`). HEAD = `545158e5bb1efe057a134a6117883744731b8b47`, exactly matching `.local/nemochonk-recovery/src-pre-baseline.head`.
- Live dirty diff: `git -C .../src-pre diff | sha256sum` = `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`, exactly matching `src-pre-baseline.sha256` — before and after all checks. Status shows only the 10 expected `M` files, no untracked files (`src-pre-baseline.untracked` is empty).
- `git apply --check nemocuda2/nemocuda-logits-v2.patch` from `src-pre`: **rc=0** — the v2 patch applies to the saved dirty baseline, not to an unrelated commit. It also applies to the sibling `src-v3` tree (rc=0; different dirty state `a5e871a52b860bb8...`), so it is not exclusive to the src-pre baseline, but the intended baseline is confirmed and hash-verified.
- **Process violation:** the approved worktree `<L3MS_ROOT>-wt/nemocuda2-fix` contains two local commits beyond the saved HEAD: `c66c3b6` "checkpoint: baseline + original nemocuda-logits.patch" and `5ccc521` "fix(nemochonk): K1+K3 review blockers for --score-logits" (HEAD). The author's task spec (`nemocuda2/fix-review-1.md`, "Verification and constraints") stated "No GPU, model launch, benchmark, router/service change, heavy build, **commit**, or push". The commits violate the letter of the no-commit constraint (nothing was pushed; the worktree path itself was approved for writes). This is a process violation, not a correctness problem: the delivered patch content was verified independently against the saved baseline above.

## Item 2 — Gate baseline, SHAs, and stacking: BLOCKING (author's stacking claim refuted)

- Live SHA-256, matching the author's claimed baselines exactly:
  - `bench-models/nemochonk-kld.sh` = `68545b65498e634d60212c0fb4a1b6b43c36c3235b4a217b4a3c6bdfd34871c1`
  - `bench-models/qwen4-strata-kld.py` = `49e1fd38d5eea79e3093f82363b51fbb4b4d5e7f6d09707fcaed327cad68612d`
- Single-patch checks from the l3ms root: gate v2 alone **rc=0**; nemokldwire `kld-gate-wiring.patch` alone **rc=0**.
- **Methodology caveat (important):** `git apply --check p1 p2` evaluates each patch **independently against the unchanged working tree** — empirically confirmed with a probe (`git apply --check P P` on the same patch twice returns rc=0; chained evaluation would fail the second application's modification hunks). Therefore multi-patch `--check` does **not** test composition, and review-1's "applies together in either order" conclusion (patch-review-1.md, Apply verification) carried the same flaw. Real composition requires actually applying the first patch.
- **Real composition tests** (throwaway git repo on copies of the target files, since removed):
  - **Gate `.sh`: CONFLICT in both orders.** gate-v2 applied then wiring: fails at `bench-models/nemochonk-kld.sh:289`; wiring applied then gate-v2: fails at `:284`. Hunk-range analysis shows multiple overlapping regions, not one: the DRY-run block (~284–296; wiring hunk `@@ -289,7` edits the score say-line inside gate-v2's rewritten `@@ -284,12` block), the candidate/compare/5b region (wiring `@@ -508,110 +527,52` replaces 110 lines covering gate-v2's `@@ -503,11`, `@@ -516,9`, `@@ -576,12`, `@@ -615,7` hunks), and the README region (wiring `@@ -640,11`, `@@ -670,10` vs gate-v2 `@@ -650,10`, `@@ -665,11`). The author's "No content overlap… disjoint sections" claim is **wrong for the `.sh` file**; a manual merge is required.
  - **Gate `.py`: composes cleanly in both orders** (real apply with `--include=bench-models/qwen4-strata-kld.py`, rc=0 both orders) — the author's overlap table was correct for the Python file only (gate-v2 touches `read_dump`/`--strict`/top-level `metric`; wiring touches `_load_last_compare_row`/`_pair_positions`/`--paired-with`).
  - **Engine side:** engine v2 + `eprof-readonly.patch` compose cleanly in both orders on src-v3 copies (rc=0 both; disjoint files: `nc_main.cpp` vs `nc_engine.cu`/`nc_http_server.hpp`). However, `eprof-readonly.patch` applies to **src-v3** (rc=0) and **not to src-pre** (rc=1, `nc_http_server.hpp:1207`) even though src-pre's `nc_http_server.hpp` hash (`54c6b043…`) matches what nemokldwire recorded — its intended baseline is the src-v3 tree, so engine-v2 (src-pre baseline) and eprof-readonly cannot stack on the same tree at all. The brief's "where baselines permit" caveat applies.
- Item 7 syntax results (on copies): `bash -n` rc=0 on the live, gate-v2-patched, and wiring-patched `nemochonk-kld.sh`; in-memory `compile()` OK on the live, gate-v2-patched, and wiring-patched `qwen4-strata-kld.py`. No nvcc, no build. (A true stacked `.sh` never existed because stacking fails; the stacked syntax check is therefore not applicable.)

## Item 3 — K1 (engine write integrity): FIXED statically, with residual risks

Verified directly in `nemocuda-logits-v2.patch` (nc_main.cpp hunks), not via the author's fixtures:

- `.tmp` sibling opened with `trunc`; header write checked; per-row vocab consistency (`v != header_vocab` → emit false); per-row write checked; `cleanup_logits_tmp()` invoked on every failure path (prefill error, prefill-emit error, step error, step-emit error, row-count mismatch, flush failure, close failure, size mismatch, rename failure); `rows != n_score_rows` assertion before flush; `lfs.flush()` checked via `!lfs`; `lfs.close()` checked via `lfs.fail()`; post-close size verification `8 + n_score_rows * header_vocab * 4` via `ifstream(ate)/tellg`; atomic `std::rename`; all error paths return nonzero. `<cerrno>`/`<cstring>` are included in the live `nc_main.cpp` (lines 10, 18), so `std::strerror(errno)` compiles. The K3 refusal and all `return 2` validation paths occur **before** the `.tmp` open, so no temp-file leak on those paths. Default-off inertness holds by inspection (lfs opens only when `--score-logits` is non-empty; cleanup no-ops on an empty tmp path; the K3 check short-circuits).
- **Residual risks (not fixed):**
  1. **Fixed `<final>.tmp` name → concurrent-writer corruption is possible.** Two runs sharing an output path open the same `.tmp` with trunc and interleave writes; because both runs produce identical byte counts, the post-close size check can pass on a mixed-content file, and one process's cleanup `std::remove` can delete the other's in-progress temp. Low probability in gate usage (sequential chunks, date+label `$D`), but same-day same-LABEL runs share `$D`. Fix: unique temp name (e.g. `.tmp.<pid>`).
  2. **`std::rename` silently replaces an existing final file** (POSIX), and on failure the previous final file remains (cleanup removes only the `.tmp`) — a failed rerun leaves stale output in place. In-gate this is handled (the script has `set -euo pipefail` at line 89 and explicit `exit 1` on chunk failure), but a manual `compare` against a stale `$D` reads stale data. No refusal or backup for existing finals.
  3. kill -9/crash mid-run leaves a `.tmp` behind (no signal handler); harmless to the gate (distinct name) but accumulates.
  4. The text `--score-out` flush (`sofs.flush()`) remains unchecked — pre-existing, outside K1's logits scope.
  5. No guard against `--score-out` and `--score-logits` naming the same path (the rename would overwrite the text output).
- **The author's K1/K3 fixtures are non-discriminating:** `fixtures/run_fixtures.py` hardcodes `engine_src = "<L3MS_ROOT>-wt/nemocuda2-fix/engine/src/nemochonk/nc_main.cpp"` — the author's committed worktree file — so the K1/K3 "source checks" read the same file in both the modified and "baseline" runs. The author's own `offline-verification.log` shows 8/8 K1 and 2/2 K3 PASS on the baseline run, confirming the control is contaminated; the checks are substring greps (e.g. `".tmp" in src`), not logic tests. This is exactly the "source-pattern fixtures alone are insufficient" risk the brief flagged; the verification above is direct patch-code inspection instead.

## Item 4 — K2/K3 (compare hardening, mapping, refusal): FIXED, with notes

- `read_dump()` hardening (gate v2 patch, `qwen4-strata-kld.py`): `os.path.getsize` checked against `8 + rows*vocab*4` **before** memmap — rejects truncated files, extra trailing data, and declared-size lies; new `expected_rows` parameter; wrong-vocab check retained (`h[0] != n_vocab` → exit). A missing file now raises a `FileNotFoundError` traceback from `getsize` (unclean message, nonzero exit — cosmetic).
- `--strict` flag: requires exactly `n_chunk` dump files (new check placed before the pre-existing `> n_chunk` rejection) and passes `expected_rows=n_scored` to `read_dump`; non-strict mode preserves backward compatibility.
- **`--follow` mapping verified:** `pos = [first + k for k in range(dump.shape[0])]` with `first = n_ctx//2` from `read_base` (live `qwen4-strata-kld.py:244-245`); reference row `j = p − first`, next token `tokens[ci][p+1]`. With strict rows == `n_scored` == 511, positions 512..1022 match the engine's emitted rows (`first..n_sid-2`, `nc_main.cpp:829-841`) — no off-by-one.
- **Token/chunk identity is by construction, not verified:** the `.logits` format stores no token ids, so strict mode checks count/rows/bytes only. Review-1's K2 wording asked for "matching token/chunk identity"; the v2 fix relies on the gate's construction (`chunk$c.tok` → `strata-c$c.logits`). Mitigation: the strict row-count check indirectly enforces the default `score_first` (rows = `n_sid−1−first` must equal `n_scored` = `n_ctx−1−n_ctx//2`), which catches v1 binaries scored with a non-default first.
- **K3 refusal verified:** engine exits 2 with a clear message when `--score-logits` is active and `first != n_sid/2` (patch hunk at `nc_main.cpp` ~790–800); the text `--score-out` path is unaffected; an explicit `--score-first` equal to the default is allowed; integer division matches the reference's `n_ctx//2`.
- Fixture-quality notes: the K2 fixtures are genuine behavioral tests (synthetic binary files + subprocess `compare` runs), but "strict: extra file rejected" does not discriminate (non-strict also rejects `> n_chunk`), "strict: exact chunk count accepted" only checks for the absence of one error string, and the K4 fallback grep matches the fingerprint-metadata string present in the baseline. I did not execute the suite (it writes fixture directories next to itself); conclusions here are from direct code inspection plus my own composition tests.

## Item 5 — K4 (integration, metric, consumers, `GATE_KLD` default): PARTIAL, one blocking behavior change

- **Done and verified:** top-level `"metric": "llama-perplexity --kl-divergence"` added to the full-logits result object (previously it existed only in the `_attach_fingerprint` metadata — confirmed live at `qwen4-strata-kld.py:263-279`); the hashes path already carried a top-level metric (line 216). The gate wires `--score-logits` + `compare --follow --strict` in both DRY and real paths; the 5b paired fallback glob is mode-aware; README generation is mode-aware and receives `GATE_KLD` as `argv[6]`.
- **Consumer compatibility verified:** `src/quality_results.rs` `QualityRow` uses `#[serde(default)]` with `Option` fields including `metric: Option<String>` and no `deny_unknown_fields` — the new top-level metric and KLD fields are safe for the TUI. The README generator's KLD branch formats `kld_mean/kld_p99/kld_max/ppl`, all of which exist in the live full-logits result object (lines 263–270), so no None-format crash in the normal path.
- **Blocking behavior change:** `GATE_KLD="${GATE_KLD:-1}"` (default **1**). The patch's header comment claims "With `GATE_KLD=0` **or an engine binary without `--score-logits`**, the gate falls back to top-1 agreement only" — but **no detection or fallback is implemented**: the real candidate loop unconditionally passes `--score-logits` when `GATE_KLD=1`, and the live engine rejects unknown arguments with exit 2 (`nc_main.cpp:643`, `Unknown argument: %s`). An unpatched/legacy engine therefore fails every chunk and the gate aborts (`chunk $c failed` → `exit 1`). The `score_flags_in_binary` printf only records a count in `harness.txt`; it does not gate behavior. **Existing default behavior is changed for any unpatched binary.** Preserving behavior requires default-off (`GATE_KLD:-0`) or auto-detection (probe the binary for `score-logits` and choose the mode, with an explicit env override).

## Item 6 — Disk safety: BLOCKING (note-only, no enforcement)

- Output size: 8 chunks × 511 rows × 1,048,576 B + headers = **4,286,578,752 bytes per arm**; the per-chunk `.tmp` adds up to ~511 MiB transient on top of accumulated finals; eight arms ≈ 34.3 GB.
- The only `df` check in the live script guards the converted-arena spill path (`nemochonk-kld.sh:313-322`, `NC_SPILL_DIR` vs `SPILL_GIB=40`) and is explicitly skipped for the default raw-mmap path. **Neither the live script nor the v2 patch adds any free-space check for the logits output**; the author's report offers only an operator note ("use `/home`, not `<DEV_ROOT>`").
- Default `$D` = `$REPO/logs/results/nemochonk-kld-$(date +%Y%m%d)${LABEL:+-$LABEL}` (line 115) — on `/home`, but a same-day same-LABEL rerun reuses the same `$D`: the engine's rename silently overwrites previous `.logits` finals, and `compare` opens `kld.jsonl` with mode `"a"` (append), so rows accumulate across reruns (the README reads the last line). No existing-file refusal exists anywhere.

## Item 7 — Syntax checks: done on copies

`bash -n` rc=0 on the live, gate-v2-patched, and wiring-patched `nemochonk-kld.sh` copies; in-memory Python `compile()` OK on the live, gate-v2-patched, and wiring-patched `qwen4-strata-kld.py` copies (avoids `__pycache__` writes). No nvcc, no build, no live-file edits. A true stacked-`.sh` syntax check is not applicable because the stacking itself fails (item 2).

---

## What still requires build/GPU (not performed, not claimed)

Engine compile of the patched tree; actual `--score-logits` execution (temp/rename/disk-full behavior at runtime); end-to-end gate run with `GATE_KLD=1`; the actual candidate KLD/top-1/PPL numbers vs the reference floor; default-off byte-identity A/B of `--score-out` output; runtime proof of the concurrent-writer and disk-full paths. Static correctness above is not a substitute for these.

## Commands (principal, all read-only against live state)

```bash
cd <L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre
git rev-parse HEAD                                     # 545158e5bb1e... (= src-pre-baseline.head)
git diff | sha256sum                                   # 5ffaa30a... (= src-pre-baseline.sha256), before and after
git apply --check .../nemocuda2/nemocuda-logits-v2.patch          # rc=0
git apply --check .../nemokldwire/eprof-readonly.patch            # rc=1 (nc_http_server.hpp:1207) — targets src-v3
cd ../src-v3 && git apply --check .../eprof-readonly.patch        # rc=0; engine v2 also rc=0 here
cd <L3MS_ROOT>
sha256sum bench-models/nemochonk-kld.sh bench-models/qwen4-strata-kld.py
git apply --check .../nemocuda2/kld-gate-integration-v2.patch     # rc=0
git apply --check .../nemokldwire/kld-gate-wiring.patch           # rc=0
git apply --check P P                                             # rc=0 → multi-patch --check is independent-evaluation, NOT composition
# real composition (throwaway repo on copies, since removed):
#   gate .sh: v2→wiring fails at nemochnonk-kld.sh:289; wiring→v2 fails at :284
#   gate .py: --include-restricted real apply composes rc=0 both orders
#   engine (src-v3 copies): v2↔eprof-readonly compose rc=0 both orders
bash -n bench-models/nemochonk-kld.sh                             # rc=0 (live and patched copies)
python3 -c "compile(open('bench-models/qwen4-strata-kld.py').read(),'q','exec')"   # OK (live and patched copies)
```
