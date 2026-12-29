# Qwen4-35B-A3B Inference Candidates & Offline Verification (2026-12-26)

Status: **offline analysis and patch verification only**. GPU runs, speed benchmarks, vision re-checks, and quality/KLD gates were **not run**. No live paths, services, settings, or past evidence were modified. No promotion.

## 1. Baseline & Artifact Distinction

| Layer | Value | Notes |
|---|---|---|
| Repo base | `a229397` on `night-shift/l3ms-qwen4` | Expected base verified |
| Release source snapshot (live) | `strata-0238` (`91eb3c22e7e3986030e2304a5d6c77d7672c3494`) | Running source basis for `0.1.89` |
| Release source snapshot (candidate) | `strata-0244` (`464a7bde8c67caf98a65a971fa8bc9856720941c`) | Bumps to `0.2.44` / engine `0.1.96` (`3cc82e5a4`) |
| Packaged Q4 CUDA binary (live) | `strata-q4-lite` `0.1.89` (`release-0.1.89-cuda13-13.0`), Control `0.1.90` | `shape: q4_lite`, `linux-x86_64`, `cuda13` (`13.0`), `archs: sm_75, sm_86, sm_89, sm_120, compute_120`, `min_driver: 580.65`, `verify_max_t: 128`, `kqp_fix: 1`, `features: [strata_on_main, strata_q4s_tier, strata_spec_long_ctx]` |
| Packaged Q4 CUDA binary (`0.1.96`) | **Not present offline** | Applying any source change requires either rebuilding `q4_lite` from pinned source or waiting for a matching `strata-q4-lite-0.1.96-linux-x86_64-cuda-cuda13` tarball |
| Different-shape / non-Q4 builds | `strata-engine-*` (Qwen3.8-Flash-Next), `glimmer`, `nemochonk`/`ncx`/`ncsy`, `hy4flash`, `dsv41`, `inkling2`, HIP/SYCL/Metal/Win32 | Must **not** be treated as drop-in Qwen4 CUDA binaries |

Compiled `q4_lite` PLE geometry (`strata/core/geometries/q4_lite.hpp` + `strata/kernels/ngram.hpp:36-56`):
- `n_embd = 2048`, `PLE_N_HEADS = 16`, `PLE_HEAD_DIM = 128` (4 blocks of 32 values, **not** Flash-Next's 160-dim / 5-block shape).
- `PLE_ROW_BYTES_Q8_0 = (128 / 32) * 34 = 136 B` (30 full rows fit in one `4 KiB` page; row 30 straddles `4080..4216`).
- `PLE_ROW_BYTES_BF16 = 128 * 2 = 256 B` (16 exact rows fit in an aligned `4 KiB` page; with `base + 32`, row 15 straddles `3872..4128`).
- Full table: `160,003,584 * 136 B = 21,760,487,424 B = 20.266 GiB` (`20.3 GiB` in engine logs).
- `C = 4096` chunk raw buffer (`4096 * 16 = 65,536` rows): **`8.5 MiB`** for `Q8_0` (`17.0 MiB` at `C = 8192`); `16.0 MiB` for `BF16` (`32.0 MiB` at `C = 8192`).

Live profile (`qwen4-35b-a3b`, RTX 4070 12 GB `sm_89`, i5-12600K 6P+4E, 64 GB DDR5):
- `GSQ-RCO-IQ3_XXS` (IQ codebook experts, **no** scalar `Q2_K`/`Q3_K` experts), `Q8_0` PLE, DFlash2 (`--spec 6`, `--draft-conf 0.35`, `--draft-tap block-input`, `--draft-fallback none`), `--kv k8v4`, `--max-context 262144`, `--kv-grow`, `--prefill 4096`, `--vram-reserve-mib 512`, `--conversation-cache-mib 3072`, `"env": {}`, no `--pcie-frac`.
- CPU vision enabled (`--vision`, `mmproj-BF16.gguf`, `threads: 8`, `strata-vision`). Existing 2026-12-25 validation reports 9/9 pictures passing, lowest free VRAM `578 MiB`, speed differences within noise, and free RAM when loaded of `40,561 / 40,296 MiB` (`39.61 / 39.35 GiB`) text-only vs `39,563 / 39,717 MiB` (`38.64 / 38.79 GiB`) with pictures (`~0.6-1.0 GiB` lower with CPU vision; note Linux `MemAvailable` counts reclaimable file pages).

## 2. `strata-0238` vs `strata-0244` Scope

`git diff --no-index --no-renames --name-status` shows **`218` modified + `176` added = `394` changed files** (180 commits in `changes.txt`). Excluding unrelated shapes/backends (`glimmer`, `nemochonk`/`ncx`/`ncsy`, `hy4flash`, `dsv41`, `metal`, `sycl`, `hip`, `rdna`, `rocm`, `gfx`, `win32`, `windows`, `macos`, `inkling`) leaves **`55` modified + `14` added = `69` shared files**. A full refresh therefore imports large unrelated surface area without an available packaged `strata-q4-lite` `0.1.96` binary.

### Hot-Path Trace: Raw PLE Prefill Gather on Ada `sm_89`

1. `engine/src/core/nv_defaults.cpp:171-202` auto-enables `STRATA_PLE_COMPACT=1` and `STRATA_PLE_COPY_STREAM=1` on `NvArchClass::Ada` (`sm_89`) even with `"env": {}` (confirmed on line 1 of `logs/results/qwen4-strata0189-20261222/kld-newstock-0189-c0.log`).
2. Prerequisites at runtime (`strata-0238` `prefill.cpp:3151-3161`): `ple_compact_on()`, pinned host buffer (`m.ple_pageable[buf].empty()`), and device raw buffer allocated (`m.ple_raw_dev != nullptr`, `8.5 MiB` at `C=4096` for `Q8_0`; BF16 also requires `m.ple_raw_row_cap >= PLE_ROW_BYTES_BF16`).
3. Raw gather call sites:
   - **`strata-0238`:** `engine/src/prefill/prefill.cpp:5296-5307` (`ple_gather`) and `:11648ff` (suffix batch).
   - **`strata-0244`:** `engine/src/prefill/prefill.cpp:5325-5339` (`ple_gather`) and `:11681-11686` (suffix batch).
4. Under the service's memory-lock limit (`8,388,608` bytes = `8 MiB` soft and hard per supervisor check of the active service and process limits; `VmLck: 0 kB`; engine logs print this rounded as `0.0 GiB`), `engine/src/kernels/ngram.cpp:690-701` fails `mlock()`, prints `"PLE table (20.3 GiB) was not locked in RAM"`, leaves `impl_->locked = false`, **and sets `impl_->faulted = true`**.
5. In `strata-0244` commit `5eedc4a7a` (`#10560`), `PleTable::gather_raw_q8_0()` (`ngram.cpp:1300-1308`) and `gather_raw_bf16()` (`:1311-1319`) add `prefetch_raw_rows()` (`:1276-1297`):
   - **Inactive when `impl_->faulted == true`:** gates on `!impl_->locked && !impl_->faulted`, whereas `gather_batch()` (`ngram.cpp:1007-1011`, citing `#7930`) intentionally ignores `impl_->faulted` because unlocked RAM pages remain reclaimable.
   - **Un-deduplicated syscalls when active:** issues one `madvise(p0, ..., MADV_WILLNEED)` syscall per row (`4096 * 16 = 65,536` syscalls per `C=4096` chunk), even though up to `30` `136 B` `Q8_0` rows fit inside a single `4 KiB` page and repeated tokens generate duplicate row IDs.
6. **Measured `PLE` line per arm** (512-token chunks in `logs/results/qwen4-strata0189-20261222/`; do **not** pool across different releases/settings):
   - `kld-cur-0181`: 1/8 > 10 ms (`94.9 ms`; also one `1.2 ms`)
   - `kld-new-0189`: 1/8 > 10 ms (`29.4 ms`)
   - `kld-newstock-0189`: **0/8** > 10 ms (`0.1-0.3 ms`)
   - `round5/quality-cur1` (`0.1.81`): 1/8 > 10 ms (`12.2 ms`)
   - `round5/quality-auto` (`0.1.89`): **2/8** > 10 ms (`93.0 ms`, `189.3 ms`)
   - `round6/quality-low` (`0.1.89`, fixed `0.09`): 3/8 > 10 ms (`121.8 ms`, `180.5 ms`, `186.9 ms`)
   - **Measurement caveat:** `stats_.ms_ple` (`strata-0238` `prefill.cpp:5622-5702`, `:6314`, `:6332`) includes async future wait, H2D upload, dequant launch, next-chunk event sync, **and** layer-1 PLE block work — not `gather_raw_q8_0()` time alone. Existing logs do **not** record major page faults or `/proc/<pid>/io read_bytes`, so OS page reclamation is a **hypothesis**, not established fact.
7. Live `0.1.89` currently issues **zero** `madvise` hints in `gather_raw_q8_0()`. Blindly removing `!impl_->faulted` without coalescing risks turning warm chunks into syscall-bound stalls.

### Applicability Check of Starting Leads & Other `0.2.44` Commits

| Commit / File | Reached by `qwen4-35b-a3b` on Ada `sm_89`? | Reason |
|---|---|---|
| `5eedc4a7a` (`#10560`, `ngram.cpp` raw PLE read-ahead) | **Partially (gate + syscall issues)** | `gather_raw_q8_0` IS hit via `STRATA_PLE_COMPACT=1` (when pinned buffer + `ple_raw_dev` exist), but `!impl_->faulted` skips it under unlocked `--ple-io ram`, and per-row `madvise` issues up to 65,536 un-deduplicated syscalls per 4K chunk |
| `da489eee1` (`prefill.cpp` `m.ple_copy` sync & `ple_raw_dev` VRAM) | **Yes** | `STRATA_PLE_COMPACT=1` and `STRATA_PLE_COPY_STREAM=1` are auto-enabled on Ada; syncs `m.ple_copy` on relayout/idle and counts `m.ple_raw_dev` (`8.5 MiB` at `C=4096` / `17.0 MiB` at `C=8192` on `q4_lite`; upstream comment's `11-21 MiB` reflects `170 B` Flash-Next rows) |
| `74b5ae982` / `#10724` / `#10780` / `#11210` (`prefill.cpp`, `lm_stage_plan.hpp`) | **Conditional (not confirmed run)** | `round5/speed/auto.engine.log:200` announces auto-enable, but `:201` immediately turns it OFF (`R in pinned RAM would cost more PCIe bandwidth than chunked prefill`; same in `round6/speed/auto.engine.log:198-199`). In `strata-0238` `prefill.cpp:13688` prints before `lm_prepare_chain` (`:13703`), which rejects at `:11121` and falls through (`:13719-13729`) to `run_impl`. Also note `lm_run` calls `gather_batch()` (`:12166`), bypassing `gather_raw_q8_0()` and the raw-row patch |
| `e93a95ef5` (`#10852`, `strata-0244` `generate.cpp:3342ff`) | **Yes (startup only; untested)** | Replaces `strata-0238`'s 4-burst `10 ms` sleep loop (`generate.cpp:3337-3382`) with a 6-burst loop and an 8-copy `256 MiB` DMA wake train. The recorded `0.1.89` idle-link launcher experiment (`docs/qwen4-35b-a3b-internal.md` §3.5) is **distinct** from this wake train; `e93a95ef5` is **untested** here, with no claim that it fixes or fails to fix switch-back |
| `b16be0cb3` (`#10772/#10726`, `pool.cpp` lazy affinity) | **No** | `round5/quality-auto-c0.log` pins all 5 P-core workers (`core >= 0`, CPUs `2,4,6,8,10`; host on `0`); fix only applies to unpinned workers (`core < 0`) or failed pins |
| `c88f6a47c` (`#11117`, `low_vram_rules.hpp` hybrid `L3_PF` guard) | **No** | `pool_affinity=Auto` (P-cores only), residency `~60-65%` (`>= 50%`), and `5` workers (`< 8`); `l3_pf_auto_default()` already returns `false` |
| `974e0ff52` (`#11104`, `cpu_moe_pool.{hpp,cpp}` 10-20 GB/s band) | **No** | Observed link readings are `3.4 GB/s` (`< 10`) or `25.0 GB/s` (`>= 20`), never in the 10-20 GB/s band |
| `09208c984` / `26b2d9dbe` (`i8_expert.cuh`, `Q2_K`/`Q3_K` prompt experts) | **No** | Live `GSQ-RCO-IQ3_XXS` uses IQ codebook experts, not scalar `Q2_K`/`Q3_K` |
| `#10738` (`kv_stream.cu` overflow bounds) | **No** | Live profile uses `--kv k8v4 --kv-grow`, not `--kv-resident` |
| `#11211` (`draft_policy.cpp` lookup retry) | **No** | Live profile uses `--draft dflash2 --draft-fallback none`, not unsettled lookup windows |
| `4cca98245` (`STRATA_UNIFIED_STARTUP`) | **Low** | Profile fill already takes `0.3-0.4 s` warm (`round5/speed/auto.engine.log`) |

## 3. Ranked Candidates

| Rank | Candidate | Target Metric | Likely Benefit (Hypotheses Until Tested) | Risk | Evidence |
|---:|---|---|---|---|---|
| **1** | **Focused patch: [`ple-raw-prefetch-coalesced.patch`](ple-raw-prefetch-coalesced.patch)** (backport onto `strata-0238` `engine/src/kernels/ngram.cpp`, refines `5eedc4a7a` + adds opt-in `STRATA_PLE_PREFETCH_RECLAIMABLE=1`) | Prefill tail latency / TTFT | Deduplicates and coalesces `madvise` calls vs un-coalesced `#10560` (up to `30x` on `q4_lite` `Q8_0` same-page packing) and enables an isolated A/B test of whether `MADV_WILLNEED` reduces the `12.2-189.3 ms` `PLE` spikes (hypothesis; live `0.1.89` issues zero hints here) | **Low** (hint-only; raw payload arithmetic unchanged — not measured end-to-end parity; default keeps `#10560` `!impl_->faulted` gate so warm chunks add zero syscalls) | Call sites traced; per-arm `PLE` spikes measured; patch verified offline |
| **2** | **Ops option: `LimitMEMLOCK=infinity`** on the serving unit (no source patch; requires separate service-change approval) | Decode & prefill tail latency | Engine log cites external/upstream `#4671` ("up to 6% faster in decode"; **not measured on this host**). Hypothesis: keeping the `20.27 GiB` PLE table locked could reduce reclaim-driven stalls if reclamation is their cause, and sets `impl_->locked = true`. Caveat: auto residency policy can still unlock a policy-locked table during load (`strata-0238` `generate.cpp:11704`, `:18258`) | **Medium** (locks `20.27 GiB` non-reclaimable RAM; if `MemAvailable` fully counted those pages, free headroom could drop from `38.64-38.79 GiB` to ~`18.4-18.5 GiB` with pictures, or `19.1-19.3 GiB` from `39.35-39.61 GiB` text-only) | Active service/process `LimitMEMLOCK`: `8 MiB` soft/hard (`8,388,608 B`), `VmLck: 0 kB` (logs round to `0.0 GiB`); `vision.md` MiB figures |
| **3** | **Targeted safety backports from `strata-0244`**: `da489eee1` + `74b5ae982` (`#10724/#10780`) + `#11210` | Stability / VRAM accounting | Syncs `m.ple_copy` on relayout/idle and counts `8.5 / 17.0 MiB` `m.ple_raw_dev` (active Ada path); layer-major staging-ring bounds and `pp_tracker` relayout reset are **conditional** (not confirmed executed in `round5`/`round6` logs) | **Low** (small isolated hunks, no expected t/s delta) | `da489eee1` path active on Ada; layer-major path fell back to `run_impl` in `round5:200-201` / `round6:198-199` |
| **4** | **Startup diagnostic backport: `e93a95ef5` (`#10852`)** (`probe_pcie_h2d_gbps` 256 MiB DMA wake train) | Startup `pcie_frac` consistency | Hypothesis: may avoid cold ASPM `3.4 GB/s -> pcie_frac 0.09` mis-reads at launch (**untested**; distinct from the `0.1.89` idle-link launcher experiment, so no claim on switch-back decode) | **Low**, **limited/untested upside** | `strata-0238` `generate.cpp:3337-3382` vs `strata-0244` `:3342ff`; `round5`/`round6` cold probe logs |
| **5** | **Full `strata-0238 -> strata-0244` refresh** | General | Brings #1 (un-coalesced), #3, #4 plus unrelated changes across 394 changed files | **High** (no packaged `0.1.96` `q4_lite` binary, large unrelated churn) | `git diff --no-index --no-renames --name-status` & `changes.txt` audit |

### Notable Discrepancy Flagged (Not Changed)

- `docs/qwen4-35b-a3b-internal.md` §4 records the `0.1.81` rule *"Never enable `STRATA_NV8211=1` on RTX 4070 12 GB"* (`-31.6%` greedy in `0.1.81`).
- In **both** `strata-0238` and `strata-0244`, `engine/src/core/nv_defaults.cpp:171-202` **auto-enables `STRATA_NV8211=1`** on `NvArchClass::Ada` (`sm_89`) when `"env": {}` — confirmed on line 1 of `logs/results/qwen4-strata0189-20261222/kld-newstock-0189-c0.log` (`29 speed switches on by default ... NV8211 ...`).
- Do **not** flip it blindly without a controlled A/B; `0.1.89` already achieved `243-249 t/s` greedy with the 29 defaults on. Reconcile the doc rule in a future measured slot.

### Switch-Back Decode Regression Note

Switch-back decode (~25% slower after swapping from another model) occurred on both `0.1.81` and `0.1.89`, and forcing an idle PCIe reading did not cure it (`docs/qwen4-35b-a3b-internal.md` §3.5). We do **not** attribute that decode regression to prefill or PLE; `strata-0244` contains no verified fix for it.

## 4. Delivered Patch & Limits

- **Patch:** [`ple-raw-prefetch-coalesced.patch`](ple-raw-prefetch-coalesced.patch) (targets `strata-0238` `engine/src/kernels/ngram.cpp`; uses compiled `PLE_ROW_BYTES_Q8_0`, `PLE_ROW_BYTES_BF16`, `PLE_N_HEADS`; clean `git apply --check`, `patch --dry-run -p1`, and reverse `patch -R --dry-run -p1`).
- **Behavior:**
  - Adds `PlePageRun`, `ple_prefetch_reclaimable_env_on()`, `should_prefetch_raw_rows()`, `coalesce_raw_row_pages()`, and `prefetch_raw_rows()`.
  - Deduplicates and merges overlapping/adjacent 4 KiB page spans with overflow checks (row index, multiplication, pointer addition, rounding) before issuing one `madvise(MADV_WILLNEED)` (POSIX) or `PrefetchVirtualMemory` (Windows) per contiguous run.
  - Guards `n_tokens * PLE_N_HEADS` against `size_t` overflow in `gather_raw_q8_0()` and `gather_raw_bf16()`.
  - Preserves `#10560` default (`!impl_->locked && !impl_->faulted`). Opt-in `STRATA_PLE_PREFETCH_RECLAIMABLE=1` (exact `"1"` only) tests coalesced hints on unlocked-but-reclaimable `--ple-io ram` tables.
- **Limits & Risks:**
  - Vision tower, decode GEMVs, and switch-back slowdown are untouched.
  - For scattered random 65,536-row chunks, coalesced run count approaches unique pages (worst case `<= n`, never worse than `5eedc4a7a`). Sorting 65,536 spans costs host CPU time (unmeasured offline on target).
  - `issue_batch_raw()` (`ngram.cpp:1182-1201`) in `strata-0244` still uses un-deduplicated per-row `madvise` (not called by `prefill.cpp`).
  - Applying this patch to production requires a `q4_lite` CUDA 13 build from `strata-0238` source (not run here).
- **Regression Cases Covered Offline ([`test_ple_prefetch_patch.py`](test_ple_prefetch_patch.py)):**
  - Patch single-file scope, no forbidden switches (`STRATA_NV8211`, `STRATA_PCIE_FAST_LINK`), no personal paths/hostnames/Tailscale IPs.
  - Extracted C++ helpers compiled with `g++ -std=c++20 -O2 -Wall -Wextra -Werror` using `q4_lite` constants (`Q8_0 = 136 B`, `BF16 = 256 B`, `PLE_N_HEADS = 16`): empty/null/zero/non-pow2 negative guards, single aligned row, `Q8_0` row 30 page straddle, 30-in-1 `Q8_0` page packing, duplicate rows, unsorted adjacent coalescing, distant disjoint gap preservation, `BF16` aligned row 15 vs `base + 32` straddle row 15, out-of-range/`UINT32_MAX` skipping, `UINTPTR_MAX` overflow guards, full gating truth table, exact env-var match, and 65,536-row (`8.5 MiB`) synthetic chunk exact-page-coverage parity (repeated, sequential, scattered).
  - Extractor negative test against a malformed patch.
- **Rollback:**
  - Runtime: unset `STRATA_PLE_PREFETCH_RECLAIMABLE` (or pass `--no-ple-prefetch` / `STRATA_PLE_PREFETCH_RECLAIMABLE=0`).
  - Source: `patch -R -p1 < ple-raw-prefetch-coalesced.patch` (or keep packaged `0.1.89` binary untouched).

## 5. Offline Verification Commands Run

```sh
timeout 60 python3 -m unittest discover -s logs/results/qwen4-candidates-20261226 -p 'test_*.py' -v
python3 maintenance/check-serving-configs.py
git diff --check
# Against a standalone copy of strata-0238 outside a parent Git index:
patch --dry-run -p1 -d <standalone-0238> < logs/results/qwen4-candidates-20261226/ple-raw-prefetch-coalesced.patch
GIT_CEILING_DIRECTORIES=<parent-dir> git apply --check <abs-path>/ple-raw-prefetch-coalesced.patch
```

## 6. Deferred GPU Test & Quality Gate Plan (NOT RUN)

No GPU, model, or benchmark commands were executed. For a future approved slot with a rebuilt `q4_lite` candidate binary:

1. **Slot & preflight:** Check `maintenance/gpu-slot.sh status`, then wrap the run with `maintenance/gpu-slot.sh run --who qwen4-ple-ab --why "A/B coalesced PLE prefetch" --router-down -- COMMAND`. Use a private loopback router for long jobs. Verify `maintenance/cpu-power-state.sh check` (`performance` governor) and `free -m` available `>= 12 GiB` before every heavy arm (respect any larger actual requirement).
2. **Paired arms & evidence:** Run `live (0.1.89)` -> `candidate (default)` -> `candidate (STRATA_PLE_PREFETCH_RECLAIMABLE=1)` -> `live (0.1.89)` with isolated `--expert-profile` copies, `TG_WARMUP=6`, `TG_PROBES=4`, and warmed PCIe probe `>= 20 GB/s`. Confirm each timed prompt executed `run_impl` (`gather_raw_q8_0()`, hitting the patch) rather than `run_layer_major` / `lm_run` (`gather_batch()` at `strata-0238` `prefill.cpp:12166`, bypassing the patch). Record per-arm `/proc/<pid>/io read_bytes`, major page-fault counts (`minflt`/`majflt`), and actual `madvise` hint counts (instrumented separately from `stats_.ms_ple`).
3. **Separate metrics:** Report decode (`greedy` and `sampled`), prefill (tail and median `PLE`/TTFT separately), and CPU vision (9-image check + free VRAM/RAM) separately.
4. **Quality gate:** Teacher-forced top-1 and **actual KLD** on identical token IDs vs same-GGUF `llama.cpp` f16 KV (or served full-vocab reference if unavailable), plus a repeat reference run for the noise floor and one-switch-off ablations. **Harness caveat:** `bench-models/qwen4-engine-upgrade.sh:59-66` passes `--window-hashes` (`qwen4-strata-kld.py compare --hashes`) **only** and does not produce actual candidate full-vocab KLD; obtain full-vocab logits separately and **block promotion if actual KLD is unavailable**. Pass bar: next-token accuracy within the binomial SE (`0.73 pp` at 4,088 positions) and KLD well below `0.013`.
5. **Rejection criteria:** Reject `STRATA_PLE_PREFETCH_RECLAIMABLE=1` unless repeatable tail/TTFT improvement over live is shown alongside fault/read and hint-count evidence, or if warm-chunk latency/prefill `tok/s` regresses vs both live arms, decode/vision regresses outside noise, any image check fails, or quality/KLD misses the gate (or cannot be computed).
6. **Status:** GPU tests **not run**; speed benchmarks **not run**; quality/KLD gate **not run**; no promotion.
