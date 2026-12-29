---
name: strata-engine-refresh
description: Put the served Strata-family engines on the newest upstream that actually helps this box, in the right order and with the gates that caught real regressions. Use when asked to update/refresh/upgrade strata-lean, adastrata, Strata or PolyStrata to latest, when a new Strata or PolyStrata release lands, when a tier is running an older engine than another tier, or when an engine change must be proven before it reaches serving.
---

# Strata engine refresh: fork builds and external packages, one order

The Strata-family tiers on this box span two delivery lanes, and they follow different upstreams. Getting
the order wrong costs a full re-run; skipping a gate ships a regression.

Read [`docs/engine-map.md`](../../../docs/engine-map.md) and [`docs/adastrata-consolidation.md`](../../../docs/adastrata-consolidation.md) first: they are the single sources of truth for which binary serves each tier, which upstream it follows, and what is live versus staged on `develop`. Never restate versions here.

- **Source-built in `carteakey/adastrata`** (`vendor/polystrata-lean` baseline, `vendor/adastrata-integration` `develop`):
  - `strata` (**Qwen3.8-Flash-Next**) and `strata-poly` (**Inkling 2 Mini**) cut from `simplexai-labs/PolyStrata` (`upstream/main`, pinned baseline `3649b66fa`).
  - `strata-nemochonk` (**NemoChonk IQ3_S**) isolated from `Niko1221/Strata` (`strata-upstream/main`, pinned baseline `464a7bde8`), keeping its paired `ncx` Python control package.
- **External packaged builds from `Niko1221/Strata`**:
  - **Qwen4-35B-A3B** (`vendor/strata-q4-next`) and **Muse Glimmer 1.5 30B** (`vendor/strata-glimmer`). Validate their control JSONs with `tools/ada_profile.py` (which enforces package boundaries and rejects candidate binary swaps).
- A PolyStrata release tag is not "newer" for Strata core (`Qwen3.8` / `NemoChonk`): inspect both `upstream/main` and `strata-upstream/main` separately with `tools/sync-upstream.sh` and `tools/audit-upstream.sh`.

## The order

Each step ends on a criterion. Do not start the next step until it holds.

### 1. Preserve

Enumerate every branch in both forks and prove each one is recoverable before touching anything:

```bash
for b in $(git -C vendor/polystrata-lean branch --format='%(refname:short)'); do
  echo "$b $(git -C vendor/polystrata-lean rev-list --left-right --count origin/polystrata-lean...$b)"
done
git -C vendor/polystrata-lean cherry origin/polystrata-lean <branch>   # '-' = patch already upstream/absorbed
```

A branch whose tip equals its remote is already safe. A branch with unique commits gets a pushed
archive tag (`archive/<name>`) before deletion; a tag is cheaper than a branch and survives cleanup.
**Criterion: every local branch is either in sync with a remote, tagged and pushed, or proven
contained by patch-id.** Report the author split of any "N commits ahead" figure before quoting it:
a 245-commit figure was 167 commits by one upstream author and 4 of ours.

### 2. Patch inventory, boot-proven

Run `vendor/adastrata-integration/tools/check-patches.sh` and read `vendor/adastrata-integration/docs/ADA_FIXES.md`. For each carry-forward patch, decide *absorbed upstream* or *still needed* by **building the clean base and booting the production config**, not by grepping for a helper name. Grep and `check-patches.sh` upstream status are hints.

The proof: a clean `v0.2.32` tree grew `--ple-gguf` and `ple_gguf_table_only()`, so the external
`Q8_0` PLE patch looked absorbed, and the boot still died on
`... does not declare itself shard 3 of 3 of this model`: the helper is consulted on the PLE load
path, not in `validate_split()`. **Criterion: each patch marked needed has a boot log showing the
failure without it; each patch marked absorbed has a boot log showing the config loading without
it.**

### 3. Candidate worktree

Build source targets in `vendor/adastrata-integration` (or a detached worktree off `develop`) via `JOBS=4 tools/build-ada.sh` (or `.agents/skills/adastrata-cherry-pick/scripts/build_ada.sh`). Keep `vendor/polystrata-lean` and `vendor/strata-lean` untouched.

`-j6` / `JOBS=4` keeps `nvcc` off the OOM edge (`rc 139`) while a model is resident. The served binary is not
touched at any point in this skill. **Criterion: `cuobjdump --list-elf` shows only `sm_89`, `tools/ada_profile.py <profile> <control_json>` passes, and `--help` parses every flag the production config passes.**

### 4. Fit gate

Boot the candidate on the **production config** (copy it, repoint `exe`) and check the box, not just
the model:

```bash
curl -s http://127.0.0.1:8024/v1/models | head -c 200       # status loaded
nvidia-smi --query-gpu=memory.used --format=csv,noheader     # VRAM while serving
grep -cE "VRAM free with everything loaded|#2065" /tmp/cand.log
free -m | head -2                                            # MemAvailable during load
ps -eo rss,comm --sort=-rss | grep strata-host | head -1     # host RSS of the engine
```

A candidate that wins speed but holds tens of GB of host RSS is not ready: one `0.1.81` candidate
held **42.3 GB RSS**, took the box to 61 GB used and 32 GB of swap, and invalidated the whole
ladder that followed. **Criterion: engine healthy, VRAM free with everything loaded recorded against
the served build's figure, zero `#2065`, and MemAvailable stays above the ~12 GB heavy-arm floor
while it serves.**

Read the gap from the log before blaming the engine. `FileExpertSource: RAM budget N GiB: K of the M
GiB of experts ... allocating N GiB page-locked cache complement` prints the host complement the
engine pins, and it is auto-sized from MemAvailable at load, so two builds measured an hour apart
can differ by 3 GiB for that reason alone (`0.1.66` 29.22 GiB against `0.1.81` 32.21 GiB on
2026-12-16). `--resident-budget-gib N` / `--ram-experts-gb N` caps it on both builds, is parsed
though hidden from `--help`, and is the knob to compare engines on a matched budget: arm `bgib`
(`BUDGET_GIB`, default 26) exists for this. Pin less and decode drops, because cold experts are read
from the SSD; the skip in step 6 then recovers past the auto-budget baseline.

### 5. Bracket

```bash
ss -ltnp | grep ":8024"          # a stale listener silently invalidates every arm
FORCE=1 L3MS_GPU_ALLOW='hex' ARMS='base b:base base' \
  ENGINE=$PWD/vendor/polystrata-lean/build/strata \
  ENGINE_B=$PWD/vendor/strata-<ver>-cand/build/strata \
  bash bench-models/bench-strata-tuning-ab.sh
```

`base` before and after the candidate proves the ladder did not drift. Read a row only when
`tg_steady_spread` is small, decode and prefill are judged separately, and the diag row has
`io_mb_per_token` in KB and `mem_available_mib` above the floor; MB/token means the run measured
the disk, not the engine. **Criterion: bracketing controls agree within the tier's ~2 to 3 t/s and
every arm has complete decode, prefill and diag telemetry, or the ladder is re-run.**

### 6. Quality gate

No engine, quant, KV type or default flip is promoted on speed alone. Run the teacher-forced
top-1/KLD comparison against a llama.cpp f16 reference on identical token ids, plus a noise-floor
rerun of the reference. **Criterion: next-token accuracy within the binomial standard error and KLD
well under the `q8_0`-KV yardstick (0.013), recorded under `logs/results/<name>-<date>/` with the
profile, reference and floor.**

### 7. Promote and record

Config line or `env` entry, sync to `maintenance/configs/`, `llama-swap.yaml` refresh,
`python3 maintenance/check-serving-configs.py --local-paths`, then update
[`docs/engine-map.md`](file:///home/kchauhan/repos/l3ms/docs/engine-map.md),
`docs/engines-meta.json`, `AGENTS.md`'s tier table and `CHANGELOG.md`. The fork repo gets its
`README.md` and, if it has one, the upstream text in `UPSTREAM_README.md`. Restart
`llama-swap.service` (never `kill -HUP` while a model holds `:8089`) and verify wake + smoke +
ui-check. **Criterion: the served tier reports the new version, the checkers pass, and every arm
not promoted has its number and reason written down.**

## Delegate the mechanics

| the work | the skill |
| :--- | :--- |
| sync/rank PolyStrata + Strata upstreams and flag overlapping patches | `adastrata-upstream-audit` |
| commit filtering, cherry-pick and conflict shapes, defaults audit, sm_89 builds | `adastrata-cherry-pick` |
| clean build verification, `ada_profile.py` arms, private-router brackets, full-vocab KLD, and per-model promotion | `adastrata-qualify` |
| switch-only arms and judging a bench row | `strata-tuning` |
| Inkling engine radar, its bracketed A/B harness, Inkling promotion | `inkling-refresh` |
| Qwen3.8 llama.cpp versus Strata parity across tiers | `qwen4exp-refresh` |
| freeing the RTX 4070 and handing it back healthy | `gpu-handoff` |

## Reporting

State the lane per tier, what each gate measured, what was promoted, and what was rejected with its
number. A refresh that ends with "updated to latest" and no rows is not finished.
