# NemoChonk 95B-A7B on RTX 4070 12 GB: Next-Steps Continuation Plan

Last updated: 2026-12-18 16:25 EST  
Workspace: `/home/kchauhan/repos/l3ms` (`HEAD 0efc908`)  
Blog repo: `/home/kchauhan/repos/carteakey.dev` (`HEAD 24b6e23`, hidden draft, unpushed)  
Unified Ada engine repo: `carteakey/adastrata` (local checkout `vendor/polystrata-lean`, branch `nemochonk-engine` at `688ffeeb1`; `carteakey/strata-lean` is archived).

Use this file to resume cleanly if a session resets or hits a usage cap.

---

## 0. Current Baseline & Ground Truth

- **Model weights (verified SHA-256):**
  - Target (`49.72 GiB` MXFP4_MOE): `/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf`
  - Unsloth Q8_0 MTP draft (`3.29 GiB`): `/mnt/media/models/mtp-NemoChonk-Nano-95B-A7B-Preview-Q8_0.gguf`
  - V3sr quantized MTP draft (`1.80 GiB`, SHA-256 verified): `/home/kchauhan/models/V3sr/mtp-NemoChonk-Nano-Q3Kout-Q2Kexp.gguf`
- **Best measured Strata (`OMNI-V4` + `src-pre`) numbers on RTX 4070 12 GB:**
  - Decode steady (`v4_10c_cg`, no MTP, `--cuda-graph 1`, calibrated `.eprof`, 10 thr): **50.17 t/s** mean (46.4-55.3), **42.43 t/s** short-prompt median, **7.0 s** startup, 0 SSD spill (`logs/results/nemochonk-20261218/sweep/champ-v4/README.md`).
  - Decode MTP-2 (`v4_mtp2`, Unsloth Q8_0 head, `NC_MTP_VRAM_SLOTS=16`): **49.75 t/s** mean, **67.25 t/s** peak (82.5% accept on best probe, 67.5% mean accept), **8.0 s** startup.
  - Warm steady prefill (`STRATA_PCIE_COLD_PREFILL=0`, `--chunk 512`, `NC_CPU_THREADS_PREFILL=16`): **217.9-247.4 t/s** (`pp512`/`pp2048`).
  - Quality gate so far (`logs/results/nemochonk-kld-20261218-omni4pre8/kld.jsonl`): **91.61% +/- 0.43 pp** top-1 over 4,088 positions vs same-GGUF `llama.cpp` f16 KV (PPL `4.7032`, floor `99.976%`). **NOT a KLD pass yet** (no candidate full-vocab logits/KLD path yet).
- **Active binaries on disk:**
  - `vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk` (OMNI-V4 + `NC_CPU_THREADS_PREFILL` + `STRATA_NC_GDP_WY_MIN_T` hook).
  - `vendor/llama.cpp-chonk/build/bin/{llama-server,llama-bench,llama-perplexity}` (`llama.cpp` + `V3sr/chonk.cpp` patches 01-06 cleanly applied & built).
  - `vendor/llama.cpp-master-next` (reference `llama-perplexity` f16 KV).
- **Frozen master expert profile:**
  - `logs/results/nemochonk-20261218/nemochonk-calibrated-20261218-postwy.eprof`
  - **CRITICAL RULE:** `strata-nemochonk` rewrites `--expert-profile` on `unload()` even when `NC_EPROF_SAVE` is unset (`nc_engine.cu:3640-3679`). Always copy this frozen file to a fresh per-arm temp path and log before/after SHA-256 hashes!

---

## 1. Immediate Step: Completed `V3sr/chonk.cpp` `run2` + `run3` (`-lm none` Breakthrough!)

### Measured `chonk.cpp` results on RTX 4070 12 GB (6/6 exact on EVERY arm)

Raw logs & JSON receipts:
- `logs/results/nemochonk-20261218/chonk-ab/run2/` (`--load-mode auto`, 4 arms)
- `logs/results/nemochonk-20261218/chonk-ab/run3/` (`cpu-share 0.25` + `--load-mode none` 100% pinned `CUDA_Host`, 3 arms)

| Arm | Load mode / CPU share | Cache MiB | Steady decode | Short-prompt med | `pp512` (warm) | `pp2048` (warm) | `pp4096` (warm) | Startup | Peak VRAM | Min RAM |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Strata OMNI-V4 (`v4_10c_cg`)** | raw mmap + `.eprof` | ~6,500 (73/512) | **50.17 t/s** | 42.43 t/s | 236.8 t/s | 247.4 t/s | 221.9 t/s | **7.0 s** | 11,798 MiB | ~48 GiB |
| `chonk_nomtp_ub512` | `auto` / `0.00` | 5,888 | 28.08 t/s | 23.38 t/s | - | 207.3 t/s | - | 24.1 s | 11,672 MiB | 48.2 GiB |
| `chonk_nomtp_ub4096` | `auto` / `0.00` | 4,608 | 29.50 t/s | 31.54 t/s | 198.1 t/s | 582.0 t/s | 658.6 t/s | 18.5 s | 11,660 MiB | 47.9 GiB |
| `chonk_cpushare25_ub512` | `auto` / `0.25` | 5,888 | 27.71 t/s | 17.71 t/s | - | 181.3 t/s | - | 27.6 s | 11,676 MiB | 47.7 GiB |
| `chonk_cpushare25_ub4096` | `auto` / `0.25` | 4,608 | 27.04 t/s | 20.07 t/s | 208.4 t/s | 577.9 t/s | 659.6 t/s | 15.0 s | 11,666 MiB | 48.7 GiB |
| `chonk_mtp2_q2k` (`PREFETCH=1`) | `auto` / `0.00` | 4,096 | 26.94 t/s | 25.05 t/s | - | 194.8 t/s | - | 14.5 s | 11,364 MiB | 49.4 GiB |
| `chonk_mtp2_nopref` (`PREFETCH=0`) | `auto` / `0.00` | 4,096 | 26.75 t/s | 19.12 t/s | - | 208.4 t/s | - | 11.5 s | 11,366 MiB | 48.6 GiB |
| **`chonk_pinned_ub4096` (NEW KING!)** | **`none` (100% pinned) / `0.00`** | **4,608** | **49.33 t/s** (peak 51.38) | **49.10 t/s** (cold `q0` 46.48!) | **319.3 t/s** | **775.1 t/s** | **854.8 t/s** (cold 850.4!) | 57.4 s | 11,742 MiB | **1.55 GiB** |

Breakthrough takeaways from `run3`:
- **100% `CUDA_Host` pinning (`--load-mode none`) is a GAME CHANGER on 12 GB:**
  - **Prefill (`pp4096`): `854.8 t/s` (`3.85x` Strata's `221.9 t/s`)**, **`pp2048`: `775.1 t/s` (`3.13x` Strata)**, **`pp512`: `319.3 t/s` (`1.35x` Strata)** — and even cold pass 1 hit `850.4 t/s`!
  - **Decode:** jumped from `29.50 -> 49.33 t/s` steady (peak `51.38 t/s`) and **`49.10 t/s` short-prompt median (`46.48 t/s` cold `q0`!)** — matching Strata's `50.17 t/s` **WITH ONLY `4,608 MiB` MoE cache, ZERO `.eprof` calibration, and NO MTP!**
  - **RAM caveat:** pinning 44.6 GiB into `CUDA_Host` dropped `MemAvailable` to `1,553 MiB` (`3.3 GiB` at ready) while desktop/browser/Eleventy were running. Safe for a single exclusive model on 64 GB RAM, but watch RAM headroom closely (do not run heavy concurrent host jobs while `-lm none` is resident).
- **`--moe-cache-cpu-share 0.25` confirmed slower than `0.00`:** `27.71` vs `28.08` (`ub512`), `27.04` vs `29.50` (`ub4096`), neutral on `pp4096`. Keep `0.00`.
- **Shortcut-MoE prefetch (`LLAMA_NEMOCHONK_MOE_PREFETCH=1`):** `+31%` on cold/short prompts (`25.05` vs `19.12 t/s` median) with identical outputs.

### run4 (2026-12-18 17:04): pinned sweep + FIRST TRUE KLD PASS

`logs/results/nemochonk-20261218/chonk-ab/run4/` (all 6/6 exact):

| Arm (`-lm none`) | Cache MiB | Steady | pp512 | pp2048 | pp4096 | Min RAM |
|---|---:|---:|---:|---:|---:|---:|
| `chonk_pinned_ub512` | 5,888 | 47.89 | - | 316.7 | - | 1.97 GiB |
| `chonk_pinned_ub2048` | 5,376 | **49.50** | 325.8 | 595.8 | 662.2 | 1.40 GiB |
| `chonk_pinned_ub4096` (run3) | 4,608 | 49.33 | 319.3 | **775.1** | **854.8** | 1.55 GiB |
| `chonk_pinned_mtp2_q2k` | 4,096 | 47.90 (peak 56.0) | - | 279.3 | - | **1.01 GiB** |

- Bigger cache did NOT help decode once pinned (5,888 MiB = 47.89 vs 4,608 MiB = 49.33). Pinned PCIe makes misses cheap, so `-ub 4096` is the best all-round config.
- MTP-2 is still neutral on 12 GB even pinned (47.9 mean). Shelve MTP for this card.
- **KLD gate (8 chunks, 8,192 tok, `chonk_kld-8chunk.log`, `-lm auto`, q8_0 KV): mean KLD 0.003345 +/- 0.00048, same-top-p 97.994 +/- 0.219%, PPL 4.7116 vs 4.7030 (+0.18%).** Well under the 0.013 q8_0-KV yardstick. This is the first real KLD pass for NemoChonk on this box. Strata is at 91.61% top-1 with no KLD path yet, so chonk.cpp is ~6.4 pp better on agreement.
- RAM risk: pinned arms leave 1.0-2.0 GiB available. Serving needs a RAM guard (close browsers, or pin less via `-lm auto` and accept 29.5 t/s decode).

**Serving verdict candidate:** `chonk.cpp -lm none -ub 4096 --moe-cache-mib 4608 --moe-cache-cpu-share 0.00`, `LLAMA_NEMOCHONK_GDP3=compact LLAMA_NEMOCHONK_MOE_PREFETCH=1`. Decode ties Strata (49.3 vs 50.2), prefill 3.85x, quality passes. Still to do before llama-swap: rerun the KLD under `-lm none` (numerics should be identical, prove it), a noise-floor arm, and a llama-swap profile with a `free -m` preflight.

### Next immediate `chonk.cpp` arms (superseded by run4 above)
1. **`chonk_pinned_ub512` (`-lm none`, `-ub 512`, `--moe-cache-mib 5888`, `cpu-share 0.00`):** Gives back `+1.25 GiB` of MoE cache vs `ub4096` -> likely **55-60+ t/s steady decode** with NO MTP!
2. **`chonk_pinned_mtp2_q2k` (`-lm none`, `-ub 512`, `--moe-cache-mib 4096`, V3sr `1.80 GiB` Q3Kout-Q2Kexp draft):** Now that PCIe cache fills run at full pinned DMA speed, test whether MTP-2 breaks **60-75+ t/s** on 12 GB!
3. **`chonk_pinned_kld` (`vendor/llama.cpp-chonk/build/bin/llama-perplexity --kl-divergence`):** `llama.cpp-chonk` ALREADY has native `--kl-divergence`! Run it against `/mnt/dev/kld-tmp/nemochonk/` reference f16 KV base so `chonk.cpp` can pass the **mandatory KLD quality gate** immediately (independent of Strata's missing logits path!).

### Active Wave-9 Vibe Workers (porting this to Strata + closing Strata KLD)
- `nemoport2` (`task-a167ce5edbc3`, spawned 16:37): porting `chonk.cpp`'s zero-copy GPU PCIe prefill (`cudaHostRegister` + `__ldcs uint4` / async H2D staging ring + existing 7 us `k_convert_mxfp4_raw_to_ocp` + chunk-scratch reduction) into `strata-nemochonk` (`src-pre` scratch copy) -> `/tmp/nemo-next.87wW99cn/wave9/strata-chonk-prefill.{patch,md}`.
- `nemocuda2` (`task-a6db8aab91f9`, spawned 16:37): implementing opt-in `--kl-base` / streamed fp16 logits in `strata-nemochonk` -> `/tmp/nemo-next.87wW99cn/wave8/nemocuda-logits.patch`.
- `nemo-review`: finished `task-6cfd98aeff87` -> `/tmp/nemo-next.87wW99cn/wave8/nemo-review.result` (read before final promotion).

---

## 2. Decision Tree After `chonk.cpp` 12 GB Numbers

- **Case A: `chonk.cpp` (`-ub 4096`, `-lm auto`/`none`) crushes Strata on prefill (e.g. > 500-1,000 t/s vs 240 t/s):**
  - Port `chonk.cpp`'s zero-copy GPU `cache_fill` (`__ldcs uint4` direct PCIe read of raw 17-byte MXFP4 experts + decoupled prefill batch scratch so big chunks stop stealing expert VRAM slots) into `strata-nemochonk` (`adastrata`).
  - Also evaluate `chonk.cpp` directly with `vendor/llama.cpp-chonk/build/bin/llama-perplexity --kl-divergence` against the reference f16 KV base file in `/mnt/dev/kld-tmp/nemochonk/`.
- **Case B: `strata-nemochonk` stays the clear 12 GB decode champion (50+ t/s vs ~30-40 t/s) and prefill needs host+PCIe work:**
  1. **Re-run profile-controlled Measurement 6 (`NC_CPU_THREADS_PREFILL=16`)** with frozen per-arm `.eprof` copies (per `nemo-review`'s audit) so the exact +19% magnitude is clean and reproducible.
  2. **Hybrid CPU + PCIe prefill split (`NC_PREFILL_PCIE_FRAC`):** collect `nemoport`'s Wave-8 rebased patch (`/tmp/nemo-next.87wW99cn/wave8/nemoport-prefill.patch`) and A/B bracket it at chunk 512/2048 (`STRATA_PCIE_COLD_PREFILL=0` control vs `NC_PREFILL_PCIE_FRAC=0.35..0.55`).
  3. **Block-major cold-expert CPU prefill prototype:** hoist weight reads across the `for (i = 0; i < cb.size(); i += 8)` group boundary in `nc_engine.cu:3200` while keeping only 8 YMM accumulators (`acc[8]`) using L1-resident K-tile partial sums (per `nemo-review` seq 1619; do NOT widen `acc[32]`).
  4. **Skew-aware VRAM slot allocator** (free +0.95 pp decode hit rate by assigning 35-108 slots/layer proportional to `.eprof` layer traffic instead of uniform 73/layer) and **watch upstream Strata PR #61** (`.strata v3.1 Compact` 35.53 GiB container, which cuts host expert traffic directly).

---

## 3. Close the Mandatory Quality Gate (Required Before Serving Promotion)

**No NemoChonk engine or config may be promoted to `llama-swap.yaml` until a true candidate KLD pass is recorded.**

### Blockers from `nemo-review` (seq 1617 & 1619) to close first
1. **Add true KLD output to `strata-nemochonk` (Wave-8 `nemocuda`):**
   - Brief: `/tmp/nemo-next.87wW99cn/wave8/nemocuda.md`
   - Deliverable: `/tmp/nemo-next.87wW99cn/wave8/nemocuda-logits.patch` — opt-in `--kl-base FILE` (streaming incremental KLD against `llama.cpp`'s `--kl-divergence-base` binary file, zero full-matrix RAM) OR streamed fp16 full-vocab logits dump.
2. **Wire `--paired-with` / `mcnemar` + per-arm frozen `.eprof` copies into `bench-models/nemochonk-kld.sh` and `ladder.sh`:**
   - Fix `_attach_pairing()` in `bench-models/qwen4-strata-kld.py` if pointing at multi-row `kld.jsonl` (single-row JSON vs JSONL).
   - Add an explicit engine option (or wrapper copy) so scoring arms never mutate the shared master `.eprof`; log before/after SHA-256 of every arm's profile.
   - Fix `steady.py` so `hit_pct` applies the same validity mask as `tg_steady_mean`, and regenerate `sweep/champ-v4/table.md`.
3. **Run the full 8-chunk (4,088 positions) KLD + top-1 + paired McNemar gate** on the winning engine (`strata-nemochonk` and/or `llama.cpp-chonk`):
   - Reference base already exists on disk (`/mnt/dev/kld-tmp/nemochonk/`); verify hashes before reuse.
   - Pass criteria (`AGENTS.md`): next-token accuracy within binomial SE of reference, KLD well under the `0.013` q8_0-KV yardstick, floor rerun recorded, and `logs/results/nemochonk-kld-<date>/{README.md,kld.jsonl}` written.
4. **Run the missing `llama.cpp` MTP parity row** (same GGUF + Unsloth Q8_0 vs V3sr Q3Kout-Q2Kexp draft) so the comparison table has no empty cells.

---

## 4. Orcherd Team State (How to Restart Wave-8 Workers)

At handoff, `orcherd daemon` was stopped (`running=false`), so the 4 Wave-8 Vibe seats never processed their inbox dispatches.

**Only restart `orcherd daemon` when the GPU is NOT running a timed benchmark** (so Vibe workers do not add CPU load during timing):
```bash
orcherd daemon start
orcherd status
```
The 4 open Wave-8 tasks (briefs in `/tmp/nemo-next.87wW99cn/wave8/`):
- `nemocuda` (`task-cf62255699a5`, **389k/400k ctx — rebind/fresh seat recommended!**): candidate KLD `--kl-base` / logits patch -> `/tmp/nemo-next.87wW99cn/wave8/nemocuda-logits.patch`.
- `nemoport` (`task-4679b4b7f385`): rebase `NC_PREFILL_PCIE_FRAC` hybrid prefill onto `src-pre` -> `/tmp/nemo-next.87wW99cn/wave8/nemoport-prefill.patch`.
- `nemodocs` (`task-5e1dc6b4d95f`): write `logs/results/nemochonk-kld-20261218-omni4pre8/README.md`.
- `nemo-review` (`task-6cfd98aeff87`, **389k/400k ctx — fresh seat recommended for next audit**): final gate tuple audit before promotion.

Note: `nemocuda` and `nemo-review` are at `389k/400k` context; if they stall or hit context limit, spawn fresh seats for them rather than nursing full sessions.

---

## 5. Finalize `carteakey/adastrata` & Blog Post

### `carteakey/adastrata` (One Repo, One Branch)
1. Currently `vendor/polystrata-lean` (`origin = carteakey/adastrata`) has `nemochonk-engine` pushed (`688ffeeb1`) with the 23 files under `engine/src/nemochonk/`, **not yet self-building** because it needs `sk_codecs_base.cpp` + `sk_codecs_avx2.cpp` from upstream Strata's generation layer.
2. Once the NemoChonk candidate passes the true KLD gate:
   - Bring over the minimal `sk_codecs_*.cpp` dependency (no web/non-Ada bloat), sync the latest `src-pre` + KLD/prefill winners, verify `build/strata`, `build/strata-poly`, and `build/strata-nemochonk` all build cleanly on `polystrata-lean` (single unified branch).
   - Run `python3 maintenance/gen-serve-schema.py` and `python3 maintenance/check-serving-configs.py --local-paths`.
   - Update `AGENTS.md` to note `carteakey/strata-lean` is archived and `carteakey/adastrata` is the single lean Ada repo.

### `carteakey.dev` Blog Post (Keep `hidden: true` Until User Approves)
- Draft path: `/home/kchauhan/repos/carteakey.dev/src/posts/local-inference/2026-12-18-nemochonk-95b-on-an-rtx-4070.md`
- Before asking Kartikey to publish:
  1. Add the `chonk.cpp` RTX 4070 12 GB head-to-head numbers (decode, prefill, MTP-2 trade-off on 12 GB vs 24 GB) and final true KLD gate numbers.
  2. Apply `nemo-review`'s accuracy fixes (qualify 67.25 t/s peak vs 49.75 t/s mean, fix `champ-v4/table.md` comparability mismatch, mention the eprof mutability lesson).
  3. Run content + design checks:
     ```bash
     cd /home/kchauhan/repos/carteakey.dev
     npm run check:content && npm run check:design
     ```
     Ensure zero em dashes (`—`), first-person voice, and accurate receipts. Only flip `hidden: false` and push when Kartikey explicitly says to publish.

---

## 6. Operational Guardrails (Do Not Forget)

- **Exclusive GPU window:** Always stop `llama-swap.service` via `require_router_down` (`bench-models/bench-env.sh`) with `L3MS_GPU_ALLOW="hex"` and `flock -n /tmp/inference-hillclimb.lock`, and restore via `bench_router_restore` on `EXIT` trap + verify `maintenance/l3ms-ctl.sh health`.
- **Never kill desktop/other-project processes:** Leave `hex`, `kwin_wayland`, and any Logan jobs (`propagate_optflow.py`) untouched.
- **Disk pressure:** `/mnt/media` is 99% full (`8.4G` free) and `/mnt/dev` is 96% (`9.9G` free). Keep new downloads/logs on `/home` (`50G` free) or `/tmp`. Use `df -hlT` (never bare `df`).
- **RAM floor:** Gate heavy runs on `free -m` `available >= 12000 MiB` (and `>= 50000 MiB` before attempting `-lm none` on 49.7 GiB weights).
