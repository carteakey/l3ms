# AGENTS

Agent and contributor guide for `L3MS` (RTX 4070 12 GB `sm_89` + i5-12600K + 64 GB DDR5).

## Scope & Lanes

One product, three lanes (Language, Media, Decisions), served by shared engines (historical migration guides in `docs/migration/history/`). Direct scripts are a last resort (only Blender headless); see `docs/migration/runtime-policy.md`.

- **Language:** Rust workbench (`src/`), `llama-swap`, `adastrata` (`vendor/polystrata-lean` baseline, `vendor/adastrata-integration` `develop`), external Strata packages (`vendor/strata-q4-next`, `vendor/strata-glimmer`), and `llama.cpp` / `MegaChonk`. `llama-swap.yaml` is the serving source of truth.
- **Media:** `media-runtimes.json`, `media-models/`, `workflows/`, `maintenance/`. Images/video run on ComfyUI (`comfyui_auto`), speech/music on `audio.cpp` (`audiocpp_auto`) via `llama-swap` (start at `docs/media-models.md` and `docs/migration/media-through-llama-swap.md`):
  - Budget **~246 s** for ComfyUI cold start.
  - Requesting `/comfyui/` evicts the resident LLM (including one serving this agent). Treat a ComfyUI batch as one blocking call with no LLM requests until it returns (`NVRM: Out of memory`).
  - `TextEncodeQwenImage21` autogrow slots use dotted ids (`"images.image_1"`), not bare `image_1`.
  - ComfyUI input dir is `vendor/ComfyUI/input/`, not `models/input/`.
- **Decisions:** `decision-runtimes.json`, `decision-models/`, `suites/`. Local models (`vllm-d3-flash`, `cloudflare-clef-flash`, `vllm-d3-27b`, `liquid-d1-2b`) run on `vendor/llama.cpp-master` (`llama_master_server`, `b13300`) via `POST /v1/systemone` (or `/upstream/<id>/v1/systemone`) with `-c = -b = -ub`. Verify `<arch>.decision.type` with `maintenance/gguf-decision-check.py` before downloading (`docs/decision-models.md`, `docs/decision-toolkit.md`).

## Context Pointers

- **Homelab ops wiki (KPC drives, mounts, L3MS endpoints, services):** `~/repos/homelabbr/wiki/` - read `~/repos/homelabbr/wiki/AGENTS.md` before editing.
- **Offline Wikipedia for served models (Kiwix on FX505):** clients of `qwen4-35b-a3b` can call a local Wikipedia ZIM over MCP (`kiwix-mcp`, 8 tools, `nopic` archive only) plus a `maxi` human viewer on `http://100.81.22.64:8099`; the forced citation prompt lives at `~/repos/homelabbr/wiki/raw/services/kiwix-citation-system-prompt.md`, service record at `wiki/services/kiwix.md`, disk-exhaustion lesson at `wiki/incidents/2026-12-17-kiwix-disk-exhaustion.md`.
- **Engine map & adastrata consolidation:** `docs/engine-map.md`, `docs/adastrata-consolidation.md`, fork maintenance plan at `vendor/adastrata-integration/docs/ADA_MAINTENANCE.md` and fix inventory at `vendor/adastrata-integration/docs/ADA_FIXES.md`.
- **Qwen3.8-Flash-Next tiers, Strata sweeps & tuning matrix:** `docs/qwen38-flash-next-internal.md`, `docs/strata-tuning-matrix.md`, `docs/strata-lean.md`, `docs/strata-perf-next-steps-2026-10.md`, `docs/incidents/2026-11-09-strata-kv-grow-oom.md`.
- **Inkling 2 Mini PolyStrata sweeps, 5-engine shootout & silicon roofline:** `docs/inkling-2-mini-optimization.md`, `docs/rtx4070-inference-ceilings.md`.
- **Benchmarks & CPU power state:** `docs/bench-runbook.md`, `bench-models/bench-env.sh`, `maintenance/cpu-power-state.sh`.
- **Blog posts & charts (`docs/*post*.md`, `carteakey.dev`):** Read `~/repos/carteakey.dev/.agents/skills/human-writer/SKILL.md`, `dataviz/SKILL.md`, and `sketches/SKILL.md`. Zero em dashes (`—`), first-person voice, use build-time SVG charts over pasted images/raw tables, and run `npm run check:content && npm run check:design` in `carteakey.dev` before pushing.
- **Classifier triage (Jev / pi codemode):** `docs/pi-jev-classifier-workflow.md` (`maintenance/codemode/`, `/jev-bench`, `/jev-log`).
- **NSFW prompts & grading:** Sibling checkout `~/repos/l2m2-nsfw` (uses `L2M2_ROOT`). Keep explicit strings out of this repo.

## Engineering Rules

- **Before calling a serving change done:** go through `.agents/skills/finish-change/SKILL.md` (docs, site, clients, posts, checks) and report every row. New skills go in `.agents/skills/` **and** need a link in `.claude/skills/`, or Claude Code does not see them.
- **One living page per model:** `docs/<model>-internal.md` holds what is live, version history, what was dropped and why, and next steps. Update it with every engine or profile change. Dated reports are evidence: link them, never edit them later.
- **No benchmark numbers here or in `llama-swap.yaml` names and descriptions.** Put them on the model's page.
- **GPU slot:** run every GPU job, including manual ones, through `maintenance/gpu-slot.sh run --who NAME --why "REASON" [--router-down] -- COMMAND`. Check `maintenance/gpu-slot.sh status` first. Do not book the GPU by message. Bench harnesses that call `require_heavy_slot` already use the same slot.
- **Engine upgrades (Qwen4):** `bench-models/qwen4-engine-upgrade.sh ENGINE CONTROL` runs live, new, live plus the quality gate.
- **One worktree per agent & mandatory closeout:** `git worktree add ~/repos/l3ms-wt/<name> -b <branch>`. The main checkout serves the live scripts and `vendor/`, so do not switch its branch. In a shared checkout, stage only your own files. Never write raw benchmark scratch dirs inside tracked `logs/results/`; run into `$(mktemp -d /tmp/l3ms-run-XXXXXX)` and promote only curated evidence via `maintenance/experiment-report.py init`. Once merged or archived, remove your worktree (`git worktree remove`) and delete its local branch (or push `wip/<name>` / tag `cand/YYYY-MM-DD/<name>` and remove the directory if parked). Never touch a worktree owned by another active agent.
- **Secrets:** run `git config core.hooksPath .githooks` once per clone. The hook runs `maintenance/check-secrets.py`; read keys from the environment.
- **Disposable `.local` (every agent, worker, seat, and automation):** `.local/` is scratch, never the system of record. Keep every durable document, active patch, and required evidence file in `docs/` or `logs/`, or record an approved exception. Verify copies, hashes, links, and privacy; preserve originals and obtain explicit user authorization before any deletion. Private material gets sanitized metadata only unless explicitly authorized otherwise. Procedure and current cleanup gate: `docs/local-workspace-policy.md`.
- **adastrata Anti-Bloat Policy:** `carteakey/adastrata` is the sole Linux CUDA `sm_89` engine fork, with two active GitHub branches (`polystrata-lean` in `vendor/polystrata-lean` as the stable baseline for `strata` and `strata-poly`, and `develop` in `vendor/adastrata-integration` adding the isolated `build-ncx/strata-nemochonk` target plus `tools/build-ada.sh`, `tools/ada_profile.py`, `tools/sync-upstream.sh`, `tools/audit-upstream.sh`, and `tools/check-patches.sh`). External Qwen4 (`vendor/strata-q4-next`) and Glimmer (`vendor/strata-glimmer`) packages stay separate; `vendor/strata-lean` (`v0.1.45`) stays untouched as archived historical fallback. Never blindly rebase onto upstream bloat. Headroom hierarchy: 1. runtime switches; 2. isolated CUDA/CPU ports; 3. deliberate clean cuts only when upstream ships verified Ada wins. Details: `docs/adastrata-consolidation.md`.
- **Serve / bench parity & guardrails:** Keep `llama-swap.yaml` and supported `bench-models/*.sh` aligned. Run `python3 maintenance/check-serving-configs.py --local-paths` after editing `llama-swap.yaml`, Strata/PolyStrata JSON configs, or adding/moving scripts in `bench-models/` or `maintenance/` (`maintenance/scripts-manifest.json`).
- **Serve-config schemas:** After rebuilding, re-slicing or switching an engine binary, run `python3 maintenance/gen-serve-schema.py` (writes `schemas/serve/<build>.json` from its `--help`; `--check` reports stale ones). Edit `schemas/serve/overlay.json` by hand to change what the config editor shows; `check-serving-configs.py` rejects flags a build does not parse.
- **Snapshots & downloads:** Snapshot `llama-swap.yaml` into `.local/backups/` (`.local/backups/llama-swap.yaml.bak-YYYYmmdd-HHMMSS`) before edits. Preserve existing files by default on downloads.
- **Disk checks:** Use `df -hlT` (local filesystems only) on KPC so dead/unreachable NFS mounts never hang the check.

## llama-swap Operations

- Always pass `--user` to `systemctl` (`systemctl --user is-active llama-swap.service`). Router listens on `:8080`; all mutually exclusive LLM and decision profiles bind `0.0.0.0:8089` (`inference_port: "8089"`) so Strata/PolyStrata Web UI is always reachable at `http://yeti-cachy.llama-alnair.ts.net:8089/` (with `allowed_hosts` configured in every Strata/PolyStrata JSON).
- **Use `maintenance/l3ms-ctl.sh`** (`health`, `models`, `wake <id>`, `smoke <id>`, `ui-check`, `restart`) so `LLAMA_SWAP_API_KEY` is read in-process from the systemd unit and never echoed or passed inline on command lines.
- **Reload caveat on fixed port `8089`:** Prefer `systemctl --user restart llama-swap.service` over `kill -HUP $(pgrep '[l]lama-swap')` whenever a model is resident on `:8089` (`SIGHUP` can start the new preload before the old server releases port `8089`).
- **Full-VRAM experiments:** `systemctl --user stop llama-swap.service`, run the experiment, then `systemctl --user start llama-swap.service`.
- **Reasoning smoke tests:** Pass `max_tokens >= 64` (smaller budgets land entirely in `<think>` / `reasoning_content`).
- **Flag check:** Master builds use `--lazy-mode on`; older PR builds use `--tensor-read-lazy on`. Verify with `llama-server --help` before porting flags.

## Active Primary Tiers

Flags live in `llama-swap.yaml` and the JSON it points to; numbers, history and rejected settings live on each model's page. Read the page before changing a tier. Older settings and results: `docs/serving-tiers.md`.

| Profile | Use | Engine | Page |
|---|---|---|---|
| `qwen4-35b-a3b` (startup preload) | Daily driver, text only | `vendor/strata-q4-next` | `docs/qwen4-35b-a3b-internal.md` |
| `qwen38-flash-next-plat` | Hardest one-shot reasoning; peer `-vision` | `vendor/polystrata-lean` (`strata`) | `docs/qwen38-flash-next-internal.md` |
| `gemma-4-26b-qat-mtp` | Reading images, fast general chat; non-MTP peer `gemma-4-26b-qat` | `llama-server` | `docs/gemma-4-26b-internal.md` |
| `inkling-2-mini` | Prose, second opinions | `vendor/adastrata-releases/<sha256>` (`strata-poly`, `bff707d4d`; rollback `vendor/polystrata-lean`) | `docs/inkling-2-mini-optimization.md` |
| `nemochonk-95b-a7b-nimble` | Daily 95B second opinion, native MXFP4, text and images, 128K (`/dev/shm` RAM chat cache) | `vendor/nimblechonk-prs` (`pr-all` `0abacb9`, `--gdp-nvfp4 off`, GPU-borrowed vision) | `docs/nemochonk-95b-a7b-internal.md` |
| `nemochonk-95b-a7b-iq3s-vision` | Fast-swap 3-bit fallback, text and images, 128K; text-only fallback `nemochonk-95b-a7b-iq3s` | `vendor/adastrata-releases/<sha256>` (`strata-nemochonk`, `90a1ee765`, `--conversation-cache-ckpts 3` + paired `vendor/strata-ncx-0244` Python control) | `docs/nemochonk-95b-a7b-internal.md` |
| `muse-glimmer-1.5-30b` | Optional dense second opinion, text only, 64K; needs nearly all VRAM, so close other GPU programs | `vendor/strata-glimmer` | `docs/muse-glimmer-1-5-30b-internal.md` |

- **Model storage:** language and decision models on `/mnt/dev/models`, media models and NemoChonk on `/mnt/media/models`, smaller ones in `~/models`. Map and rules: `docs/model-storage.md`. Cap copies onto `/mnt/dev` (`rsync --bwlimit=20M`): Qwen4 reads from it while serving.
- **Qwen4 on this card:** `qwen4-35b-a3b` (engine `0.1.97`) takes no `--pcie-frac` and no Tier-1 env. Never set `STRATA_NV8211=1` or `STRATA_PCIE_FAST_LINK=1` (measured regressions).
- **Inkling:** keep `STRATA_POLY_ASYNC_RETURN=0` and `STRATA_FORCE_BLOCK_DRAFT=1`.
- **NemoChonk + Vibe:** launch local sessions with `vibe --agent local` (`~/.vibe/agents/local.toml`: `active_model = "nemochonk-local"`, `enable_subagents = false`). Vibe 3.2.9 spawns subagents by default (`tools.subagent` in `run_typescript`), which serialize on single-slot local engines.
- **Retired profiles** (settings, configs, how to bring one back): `docs/.archive/retired-2026-12-23/README.md`.
- **Qwen3.8:** MTP (`--spec 4`) beats DFlash 2 on 12 GB.

## Engine & Bench Gotchas

- **Vendor clones:** Check `git status` before trusting or rebuilding (`vendor/llama.cpp` is a **symlink** to `vendor/llama.cpp-master` (`b13300`), so refreshing master also moves Gemma 4, decisions, humanizer and embeddings; stage new master builds in `vendor/llama.cpp-master-next` and A/B before promoting; `vendor/llama.cpp-exp-stack-v2` holds both `llama-server` MTP and `llama-server-exp`).
- **PLE SSD rule:** Keep Qwen3.8 PLE table on NVMe via mmap (`-ot "per_layer_token_embd\.weight=CPU"`, never `--no-mmap` or `--mlock`).
- **Bench hygiene:** Gate on `maintenance/cpu-power-state.sh check` (`performance` governor via `cpupower.service`), capture frontmatter via `bench-models/bench-env.sh`, use `TG_WARMUP=6` / `TG_PROBES=4` (read `tg_steady_mean`), isolate `--expert-profile` per A/B arm, verify `PCIe probe:` >= `20 GB/s` (guards against Gen1 ASPM cold-probe `-15 t/s` dips), and verify SSD spill with `/proc/<pid>/io read_bytes` (not zram). Greedy output on Strata is non-deterministic across boots/passes.
- **Long runs need their own router:** Do not run a long agent job or benchmark through the shared llama-swap on `:8080`. Any other client (Home Assistant, Lytte, an open Pi session) that asks for another model unloads yours, and each reload takes about a minute; one run had 14 engine starts in 40 minutes (2026-12-25). Start the job with `maintenance/gpu-slot.sh run --router-down --who NAME --why "REASON" -- CMD`, and have CMD start a private llama-swap on `127.0.0.1:18080` whose config has only the models it needs, with no `hooks` preload and with `--host 127.0.0.1` on the engine. `gpu-slot.sh` starts the shared router again when the job ends. `l3ms-ctl.sh maintenance on` is for upgrades: it refuses until the unit has `KillMode=control-group`, and stays on until `maintenance off`.
- **Quality gate (mandatory, before any promotion):** No engine refresh or re-slice, quant, KV type, `STRATA_*` switch or default flip reaches serving on speed alone. Run teacher-forced top-1/KLD on identical token ids: candidate vs reference, a noise-floor rerun of the reference, and one-switch-off ablation arms when the candidate bundles several changes. Reference is llama.cpp f16 KV on the same GGUF (`bench-models/qwen4-strata-kld.sh`, method in `logs/results/qwen4-kld-20261209/README.md`); where no same-quant llama.cpp exists, the currently served build with full-vocab logits (`bench-models/inkling-quality-run.sh`, `logs/results/inkling-quality-20261210/`). Record `logs/results/<name>-<date>/{README.md,kld.jsonl}` with `profile`, reference and floor (the TUI's quality row reads it). Pass: next-token accuracy within the binomial standard error and KLD well under the q8_0-KV yardstick (0.013); anything else needs the ablation arm that explains it. Gate every heavy arm on `free -m` available >= 12 GB: back-to-back pinned Strata runs plus a mapped `llama-perplexity` hung KPC twice on 2026-12-09.
- **Rust target cache:** If repo-detection tests fail with `left: None` due to a foreign `CARGO_MANIFEST_DIR`, run `cargo clean -p l3ms`.

## Structure

- `src/`: Rust TUI workbench (`app.rs`, `ui/`, `cli.rs`, `param_registry.rs`, `param_builder.rs`, `llama_swap.rs`, `config_store.rs`, `script_store.rs`)
- `l3ms/`, `model_downloader/`: Legacy Python TUI & downloader compatibility boundary
- `media-runtimes.json`, `media-models/`, `workflows/`, `audiocpp-server.json`: Media lane
- `decision-runtimes.json`, `decision-models/`, `suites/`: Decision lane
- `maintenance/`: Checkers (`check-serving-configs.py`, `gguf-decision-check.py`, `cpu-power-state.sh`), `l3ms-ctl.sh`, downloaders, `codemode/`
- `.venv*`, `vendor/`, `.toolkit/`: Ignored per-host runtime state (never commit). Python venvs: `.venv-comfy` has `torch`/`safetensors`/`numpy` (use for HF-to-GGUF conversion); `vendor/strata/.venv` has `tokenizers`.

## Versioning & Planning Authority

- Use SemVer (`MAJOR.MINOR.PATCH`) and update `CHANGELOG.md` on user-visible changes. Retain legacy Python TUI/downloader until Rust parity coverage is explicit.
- **GitHub Issues on `carteakey/l3ms`** is authoritative for committed work (`TODO.md` mirrors open issues plus labelled speculative notes; `docs/` holds evidence; Linear was retired 2026-11-07).
- **Notion `Forge`** is shared cross-repo context (`Agent Operating Guide`, L3MS `Projects` row, `Open Work — GitHub`), not the tracker. Do not mirror this repo or its backlog into Notion, and do not copy Notion-only material into public commits without authorization.
