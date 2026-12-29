---
name: inkling-refresh
description: Audit, discover, build, and A/B benchmark Inkling 2 Mini inference engines on RTX 4070 12 GB (PolyStrata primary, llama.cpp fallback, upstream Strata, Maya, and new community engines). Use when checking for Inkling 2 Mini engine/PR updates, hunting new prefill or decode wins, scouting new inference engines, or promoting a faster PolyStrata build/config.
---

# Inkling 2 Mini Engine Refresh & Hill-Climb Workflow

End-to-end loop for tracking upstream Inkling 2 Mini engines, scouting new community engines, compiling lean Ada `sm_89` test builds, and promoting verified wins on the RTX 4070 12 GB (`yeti-cachy`).

Reference context (read on demand, not repeated here):
- Sweep ledger, 5-engine shootout, and rejected arms: [`docs/inkling-2-mini-optimization.md`](file:///home/kchauhan/repos/l3ms/docs/inkling-2-mini-optimization.md)
- Which engine each Inkling tier runs, and the upstream it follows: [`docs/engine-map.md`](file:///home/kchauhan/repos/l3ms/docs/engine-map.md)
- Measured RTX 4070 silicon ceilings (`455.8 GB/s` VRAM, `25.0 GB/s` PCIe H2D, `60.0 GB/s` DDR5, `60.5 TFLOPS` FP16, `3.92 GB/tok` Inkling traffic): [`docs/rtx4070-inference-ceilings.md`](file:///home/kchauhan/repos/l3ms/docs/rtx4070-inference-ceilings.md)
- Served configs & binary: [`vendor/polystrata-lean/polystrata-inkling2-iq3s-256k.json`](file:///home/kchauhan/repos/l3ms/vendor/polystrata-lean/polystrata-inkling2-iq3s-256k.json) (`GSQ-RCO IQ3_S` + `DFlash 2` primary) and [`vendor/polystrata-lean/polystrata-inkling2-256k.json`](file:///home/kchauhan/repos/l3ms/vendor/polystrata-lean/polystrata-inkling2-256k.json) (`UD-Q4_K_XL` peer), both on `vendor/polystrata-lean` (`carteakey/adastrata`, branch `polystrata-lean`, which builds both `build/strata-poly` and `build/strata`; `vendor/strata-lean` is kept only as archived `v0.1.45` fallback).

---

## Step 1: Audit Upstream Engines & Scout New Engines

Run the radar script first:

```bash
.agents/skills/inkling-refresh/scripts/audit-upstream.sh
```

It inspects:
1. **`simplexai-labs/PolyStrata`** — new releases, commits since local `adastrata`, and open PRs (CUDA prefill/decode/VMM/KV/lookup/prefix-pinning).
2. **`Niko1221/Strata`** — commits/releases touching Inkling or shared CUDA kernels.
3. **`ggml-org/llama.cpp`** — open/merged PRs matching `inkling`, `moe-cache`, `nvfp4`, `dspark`.
4. **New engine discovery** — GitHub repo search for newly published Inkling 2 / `inkling2_loop` CUDA engines (e.g. Maya forks, custom kernels, vLLM/SGLang/ExLlama support).

**Fast-reject filter for RTX 4070 12 GB (`sm_89` + i5-12600K):**
- Skip Blackwell-only (`sm_120`), AMD HIP/ROCm-only, Metal-only, and SYCL-only PRs.
- Skip AVX-512-only CPU expert paths (Alder Lake i5-12600K has AVX-VNNI, no AVX-512).
- **Required Inkling 4070 invariants (`profiles/rtx4070-12gb/inkling.json` + `ADA_FIXES.md`):**
  1. **Link wakeup retry:** unpatched PolyStrata can measure `3.4 GB/s` on a cold Gen1 link and clamp expert swaps from `64` to `9`; verify `PCIe probe >= 20 GB/s` (and keep `bff707d4d` bounded 1.5 s retry on `develop`).
  2. **Partial expert residency + block drafting:** neural drafters win on `GSQ-RCO IQ3_S` + `DFlash 2 Q8_0` (`>= 2,500` of `3,072` experts resident); keep `STRATA_FORCE_BLOCK_DRAFT=1` (upstream `own_blocks()` covers Inkling DFlash 2, and the env var stays as a defensive safety net) and verify `drafts accepted > 0` in the engine log.
  3. **Synchronous return:** keep `STRATA_POLY_ASYNC_RETURN=0` (upstream `=1` default regressed `pp2k` ~4% on this card).
- Check quant relevance (`IQ1_S`/`IQ2_*`/`IQ3_*`/`Q2_0`/`IQ4_NL` kernels fire on `GSQ-RCO IQ3_S`; `NVFP4`/`Q8_0` fire on `UD-Q4_K_XL`).
- Run `vendor/adastrata-integration/tools/sync-upstream.sh`, `tools/audit-upstream.sh --source polystrata`, and `tools/check-patches.sh` alongside the radar script.

**Done when:** You have a concrete shortlist of 1–3 candidate releases, PRs, or engines worth compiling, with expected mechanism (prefill, decode, long-context KV, or prefix reuse).

---

## Step 2: Build Isolated Test Worktree(s)

Never overwrite `vendor/polystrata-lean/build/strata-poly` before benchmarking. Build candidates in a detached worktree under `/tmp/poly-refresh-wt`:

```bash
git -C vendor/polystrata-lean fetch upstream --tags
git -C vendor/polystrata-lean worktree add --detach /tmp/poly-refresh-wt <tag-or-commit>
cmake -G Ninja -S /tmp/poly-refresh-wt/engine -B /tmp/poly-refresh-wt/build \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CUDA_ARCHITECTURES=89 \
  -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc \
  -DSTRATA_ENABLE_CUDA=ON \
  -DSTRATA_BUILD_POLY=ON \
  -DSTRATA_BUILD_TESTS=OFF \
  -DSTRATA_BUILD_HY4=OFF \
  -DSTRATA_BUILD_SPLIT=OFF \
  -DSTRATA_BUILD_CONVERSATION_TESTS=OFF
cmake --build /tmp/poly-refresh-wt/build --target strata-poly -j10
```

**Carry-forward patches on `adastrata` (verify with `vendor/adastrata-integration/tools/check-patches.sh` and boot checks after any upstream sync):**
1. `STRATA_FORCE_BLOCK_DRAFT=1` (`engine/src/poly/engine.hpp`) — defensive partial-expert block-drafting guard alongside upstream `own_blocks()`.
2. PolyStrata cold-link PCIe retry (`bff707d4d` on `develop`, `engine/src/poly/engine.cpp`) — retries probes below 20 GB/s for up to 1.5 s so cold links do not clamp swap counts to 9.
3. External `Q8_0` PLE shard support (`gguf_reader.hpp`, `native_dense.cpp`) + 4x PCIe ASPM warmup (`generate.cpp`) for the co-built `strata` binary.
4. Keep `STRATA_POLY_ASYNC_RETURN=0` and validate the control JSON with `python3 vendor/adastrata-integration/tools/ada_profile.py inkling "$CONTROL_JSON"`.

If seeding a new fork or PR branch from a shallow checkout (`git rev-parse --is-shallow-repository`), run `git fetch --unshallow upstream` before pushing to GitHub.

For an open PR test arm, snapshot the base binary (`cp /tmp/poly-refresh-wt/build/strata-poly /tmp/strata-poly-base`), cherry-pick the PR commit (`git -C /tmp/poly-refresh-wt cherry-pick --no-edit <sha>`), and run an incremental `cmake --build` (~15 s).

If testing a **brand-new engine**, build in `/tmp/bench-<engine>` and verify it loads `/mnt/dev/models/unsloth/Inkling-2-Mini-GGUF/Inkling-2-Mini-UD-Q4_K_XL.gguf` cleanly before benchmarking.

**Done when:** Candidate binaries exist in `/tmp/` and `--help` succeeds.

---

## Step 3: Run Noise-Controlled Bracketed A/B Benchmark

1. **Gate CPU governor:**
   ```bash
   ./maintenance/cpu-power-state.sh check
   ```
   Do not run or quote numbers under `powersave`.
2. **Free the RTX 4070:**
   ```bash
   systemctl --user stop llama-swap.service
   ```
3. **Run bracketed A/B (`base` at start AND end to detect thermal/RAM drift):**
   ```bash
   python3 .agents/skills/inkling-refresh/scripts/bench-inkling-ab.py \
     --arm base_start:/home/kchauhan/repos/l3ms/vendor/polystrata-lean/build/strata-poly \
     --arm cand_poly:/tmp/strata-poly-cand:--window=4,--draft-model=/mnt/dev/models/ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF/dflash2-Inkling-2-Mini-Q8_0.gguf:STRATA_FORCE_BLOCK_DRAFT=1 \
     --arm strata_cand:strata:/tmp/strata-inkling/strata-inkling:--max-context=131072,--draft=dflash2 \
     --arm base_end:/home/kchauhan/repos/l3ms/vendor/polystrata-lean/build/strata-poly
   ```

The harness enforces:
- Isolated `--expert-profile` per PolyStrata arm (prevents shared-profile steady-decode drift) and supports both `poly` (default) and `strata` (`--arm name:strata:/path/to/strata-inkling:...`) engines on identical token IDs.
- Identical model (`GSQ-RCO IQ3_S` default, or `--model` for `UD-Q4_K_XL`) and production env (`STRATA_PREFILL_NVFP4=w4a8`, `STRATA_PREFILL_IQ1S=int8`, `STRATA_INK_FAST_CTRL=1`, `STRATA_INK_PRESTAGE=0`). Warns loudly if `--draft-model` is passed yet `drafts_accepted == 0`.
- Metrics: `tg_steady` (6 fresh coding prompts x 256 tok, mean of last 4), `edit_tg` (code-edit prompt measuring `--window 6 --lookup 3`), `pp2k` / `pp8k` / `pp20k` (unique prefixes), `post20k_tg` (128 tok after 20K prompt), `vram_peak_mib`, `experts_gpu`, and `load_s`.
- Appends structured JSONL rows with `bench-env.sh` system frontmatter to `logs/results/inkling-refresh-ab.jsonl`.
- **Multi-piece prompt regression gate:** Whenever modifying `Engine::cover()`, `read_groups()`, `carry_take()`, `widen_stage()`, or `vmm_map()`, test a multi-piece prompt (e.g., `60k` text + synthetic `SVE1` image + `32k` text via `GENI`), not just a single-piece text prompt. Note `strata-poly --serve` prints `READY <ctx> stop` (match with `startswith("READY")`), and always drain `stderr` on a background thread before sending `QUIT` to avoid pipe deadlock.

**Done when:** Bracketed controls (`base_start` vs `base_end`) agree within ~2% and every candidate arm has complete decode, prefill, post-20K, and VRAM telemetry.

---

## Step 4: Promote Winner & Restore Live Serving

Promote **only** arms that win clearly on the RTX 4070 without regressing decode, post-20K decode, or 256K stability:

1. Update `vendor/polystrata-lean` branch `polystrata-lean` (preserving the carry-forward patches in Step 2), rebuild `vendor/polystrata-lean/build/strata-poly` (and `strata` if shared code changed) for `sm_89`, and remove `/tmp/poly-refresh-wt`.
2. Update `vendor/polystrata-lean/polystrata-inkling2-iq3s-256k.json` (and `polystrata-inkling2-256k.json` if applicable, keeping `allowed_hosts` intact) and run:
   ```bash
   python3 maintenance/check-serving-configs.py --local-paths
   ```
3. Restart and verify live serving + Tailscale Web UI:
   ```bash
   systemctl --user start llama-swap.service
   maintenance/l3ms-ctl.sh wake inkling-2-mini
   maintenance/l3ms-ctl.sh smoke inkling-2-mini
   maintenance/l3ms-ctl.sh ui-check
   ```
4. Record the measured A/B table (promoted AND rejected arms) in [`docs/inkling-2-mini-optimization.md`](file:///home/kchauhan/repos/l3ms/docs/inkling-2-mini-optimization.md), update summary numbers in [`AGENTS.md`](file:///home/kchauhan/repos/l3ms/AGENTS.md) and [`CHANGELOG.md`](file:///home/kchauhan/repos/l3ms/CHANGELOG.md), and sync `~/repos/homelabbr/wiki/wiki/services/l3ms.md` if endpoints or headline speeds changed.
5. Sync Pi (`~/.pi/agent/models.json` after backing up to `.bak-$(date +%Y%m%d-%H%M%S)` and `~/repos/agentk/configs/pi/models.json` keeping `"apiKey": "${LLAMA_SWAP_API_KEY}"`, verified via `pi --list-models`). If updating the `carteakey.dev` Inkling post, refresh the top `{% progression_chart %}`, frontmatter `title`/`description`, `src/_data/benchmarks.yaml`, and `## Changelog`, then run `npm run check:content && npm run check:design`.
