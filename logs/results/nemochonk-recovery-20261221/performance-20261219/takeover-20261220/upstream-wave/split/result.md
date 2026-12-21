> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/split/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk upstream split port — `--pcie-frac` hybrid CPU/GPU split prefill

Seat: `nc-split` (dispatch `disp-029`). 2026-12-20 ~19:40 UTC. Static port only: no GPU, no builds, no services, no commits, no vendor or git-state modification (verified below).

## Verdict

**Port produced.** The minimal opt-in hybrid CPU/GPU split prefill (`f83f8efc821f` + `549b51775f34`) ports cleanly onto the dirty local baseline `vendor/strata-nemochonk-ab/src-pre` as a 64-insertion/1-deletion patch over 3 files. `984442ace399` is **not needed and must not be applied** (reason below). Two `549b51775f34` hunks (Tmax/`off_cap` chunk policy) have **no local anchor** and were skipped — documented as the precise coupling blocker for that sub-part. Default behavior is preserved by construction (all new code is gated on `pcie_frac < 0.9999`, default 1.0).

## Deliverables (all under this directory)

| File | Content |
|---|---|
| `nc-pcie-frac-split.patch` | The port. sha256 `b9fa9f2f76f5ece344ef30fa4ce72a1d61615795229b8b622561d551d886fa6b`. Paths are `a/-b/vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk/{nc_engine.cu,nc_engine.hpp,nc_main.cpp}`; apply from repo root with `git apply -p1` (default). |
| `base/engine/src/nemochonk/*` | Pristine private copies of the dirty baseline + `base/SHA256SUMS.txt` (baseline hashes). |
| `work/engine/src/nemochonk/*` | Private edited copies the patch was diffed from. |
| `upstream/{f83f8efc821f,549b51775f34,984442ace399}.json` | Raw `gh api` commit receipts (full patches). |
| `git-apply-check-receipt.txt` | `git apply --check` receipt against the real tree. |

Baseline hashes (dirty tree, used as-is per dispatch):
- `nc_engine.cu` `db07627b331fcabc637a3f7514cab47e968250f1c2817aca8d6f658eef88f723`
- `nc_engine.hpp` `853bd98c27ecf2da168883c3cc8c8a98500cd82dca9f3a2a9bc8e90f245c4c9e`
- `nc_main.cpp` `dfab04eec0f80a258e4f9f39cee53ab37303c85c04fc894c2e3daa060a862933`

## Upstream commits verified via `gh api` (Niko1221/Strata)

- `f83f8efc821f3a8992ae326a9ef5d368664e8e52` (2026-12-20T10:01:22Z) "add `--pcie-frac` split (CPU and GPU staging at the same time) - prefill 77.7 -> 377 tok/s": `nc_engine.cu` +38, `nc_engine.hpp` +1, `nc_main.cpp` +2.
- `549b51775f343f11d654b7f1e1c5d8f432b69cad` (same timestamp) "adaptive prefill split (`--pcie-frac auto`), gate opens from 1 GB/s, auto chunk 2048": `nc_engine.cu` +27/-5, `nc_engine.hpp` +1/-1, `nc_main.cpp` +2/-2.
- `984442ace39935221c4a5c3d55411dfbc3406d43` (2026-12-20T13:32:22Z) "cold-PCIe frac loop still used pre-#134 pair accessors": `nc_engine.cu` +4/-4, pair `.first/.second` -> `ExpertHit` `.tok/.wt`.

## Existing local overlap (checked first)

- Local already has a **different** share mechanism: `NC_DECODE_PCIE_FRAC` env (`nc_decode_pcie_frac()`, `nc_engine.cu:42`) gives single-token **decode** (T < 32) a second cold-expert lane via `decode_pcie_flag`. The upstream `--pcie-frac` is a **prefill** split (T >= `cold_stage_min_t`) that re-divides `plan.cold_pcie` between the PCIe lane and `plan.cpu_groups`. They compose; no conflict. Both default off/neutral.
- Local cold-staging arm/disarm lives in `load()` (`STRATA_PCIE_COLD_PREFILL` env + 16 MiB H2D probe, `nc_engine.cu:4569-4618`) — the upstream gate-opening hunk lands inside this same probe block.
- Local `plan.cold_pcie` is `std::vector<std::pair<int, std::vector<std::pair<int32_t, float>>>>` (`nc_engine.cu:2764`) — pre-#134 pair style.

## What the patch does (8 hunks)

1. `nc_engine.hpp`: add `NcEngineOpts::pcie_frac` (default 1.0; -1 = auto) after `max_chunk`.
2. `nc_main.cpp`: usage line for `--pcie-frac F|auto`.
3. `nc_main.cpp`: arg parse (`auto` -> -1.0, else clamp 0..1).
4. `nc_engine.cu` Impl: add fields `pcie_frac = 1.0`, `pcie_frac_now = -1.0` (after `is_gguf`; local Impl has no `is_strata`/`mix_chunk`, so upstream's exact anchor did not exist).
5. `nc_engine.cu` `load()`: `impl_->pcie_frac = opts.pcie_frac;` after the `seg_graphs_on` assignment.
6. `nc_engine.cu` `sync_and_dispatch_moe` plan loop (Impl member, so bare field refs resolve): the merged f83f+549b split block before `plan.n_gpu_tasks = tok_off;` — `frac_sel` picks `pcie_frac_now` else `pcie_frac`; when `use_pcie_cold && frac_sel < 0.9999`, stable-sort `cold_pcie` by token count desc, keep the top `n_gpu` on the PCIe lane, rebuild the tail as `CpuExpertGroup`s (step 8) into `plan.cpu_groups`, then `cold_pcie.resize(n_gpu)`. Both lanes then run concurrently (CPU pool async start + PCIe staged groups already exist locally).
7. `nc_engine.cu` `load()` PCIe probe gate: prepend `if (opts.pcie_frac < 0.9999 && gbps >= 1.0 && Tmax >= 256) { enable_cold_stage = true; cold_min_t = 256; } else if (gbps >= 36.0) {...}` — opens cold staging by itself on a slow link when a share is requested; local else-if chain (`gbps >= 22.0 && Tmax >= 512 && eff_cpu_thr <= 12`) preserved verbatim.
8. `nc_engine.cu` `forward_input_impl`: set `impl_->pcie_frac_now` once per forward — auto table (0.25/0.30/0.35/0.50 by effective chunk <=512/1024/2048/>2048) when `opts_.pcie_frac < 0.0`, else the fixed value. Inserted after the context-overflow check (local has extra checks vs upstream context).

## Adaptations vs upstream (all forced by local divergence)

- **`cpu_group_step` fixed at 8** (upstream: `(fmt == KQUANT && nc_cpu_has_avx512()) ? NC_KQUANT_MAX_GROUP : 8`). Neither symbol exists locally, and local `CpuExpertGroup` has `token_idx[8]`/`weight[8]` (`nc_cpu_mxfp4.hpp:32-52`, "1..8 tokens") — upstream's larger KQUANT group step **would overflow these arrays**. Do not port that sub-expression without widening the arrays.
- **Pair accessors kept** (`.first`/`.second` on `pair<int32_t,float>`), matching local `cold_pcie`.
- Insert anchors moved to local equivalents (Impl field block, `load()` seg_graphs block, post-overflow-check in `forward_input_impl`); upstream context lines did not exist verbatim at those spots.

## `984442ace399` — NOT applied (precise reason)

It fixes upstream's post-#134 tree where `cold_pcie` became `pair<int, vector<ExpertHit>>`. Locally there is **no `ExpertHit` struct anywhere** (grep: 0 hits) and `cold_pcie` is still the pre-#134 pair type, which is exactly what `f83f8efc821f` originally targeted. Applying `984442ace399` here would **break compilation** (`.tok`/`.wt` on `std::pair`). "As needed" = not needed.

## Skipped: `549b51775f34` Tmax/`off_cap` hunks (precise blocker)

Upstream hunks `@@ -5524` (force `Tmax = 2048` when `pcie_frac < 0.9999 && headroom >= 1536 MiB`) and the `off_cap = (pcie_frac < 0.9999) ? 2048 : (allow_1024 ? 1024 : 512)` clamp target a block `if (expert_bytes > 0 && !experts_fit_vram) { const int off_cap = ...; if (Tmax > off_cap) Tmax = off_cap; }` that **does not exist in the local tree** — `experts_fit_vram` and `off_cap` have zero hits locally. Local chunk sizing is a different headroom-tiered if/else (`nc_engine.cu:4191-4196`: 4096/2048/1024/256 by `headroom`/`allow_1024`). Porting the "auto chunk 2048" policy would require reworking local `Tmax` selection — out of minimal-port scope. **Blocker statement:** the 549b chunk-size policy is coupled to an upstream VRAM-fit reflow absent locally; the split mechanism itself (frac selection, gate opening, per-forward auto share) is fully ported without it. Consequence: with `--pcie-frac auto` locally, the chunk size stays on the local headroom tiers (max 1024 on this 12 GB box at typical headroom) and the auto table's >2048 row (0.50) is unreachable until chunk policy is separately reworked.

## Default-behavior preservation (argument + static checks)

- Default `pcie_frac = 1.0`: split block condition `frac_sel < 0.9999` false (forward sets `pcie_frac_now = 1.0`); gate branch `opts.pcie_frac < 0.9999` false -> local else-if chain byte-identical; no other reader of the new fields. Net behavior change at default: none.
- `git apply --check` rc=0 against the real dirty tree (receipt in `git-apply-check-receipt.txt`; stat: 3 files, +64/-1).
- Brace balance base vs work `nc_engine.cu`: 976/976 -> 984/984 (matched pairs only).
- Vendor integrity after all work: `sha256sum -c base/SHA256SUMS.txt` all OK; `git status --short vendor/strata-nemochonk-ab/` empty. No vendor or git-state modification.

## Known inherited edge (from upstream, not introduced here)

`run_mtp_batch` (`nc_engine.cu:3603`, call at 3637) also builds plans via `sync_and_dispatch_moe` outside `forward_input_impl`. In **auto** mode, if a plan were built before any forward call set `pcie_frac_now`, `frac_sel` would fall back to `pcie_frac = -1.0` and `n_gpu`'s size_t cast would be invalid. Upstream has the identical structure; in practice the first forward is always a prefill through `forward_input_impl`, and this box runs no MTP (gpu-quick README). Default mode is unaffected (block skipped at frac 1.0). Flag for the first auto-mode test.

## Test plan (not executed — no builds/GPU authorized)

1. **Build**: apply patch to a private copy of `src-pre` (not vendor), build the engine per `src-pre` build docs; confirm compile (especially the plan-loop block: `use_pcie_cold`, `m.slices`, `CpuExpertGroup` fields all confirmed present locally by grep).
2. **Default-off regression**: run the existing pp2048/pp4096 prefill probes and a decode steady run with no `--pcie-frac` (default 1.0); expect bit-identical plan logs and within-noise tok/s vs the pre-patch binary (greedy output on Strata is non-deterministic across boots — compare plan structure, not token text).
3. **Opt-in split**: `--pcie-frac 0.5` with cold staging on; verify from logs that `cold_pcie` shrinks and `cpu_groups` grows correspondingly, both lanes active, and prefill tok/s vs the 218.79 t/s `standard` and 82.01 t/s `matched2` references in `gpu-quick/README.md`.
4. **Gate opening**: `--pcie-frac 0.35` on a throttled/slow link (or simulated low `gbps`): confirm the probe log prints cold-expert GPU prefill ON with `cold_min_t = 256` where the stock gate would stay OFF.
5. **Auto mode**: `--pcie-frac auto`; confirm `pcie_frac_now` follows the chunk table and the first forward precedes any MTP batch (edge above).
6. **Quality gate before any promotion** (per repo rules): teacher-forced top-1/KLD candidate vs reference on identical token ids, plus a noise-floor rerun; the split changes only which lane computes an expert, but the per-expert partial-sum order into the fp32 accumulator changes, so do not compare token text at 0 tolerance (same caveat as the local `NC_DECODE_PCIE_FRAC` note at `nc_engine.cu:31-41`).
7. RAM watchdog: gate any heavy arm on `free -m` available >= 12 GB.

## Not done (out of scope per dispatch)

No builds, no GPU runs, no service/router changes, no commits/pushes, no vendor edits, no additional workers. Upstream PR #10138 head moved again after the 19:15 UTC audit (`d50d1cb290b4` at last check) — re-verify before any future cherry-pick session.
