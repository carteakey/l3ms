---
name: chonk-refresh
description: Move the NemoChonk engine (MegaChonk, our build of V3sr/chonk.cpp) to a new upstream release, or prove a new engine setting, without touching the live model until it passes. Use when asked whether there is anything upstream to pull for NemoChonk, chonk.cpp or MegaChonk, when a chonk.cpp release lands, when porting a llama.cpp PR into it, or when changing a setting in the NemoChonk launcher.
---

# Chonk refresh

Scope: **MegaChonk / `V3sr/chonk.cpp`** (`nemochonk-95b-a7b` and `nemochonk-95b-a7b-vision` MXFP4 profiles) only.
For the daily Strata **`ncx`** engine (`nemochonk-95b-a7b-iq3s-vision`, `build-ncx/strata-nemochonk`), route upstream audits, source ports, and qualification through `carteakey/adastrata` using `adastrata-upstream-audit`, `adastrata-cherry-pick`, and `adastrata-qualify` (`docs/adastrata-consolidation.md`).
For **NimbleChonk** (`nemochonk-95b-a7b-nimble`, `.ncxmodel` native MXFP4), upstream is `hamb1y/nimblechonk` (fork `carteakey/nimblechonk`, integrated local build `vendor/nimblechonk-prs` `pr-all`); always use `--gdp-nvfp4 off` (37% lower 4,088-pos KLD than default) and `--offline --no-auto-update --disk-spillover on --disk-cache-dir /dev/shm/nimble-kv --disk-cache-max-gb 4.0`.

Results, live settings and rejected ideas: [`docs/nemochonk-95b-a7b-internal.md`](../../../docs/nemochonk-95b-a7b-internal.md).
Read it first, so nothing already rejected is tested again. Versions and speeds belong there, not here.

| What | Where |
|---|---|
| Live engine | `vendor/llama.cpp-chonk-v21` (since 2026-12-23; `vendor/llama.cpp-chonk` is the v2.0.0 fallback), remote `carteakey/megachonk` (public) |
| Launcher, all runtime switches | `maintenance/nemochonk-chonk-serve.sh` |
| Upstream | `V3sr/chonk.cpp`: one patch over a pinned llama.cpp commit, not a normal fork |
| Benchmark, quality, recall and live checks | `logs/results/nemochonk-dflash2-20261222/harness/` |

## 1. See what is new

```bash
gh release list -R V3sr/chonk.cpp -L 5
gh pr list -R V3sr/chonk.cpp --state all -L 15
cd vendor/llama.cpp-chonk
git fetch https://github.com/V3sr/chonk.cpp.git refs/tags/vX:refs/tags/upstream-vX
git show upstream-vX:README.md | sed -n '/What.s New/,/^## GPUs/p'
```

Also search open and recent PRs in `ggml-org/llama.cpp` (NemoChonk, moe-cache, gated delta net, lightning indexer, checkpoint, CUDA flash
attention). Check each against our source before calling it useful: we use our own chat parser and already carry several of them.

Skip what cannot run here: Blackwell or AMD only, AVX-512 only, or anything needing all experts pinned (about 45 GiB of RAM).
**Done when** you can name what should improve on this card, or have said there is nothing to pull.

## 2. Build it beside the live one

Take the base commit from `scripts/build_linux_cuda.sh` (`LLAMA_CPP_BASE_SHA`).

```bash
git show upstream-vX:patches/chonk-vX.patch > <scratch>/chonk.patch
git fetch --depth 1 https://github.com/ggml-org/llama.cpp.git <base-sha>
git worktree add -b megachonk-vX-upstream ../llama.cpp-chonk-vX <base-sha>
cd ../llama.cpp-chonk-vX && git apply --index <scratch>/chonk.patch && git commit -m "chonk.cpp vX on llama.cpp <base>"
```

Then cherry-pick our commits from the live branch **one at a time**. The cherry-pick is a three-way merge, so most apply cleanly.
For each conflict, first check whether upstream already has the change, and drop ours if it does. Always keep:

- **Partial pinning** (`LLAMA_MOE_PIN_LAYERS`, `LLAMA_MOE_PIN_RESERVE_MIB`). Upstream can only pin every layer.
- **Streaming prefill across pinned and unpinned layers.** Without it, long prompts fall back to the slow path.
- **The NemoChonk chat parser** (`LLAMA_NEMOCHONK_PARSER`).

Every variable the launcher exports must still be read: `git grep -l NAME -- src common ggml/src tools`. A renamed one is ignored
silently.

Build with the live options (copy `live-options.txt` from another `vendor/llama.cpp-chonk-*/build`; the live `build` has none, so
compare the `CMakeCache.txt` settings), `nice -n 15 ninja -j 8 llama-server llama-perplexity`, on disk and
never in `/tmp`. Do not build while a benchmark runs.
**Done when** both programs exist, our patches are listed as kept or absorbed, and the live folder is unchanged.

## 3. Speed

Add the build to `ARMS` in `dflash_bench.py`, then run live, new, live, new:

```bash
maintenance/gpu-slot.sh run --who NAME --why WHY --router-down -- \
  env PIN=24 python3 .../harness/dflash_bench.py steady TAG live_arm new_arm live_arm new_arm
```

- **Same `PIN` in every arm.** Each pinned layer needs 1,632 MiB. The harness refuses to start when RAM is short; lower `PIN` for all
  arms and rerun.
- Leave the machine idle: no builds, downloads or browser. The CPU/PCIe split makes results sensitive to other CPU load.
- Measure **idle CPU** too (`cores_idle` in `dflash_bench.py TAG ARM`). A setting can win on speed and still keep cores at 100% for as
  long as the model is loaded.
- One slow round means nothing on its own: both the live and the new build have had one. Repeat before blaming the change. `PAUSE=4`
  adds silence before each prompt, as in normal use.
- Look in the server log for `fallback`, `declined` and the slot count before believing a slow result.

**Done when** both runs of the new build beat both runs of the live one, or you have said there is no clear gain.

## 4. Quality and recall

Nothing goes live on speed alone.

```bash
env PIN=21 KTAG=-vX python3 .../dflash_bench.py kld new_arm                     # -ub 1, the path used while writing
env PIN=21 KTAG=-vX-4k KSPEC=4k:2048 python3 .../dflash_bench.py kld new_arm    # large batches, the path used while reading
env PIN=24 python3 .../recall.py new_arm                                        # eight codes at 20K and 122K
```

The CPU/PCIe split only runs for batches of a few tokens, so the usual large-batch check never sees it. Both are needed.
**Pass:** KLD well under 0.013, same-top-word rate within its error of the live build, all eight codes in the final answer. If the
answer is cut off, raise `NMAX` and rerun; do not count it either way.

## 5. Go live

**Ask the user first.** Then:

1. Copy the launcher to `.local/backups/`, and note the live commit and build folder for the way back.
2. Copy `build` to `build-<name>-pre-<change>`, fast-forward the live branch and rebuild, or change the one setting. Never while
   NemoChonk is loaded.
3. Run `python3 maintenance/check-serving-configs.py --local-paths`. The service reads its own copy of the config, so copy
   `llama-swap.yaml` to `~/services/l3ms/` and restart the router if it changed. The launcher and `vendor/` are links and need no copy.
4. Run `live_check.py` in the GPU queue without `--router-down`: chat, tool call, speed, and the image model.
5. `maintenance/l3ms-ctl.sh wake qwen4-35b-a3b` puts the default model back. Until then, NemoChonk holds the RAM and the next
   queued job waits.

If any check fails, restore the backup and say so.
**Done when** the live check passes and these are updated: the guide (Version History, evidence, rejected items), `CHANGELOG.md`,
`docs/dashboard-meta.json` (then `python3 docs/generate_dashboard_data.py`). No speeds in `llama-swap.yaml`.

## Traps

- `--moe-cache-fit` could not measure a DFlash draft before v2.1, and left the expert cache off without an error.
- Do not wait for a job with `pgrep -f 'its command'`: the waiting shell matches itself. Use `tail --pid=PID -f /dev/null`.
- Older speeds came from other prompts, contexts and pin counts. Compare only arms from the same run.
- Pushing to `carteakey/megachonk`, or commenting on an upstream PR, is public. Ask each time.
