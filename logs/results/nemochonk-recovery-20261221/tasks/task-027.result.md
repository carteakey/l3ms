> Sanitized archive of `.local/nemochonk-recovery/tasks/task-027.result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 8 result: candidate KLD path for the NemoChonk quality gate

**Seat:** nemocuda
**Task:** Give `bench-models/nemochonk-kld.sh` a candidate KLD path (CPU-only, no GPU)
**Approach chosen:** **A** — full-vocab fp32 logits dump via a new `--score-logits FILE` flag

## Why approach A over B

Approach A has the least new memory pressure because the full-vocab fp32 logits are **already on the host**.
The score loop in `nc_main.cpp` calls `eng.forward_tokens(..., need_full_logits=true, out_last_logits=&slogits, ...)`
on every scored position. Inside `nc_engine.cu` (`forward_input_impl`, ~line 5585), when `need_full_logits &&
out_last_logits`, the engine does `cudaMemcpyAsync(out_last_logits->data(), gl.d_logits, vocab_size * sizeof(float),
cudaMemcpyDeviceToHost, ...)` — the entire 262,144-entry fp32 logits row is already copied to the host vector
`slogits` before `score_emit` runs. The existing code then throws all but the argmax away.

Approach A simply also writes `slogits` to a file. Zero new VRAM, zero new host allocation beyond the
`std::ofstream` buffer. Approach B (`--kl-base`) would require parsing llama.cpp's uint16-quantized base file
format (per-row scale/min_log_prob headers + quantized log-probs), dequantizing, and computing KLD incrementally
— a whole new code path with new bug surface, for zero memory benefit.

Additionally, `bench-models/qwen4-strata-kld.py` already has a `read_dump()` function that reads exactly the
format written here (int32 `[n_vocab, n_rows]` header + float32 rows), so the gate script can use the existing
`compare` code path without `--hashes` and get KLD, top-1, ppl, p99, max — no changes to the Python tool needed.

## What changed

All changes are in `engine/src/nemochonk/nc_main.cpp` (the only file touched). The patch is against the
src-pre dirty state (commit `ef30d58` in the worktree, which is `545158e` + src-pre's uncommitted diff).

| Location | Change |
|---|---|
| `nc_main.cpp:158-159` | Usage text for `--score-logits FILE` |
| `nc_main.cpp:553` | Added `score_logits_path` to the `std::string` declaration |
| `nc_main.cpp:640` | Argument parsing: `else if (a == "--score-logits") score_logits_path = nx();` |
| `nc_main.cpp:799-820` | Open binary logits file, write `int32 [vocab_size, n_score_rows]` header |
| `nc_main.cpp:826-833` | Inside `score_emit`: write `slogits.data()` as raw fp32 row before the existing argmax text output |
| `nc_main.cpp:878-882` | Flush logits file, print `[nc] score logits: ...` summary line |

## Exact CLI shape the gate script would call

```bash
# Current (top-1 only):
$CAND_BIN --model $MODEL ... --score-tokens $TOKDIR/chunk$c.tok --score-out $D/strata-c$c.hashes

# With KLD (add one flag):
$CAND_BIN --model $MODEL ... --score-tokens $TOKDIR/chunk$c.tok \
    --score-out $D/strata-c$c.hashes --score-logits $D/strata-c$c.logits

# Then score with the existing compare tool (no --hashes, add --follow):
$PY bench-models/qwen4-strata-kld.py compare $BASE $D/strata-c*.logits --follow \
    --label strata-nemochonk --reference 'llama.cpp f16, same GGUF' --floor $FLOOR --out $D/kld.jsonl
```

The `--follow` flag is required because the score path writes rows in scored-position order
(`first..n_sid-2`), and `--follow` maps dump row `k` to position `first + k`, which is exactly how the
base file's per-chunk rows are indexed (`j = p - first`).

## File format

Binary, little-endian, matching `qwen4-strata-kld.py:read_dump()`:

```
offset  0: int32  n_vocab   (262,144)
offset  4: int32  n_rows    (n_sid - 1 - first; e.g. 511 for n_sid=1024, first=512)
offset  8: float32[n_rows][n_vocab]  raw logits, row-major, one row per scored position
```

Row `k` holds the logits after consuming tokens `0..first+k` (teacher-forced), i.e. the prediction for
position `first + k + 1`. This is the same convention as the existing `--score-out` text rows and the same
convention llama.cpp's `--kl-divergence-base` uses.

## Expected bytes per position

- vocab_size = 262,144 (from `nc_config.hpp:47`)
- fp32 = 4 bytes/element
- **Per row: 262,144 * 4 = 1,048,576 bytes (exactly 1 MiB)**
- 2-chunk gate (1,022 scored positions total, 511/chunk): ~511 MiB per chunk file, ~1,022 MiB total
- 8-chunk gate (4,088 scored positions total, 511/chunk): ~511 MiB per chunk file, ~4 GiB total
- Header: 8 bytes per file

Rows are appended sequentially to the file as each position is scored. The full matrix is never materialized
in RAM — only the current position's row exists in `slogits` (already allocated by the existing code path).

## Constraints compliance

| Constraint | How it is met |
|---|---|
| Exact, not approximated | Writes the same fp32 `slogits` values the argmax is computed from — the exact logits from `gl.d_logits` after the LM head, copied D2H by the existing `forward_tokens` path |
| Opt-in, default-off | New `--score-logits` flag; when absent, `lfs.is_open()` is false and nothing changes |
| No new VRAM beyond a single position row | Zero new VRAM — the logits are already on host in `slogits`; the patch only adds a file write |
| Must not perturb argmax or token accounting | The logits write happens inside `score_emit` before the existing argmax computation, reads the same `slogits` vector, and does not modify it. The `sofs` text output is byte-identical. No engine state is touched |

## What was NOT verified (no GPU available)

- **Actual logits values**: The binary was compiled but never run (RTX 4070 is busy with the serialized
  benchmark). The fp32 values written are whatever `forward_tokens` produces — this patch does not change
  the compute path at all, only adds a file write of data already on host.
- **End-to-end KLD number**: Cannot run the gate without the GPU. The compare tool path (`read_dump` +
  `log_softmax` + KLD accumulation) is pre-existing code that was already used for the Qwen4 gate.
- **File size on disk**: Expected ~1 MiB/row is arithmetic from vocab_size=262,144 and fp32=4 bytes;
  not measured from a real run.
- **`eng.config().vocab_size` at header-write time**: The header is written before the first
  `forward_tokens` call. `config()` returns `cfg_` which is populated at engine load time (before any
  forward pass), so `vocab_size` should be correct. This is verified by code reading, not execution.

## Compile receipt

```
$ mkdir -p /tmp/<WORK_DIR>/wave8/nemocuda-wt/build-nemocuda
$ cd /tmp/<WORK_DIR>/wave8/nemocuda-wt/build-nemocuda
$ cmake ../engine/src/nemochonk -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=89
-- The CXX compiler identification is GNU 16.2.1
-- The CUDA compiler identification is NVIDIA 13.5.79
-- strata-nemochonk: CUDA 13.5.79 using CMAKE_CUDA_ARCHITECTURES = 89
-- Configuring done (2.6s)
-- Generating done (0.0s)

$ ninja
[3/14] Building CXX object CMakeFiles/nemochonk_core.dir/nc_cpu_mxfp4_avx2.cpp.o
[7/14] Building CUDA object CMakeFiles/nemochonk_core.dir/nc_kernels.cu.o
[8/14] Building CXX object CMakeFiles/strata-nemochonk.dir/nc_main.cpp.o
[11/14] Building CUDA object CMakeFiles/nemochonk_core.dir/nc_engine.cu.o
[12/14] Linking CXX static library libnemochonk_core.a
[13/14] Linking CXX executable nc_unit_test
[14/14] Linking CXX executable strata-nemochonk

(pre-existing stb_image.h unused-variable warnings only; none from the changed code)

$ strings strata-nemochonk | grep -c score-logits
4
```

Binary: `/tmp/<WORK_DIR>/wave8/nemocuda-wt/build-nemocuda/strata-nemochonk` (7,515,896 bytes)

## Patch verification

```
$ git -C /tmp/<WORK_DIR>/wave8/verify-wt apply --check /tmp/<WORK_DIR>/wave8/nemocuda-logits.patch
PATCH APPLIES CLEAN
```

The patch applies cleanly against the src-pre baseline state (commit `ef30d58` = `545158e` + src-pre's
uncommitted diff). 84 lines, single file: `engine/src/nemochonk/nc_main.cpp`.

## How a 1-line diff of the emitted KLD against the reference floor should read

The reference floor (`ref-rerun-floor.log`) shows `Mean KLD: -0.000000 ± 0.000000` (llama.cpp f16 vs itself).
The q8_0-KV yardstick from AGENTS.md is KLD well under 0.013. A candidate KLD pass should read:

- `kld_mean` in `kld.jsonl` should be **well under 0.013** (the q8_0-KV yardstick)
- `kld_mean` should be within ~2x the binomial standard error of the floor's KLD
- `top1_agree` should be within the binomial noise band of the floor's top-1 (99.976% at 8 chunks)
- If `kld_mean` exceeds 0.013, the one-switch-off ablation arms (raw0, evict0, devroute0, etc.) identify
  which switch is responsible

Concretely, the `metric` field in the row should change from `"top1-only (window hashes)"` to
`"llama-perplexity --kl-divergence"`, and `kld_mean`, `kld_p99`, `kld_max`, `ppl` fields should appear
(populated by the existing compare tool code path, currently unused for this engine).

## Source lines cited

- `nc_main.cpp:155-160` — usage text block for score flags
- `nc_main.cpp:551-553` — score path variable declarations
- `nc_main.cpp:636-641` — score flag argument parsing
- `nc_main.cpp:757` — `if (!score_tokens_path.empty())` score path entry
- `nc_main.cpp:793-797` — `sofs` open (existing)
- `nc_main.cpp:799-820` — NEW: `lfs` open + header write
- `nc_main.cpp:822-852` — `score_emit` lambda (NEW: logits write at :826-833)
- `nc_main.cpp:875-884` — NEW: `lfs` flush + summary
- `nc_engine.cu:5585-5591` — existing D2H copy of full-vocab logits to `out_last_logits` (the data source)
- `nc_engine.hpp:332` — `const NcConfig& config() const { return cfg_; }` (vocab_size accessor)
- `nc_config.hpp:47` — `int vocab_size = 262144;`
- `qwen4-strata-kld.py:40-47` — `read_dump()` format this patch writes
- `qwen4-strata-kld.py:253-270` — compare loop that consumes the dump (KLD, top-1, ppl)

