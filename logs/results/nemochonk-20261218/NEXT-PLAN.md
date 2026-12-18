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

## 1. Immediate Step: Completed `V3sr/chonk.cpp` `run2` & Next Follow-Up Arms

### Measured `chonk.cpp` `run2` results on RTX 4070 12 GB (`--load-mode auto`, 6/6 exact all arms)

Raw logs & JSON receipts: `logs/results/nemochonk-20261218/chonk-ab/run2/` (`driver.log`, `summary.json`, `env.txt`).

| Arm | Cache MiB | Steady decode | Short-prompt med | `pp512` (warm) | `pp2048` (warm) | `pp4096` (warm) | Startup | Peak VRAM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Strata OMNI-V4 (`v4_10c_cg`)** | ~6,500 (73/512) | **50.17 t/s** | **42.43 t/s** | **236.8 t/s** | 247.4 t/s | 221.9 t/s | **7.0 s** | 11,798 MiB |
| `chonk_nomtp_ub512` | 5,888 | 28.08 t/s | 23.38 t/s | - | 207.3 t/s | - | 24.1 s | 11,672 MiB |
| `chonk_nomtp_ub4096` | 4,608 | 29.50 t/s | 31.54 t/s | 198.1 t/s | **582.0 t/s** | **658.6 t/s** | 18.5 s | 11,660 MiB |
| `chonk_mtp2_q2k` (`PREFETCH=1`) | 4,096 | 26.94 t/s | 25.05 t/s | - | 194.8 t/s | - | 14.5 s | 11,364 MiB |
| `chonk_mtp2_nopref` (`PREFETCH=0`) | 4,096 | 26.75 t/s | 19.12 t/s | - | 208.4 t/s | - | 11.5 s | 11,366 MiB |

Key takeaways from `run2`:
- **Prefill ceiling shattered:** `chonk_nomtp_ub4096` hit **658.6 t/s** at `pp4096` (**2.97x** Strata's `221.9 t/s`) and **582.0 t/s** at `pp2048` (**2.35x** Strata), even with `--load-mode auto` pinning only ~27.5 GiB (~61%) of experts. This proves **Case A** in Section 2 below.
- **Decode stays Strata's domain:** Strata `v4_10c_cg` (`50.17 t/s`) is **1.70x faster** than `chonk_nomtp_ub4096` (`29.50 t/s`) on 12 GB because of calibrated `.eprof` static placement, AVX2 miss execution, and CUDA graphs.
- **MTP-2 on 12 GB confirmed neutral/negative in `chonk.cpp` too:** V3sr's `1.80 GiB` Q3Kout-Q2Kexp draft achieved `41.0-86.1%` acceptance (mean len `1.82-2.72`, identical token-for-token with `PREFETCH=1` vs `0`), yet steady decode dropped from `28.08 -> 26.94 t/s` because giving up `1.8 GiB` of MoE cache (`5888 -> 4096 MiB`) hurt miss rate more than drafting helped.
- **Shortcut-MoE prefetch (`LLAMA_NEMOCHONK_MOE_PREFETCH=1`):** `+31%` on cold/short prompts (`25.05` vs `19.12 t/s` median, `14.39` vs `6.45 t/s` on `q0`) with identical outputs; neutral on warm steady (`26.94` vs `26.75`).

### Next `chonk.cpp` follow-up arms to run
1. **Test `-lm none` (100% pinned `CUDA_Host`)** ONLY when `free -m` shows `available >= 50000 MiB` (watch `min_ram_mib`):
   - `chonk_nomtp_ub4096_pinned` (`-lm none`, `-ub 4096`, `--moe-cache-mib 4608`, `pp512`/`pp2048`/`pp4096` warm passes 2-3 -> expect `800-1,100+ t/s` on `pp4096` and faster decode!).
   - `chonk_nomtp_ub512_cpushare25` (`-lm auto` vs `-lm none`, `--moe-cache-cpu-share 0.25` vs `0.00` to see if CPU miss assist closes the gap toward Strata on 12 GB).
2. **Test `chonk.cpp` fork-only knobs (optional if `-lm none` shines):**
   - Patches 01-06 are in `vendor/llama.cpp-chonk`, but `LLAMA_MOE_CACHE_FILL_CTAS=4`, `LLAMA_MOE_CACHE_BORROW=0`, `LLAMA_DRAFT_GPU_ARGMAX=1`, and `LLAMA_MOE_CACHE_STATS=1` are fork-only in `chonk.cpp` (`/tmp/chonk-ref/release_bundle/upstream_prs/UPSTREAM_PR_AUDIT.md`). Check `CUDA_CACHE_FILL_BLOCKS` in `vendor/llama.cpp-chonk/ggml/src/ggml-cuda/internal-ops.cu` if CTA tuning matters.
3. **Test V3sr's `1.80 GiB` draft in `strata-nemochonk`:**
   - Check if `strata-nemochonk` accepts `/home/kchauhan/models/V3sr/mtp-NemoChonk-Nano-Q3Kout-Q2Kexp.gguf` (note Strata already shares LM head/embeddings and caps MTP slots via `NC_MTP_VRAM_SLOTS=16`, so Q2K experts mainly cut CPU RAM/cold misses if supported).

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
