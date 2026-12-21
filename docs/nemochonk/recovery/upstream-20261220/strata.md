> Sanitized archive of `.local/nemochonk-recovery/upstream-20261220/strata.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk upstream delta — Strata / PolyStrata (read-only, 2026-12-20)

Verified via `gh api` at 2026-12-20 ~19:15 UTC against the dispatch's known hashes
(Strata main `1503ce9f3b2b`, PR #10138 `5f988b222a66`; PolyStrata main `5a3951735137`, PRs 872/881/890/909).
No builds, GPU, router, git, or external writes performed.

## Heads

- **Niko1221/Strata main: UNCHANGED** at `1503ce9f3b2b` (2026-12-19T12:20:33Z). Tip commit is HIP-only
  pool-prefill copy ordering ("NVIDIA keeps its order") — no CUDA/sm_89 delta on main.
  https://github.com/Niko1221/Strata/commit/1503ce9f3b2b175c7b1feb74c1f2dd5cf58656e2
- **simplexai-labs/PolyStrata main: MOVED** `5a3951735137` → `5f617bd2f6d6` (exactly 1 commit,
  2026-12-20T07:37:14Z): Metal-only revert of default-on BasinKV QSA prefill (#915). Not CUDA-relevant.
  https://github.com/simplexai-labs/PolyStrata/commit/5f617bd2f6d64e2955c0dd748e4341b4f580cb02

## Strata PR #10138 (native `strata-nemochonk` engine) — HEAD MOVED, still open

`5f988b222a66` → **`d50d1cb290b4`** (2026-12-20T17:38:25Z), **+57 commits in ~18 h**, not merged.
PR body is stale (claims HEAD `2800c85f4`). Fatbin includes `sm_89`; native multi-shard GGUF, 19 quants.
https://github.com/Niko1221/Strata/pull/10138
(Merge commits #126–#144 reference community-fork PR numbers that 404 on the main repo.)

### Correctness fixes — audit the local fork before any further quality gates

1. **`e431c81d2f05` severe sampling bug fix** (+38% isolated / +60–111% sampled decode claim;
   cherry-picked from `081ea304f533`). Patch shows two bugs: (a) `nc_filter_logits_f32` GPU candidate
   filter was not passed `top_k`, so top-k truncation was missing from the fused sample path;
   (b) `step_mtp_impl` sampled via CPU full-vocab logits + `nc_sample_logits` instead of fused
   `forward_and_sample`. Files: `nc_engine.cu`, `nc_kernels.cu`, `nc_unit_test.cpp`.
   https://github.com/Niko1221/Strata/commit/e431c81d2f05
2. **`85992f422e4a` MoE `latent_accum` atomicAdd → slot-ordered combine** + align batched/grouped
   MXFP4 — non-determinism/correctness fix in the exact MXFP4 expert kernels used on sm_89.
   https://github.com/Niko1221/Strata/commit/85992f422e4a
3. **`7a89b57843a2` decode UE8M0 scale 255 as 0.0f on GPU to match CPU** (MXFP4 NaN-scale fix;
   port of main commit `b2e02b825aa8`, Dec 18).
   https://github.com/Niko1221/Strata/commit/7a89b57843a2
4. **`49492aa2d7c9` DSA indexer top-k tie-stable and ascending** (port of main `b45b1f6517b7`, Dec 18;
   deterministic indexer selection above 2048 context).
   https://github.com/Niko1221/Strata/commit/49492aa2d7c9
5. **`984442ace399` cold-PCIe frac loop used pre-#134 pair accessors** — `0de013b` did not compile;
   build fix for the `--pcie-frac` cold-expert repack path (bracket env uses
   `STRATA_PCIE_COLD_PREFILL=1`).
   https://github.com/Niko1221/Strata/commit/984442ace399

### Pinned prefill / PCIe — direct Wave 10 relevance

6. **`f83f8efc821f` + `549b51775f34` `--pcie-frac` split** (merged via fork PR #130 at `1248734a7730`):
   CPU and GPU staging at the same time, **claimed prefill 77.7 → 377 tok/s (~4.85x)**; adaptive
   `--pcie-frac auto`, gate opens from 1 GB/s, auto chunk 2048. Different mechanism than the local
   `NC_PREFILL_DIRECT_PIN=1` direct-pinned-read line (24.2 GB/s probe) — read before bracket verdicts.
   https://github.com/Niko1221/Strata/commit/f83f8efc821f
7. **`2258420277e8` dynamic LRU promotion ON BY DEFAULT on STRP `.strata` packs**
   (`STRATA_STRATA_LRU=0` to opt out) — default flip; affects `--promote 3` arm comparability if ported.
   https://github.com/Niko1221/Strata/commit/2258420277e8

### Prefill kernels / quants / MXFP4 tooling

8. `fe36f3ffd682` 2-stage cp.async/SMEM T≤16 TC kernels for Q4_K/Q5_K/IQ3_XXS/IQ3_S/IQ2_S (MXFP4 native
   not in list). https://github.com/Niko1221/Strata/commit/fe36f3ffd682
9. `3a59b1192b41` native IQ2_XS/IQ2_S/IQ3_XXS/IQ3_S dequant + GEMV safety net.
   https://github.com/Niko1221/Strata/commit/3a59b1192b41
10. `fa93e54166ba` / `e8d4ae04eff8` opt-in DP4A INT8 trunk + grouped-expert prefill (`NCX_PP_DP4A`,
    `NCX_GROUPED_DP4A`) — sm_89 has tensor cores; opt-in, likely no win here.
11. `4c26af225770` + `ad2cc5c6b5b9` exact ±0.0 MXFP4 dead-neuron scanner + ragged compaction helper
    (`nc_dead_compact.hpp`) — MXFP4 quality tooling.

### DFlash2 / MTP (bracket keeps these off; older chonk.cpp line cares)

`e654c6a5ef69` (STRATA_NC_DF2_PROF timing), `336d63187c65` (drafter ring-attention + CUDA graph),
`0e15bede1914` (Tree-DFlash2, no speed-up measured), `400f39126494` (Draft32K),
`9193acc695ff` (adaptive-depth k=0 baseline fix), `acbc4d771999` (Q8 g64 draft_body GEMM 5.68→3.01 ms),
`30348a14ce89` (GPU-filter MTP logits), `27f206ca2be9` (heap-select top_k), `09bf16422623` (TUI `--drafting mtp|off`).

### Not relevant to single RTX 4070 12 GB (sm_89)

`481724172500` (sm_70-only WMMA), `114ffc245d2c` (pre-Volta BF16 cuBLAS), `7ad82e5479a8` (sm_61 guards),
`03cb2f1ab87e` (AVX1; i5-12600K has AVX2), `1c25cca82dd0` + `eb1ec8d74c4f` (peer-device/multi-GPU),
`c01ec7950d1e` (HIP packages), `00d1d13d3026` / `b4ab3b772b9d` (Windows), vision-CPU commits
(`843186cc50a4`, `ba91299dd5fb`, `c80cc07c6d00`; local bracket GGUF is text-only).

## PolyStrata PRs

- **#909** (poly NemoChonk port, "HIP, zero core diff" title): head **`c64abadabf6c`**, updated today
  17:01:51Z. New since Dec 19: merge of main `5a3951735` (`c1e0835331cb`, +498 upstream commits);
  `8b57beaa45db` opt-in `NC_MQA_TILE=1` bit-exact MQA attention; `e5087ef52435` + `9f580c45f75f`
  Tekken v15 tool parser + [THINK] closure fix (aligned to llama.cpp #32271); **`19f3ea78a92f`
  `--kv q8_0` / `NC_KV_Q8=1` MQA K/V + indexer K ("unblocks 256K on 16 GB, +75% expert arena")**;
  head `c64abadabf6c`: `--kv q4_0` (MQA Q4_0 + indexer Q8_0), `NC_DRAFT_VRAM_MIB`, `--draft-screen`,
  Leviathan MTP. KV-quant memory levers matter for a 12 GB card despite the HIP title — verify CUDA
  backend coverage before use. https://github.com/simplexai-labs/PolyStrata/pull/909
- **#872** text-only NemoChonk poly: open, head `d269c0d3267e`, last update 2026-12-19T15:23:55Z.
- **#881** Pixtral vision: open, head `abe41b170ae2`, updated 2026-12-19T13:29:40Z.
- **#890** `--layer-split`, 512K BasinKV, SSD/MTP/GDP snapshots: open, head `64d722b5d89f`,
  updated 2026-12-19T09:49:39Z.
- **New today, not NemoChonk-specific:** #917 `ev_hr_` staging-copy race → `draft_input()`
  (correctness, draft path, open; matters when MTP/window replay is on) —
  https://github.com/simplexai-labs/PolyStrata/pull/917 ; #921 `STRATA_POLY_BELL_THREAD=1` doorbell
  thread (dual-GPU Windows deadlock only — not relevant single 4070); #927 DP4A int8 for sm_75
  (not sm_89); #902 stale GPU KV on disk-restore + stream-order Q4 row loads (open);
  #915 merged to main (Metal only).

## Unknowns

- Previous head SHAs of PolyStrata PRs 872/881/890/909 were not in the dispatch; their delta is
  assessed from `updated_at` + commit dates only.
- Whether the local fork (`vendor/strata-nemochonk-ab`, candidate worktree
  `l3ms-wt/nemochonk-prefill-port` @ `545158e5`) already carries ports of `081ea304f533`,
  `85992f422e4a`, `7a89b57843a2`, `49492aa2d7c9` — **not audited** (GitHub-read-only scope).
  Note `b45b1f651`/`b2e02b825` are already on Strata main (Dec 18), but the nemochonk engine files
  are PR-branch-specific, so the engine-line ports still need checking.
- The 77.7 → 377 tok/s `--pcie-frac` claim is upstream's own measurement on unknown hardware; unverified.
- Sampled-decode t/s baselines measured locally before `e431c81d2f05` may be invalid if the local
  fork shares the top_k/CPU-sample bug; teacher-forced top-1/KLD gates likely unaffected (greedy path).

## Recommended next actions

1. Audit the local `strata-nemochonk` fork for items 1–4 above **before any further quality-gate or
   sampled-decode runs**; re-baseline if the sampling bug is present.
2. Read upstream `--pcie-frac` split design (`f83f8efc821f`) against the Wave 10 direct-pinned-read
   bracket — concurrent CPU+GPU staging is a different mechanism than `NC_PREFILL_DIRECT_PIN=1` and
   claims a larger prefill win.
3. If any STRP-pack work is ported, account for the default-on LRU promotion flip (`2258420277e8`).
4. Re-check PR #10138 head before any cherry-pick session; it is moving fast (+57 commits/~18 h).
