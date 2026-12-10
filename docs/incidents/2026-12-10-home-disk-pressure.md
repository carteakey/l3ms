# Incident: Home Disk Pressure (2026-12-10)

- **Date**: 2026-12-10
- **Seat / task**: `muse-disk`, Orcherd task `task-2c2c98ba3ae1` (dispatch `disp-96cf272f5574`)
- **Mode**: REPORT ONLY. Nothing was deleted, moved, or pruned while writing this report.
- **Headline**: `/home` is on a 462 GiB btrfs device that is 98% full with 9.6 GiB free.
  Tier 1 below identifies **44.40 GiB** reclaimable at the lowest risk, with no serving
  reference to any of it. That meets the 40 GiB target without touching a single model
  file in `~/models`. A further ~20.39 GiB is Tier 2 (regenerable, but referenced,
  fresh, or needing one verification first).

Sizes are GiB (`du` bytes / 2^30). The filesystem is mounted `compress=zstd:1`, so
`du` numbers are on-disk allocations and freed space after deletion will be close to,
but not exactly, the table values.

## Device and btrfs state (read-only checks)

| Check | Result |
|---|---|
| `df -hlT / /home /mnt/dev/models /mnt/media` | `/` and `/home`: `nvme0n1p1` btrfs 462G, 450G used, **9.6G avail, 98%**. `/mnt/dev`: ext4 (nvme1) 238G, 209G used, 30G free, 88%. `/mnt/media`: ext4 (nvme2) 458G, 281G used, **154G free**, 65% |
| `btrfs filesystem df /home` (no sudo, works) | Data single 447.43 GiB total / 438.87 GiB used (98.09%); Metadata DUP 6.50 GiB / 5.07 GiB used (78.07%); System DUP 32 MiB; GlobalReserve 512 MiB unused |
| `btrfs filesystem usage /home` | Device 461.45 GiB, allocated 460.50 GiB, unallocated only 977 MiB, estimated free 9.51 GiB |
| Subvolumes on the device | `/@`, `/@home`, `/@srv`, `/@root`, `/@cache`, `/@log`, `/@tmp` (from `/proc/mounts`) |
| Snapshots | `/.snapshots` exists (root-only, `ls` gives Permission denied as this user); `snapper list` returns AccessDenied (DBus/polkit); `btrfs subvolume list` needs root. **Snapshot size is unknown without sudo** |
| `logs/` | 25 MiB in this worktree, 34 MiB in the main checkout. Log pruning is not the fix, as briefed |

Two consequences follow. First, the 98% figure is **device-wide**, not `/home`
subvolume-wide: the OS, Docker under `/var`, and the other subvolumes share
`nvme0n1p1`, and deleted space held by snapshots does not return to the device until
the snapshot is deleted. Second, with only 977 MiB unallocated, large allocations
can fail or trigger metadata balancing even though `df` shows 9.6G free.

Commands for the user to size snapshots (needs sudo, not run here):

```bash
sudo snapper list
sudo btrfs subvolume list /home
sudo btrfs filesystem usage /home
sudo du -shx /.snapshots/*
```

## Method

- `du -shx` / `du -sx --block-size=1` under `timeout` for every size; `df -hlT` only
  (never plain `df`, which can hang on dead NFS mounts). Cross-checks matched the
  brief: vendor 53.24 GiB, `~/.cache` top-level sum 53.00 GiB, `~/models` regular
  files 137.31 GiB.
- Vendor references were checked as the literal string `vendor/<name>` against
  `llama-swap.yaml`, `maintenance/configs/strata/*.json`, and `bench-models/*.sh`
  (51 files). Bare-name substring hits were not trusted: `strata` and `llama.cpp`
  match dozens of unrelated paths.
- Model references were checked by basename and full path against `llama-swap.yaml`,
  `media-runtimes.json`, `decision-runtimes.json`, `maintenance/configs/**/*.json`,
  `media-models/`, `decision-models/`, `workflows/`, and `bench-models/*.sh`, plus
  every symlink name/target under `vendor/ComfyUI/models/`. One miss was caught by
  hand and matters: the Qwen4 `trunk40.gguf` in `~/models` is referenced only by the
  host serve configs inside `vendor/strata-q4/*.json`, so it is **KEEP**, not a
  candidate.
- Not searched: the sibling checkout `~/repos/l2m2-nsfw` (media/NSFW workflows live
  there per `AGENTS.md`). Anything that only it might use is marked "verify sibling".

## Tier 1: reclaim first (lowest risk, 44.40 GiB)

No row below is referenced by a serving config. Cache rows are re-downloadable;
vendor rows delete only the `build/` directory and keep the full source checkout
(and its git history), so a rebuild restores them. Worktree clones share their
`.git` object store with a parent clone (see appendix), which is why whole-clone
totals are barely larger than their `build/` sizes.

### Tier 1a: `~/.cache` regenerable downloads (34.27 GiB)

| # | Candidate | GiB | Evidence | Risk | Exact command |
|---|---|---|---|---|---|
| 1 | `~/.cache/uv` (`archive-v0` 29.3 GiB of wheels/sdists) | 30.08 | uv wheel/sdist/git cache; regenerable by re-download | Low. Next install re-downloads; offline installs fail until reconnected. `uv cache prune` is the gentler variant and frees only stale entries (unknown subset) | `uv cache clean` |
| 2 | `~/.cache/codex-runtimes` | 1.70 | Downloaded Codex primary runtime | Low. Re-downloaded on next Codex run | `rm -rf ~/.cache/codex-runtimes` |
| 3 | `~/.cache/Shelly/openai-codex-desktop` | 0.72 | App download cache inside Shelly (0.76 GiB total) | Low. Re-downloaded by the app | `rm -rf ~/.cache/Shelly/openai-codex-desktop` |
| 4 | `~/.cache/ms-playwright` | 0.68 | Downloaded browser binaries | Low. Reinstall with `playwright install` when needed | `rm -rf ~/.cache/ms-playwright` |
| 5 | `~/.cache/pnpm` | 0.54 | pnpm store cache | Low. Store entries re-fetch; existing `node_modules` hardlinks keep their data | `rm -rf ~/.cache/pnpm` |
| 6 | `~/.cache/pip` | 0.20 | pip wheel cache | Low. Re-downloads | `python3 -m pip cache purge` |
| 7 | `~/.cache/mesa_shader_cache` + `~/.cache/nvidia` | 0.12 | GPU shader caches | Low. Short shader-compile hitches on next launch | `rm -rf ~/.cache/mesa_shader_cache ~/.cache/nvidia` |
| 8 | `~/.cache/electron` | 0.11 | Electron binary cache | Low. Re-downloads | `rm -rf ~/.cache/electron` |
| 9 | `~/.cache/node-gyp` | 0.06 | node-gyp header/toolchain cache | Low. Re-downloads on next native build | `rm -rf ~/.cache/node-gyp` |
| 10 | `~/.cache/thumbnails` | 0.06 | Desktop thumbnail cache | Low. Regenerated on demand | `rm -rf ~/.cache/thumbnails` |

### Tier 1b: stale `vendor/` build directories, zero serving references (10.14 GiB)

All paths are under `/home/kchauhan/repos/l3ms/vendor/` (this worktree's `vendor`
is a symlink to that directory). "Refs" is the count of serve/bench files containing
the literal `vendor/<name>` path.

| # | Candidate (`build/` only unless noted) | GiB | Evidence | Risk | Exact command |
|---|---|---|---|---|---|
| 11 | `llama.cpp-pr-test-28770-28699-28213/build` | 3.14 | Last commit 2026-09-20, refs 0, standalone clone | Low. Source kept; rebuild restores | `rm -rf /home/kchauhan/repos/l3ms/vendor/llama.cpp-pr-test-28770-28699-28213/build` |
| 12 | `strata-v0.2.12/build` | 1.00 | Last commit 2026-11-07, refs 0, worktree of `vendor/strata` | Low. Source kept | `rm -rf /home/kchauhan/repos/l3ms/vendor/strata-v0.2.12/build` |
| 13 | `strata-v0.2.6/build` | 0.89 | Last commit 2026-10-25, refs 0, worktree of `vendor/strata`; untracked `.venv` inside the clone is outside `build/` and untouched | Low. Source kept | `rm -rf /home/kchauhan/repos/l3ms/vendor/strata-v0.2.6/build` |
| 14 | `strata-adapt-fetch/build` | 0.88 | Last commit 2026-11-07, refs 0, worktree of `vendor/strata` | Low. Source kept | `rm -rf /home/kchauhan/repos/l3ms/vendor/strata-adapt-fetch/build` |
| 15 | `strata-v0.1.44.1/build` | 0.84 | Last commit 2026-10-14, refs 0, worktree of `vendor/strata`; untracked `.venv` and `*.bak-*` jsons are outside `build/` and untouched | Low. Source kept | `rm -rf /home/kchauhan/repos/l3ms/vendor/strata-v0.1.44.1/build` |
| 16 | `llama.cpp-pr-test-29030/build` | 0.83 | Last commit 2026-09-19, refs 0, standalone clone | Low. Source kept | `rm -rf /home/kchauhan/repos/l3ms/vendor/llama.cpp-pr-test-29030/build` |
| 17 | `llama.cpp-unsloth-release` (whole dir) | 0.47 | Flat binary drop (`.so` files at root), no `.git`, no source, refs 0 | Low. Re-obtainable from the upstream release it came from | `rm -rf /home/kchauhan/repos/l3ms/vendor/llama.cpp-unsloth-release` |
| 18 | `llama.cpp-unsloth-inkling2` (whole dir) | 0.47 | Flat binary drop, no `.git`, no source, refs 0 | Low. Same as above | `rm -rf /home/kchauhan/repos/l3ms/vendor/llama.cpp-unsloth-inkling2` |
| 19 | `llama.cpp-unsloth/build` | 0.45 | Last commit 2026-09-01, refs 0, worktree of `llama.cpp-pr-test-28023-28068-27941` | Low. Source kept | `rm -rf /home/kchauhan/repos/l3ms/vendor/llama.cpp-unsloth/build` |
| 20 | `llama.cpp-mtp28104/build` | 0.44 | Last commit 2026-09-01, refs 0, detached worktree of `llama.cpp-master` | Low. Source kept | `rm -rf /home/kchauhan/repos/l3ms/vendor/llama.cpp-mtp28104/build` |
| 21 | `audio.cpp-955c872` (whole dir) | 0.42 | Directory contains only `build/` — no source at all — refs 0 | Low. Nothing to rebuild from in place; `audio.cpp-v0.9.6` is the referenced copy | `rm -rf /home/kchauhan/repos/l3ms/vendor/audio.cpp-955c872` |
| 22 | `llama.cpp-pr-test-mix/build` | 0.30 | Last commit 2026-08-29, refs 0, worktree of `llama.cpp-pr-test-27836` | Low. Source kept | `rm -rf /home/kchauhan/repos/l3ms/vendor/llama.cpp-pr-test-mix/build` |

Retiring a Tier 1b worktree clone entirely (instead of just its `build/`) adds only
~1.15 GiB more, because the source trees are small and `.git` is shared. Do that
with the parent's own command, never with a bare `rm -rf` of the worktree, e.g.
`git -C /home/kchauhan/repos/l3ms/vendor/llama.cpp-master worktree remove --force
/home/kchauhan/repos/l3ms/vendor/llama.cpp-mtp28104`. Parents: `llama.cpp-master`
for `mtp28104`; `llama.cpp-pr-test-28023-28068-27941` for `llama.cpp-unsloth`;
`llama.cpp-pr-test-27836` for `pr-test-mix`; `vendor/strata` for `strata-adapt-fetch`,
`strata-v0.1.44.1`, `strata-v0.2.6`, `strata-v0.2.12`. The two standalone clones
(`pr-test-28770-...`, `pr-test-29030`) and the two flat binary drops can simply be
`rm -rf`ed whole once you are sure no September bench script will be rerun.

## Tier 2: reclaim after one check each (~20.39 GiB)

| # | Candidate | GiB | Evidence | Risk | Exact command |
|---|---|---|---|---|---|
| 23 | `~/.cache/huggingface/hub/blobs` | 7.40 | Real content is only 12 blobs: faster-whisper (6 variants, 4.10 GiB), `nagisanzeninz/nagi-smol-v0` (1.79), `answerdotai/ModernBERT-large` (1.48). The other `models--*` dirs are 0-blob shells (downloads used a local dir in `~/models`). nagi-smol and ModernBERT are pinned and re-fetchable via `maintenance/fetch-nagi-smol.py`; no faster-whisper reference was found in this repo | Medium-low. Re-download needed; whisper may belong to a sibling project — check `~/repos/lvat` / lytte tooling first. Gated models would need their token back | `rm -rf ~/.cache/huggingface/hub/blobs ~/.cache/huggingface/hub/models--*` (or per-model subdirs) |
| 24 | `llama.cpp-pr-test-28023-28068-27941/build` + `build-unsloth` | 2.11 | Last commit 2026-08-31; referenced by 2 bench scripts from the September qwen38 campaigns; master has moved to 2026-12-09 since | Medium-low. Bench scripts keep their paths but need a rebuild first. Source and standalone `.git` (0.43 GiB) kept by build-only deletion | `rm -rf /home/kchauhan/repos/l3ms/vendor/llama.cpp-pr-test-28023-28068-27941/build /home/kchauhan/repos/l3ms/vendor/llama.cpp-pr-test-28023-28068-27941/build-unsloth` |
| 25 | `llama.cpp-pr-test-28243/build` | 1.42 | Last commit 2026-09-11; referenced by 2 bench scripts (`bench-llama-qwen38-28243-*`) | Medium-low. Same rebuild caveat as row 24 | `rm -rf /home/kchauhan/repos/l3ms/vendor/llama.cpp-pr-test-28243/build` |
| 26 | `llama.cpp-pr-test-27742/build` + `build-pr27837` | 1.23 | Last commit 2026-08-28; referenced by 3 bench scripts | Medium-low. Same rebuild caveat | `rm -rf /home/kchauhan/repos/l3ms/vendor/llama.cpp-pr-test-27742/build /home/kchauhan/repos/l3ms/vendor/llama.cpp-pr-test-27742/build-pr27837` |
| 27 | `~/.cache/orcherd-team-target`, `orcherd-ns56-qwen38-target`, `orcherd-ns57-qwen38-target` | 2.74 | Cargo target dirs parked in the cache. The ns56/ns57 ones changed on 2026-12-10 (today) — another seat may be mid-build in them | Medium. Coordinate with the owning seat first; a running build loses its artifacts | `rm -rf ~/.cache/orcherd-team-target ~/.cache/orcherd-ns56-qwen38-target ~/.cache/orcherd-ns57-qwen38-target` |
| 28 | `ik_llama.cpp/build` | 1.09 | Last commit 2026-09-08; referenced by 4 ik bench scripts | Medium-low. Rebuild before any ik campaign rerun | `rm -rf /home/kchauhan/repos/l3ms/vendor/ik_llama.cpp/build` |
| 29 | `llama.cpp-pr-test-27836/build` | 0.89 | Last commit 2026-08-28; referenced by 1 bench script. **The source tree has an uncommitted edit** (`src/models/qwen4exp.cpp` modified) | Medium-low for `build/` only. Do NOT delete the whole clone until that edit is committed or stashed | `rm -rf /home/kchauhan/repos/l3ms/vendor/llama.cpp-pr-test-27836/build` |
| 30 | `~/.cache/ns-cdev166-base` + `ns-cdev166-base-qwen38` | 0.89 | Cargo target dirs, both dated 2026-12-10 (today) | Medium. Same coordination caveat as row 27 | `rm -rf ~/.cache/ns-cdev166-base ~/.cache/ns-cdev166-base-qwen38` |
| 31 | One of `~/.cache/ship-prep/lytte` / `lytte-54` | 0.86 | Two near-identical 28k-file prep trees (0.86 GiB each, 1.71 GiB total, dated 2026-12-09; file lists differ only in `.bin` shim path lengths and a test-result file) | Medium-low. Confirm which tree is current before deleting either | `rm -rf ~/.cache/ship-prep/lytte-54` (or `lytte`, once confirmed stale) |
| 32 | `~/.cache/zen` + `~/.cache/mozilla` | 1.15 | Browser caches | Medium-low. Logins/bookmarks live outside `~/.cache`; profiles keep working, pages re-render | `rm -rf ~/.cache/zen ~/.cache/mozilla` |
| 33 | `~/.cache/spotifast` | 0.61 | App cache | Medium-low. Re-downloads | `rm -rf ~/.cache/spotifast` |
| 34 | `llama.cpp-master-next/build` | 0.41 | Last commit 2026-12-09, refs 0 literal, but `AGENTS.md` designates this worktree as the staging area for new master builds to A/B before promoting | Medium. Fresh staging build — check with whoever staged it. `build/` deletion is safe for the checkout itself | `rm -rf /home/kchauhan/repos/l3ms/vendor/llama.cpp-master-next/build` |
| 35 | `polystrata-poly12/build` (0.35) and `polystrata-lean-v2/build` (0.50) | 0.85 | `poly12`: last commit 2026-12-07, refs 0, but served-result logs from 2026-12-07 exist. `lean-v2`: last commit 2026-12-10 (today), refs 0, worktree of `polystrata-lean` | Medium. Both look like in-flight A/B work by another seat; verify owner before touching | `rm -rf /home/kchauhan/repos/l3ms/vendor/polystrata-poly12/build` (each separately, after verification) |

Deleting the four referenced `llama.cpp-pr-test-*` clones whole (rows 24–26, 29)
instead of build-only would free 8.02 GiB in total, but row 29's uncommitted edit
and the bench-script references argue for build-only first.

## Tier 3: verify, then move or delete (not counted above)

| Candidate | GiB | Why it is not Tier 1/2 | Suggested move-first command |
|---|---|---|---|
| `vendor/Strata-data/mtp/tensors` (4.86) + `mtp/mtp-q2_0.gguf` (0.83) | 5.68 | Intermediate tensors (2026-09-30) from which `mtp/rt` (0.77) and `mtp/rt-lamina` (0.77) were built; both `rt` outputs are referenced by serve configs and `bench-strata-tuning-ab.sh`. No rebuild script was confirmed in this pass | Move to `/mnt/media` and symlink back if a rebuild is ever needed: `mv /home/kchauhan/repos/l3ms/vendor/Strata-data/mtp/tensors /mnt/media/models/media/strata-mtp-tensors && ln -s /mnt/media/models/media/strata-mtp-tensors /home/kchauhan/repos/l3ms/vendor/Strata-data/mtp/tensors` |
| `vendor/Strata-data/packs/iq3_s` | 1.44 | No serve-config reference found (the referenced packs are `iq3_xxs`, `sc117_iq3_xxs`, `ud-iq2_xs`). It may be the Inkling pack under a different loader path — unverified | Verify against the Inkling serve config, then move as above or delete |
| `~/models/media/Qwen-Image-2.1/diffusion_models/` near-duplicate variants: `qwen-image-2.1-turbo-int8-convrot` (6.76), `qwen_image_2.1_int8_convrot` (6.76), `NoctQ_V4_int8_convrot` (6.76) | 6.76 each | All three are name-referenced and ComfyUI-symlinked, so none is provably dead from this repo. But three ~7 GiB variants of one model is the clearest "move, don't delete" candidate in `~/models`; `/mnt/media` has 154 GiB free and already hosts the moved media models behind symlinks in `~/models/media/` | `mv ~/models/media/Qwen-Image-2.1/diffusion_models/<variant>.safetensors /mnt/media/models/media/Qwen-Image-2.1/ && ln -s /mnt/media/models/media/Qwen-Image-2.1/<variant>.safetensors ~/models/media/Qwen-Image-2.1/diffusion_models/` after confirming the variant is unused |
| `vendor/ComfyUI/models/loras/` real files (5 safetensors) | 3.07 | The only non-symlink content under `ComfyUI/models/` (everything else symlinks out). Filenames suggest the sibling NSFW repo (`~/repos/l2m2-nsfw`) uses them; that repo was out of scope for the reference grep | Check the sibling repo's workflows, then move to `/mnt/media` with a symlink back, as `~/models/media` already does for ACE-Step/Kokoro/MiniMax-H3 |
| `~/.cache/lytte-salvage` (`chunks/` 2.84 GiB of `.caf` audio from 2026-12-03, `out/` 0.47) | 3.33 | **User data sitting in a cache directory** (salvage chunks + diarized output, dated 2026-12-09). It survived only because nobody purged the cache. Do not blind-delete; do move it somewhere that cannot be cache-purged | `mv ~/.cache/lytte-salvage /mnt/media/models/media/lytte-salvage` (or a documents dir) once the salvage is confirmed imported elsewhere |

## `~/models`: breakdown, references, duplicates

Real (non-symlink) top level on `/home` — symlink entries contribute ~0 and point at
`/mnt/dev/models` or `/mnt/media`, so they are not double-counted anywhere above.

| Entry | GiB | Contents / reference evidence |
|---|---|---|
| `media/` | 70.35 | `Qwen-Image-2.1` 29.61, `FLUX.2-Klein-9B` 26.08, `FLUX.3-Klein` 9.93, `Breeze-TTS-2-GGUF` 4.73 — all name-referenced by media generators/configs. `ACE-Step-1.5`, `Kokoro-82M-GGUF`, `MiniMax-H3`, `MiniMax-H3-Image` are symlinks to `/mnt/media/models/media/` |
| `qwen4-35b-a3b-strata-pack/` | 25.23 | `qwen4-...-trunk40.gguf` 22.47 (referenced by `vendor/strata-q4/*.json` serve configs), `mtp-rt/` 1.87, `pack/` 0.76, Loop safetensors 0.14 — the primary Qwen4 tier's pack |
| `ggml-org/` | 16.92 | `vllm-d3-flash-GGUF` 9.73, `Clef-Flash-GGUF` 6.89, `embeddinggemma-2-GGUF` 0.29 — the decision lane models |
| `unsloth/` (real files only) | 15.46 | `gemma-4-26B-A4B-it-qat-GGUF` 14.62 (primary VLM tier) plus `Qwen3.8-Flash-Next-GGUF/mmproj-F16` 0.84. `unsloth/UD-IQ2_XS` is a symlink to `/mnt/dev/models/unsloth/UD-IQ2_XS` |
| `jialinyyzz/humanizer` | 9.34 | `humanizer-12b-Q6_K.gguf`, referenced by the llama-humanizer tier |
| `SC117` | 0 (symlink) | Symlink to `/mnt/dev/models/SC117` (44.87 GiB on `/mnt/dev`, not on `/home`) |
| `liquid/`, `turintech/` | ~0.00 | Empty (4 KiB each) |

Reference result: of 87 regular files under `~/models`, every file over 0.1 GiB is
referenced by basename or full path in the serving/media/decision corpus, by a
ComfyUI symlink, or by the `vendor/strata-q4/*.json` host configs — with the single
apparent exception (`trunk40.gguf`) resolving to referenced once those host configs
were included. The only unreferenced files are sub-KiB metadata (`.cache/huggingface`
download markers, checksums, READMEs). **There is no unreferenced large model file
on `/home` to delete.** The reclaimable models space is the Tier 3 move-to-`/mnt/media`
variants, which free the device without deleting data.

Duplicates (`~/models` vs `/mnt/dev/models`, same basename + same size): 4 files,
all sub-KiB HF metadata markers, 317 bytes total. No large duplicates exist.
`/mnt/dev/models` (209G used of 238G, 30G free) holds `unsloth/` 90.4 GiB,
`PLE-Q8/` 50.7 GiB, `SC117/` 44.9 GiB, `ISTA-DASLab/` 11.2 GiB — it is not part of
the `/home` problem, but at 88% it is not a good target for large moves either;
`/mnt/media` (154G free) is.

## KEEP list (checked, deliberately not candidates)

- `vendor/llama.cpp` symlink and its target `vendor/llama.cpp-master` — active
  master (last commit 2026-12-09), serving fallback/Gemma tiers, 3.06 GiB `build/`.
- `vendor/strata-lean` — kept historical fallback per brief (and parent worktree
  host for `polystrata-lean`'s siblings); serve configs reference it.
- `vendor/polystrata-lean` — primary Qwen3.8/Inkling engine (last commit
  2026-11-28 on its branch, worktree activity 2026-12-10).
- `vendor/strata-q4` — primary Qwen4 bundle; its bundled `strata-qwen4-*.json`
  configs are the serving source for the startup-preload tier.
- `vendor/ComfyUI` (serving), `vendor/acestep.cpp`, `vendor/audio.cpp-v0.9.6`
  (referenced serving binaries; their `build/` dirs are the running code).
- `vendor/llama.cpp-d3` (decision lane `d3_server`), `llama.cpp-exp-latest`,
  `llama.cpp-exp-stack-v2`, `llama.cpp-inkling2-lean`, `llama.cpp-qwen4`
  (referenced by `llama-swap.yaml` / fallback bench scripts).
- `vendor/Strata-data/packs/{iq3_xxs,sc117_iq3_xxs,ud-iq2_xs}` and
  `Strata-data/mtp/rt`, `mtp/rt-lamina` — referenced by the 8 strata serve configs
  in `maintenance/configs/strata/` and the tuning bench script.
- Everything large under `~/models` (see previous section) and the
  `SC117` / `UD-IQ2_XS` symlinks into `/mnt/dev/models`.
- `~/.cache/lytte-salvage` — user audio data in a cache dir; move it (Tier 3),
  never purge it as cache.

## Appendix A: every `vendor/` entry

`build/` sums `build/` plus any `build-*/` directories (`build-xcframework.sh` is a
source file and excluded). `.git` is the size of the `.git` entry itself: for
worktree clones it is a 4 KiB pointer file and the object store lives in the
parent clone, so whole-clone deletion must go through the parent (see Tier 1b note).
Refs = files in `llama-swap.yaml` + `maintenance/configs/strata/*.json` +
`bench-models/*.sh` containing the literal `vendor/<name>`.

| Clone | Total GiB | build/ GiB | .git GiB | Last commit | Git type | Refs | Verdict |
|---|---:|---:|---:|---|---|---:|---|
| `Strata-data` | 12.99 | 0.00 | 0.00 | no-.git | no-.git | 9 | KEEP (runtime packs/mtp); tensors + iq3_s pack Tier 3 |
| `llama.cpp-master` | 3.76 | 3.06 | 0.50 | 2026-12-09 | standalone-.git-dir | 7 | KEEP symlink target, active master |
| `ComfyUI` | 3.52 | 0.00 | 0.31 | 2026-11-24 | standalone-.git-dir | 1 | KEEP serving; loras Tier 3 |
| `llama.cpp-pr-test-28770-28699-28213` | 3.32 | 3.14 | 0.01 | 2026-09-20 | standalone-.git-dir | 0 | TIER 1 build/ |
| `llama.cpp-pr-test-28023-28068-27941` | 2.70 | 2.11 | 0.43 | 2026-08-31 | standalone-.git-dir | 2 | Tier 2 build/ (bench refs, Aug) |
| `llama.cpp-pr-test-28243` | 2.02 | 1.42 | 0.43 | 2026-09-11 | standalone-.git-dir | 2 | Tier 2 build/ (bench refs, Sep) |
| `llama.cpp-pr-test-27742` | 1.82 | 1.23 | 0.43 | 2026-08-28 | standalone-.git-dir | 3 | Tier 2 build/ (bench refs, Aug) |
| `strata-lean` | 1.54 | 1.49 | 0.00 | 2026-11-09 | worktree | 8 | KEEP per brief (historical fallback) |
| `llama.cpp-pr-test-27836` | 1.48 | 0.89 | 0.42 | 2026-08-28 | standalone-.git-dir | 1 | Tier 2 build/ only (uncommitted src edit) |
| `strata-q4` | 1.28 | 0.00 | 0.00 | no-.git | no-.git | 5 | KEEP primary Qwen4 bundle |
| `ik_llama.cpp` | 1.24 | 1.09 | 0.03 | 2026-09-08 | standalone-.git-dir | 4 | Tier 2 build/ (Sep, bench refs) |
| `strata-v0.2.12` | 1.10 | 1.00 | 0.00 | 2026-11-07 | worktree | 0 | TIER 1 build/ |
| `strata-latest` | 1.05 | 0.95 | 0.00 | 2026-11-02 | worktree | 2 | KEEP/verify (bench refs, Nov 2) |
| `llama.cpp-pr-test-29030` | 1.01 | 0.83 | 0.01 | 2026-09-19 | standalone-.git-dir | 0 | TIER 1 build/ |
| `strata-v0.2.6` | 0.97 | 0.89 | 0.00 | 2026-10-25 | worktree | 0 | TIER 1 build/ |
| `audio.cpp-v0.9.6` | 0.97 | 0.72 | 0.00 | no-.git | no-.git | 1 | KEEP serving ref |
| `strata-adapt-fetch` | 0.93 | 0.88 | 0.00 | 2026-11-07 | worktree | 0 | TIER 1 build/ |
| `strata-v0.1.44.1` | 0.90 | 0.84 | 0.00 | 2026-10-14 | worktree | 0 | TIER 1 build/ |
| `llama.cpp-exp-latest` | 0.73 | 0.55 | 0.00 | 2026-11-03 | worktree | 2 | KEEP serving ref |
| `polystrata-lean` | 0.72 | 0.39 | 0.18 | 2026-11-28 | standalone-.git-dir | 4 | KEEP primary engine |
| `strata` | 0.71 | 0.16 | 0.14 | 2026-09-30 | standalone-.git-dir | 15 | KEEP parent repo for worktrees |
| `polystrata-main` | 0.68 | 0.51 | 0.00 | 2026-12-09 | worktree | 2 | KEEP/verify (bench refs, Dec 9) |
| `polystrata-lean-v2` | 0.66 | 0.50 | 0.00 | 2026-12-10 | worktree | 0 | VERIFY fresh (Dec 10, in-flight?) |
| `llama.cpp-inkling2-lean` | 0.62 | 0.43 | 0.00 | 2026-11-23 | worktree | 2 | KEEP serving/bench ref |
| `llama.cpp-master-next` | 0.61 | 0.41 | 0.00 | 2026-12-09 | worktree | 0 | Tier 2 verify (fresh A/B staging, Dec 9) |
| `llama.cpp-unsloth` | 0.61 | 0.45 | 0.00 | 2026-09-01 | worktree | 0 | TIER 1 build/ |
| `llama.cpp-mtp28104` | 0.61 | 0.44 | 0.00 | 2026-09-01 | worktree | 0 | TIER 1 build/ |
| `llama.cpp-qwen4` | 0.58 | 0.38 | 0.00 | 2026-12-04 | worktree | 1 | KEEP fallback ref, fresh |
| `polystrata` | 0.56 | 0.33 | 0.07 | 2026-11-28 | standalone-.git-dir | 4 | KEEP serving ref |
| `polystrata-poly12` | 0.52 | 0.35 | 0.00 | 2026-12-07 | worktree | 0 | VERIFY (Dec 7 A/B, refs 0) |
| `llama.cpp-d3` | 0.48 | 0.31 | 0.00 | 2026-10-12 | worktree | 1 | KEEP decision lane |
| `llama.cpp-unsloth-release` | 0.47 | 0.00 | 0.00 | no-.git | no-.git | 0 | TIER 1 delete whole (flat binaries) |
| `llama.cpp-unsloth-inkling2` | 0.47 | 0.00 | 0.00 | no-.git | no-.git | 0 | TIER 1 delete whole (flat binaries) |
| `llama.cpp-pr-test-mix` | 0.47 | 0.30 | 0.00 | 2026-08-29 | worktree | 0 | TIER 1 build/ |
| `llama.cpp-exp-stack-v2` | 0.45 | 0.27 | 0.01 | 2026-09-28 | standalone-.git-dir | 2 | KEEP serving ref |
| `audio.cpp-955c872` | 0.42 | 0.42 | 0.00 | no-.git | no-.git | 0 | TIER 1 delete whole (only build/, no source) |
| `acestep.cpp` | 0.27 | 0.19 | 0.04 | 2026-11-17 | standalone-.git-dir | 1 | KEEP serving ref |
| `comfy-mcp` | 0.00 | 0.00 | 0.00 | 2026-09-08 | standalone-.git-dir | 0 | KEEP (0.005 GiB, not worth the risk) |
| `llama.cpp` | 0.00 | 0.00 | 0.00 | - | symlink | 20 | KEEP symlink to master |

Vendor total 53.24 GiB: `build/` 26.95 GiB, `.git` entries 3.02 GiB (standalone
clones only; worktree object stores are counted under their parents, e.g.
`llama.cpp-master/.git` 0.50 GiB backs the other six linked worktrees), source plus everything
else the remainder. The single largest entry, `Strata-data` (12.99 GiB), is not a
clone at all: it is runtime pack/MTP data referenced by the strata serve configs.

## Appendix B: `~/.cache` top 15 (of 144 top-level entries, 53.00 GiB total)

| # | Entry | GiB | Classification |
|---|---|---:|---|
| 1 | `uv` | 30.08 | Tier 1 — regenerable wheel/sdist/git cache re-downloads |
| 2 | `huggingface` | 7.40 | Tier 2 — regenerable blobs; whisper verify, nagi/ModernBERT pinned re-fetch |
| 3 | `lytte-salvage` | 3.33 | Tier 3 — USER AUDIO DATA in cache dir; move, never purge |
| 4 | `ship-prep` | 1.71 | Tier 2 — two near-identical prep trees; delete one after confirming current |
| 5 | `codex-runtimes` | 1.70 | Tier 1 — re-downloadable runtime |
| 6 | `orcherd-team-target` | 1.19 | Tier 2 — cargo target (2026-11-27); coordinate owner |
| 7 | `orcherd-ns56-qwen38-target` | 0.82 | Tier 2 — cargo target dated today; coordinate owner |
| 8 | `Shelly` | 0.76 | Tier 1 (codex-desktop part) — app download cache inside Shelly |
| 9 | `orcherd-ns57-qwen38-target` | 0.73 | Tier 2 — cargo target dated today; coordinate owner |
| 10 | `zen` | 0.71 | Tier 2 — browser cache |
| 11 | `ms-playwright` | 0.68 | Tier 1 — re-installable browsers |
| 12 | `spotifast` | 0.61 | Tier 2 — app cache |
| 13 | `pnpm` | 0.54 | Tier 1 — regenerable store cache |
| 14 | `ns-cdev166-base-qwen38` | 0.45 | Tier 2 — cargo target dated today; coordinate owner |
| 15 | `ns-cdev166-base` | 0.45 | Tier 2 — cargo target dated today; coordinate owner |

Just below the cut: `mozilla` 0.44 GiB (browser cache, Tier 2 with row 32),
`godot` 0.21, `speech.cpp` 0.10 (model cache for the speech lane — verify before
touching), `pip` 0.20 (Tier 1, row 6). Everything else is under 0.12 GiB.

## What was not checked


- **Snapshot consumption.** `/.snapshots` could not be sized without sudo
  (Permission denied; `snapper list` AccessDenied; `btrfs subvolume list` needs
  root). If snapshots of `/@home` are retained, Tier 1 deletions may appear to
  free less than the table until old snapshots are pruned.
- **Sibling repos.** `~/repos/l2m2-nsfw`, lytte tooling, and any other checkout
  that might reference the ComfyUI loras, the faster-whisper HF blobs, or the
  Qwen-Image variants were not grepped (out of scope for this seat). Tier 2/3
  rows that say 'verify sibling' need that check.
- **Host serve configs outside the repo corpus.** Configs that live only inside
  vendor bundles (found: `vendor/strata-q4/*.json`) can reference paths the repo
  corpus misses. The one large case (`trunk40.gguf`) was caught by hand; a
  config in a ~/.config location, if any exists, was not enumerated.
- **Other `/home` consumers.** This report covers the three briefed consumers
  (vendor, `~/.cache`, `~/models`) plus the device state. The remaining device
  usage sits in `/`, `/var` (including Docker), `/srv`, `/root`, `/@cache`,
  `/@log`, `/@tmp` subvolumes and snapshots, none of which were sized here.
- **No deletions were performed and no cargo/docker/pip cleanup was run**, per
  the brief. All sizes come from read-only `du`/`find`/`grep`/`git log`.

## Verification commands run


- `df -hlT / /home /mnt/dev/models /mnt/media`; `btrfs filesystem df /home`;
  `btrfs filesystem usage /home`; `ls -ld /.snapshots`; `snapper list` (denied)
- Vendor: `du -sx --block-size=1` per clone and per `build*/`/`target/`/`.git`
  subdir; `git -C <clone> log -1 --format=%cs`; `.git` file-vs-directory and
  `git worktree list` in `llama.cpp-master`; literal `vendor/<name>` grep over
  `llama-swap.yaml`, `maintenance/configs/strata/*.json`, `bench-models/*.sh`
- Cache: `du -sx --block-size=1` per top-level entry (144 entries) and subdir
  breakdowns for `uv`, `huggingface`, `lytte-salvage`, `ship-prep`,
  `codex-runtimes`, `Shelly`; HF blob-per-model resolution via snapshot symlinks
- Models: `du` per top-level entry and per subdir for `media`, `ggml-org`,
  `jialinyyzz`, `unsloth`, `qwen4-35b-a3b-strata-pack`; regular-file inventory
  (87 files) with basename/path reference check against the serving, media, and
  decision corpora plus ComfyUI symlink names/targets; basename+size duplicate
  intersection between `~/models` and `/mnt/dev/models`

Not run: any delete/move/prune; `cargo`, `docker`, `pip` cleanup; sudo commands;
any test suite (report-only task, no code changed).
