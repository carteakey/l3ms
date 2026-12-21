> Sanitized archive of `.local/nemochonk-recovery/nemocuda2/recovery.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Recovery report: nemocuda2 (task-027)

**Seat:** nemocuda2
**Original task:** wave 8 — candidate KLD path for the NemoChonk quality gate (CPU-only, no GPU)
**Recovery date:** 2026-12-19
**Status:** Patch fully recovered from git object store. Compile receipt survives in archived result.

## What was lost and what survived

| Item | Status |
|---|---|
| `/tmp/<WORK_DIR>/wave8/nemocuda-wt` (worktree) | **Lost** — `/tmp` wiped by reboot; git worktree metadata marked `prunable` |
| `/tmp/<WORK_DIR>/wave8/nemocuda-logits.patch` | **Lost** — was in `/tmp` |
| `/tmp/<WORK_DIR>/wave8/nemocuda.md.result` | **Lost** — was in `/tmp`; archived copy survives at `.local/nemochonk-recovery/tasks/task-027.result.md` |
| Compiled binary `build-nemocuda/strata-nemochonk` | **Lost** — was in `/tmp` |
| Git commits `ef30d58` (baseline) and `063b62f` (feature) | **Survived** — in the object store at `<DEV_ROOT>/nemochonk-builds.q3ANvlPZ/strata-nemochonk-cand` |
| Original spec | **Survived** — `.local/nemochonk-recovery/tasks/task-027.spec.md` |
| Original result report | **Survived** — `.local/nemochonk-recovery/tasks/task-027.result.md` |

## Recovered artifact

**File:** `nemocuda-logits.patch` (this directory)
**SHA-256:** `c93b95f4480c60d713fdb0998c8e3e231398a7a2b2bdd0a45f08f8bcd6c910ef`
**Size:** 4,868 bytes, 84 lines
**Content:** byte-identical to the original delivery — recovered via `git diff ef30d58..063b62f` from the surviving git object store, not reconstructed from memory.
**Stat:** 1 file changed, 39 insertions(+), 1 deletion(-) — `engine/src/nemochonk/nc_main.cpp` only.

## Intended baseline

The patch is against the **src-pre dirty state**, captured as commit:

```
ef30d58f66afdaa6d1e75b92c6f1417c71deac43  baseline: src-pre dirty state (wave 8 starting point)
```

This commit is `545158e5bb1efe057a134a6117883744731b8b47` (upstream HEAD) + src-pre's full uncommitted
diff at the time of the original session. Verified identical to src-pre's current working tree:

```
$ diff <(git show ef30d58:engine/src/nemochonk/nc_main.cpp) \
       <L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk/nc_main.cpp
IDENTICAL
```

The feature commit on top of the baseline:

```
063b62fd449c664544d56cdb4477f8d7e70746e8  feat(nemochonk): add --score-logits for full-vocab fp32 logits dump
```

## Exact `git apply --check` command and result

The baseline tree was extracted to a temporary subdirectory of this recovery directory via
`git archive ef30d58 | tar -x -C <dir>` (not a git worktree — no `git worktree add` was performed),
then checked:

```
$ cd <L3MS_ROOT>/.local/nemochonk-recovery/nemocuda2/verify-baseline
$ git apply --check ../nemocuda-logits.patch
PATCH APPLIES CLEAN
(exit 0, no output from git apply --check)
```

The `verify-baseline` directory was removed after the check passed.

To reproduce the verification:

```bash
RECOVERY=<L3MS_ROOT>/.local/nemochonk-recovery/nemocuda2
mkdir -p "$RECOVERY/verify-baseline"
cd <DEV_ROOT>/nemochonk-builds.q3ANvlPZ/strata-nemochonk-cand
git archive ef30d58 | tar -x -C "$RECOVERY/verify-baseline"
cd "$RECOVERY/verify-baseline"
git apply --check ../nemocuda-logits.patch && echo "PATCH APPLIES CLEAN"
```

Alternatively, against any tree that matches the src-pre dirty state (e.g. a fresh worktree with
src-pre's uncommitted diff applied).

## What the patch does (summary from original report)

Adds an opt-in `--score-logits FILE` flag to the teacher-forced scorer in `nc_main.cpp`. When present,
alongside the existing `--score-out` text rows (`<k> <pos> 1 0 <argmax>`), the engine also writes
full-vocab fp32 logits per scored position to a binary file.

**Why approach A (logits dump) over B (`--kl-base`):** the full-vocab fp32 logits are already on the
host — `forward_tokens(..., need_full_logits=true, out_last_logits=&slogits, ...)` copies the entire
262,144-entry row D2H on every scored position (`nc_engine.cu` ~line 5585). The existing code computes
argmax from `slogits` and discards the rest. The patch simply also writes `slogits` to a file: zero new
VRAM, zero new host allocation beyond the `ofstream` buffer. Approach B would need to parse llama.cpp's
uint16-quantized base format and compute KLD inline — new code path, new bug surface, zero memory benefit.

**Format** (matches `qwen4-strata-kld.py:read_dump()` exactly):

```
offset 0: int32  n_vocab   (262,144)
offset 4: int32  n_rows    (n_sid - 1 - first; e.g. 511 for n_sid=1024, first=512)
offset 8: float32[n_rows][n_vocab]  raw logits, row-major, one row per scored position
```

**Bytes per position:** 262,144 × 4 = 1,048,576 bytes (exactly 1 MiB). Streamed sequentially; the full
matrix is never materialized in RAM.

**Gate script CLI change** (one flag per chunk + compare invocation change):

```bash
# Candidate invocation — add --score-logits:
$CAND_BIN --model $MODEL ... --score-tokens $TOKDIR/chunk$c.tok \
    --score-out $D/strata-c$c.hashes --score-logits $D/strata-c$c.logits

# Compare — drop --hashes, add --follow:
$PY bench-models/qwen4-strata-kld.py compare $BASE $D/strata-c*.logits --follow \
    --label strata-nemochonk --reference 'llama.cpp f16, same GGUF' --floor $FLOOR --out $D/kld.jsonl
```

`--follow` maps dump row `k` to position `first + k`, matching how the base file's per-chunk rows are
indexed (`j = p - first`). The compare tool then emits `kld_mean`, `kld_p99`, `kld_max`, `ppl`, and
`top1_agree` — the `metric` field changes from `"top1-only (window hashes)"` to
`"llama-perplexity --kl-divergence"`.

**Constraints compliance:** exact (same fp32 values the argmax comes from), opt-in/default-off (new flag;
`lfs.is_open()` is false when absent), zero new VRAM (logits already on host), does not perturb argmax
or token accounting (write happens inside `score_emit` before the existing argmax computation, reads but
does not modify `slogits`; `sofs` text output is byte-identical).

## Compile receipt (survives in archived result)

From the original session (2026-12-18), preserved in
`.local/nemochonk-recovery/tasks/task-027.result.md`:

```
$ cmake ../engine/src/nemochonk -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=89
-- The CXX compiler identification is GNU 16.2.1
-- The CUDA compiler identification is NVIDIA 13.5.79
-- strata-nemochonk: CUDA 13.5.79 using CMAKE_CUDA_ARCHITECTURES = 89
-- Configuring done (2.6s)

$ ninja
[8/14] Building CXX object CMakeFiles/strata-nemochonk.dir/nc_main.cpp.o
[11/14] Building CUDA object CMakeFiles/nemochonk_core.dir/nc_engine.cu.o
[14/14] Linking CXX executable strata-nemochonk

$ strings strata-nemochonk | grep -c score-logits
4
```

Binary was 7,515,896 bytes. **Not re-run during recovery** — llama-swap is active and the GPU is busy
(11,313 MiB used); the constraint prohibits heavy builds. The compile receipt from the original session
is the authoritative build verification.

## What could NOT be recovered

- The compiled binary (`build-nemocuda/strata-nemochonk`) — was in `/tmp`; can be rebuilt from the
  recovered patch when the GPU is free.
- The `verify-wt` worktree used for the original `git apply --check` — was in `/tmp`; replaced by the
  `git archive` extraction method described above.
- The original `/tmp` directory structure — entirely gone.

## What was NOT verified (carried over from original report)

- Actual logits values (binary never run — no GPU available then or now)
- End-to-end KLD number (requires GPU gate run)
- On-disk file size from a real run (1 MiB/row is arithmetic from vocab_size=262,144 × fp32=4 bytes)
- `eng.config().vocab_size` at header-write time (verified by code reading: `config()` returns `cfg_`
  populated at engine load, before any forward pass)

## Comparison with nemocuda seat

The `nemocuda` seat is being resumed for a different task (`task-030`). As of this recovery,
its directory (`.local/nemochonk-recovery/nemocuda/`) contains only `recovery-note.md` — no competing
patch. This recovery is the authoritative copy of the `task-027` deliverable. No shared tree
was edited; no new git worktree was created.
