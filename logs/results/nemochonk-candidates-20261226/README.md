# NemoChonk Inference Candidates and Offline Verification (2026-12-26)

Status: **offline analysis, patch, and CPU unit tests only.** GPU execution, model calls, CUDA compilation, speed benchmarks, and quality gates were **not run**. No live config or engine tree was modified, and no candidate is promoted.

## Source Revisions Analyzed

- `ncx-0244`: `3f4f6c0646f56ebc2471355a9664f97252bed416` (Strata v0.2.44 `ncx` + local patches: `6579148ab` AVX-VNNI/hoisted Q8_K, `719f18b87` W2 zero-lane skip, `f8c7d5c8a` PCIe wake-up, `dc2dbe2d1` PR 10932, `b861794ce` `k_iq_tc_w1` accumulators, `3f4f6c064` PR 10758).
- `mx-242`: `ab5cbf0acdaaa9b0ea1635fcf26d1cc84134753f` (`megachonk-v2.4.2-ada`).
- `mx-210`: `aab16ac556fc6bc4c62200578341afa12e98e68f` (`megachonk-v2.1.0-ada`).
- Repository base: `a22939789c3909864f9d11862249307aad210d1b`.
- Target daily profile: `nemochonk-95b-a7b-iq3s-vision` (`IQ3_S`, 128K `q8_0` KV, `DMTP5`, `NCX_SPEC_CPU=0`, `NCX_SPEC_SAMPLED=1`, `temperature=1.0`, `top_p=1.0`, `min_p=0.005`, `--conversation-cache-mib 6144 --conversation-cache-slots 8`, `nemochonk_vision_device: "cpu"` with `NCX_VISION_BORROW` defaulting on).

Note on `nemochonk_vision_device: "cpu"`: keeps the 1.62 GiB vision encoder weights in host RAM (`--vision-mode cpu`) so VRAM stays dedicated to the expert pool, while `NCX_VISION_BORROW` defaults on (`ncx_serve.inc:801`) so image encoding borrows cold expert slots on the GPU (~2.0 s for 1288x728 vs 58.6 s on CPU). Do **not** switch `nemochonk_vision_device` to `"gpu"`.

## Ranked Candidates

| Rank | Candidate | Engine / Type | Likely Benefit | Risk | Evidence |
|---:|---|---|---|---|---|
| 1 | Conversation-cache checkpoint retention cap (`--conversation-cache-ckpts` / `NCX_CONV_CACHE_CKPTS`) | `ncx-0244` isolated source patch ([patch](conv-cache-ckpt-retention.patch)) | Hypothetical **243.84 MiB/chat** blob savings at 86K with `cap=3` (`8 x 243.84 MiB = 1.905 GiB`; raises modeled 86K capacity in 6,144 MiB from **7 -> 8 chats**) or **270.94 MiB/chat** at `cap=2` (`2.117 GiB`) | Very low (opt-in, default `0` is **strictly identical** to original `ncx-0244`; `ncx_park_restore()` and default `need_bytes` accounting untouched) | Source-verified in `ncx_serve.inc` and `ncx_main.cu`; 5/5 offline tests pass via `g++` compiling extracted patched functions alongside unpatched originals |
| 2 | Sampled DMTP-5 gate latch (`spec_gate_sampled=1.0` on 12 GB Ada) | `ncx-0244` zero-rebuild env A/B (`NCX_SPEC_MTPGATE=0`) | Potential decode tok/s lift on `temperature=1.0` requests by preventing one rejected cycle from locking DMTP-5 off for 23+ tokens across requests | Low-medium (may hurt tok/s on very low-acceptance prose) | Source-verified in `ncx_arch.hpp:405`, `ncx_serve.inc:1188-1201`, `ncx_spec2.inc:239,582,648,746`; offline lockout diagnostic passes |
| 3 | On-device IQ expert verify deduplication | `ncx-0244` zero-rebuild env A/B (`NCX_IQ_DEDUP=1`) | Fewer duplicate IQ3_S weight reads on repeated resident experts inside DMTP-5 verify windows (`T=2..6`); bit-exactness with `T=1` is a **source claim pending hardware/quality checks** | Low (may add small grouping-kernel overhead on fast-link Ada) | Source-verified in `ncx_main.cu:2980-2983` and `ncx_iq_experts.cuh:1224-1240` (default off on `ADA`) |
| 4 | Batched sampled logit filter `FAST_CAND` 256 -> 512 | `ncx-0244` minor source patch (deferred) | Avoids re-reading 1 MiB logits twice + 2 extra `cudaStreamSynchronize` calls on uncertain `T=1.0, min_p=0.005, top_k=0` verify rows with 257..512 survivors; **always** doubles per-row copy volume (`+2 KiB/row`, `+16 KiB` at `n_rows=8`, `ncx_serve.inc:443`) | Very low (still falls back when `cnt > 512`) | Source-verified in `ncx_serve.inc:320,403,442-456` |
| 5 | MXFP4 vision margin (`--mmproj-on-demand` with higher `-fitt`) and `CHONK_MM_SMALL_K=1` test gap | `mx-210` / `mx-242` comparison path (no patch) | Restores ~5.6-7.9 s GPU vision encoding on MXFP4 vs 46.2 s CPU if a safe `-fitt` margin is proven; closes untested K=3 kernel gap | Medium (104 MiB free VRAM at `-fitt 512` is too tight for daily use) | Source-verified in `mx-210/tools/server/server-context.cpp:1882`, `mx-242/tools/server/server-context.cpp:1926-1938`, and `mx-242/ggml/src/ggml-cuda/chonk/mm-small-k.cuh:14-20,133-138` |

## Rank 1 Details: Isolated Patch

Patch file: `conv-cache-ckpt-retention.patch` (applies cleanly to `ncx-0244` `3f4f6c064`, touches only `engine/src/nemochonk/ncx/ncx_main.cu` and `engine/src/nemochonk/ncx/ncx_serve.inc`). **Does not modify `ncx_park_restore()` or default `need_bytes` invalid-MTP accounting**, so `cap=0` matches original `ncx-0244` identically.

### Root Cause, Memory Evidence & Exact Call Sites

- Exact GDP checkpoint size (`ncx_serve.inc:73`): `32 * ((3072 + 9216 + 4608) * 3 * 2 + 24 * 64 * 128 * 4) = 28,409,856 B` (`27.094 MiB/ckpt`).
- Exact `q8_0` DSA KV size (`nc_kv_row_bytes(256, Q8_0) = 272 B` from `nc_unit_test.cpp:2125`, plus `IDX_HD * 2 = 256 B`, 8 DSA layers): `6,400 B/tok` (`6.25 KiB/tok`).
- Modeled 86K-token parked chat (DSA KV `524.90 MiB`; `toks`, `hprev`, and `mtp_ring` add small fixed/per-ckpt overhead on top of these blob figures):
  - Uncapped (`12` ckpts): `524.90 + 325.12 = 850.03 MiB/chat` (**62% checkpoint overhead**). Eight uncapped 86K entries (`6,800.2 MiB`) **exceed** the `6,144 MiB` budget, so modeled capacity is **7 chats** (`5,950.2 MiB`, 8th evicted by **byte pressure** even with 8 slots).
  - `cap=3`: `524.90 + 81.28 = 606.18 MiB/chat` (hypothetical blob savings `243.84 MiB/chat`; `8 x 243.84 MiB = 1.905 GiB`). Modeled capacity in `6,144 MiB` becomes **8 chats** (`4,849.5 MiB`; slot cap binds before byte cap).
  - `cap=2`: `524.90 + 54.19 = 579.09 MiB/chat` (hypothetical blob savings `270.94 MiB/chat`; `8 x 270.94 MiB = 2.117 GiB`). Modeled 8-chat usage: `4,632.7 MiB`.
- Modeled 20K-token parked chat (DSA KV `122.07 MiB`, 6 ckpts = `162.56 MiB`, total `284.63 MiB`, **133% checkpoint overhead**).
- **Historical evidence vs modeled capacity**: the live Dec 25 logs showed `slots=4/4` with 6 evictions parking 20K-86K chats under the earlier **`3,072 MiB / 4 slots`** configuration (reflecting **slot pressure** and/or byte pressure). The figures above are **modeled** capacity under `6,144 MiB / 8 slots`, not measured evictions.
- Patch introduces shared selector `ncx_select_park_ckpts()` used by both `ncx_park_need_bytes()` and `ncx_park_save()`, exposed via `--conversation-cache-ckpts N` / `NCX_CONV_CACHE_CKPTS=N` (default `0` = legacy keep-all; negative CLI values clamped to `0` so they do not fall through to env).
- **Trailing `[THINK]`/`[/THINK]` handling (`34`, `35`)**: `live_prompt_len` is `n` (`ncx_serve.inc:956`), while `pre_tail` sits at `n - 1` or `n - 2` (`ncx_serve.inc:963-967`, stripping `35` then `34` in that exact order when `n >= 18` and `pt >= 16`). Priority 2 explicitly prefers the checkpoint at `pre_tail` (falling back to latest `<= eff_prompt` if absent):
  - Recommended **`cap=3`**: retains `{pre_tail (85998), end_of_prompt (86000), end_of_gen (86400)}` -> **0 re-prefill** on both stripped (`85998`) and full (`86000`) follow-ups.
  - **`cap=2`**: retains `{pre_tail (85998), end_of_gen (86400)}` -> reuses **`85998`** on stripped follow-ups and **`85998`** (2 tokens re-prefill) on full follow-ups.
- **STDOUT protocol compatibility**: `INFO` line format is unchanged.

### Deferred Items & Documented Risks (Not in This Patch)

Kept out of `conv-cache-ckpt-retention.patch` so `cap=0` stays strictly identical to original `ncx-0244`:

1. **Non-tail MTP-ring H2D copy skip (`ncx_serve.inc:268-281`)**: `ncx_park_restore()` copies `p.mtp_ring` (`4,259,840 B = 4.06 MiB` H2D for `W_mtp=8192`) even when `pc - 1 <= p.mtp_ring_max - p.mtp_w` (where `ncx_ckpt_restore()` clamps `mpos_lo == mpos`, leaving 0 usable cells). **Risk**: resetting `ring_max_written = ck_mpos` changes the next clamp at `ncx_serve.inc:111` (e.g., after appending 128 cells and re-saving/re-restoring from `pc=40960`, `high=80000`, original yields `mpos_lo=41087, high=80000` / 0 usable while reset yields `mpos_lo=40959, high=41087` / 128 usable). Any future skip patch must preserve original `mpos_lo` and `ring_max_written` assignments and test repeated save/restore cycles.
2. **Invalid-MTP `need_bytes` over-estimate (`ncx_serve.inc:153-173,214-220`)**: when `mtp_valid` is false, `ncx_park_need_bytes()` still adds `c.hprev.size() * 2` (`6,144 B/ckpt`, `72 KiB` for 12 ckpts) even though `ncx_park_save()` clears `c.hprev`. **Risk**: fixing it changes eviction decisions at the exact budget boundary; evaluate separately as an accounting-only change.
3. **Deep copy of `best_parked->ckpts` into live `cks` (`ncx_serve.inc:904-911`)**: requires changing `NcxCkpt::blob` ownership (broader refactor).

### Limits, Regression Cases & Rollback

- **Trade-off / regression case**: in the 86.4K baseline fixture (9 retained 4K-grid checkpoints from `49,152` to `81,920`), an edit/rewind at **token `60,000`** resumes at `57,344` on the baseline (~2,656 tokens / ~1.3 s re-prefill at 2,000 t/s), whereas `cap=2` or `3` drops `57,344` and re-prefills `60,000` tokens (~30 s at 2,000 t/s). Multi-turn continuations and stripped trailing `[THINK]`/`[/THINK]` turns remain protected.
- **Rejection criteria**: reject `cap=2`/`3` if agent workloads show rewind/edit re-prefill time exceeding eviction-avoided prefill time, or if `conv-cache` restore/resume tests regress on token parity or image-prefix validation.
- **Rollback**: unset `NCX_CONV_CACHE_CKPTS` / pass `--conversation-cache-ckpts 0` (immediate runtime rollback to exact original behavior), or reverse the patch with `git apply -R conv-cache-ckpt-retention.patch` and rebuild.

## Rank 2 Details: Sampled DMTP-5 Gate Latch

- On 11-22 GiB Ada (`RTX 4070`), `arch_vram_rules()` (`ncx_arch.hpp:405`) sets `spec_gate_sampled = 1.0`, whereas greedy (`spec_gate`) and 24+ GiB Ada / BW-big / GB10 / RDNA3.5 (`spec_gate_sampled`) all use `0.0`.
- `Spec2::mtp_rate_ratio` starts at `1.0` (`ncx_spec2.inc:239`), is shared persistently across sampled requests within `|temp - last_sampled_temp| <= 0.15` (`ncx_serve.inc:1188-1199`), and updates via `0.9 * old + 0.1 * ratio` (`ncx_spec2.inc:648,746`).
- **One rejected cycle** (`ratio = c1 / (c1 + dt) = 0.85`) drops `mtp_rate_ratio` to `0.985 < 1.0`, locking DMTP-5 off for `mtp_probe_every = 24` cycles (`ncx_spec2.inc:582`). Even a `1.12x` winning probe only recovers to `0.9985 < 1.0` (another 23 cycles off).
- Test with zero rebuild via `NCX_SPEC_MTPGATE=0` vs unset default (`1.0`). Reject if low-acceptance prose regresses net decode tok/s across mixed code + prose prompts. Rollback: unset `NCX_SPEC_MTPGATE`.

## MXFP4 Contrast (`mx-210` vs `mx-242`) & Closed Paths

- **Text comparison (settled at equal 28/28 pinned layers, same `MXFP4_MOE` GGUF, 128K `q8_0` KV)**:
  - Write 900 tok: `55.2, 56.0` (`mx-210`) vs `53.5, 56.0` (`mx-242`).
  - Read 16K-18K: `1,030-1,059` vs `1,032-1,060`.
  - Read 116K / recall: `1,030 t/s, 8/8` vs `1,030 t/s, 8/8`.
  - Same-quant KLD 1K / 4K (limit `0.013`): `0.003257 / 0.002890` (Dec 23 baseline) vs `0.003257 / 0.002890`.
  - **No speed or quality reason to move MXFP4 from `mx-210` to `mx-242` for text.**
  - **Reproducibility note**: `mx-242.md`'s private `serve.sh` sets **`CHONK_PIN_BUDGET_GIB=64`** and **`CHONK_MM_SMALL_K=1`** (despite the source default being off in `mm-small-k.cuh:14-20`). Every MXFP4 comparison arm must confirm startup log **`selected 28/28`** pinned layers.
- **On-demand vision VRAM margin (source difference)**:
  - `mx-210/tools/server/server-context.cpp:1882` skipped adding `mmproj_mem` when `--mmproj-on-demand` was set (`if (has_mmproj && !params_base.mmproj_on_demand && ...)`), contributing to the Dec 23 CUDA OOM (647 MiB graph vs ~594 MiB free).
  - `mx-242/tools/server/server-context.cpp:1926-1938` removed `!params_base.mmproj_on_demand` and records `mmproj_mem` in `params_base.mmproj_reserve` (consumed in `common/common.cpp:1371,1404,1607,1783` and `common/fit.cpp:361,1113`).
  - Even on `mx-242`, `--mmproj-on-demand` with `-fitt 512` left only **104 MiB lowest free VRAM** (5.6-7.9 s per 1288x728 image vs 46.2 s CPU, 9/9 checks). Any future test must raise `-fitt` (e.g., `1024-1280`) and compare `mx-242` against `mx-210` at the **same** raised `-fitt`.
- **`CHONK_MM_SMALL_K=1` coverage gap**: source default is off (`mx-242/ggml/src/ggml-cuda/chonk/mm-small-k.cuh:14-20`), though `mx-242.md`'s launcher turns it on. Fixed NemoChonk specializations `(K=3,M=1)`, `(K=3,M=3)`, `(K=1,M=3)` (lines 133-138) have **no unit tests** in `mx-242/tests/chonk/`. Verify `CHONK_MM_SMALL_K=0` vs `1` output parity before relying on it.
- **Closed / rejected paths (do not retry)**:
  - `CHONK_GPU_SPARSE_DOWN=1`: lost (`44-46 t/s`, slower).
  - Cache borrow in `mx-242`: 1 of 2 failing chonk unit tests shows unexpected extra refills (15 other failures are outdated tests); keep borrow off.
  - 816 MiB expert-bank copy: still required for ~32-127 token batches and non-streaming fallback; removal saves only 464 MiB at `-ub 2048` and was rejected Dec 23. Do not delete.
  - Issue #69 is stale. Do not cite the outside Dec 25 run as a valid power-gated benchmark.
- **Quality gate distinction**: always separate **same-quant** KLD (`mx-210`/`mx-242` vs f16 KV on the same MXFP4 GGUF: `0.002890` at 4K) from **cross-quant** historical comparisons (`IQ3_S` vs `MXFP4`: `0.0420` KLD, `92.97%` top-1 in the Dec 25 snapshot). Never treat a top-1 window hash (`bench-models/nemochonk-kld.sh`) as candidate KLD.

## Offline Verification Run

Commands executed (all passing, no GPU used):

- `timeout 60 python3 -m unittest discover -s logs/results/nemochonk-candidates-20261226 -p 'test_*.py' -v` -> **5/5 OK**:
  - Patch hygiene and sanitization check (`ncx_main.cu` and `ncx_serve.inc` only, no `ncx_park_restore` edits, no personal paths/hostnames/keys).
  - Standalone `git apply --check`, `patch --dry-run -p1`, `git apply`, `git apply --reverse --check` outside the parent Git index, plus negative corrupted-patch test and byte-for-byte `ncx_park_restore()` invariance check.
  - `g++ -std=c++17 -O2 -Wall -Wextra -Werror` compiling and executing the actual extracted patched functions alongside `ncx_park_need_bytes_orig()` and `ncx_park_save_orig()` with minimal CPU stubs:
    - Follow-up prefix reuse (`ncx_serve.inc:736-759` check) with trailing `[34, 35]` at `86000` (stripped -> caps `0/2/3` reuse `85998/85998/85998`; full -> caps `0/2/3` reuse `86000/85998/86000`).
    - Exact `cap=0` parity with original `need_bytes` and `save` (including the deferred invalid-MTP over-estimate of `12 * H * 2` bytes).
    - Mixed tag boundaries matching `ncx_serve.inc:966-967` order: `[35]`, `[34]`, reversed `[35, 34]`, duplicate `[34, 35, 35]`, missing `pre_tail`, normal prompt, and short `< 18`-token prompt.
    - Repeated save/restore check on untouched `ncx_park_restore()` (`pc=40960`, `high=80000`, `W=8192`, advance 128 cells -> `mpos=41087, mpos_lo=41087, ring_max_written=80000`).
  - Memory capacity model matching `ncx_serve.inc:73` and `nc_unit_test.cpp:2125` (`1.905 GiB` / `2.117 GiB` hypothetical blob savings, `7` vs `8` modeled 86K capacity in `6,144 MiB`).
  - Sampled DMTP-5 gate latch diagnostic matching `ncx_arch.hpp:405` and `ncx_spec2.inc:582,648,746`.
- `python3 maintenance/check-serving-configs.py`, `git diff --check`, `git diff --cached --check`, `python3 maintenance/check-secrets.py --staged` -> **passed**.

Note: full CUDA compilation of `ncx_main.cu` was **not** run in this offline task. Compile in an isolated side build tree before any GPU test.

## Future GPU Verification Plan (Not Run)

Run only after building the patched `ncx-0244` binary in a side directory (do not overwrite the live tree):

1. **Slot & environment gates (before every heavy arm)**:
   - Check `maintenance/gpu-slot.sh status`.
   - Wrap every run with `maintenance/gpu-slot.sh run --who NAME --why REASON --router-down -- COMMAND`.
   - Use a private loopback router for long jobs.
   - Gate on `maintenance/cpu-power-state.sh check` (`performance` governor; fail on `powersave`).
   - Require `free -m` available `>= 12 GiB` before every heavy arm (and actual larger minimums for MXFP4 28/28: `>= 52,340 MiB` text, `>= 55,640 MiB` vision).
   - Verify warmed `PCIe probe >= 20 GB/s`, isolate `--expert-profile` per arm, and record `/proc/<pid>/io` SSD `read_bytes`.
2. **Paired A/B order**: live / candidate / live, using `TG_WARMUP=6` / `TG_PROBES=4` (read `tg_steady_mean`), reporting **distinct** decode, prefill, and vision results:
   - **Arm A (`ncx-0244`, Rank 1)**: pure cap-only A/B (`--conversation-cache-ckpts 0` vs `3`, optional `2`, vs `0`, plus unpatched binary sanity check confirming `cap=0` parity) under 4-8 concurrent 20K-86K agent conversations; measure `evictions`, `used MiB`, park/restore ms, stripped `[THINK]`/`[/THINK]` resume hits, and token-60K rewind fallback rate. Rollback: unset `NCX_CONV_CACHE_CKPTS` / pass `0`, or revert to unpatched binary.
   - **Arm B (`ncx-0244`, Rank 2)**: `NCX_SPEC_MTPGATE` unset (`1.0`) vs `0` vs unset on mixed code + prose + tool calls at `temperature=1.0`, same seed/prompts.
   - **Arm C (`ncx-0244`, Rank 3)**: `NCX_IQ_DEDUP=0` vs `1` vs `0` at equal config (also checks the dedup bit-parity source claim on Ada).
   - **Arm D (`mx-210` vs `mx-242`, Rank 5)**: equal **28/28 pinned layers** (verify startup log `selected 28/28`, note `mx-242` launcher sets `CHONK_PIN_BUDGET_GIB=64` and `CHONK_MM_SMALL_K=1`), same `MXFP4_MOE` GGUF, 128K context, raised `-fitt 1024-1280`, `--mmproj-on-demand` with 3+ large images in a row (record lowest free VRAM + encode latency); separately A/B `CHONK_MM_SMALL_K=0` vs `1` for output parity.
3. **Mandatory quality gate (before any promotion)**:
   - Teacher-forced top-1 **and actual KLD** on identical token IDs vs same-GGUF `llama.cpp` f16 KV (or currently served full-vocab reference where no same-quant `llama.cpp` reference exists).
   - Repeat the reference for the noise floor; run one-switch-off ablations whenever bundling changes.
   - Pass criteria: next-token accuracy within the binomial SE and mean KLD well below `0.013`. Do not treat top-1 window hashes as candidate KLD.
   - Confirm exact token parity and image/tool checks before any promotion decision.
