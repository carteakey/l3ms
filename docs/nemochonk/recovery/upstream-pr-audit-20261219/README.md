> Sanitized archive of `.local/nemochonk-recovery/upstream-pr-audit-20261219/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Strata / PolyStrata upstream audit — 2026-12-19 21:24 UTC

Read-only targeted audit. No build, GPU job, model launch, router change, commit, or push. `llama-swap` remains intentionally stopped. Public refs were checked with `git ls-remote` and blob-less shallow fetches into this directory. This was a targeted NemoChonk/Ada audit, not an exhaustive review of every open PR.

## Current measured baseline (unchanged)

| Engine | Sustained decode | Best prefill | Quality status |
|---|---:|---:|---|
| Strata OMNI-V4, no MTP | **50.17 t/s** | 236.8 / 247.4 / 221.9 t/s pp512/pp2048/pp4096 | 91.61% top-1 only; no candidate KLD pass |
| Strata OMNI-V4 MTP-2 | 49.75 t/s mean; **67.25 t/s peak probe** | not the prefill champion | MTP is not a mean win on 12 GB |
| chonk.cpp pinned `-ub 2048` | **49.50 t/s** | 595.8 t/s pp2048; 662.2 pp4096 | KLD pass was measured in auto mode, not pinned |
| chonk.cpp pinned `-ub 4096` | 49.33 t/s | **319.3 / 775.1 / 854.8 t/s pp512/pp2048/pp4096** | same pinned-KLD caveat |

## Local refs compared

| Tree | Local ref | Meaning |
|---|---|---|
| `vendor/strata-nemochonk-ab/src-pre` | `545158e5bb1e` + preserved dirty OMNI changes | Benchmarked NemoChonk champion base |
| `vendor/adastrata-nc` | `688ffeeb1` on `nemochonk-engine` | Vendored NemoChonk engine in our unified Ada fork; not yet self-building |
| `vendor/polystrata-lean` | `d0dfb7d29` on `polystrata-lean` | Lean Qwen3.8/Inkling cut based on upstream `3649b66fa` |
| `vendor/strata-lean` | `2e7e99de8`, tag `strata-lean-v0145-archive` | Historical v0.1.45 fallback |

## Niko1221/Strata and the NemoChonk PR fork

### Verified refs

- `Niko1221/Strata` `main` and tag `v0.2.35`: `1503ce9f3b2b175c7b1feb74c1f2dd5cf58656e2`.
- Release notes identify app/control `0.2.35` / `0.1.85` and a new `strata-nemochonk` `0.1.85` engine.
- Our benchmarked base `545158e5bb1e` is an ancestor of Niko `main`; Niko `main` is **481 commits ahead** of that base.
- `Niko1221/Strata` PR **#10138** head is `5f988b222a662c79b8342b7a526244ac63762211`, exactly the current `RubenTorney/Strata` `feat/nemochonk-nano-95b` head.
- That PR/fork head is **192 commits ahead of our local `545158e5bb1e` and 0 behind**.
- Niko `main` and PR #10138 have diverged: merge-base `2800c85f4b`; at check time `main..PR = 172`, `PR..main = 461`.

### Release caution

This is not a drop-in replacement for our benchmarked GGUF engine:

- Upstream issue **#10327** reports `0.1.85` rejecting a community GGUF with `not a .strata file` (reported on HIP). Verify CUDA/GGUF support explicitly rather than assuming the release binary accepts our files.
- Issue **#10354** says the released NemoChonk engine is single-GPU while the PR branch retains the 2-GPU path. That does not block our single 4070, but confirms release and PR branch are different products.
- Niko `main` contains release-path `ncx` work, including INT8 grouped prefill enabled for Ada, GDP WY prefill, early/shared-expert decode scheduling, and borrowed/deferred prefill chunks on approximately 12 GB cards. These are candidates to study, but they are not proof that our `nc_*` GGUF/OMNI path gets the same win.
- Niko `main` already contains PR #47 (`0aad1b8`, CUDA graphs for GDP segments and one-kernel MTP rollback), which we already ported. Do not port it twice.

### Highest-value PR-fork commits since our base

| Priority | Commit / PR | What it changes | 12 GB Ada assessment |
|---|---|---|---|
| Correctness first | `f9dc280` / PR #53 | Keeps MTP/lookup drafts within one verify chunk | Directly relevant correctness fix |
| Correctness first | `7f95918` / PR #115 | Prevents rollback into history that outlives a reset; Round 6 hardens all history pointers | Directly relevant; audit with our graph/rollback changes |
| Correctness first | `1f3cedc` / PR #110 | Prevents warp divergence before full-mask MXFP4 W1 shuffles | Relevant MXFP4 correctness fix |
| VRAM | `89e6b4c` / PR #93 | Stops sizing sm_80+ FP8 dequant scratch by `2*Tmax*max_linear_io` | sm_89 is in scope; could return VRAM, must measure |
| Pinned decode | `655888e`, `c1a08e4`, `37cad7f` / PRs #69/#95 | Opt-in pinned host arenas, direct cold-expert DMA, LRU promotion DMA, auto-enable with cold PCIe staging | Closest upstream match to the chonk.cpp pinned win and our `nemopin` work; semantic dedup required |
| Zero-copy decode | `cc9a35f` / PR #82 | `STRATA_NC_CPU_ZEROCOPY`: read CPU-expert output over PCIe instead of H2D behind promotions | Directly relevant to decode misses; default-off candidate |
| Mapped copies | `693deb0` / PR #109 and `b35f178` Round 6 | Kernel-copy router D2H/group H2D through mapped memory; Round 6 makes SM-copy H2D default-on when host mapping exists, with `STRATA_NC_KCOPY=0` escape | Relevant, but split Round 6: default-on behavior needs separate inertness review |
| Grouped prefill | `f44ec65` | sm_80+ tensor-core grouped MoE prefill for GGUF MXFP4/IQ/k-quant experts; raises group cap to 64 tokens | **Top prefill candidate.** Upstream RTX 3070 IQ3_XXS: 355-360 -> 612-633 t/s; no 4070 result yet |
| Exact kernel rounds | `4f80835` Round 5, `b35f178` Round 6 | sm_80+ grouped MoE, GDP/MQA/BF16 kernels, direct D2H, K-split GEMV, scratch/carveout changes | Relevant architecture, but large bundled commits; isolate one change at a time. Claimed 2.1x prefill is not an sm_89 measurement |
| Limited VRAM | `29a070a` / PR #81 | Fixes auto-chunk VRAM accounting; caps host-offloaded MoE at 512 tokens below 20 GiB; AVX2/AVX-512 K-quant work | **Top config candidate.** Upstream RTX 3080 Ti reports 57-75 t/s decode vs 49-62 baseline; not our CPU/GPU |
| Mixed quants | `6bf9196` | Allows GGUF layers mixing MXFP4 with IQ/k-quant experts and adds AVX2 rows | Only needed for mixed/GSQ-RCO files; not a reason to change the current pure-MXFP4 champion |
| Peer regression | `373f6be` | Fixes a reported -14.1% prefill regression from guarded peer reads and skips redundant MTP rollback sync | Mostly peer/MTP, but inspect the vectorized/grid-cap portions independently |

Our dirty tree has no occurrences of the upstream names `STRATA_NC_PIN_COLD`, `STRATA_NC_CPU_ZEROCOPY`, `STRATA_NC_KCOPY`, or the `k_strata_tc_w1` grouped kernels. That does **not** prove logical independence from our `NC_RAW_MMAP_EXPERTS`, `NC_GPU_RAW_CONVERT`, `NC_DECODE_PCIE_FRAC`, or recovered `nemopin`/`nemoport2` patches; a semantic overlap matrix is still required.

## simplexai-labs/PolyStrata

### Verified refs

- `main`: `5a39517351373ec01d7db772089bea0608e41509`.
- Latest stable tag found: `v0.2.20-poly.16` -> `bb3381bda362cfac82dd15ae5ff791f95672f9ce`; `poly.16-rc.3` also exists.
- Our lean base `3649b66fa` is **505 commits behind main** and **480 behind the poly.16 tag**.
- No NemoChonk commits or NemoChonk engine paths were found on PolyStrata `main` (the only `nemo*` paths are unrelated Nemotron files).
- Recent `main` work is predominantly Metal/Apple, Qwen4, packaging, and Windows. The poly.13-poly.16 range does contain CUDA DFlash2, Qwen4, Inkling, BasinKV, and VRAM changes, but no verified RTX 4070 sm_89 win from this audit. Do not blind re-slice the serving tiers.

### NemoChonk PRs found (none merged into `main`)

| PR | Head / stack | Content | Assessment for us |
|---|---|---|---|
| **#872** | `d269c0d3`; merge ref present; stacked on recent `main` | Keeps NemoChonk experts cached across VRAM resize by separating `Layer::moe_cache` from `Layer::moe` | Useful correctness idea, but tested on RX 9070 XT and touches shared poly cache paths; regression-test Qwen3.8/Inkling before any port |
| **#881** | `abe41b17`; includes #872; merge ref present | Adds Pixtral vision for NemoChonk | Not needed for the current text-only champion |
| **#890** | `64d722b5`; includes #881; open draft per GitHub search; merge ref present | Multi-GPU `--layer-split`, 512K BasinKV, SSD snapshots, MTP/GDP snapshots, MSVC fixes | Too broad and mostly multi-GPU/long-context; do not port wholesale for one 4070 |
| **#909** | `a19491e7`; based exactly on our old `3649b66fa`; **505 behind main; no merge ref, status unverified** | Full poly NemoChonk lot stack, host/VRAM expert caches, read-ahead, separate MTP file, `NC_DENSE_MMQ` | Mechanically close to our base but stale/divergent. Mine isolated ideas only after status and overlap review |

Specific #909 findings:

- `47cc9c82` `NC_HOST_CACHE_MIB`: pinned host expert tier; upstream reports 86.8 -> 97.0 t/s at 16K/batch 2048 on a different 34.5 GiB file and host. Relevant to our pinned-prefill investigation, with serious RAM-headroom risk.
- `4adc7ac1` `NC_READ_AHEAD`: previous-batch expert read-ahead into a pinned buffer; reports +7.8% to +11.8% prefill and bit-exact output by construction. It defaults **on** and describes a 1,152 MiB buffer; our port must be default-off and RAM-gated.
- `a19491e7` `NC_DENSE_MMQ=1`: reports +31.7% 8K prefill on Unsloth and +6.7% on the official file, but changes activations from Q8_1 to FP16, changes argmax at 1.1-1.3% of positions, and reports mean KL about `1e-3`. No Ada benchmark was found. **Not a clean quality-gate candidate; leave opt-in and do not promote on speed.**
- `c1b465d8` lot 5c: poly-specific VRAM LRU expert cache and grouped `native_mmvq_ids` path. Useful architecture reference, not a drop-in patch for `strata-nemochonk`.

## chonk.cpp status from the earlier live audit today

Full report: `logs/results/nemochonk-20261218/chonk-upstream-update-20261219.md`.

- `v1.2.0` is `f9a7420f132d`; `main` was `d6880da1361c`.
- Our llama.cpp base `e5d71b5` is 35 commits ahead of chonk's pinned `80ca635`; current llama.cpp master was 53 ahead of ours.
- The new core patch does not apply cleanly to our base or on top of our local diff.
- Prefer isolated evaluation of lookahead/split-join, MXFP4 few-row MMQ (`fc811bad`), and NemoChonk recurrent rollback (`67c5ad3`); upstream RTX 3090 controls vary several percent and `strike1_graph` regressed cold results.
- Read-only port audit `task-016` remains paused pending explicit user approval.

## Recommended static order (no build yet)

1. Build a semantic overlap matrix: upstream commits above vs dirty OMNI-V4 and recovered `nemopin`, `nemoport2`, `nemoscratch`, and KLD patches.
2. Isolate correctness fixes first: verify-chunk clamp, rollback/reset history guard, MXFP4 shuffle divergence, and sm_80+ scratch sizing.
3. Compare three default-off decode/prefill candidates against our existing ports rather than stacking everything:
   - pinned arena + promotion DMA (`655888e`/`c1a08e4`/`37cad7f`);
   - CPU zero-copy and mapped kernel copies (`cc9a35f`, then isolated parts of `693deb0`/`b35f178`);
   - GGUF tensor-core grouped prefill (`f44ec65`).
4. Evaluate PR #81's limited-VRAM auto-chunk accounting as a config/correctness candidate, not as a bundled kernel refresh.
5. From PolyStrata, inspect only read-ahead/host-cache/cache-resize logic. Avoid the broad #890 stack and do not promote `NC_DENSE_MMQ` without passing our quality gate.
6. Any build requires new explicit approval, an isolated persistent worktree, default-off inertness, full sm_89 compilation and unit tests, paired bracketed A/B controls, and teacher-forced top-1/KLD plus reference noise floor. No promotion on upstream benchmarks or speed alone.

## Evidence

Blob-less bare refs and fetched objects are in:

- `.local/nemochonk-recovery/upstream-pr-audit-20261219/niko-strata.git`
- `.local/nemochonk-recovery/upstream-pr-audit-20261219/ruben-strata.git`
- `.local/nemochonk-recovery/upstream-pr-audit-20261219/polystrata.git`

Useful inspection commands:

```bash
A=.local/nemochonk-recovery/upstream-pr-audit-20261219
git -C "$A/ruben-strata.git" log --reverse --oneline 545158e5bb1e..upstream/feat/nemochonk-nano-95b
git -C "$A/ruben-strata.git" show -s --format=fuller f44ec65
git -C "$A/niko-strata.git" log --oneline 545158e5bb1e..upstream/main -- engine/src/nemochonk
git -C "$A/polystrata.git" log --reverse --oneline upstream/main..upstream/pr/909/head
```
