# AGENTS

Agent and contributor guide for `L3MS` (RTX 4070 12 GB `sm_89` + i5-12600K + 64 GB DDR5).

## Scope & Lanes

One product, three lanes (Language, Media, Decisions), served by shared engines (historical migration guides in `docs/migration/history/`). Direct scripts are a last resort (only Blender headless); see `docs/migration/runtime-policy.md`.

- **Language:** Rust workbench (`src/`), `llama-swap`, `Strata` (`strata-lean`), `PolyStrata` (`polystrata-4070`), and `llama.cpp`. `llama-swap.yaml` is the serving source of truth.
- **Media:** `media-runtimes.json`, `media-models/`, `workflows/`, `maintenance/`. Images/video run on ComfyUI (`comfyui_auto`), speech/music on `audio.cpp` (`audiocpp_auto`) via `llama-swap` (start at `docs/media-models.md` and `docs/migration/media-through-llama-swap.md`):
  - Budget **~246 s** for ComfyUI cold start.
  - Requesting `/comfyui/` evicts the resident LLM (including one serving this agent). Treat a ComfyUI batch as one blocking call with no LLM requests until it returns (`NVRM: Out of memory`).
  - `TextEncodeQwenImage21` autogrow slots use dotted ids (`"images.image_1"`), not bare `image_1`.
  - ComfyUI input dir is `vendor/ComfyUI/input/`, not `models/input/`.
- **Decisions:** `decision-runtimes.json`, `decision-models/`, `suites/`. Local models (`vllm-d3-flash`, `cloudflare-clef-flash`, `vllm-d3-27b`, `liquid-d1-2b`) run on `vendor/llama.cpp-master` (`llama_master_server`, `b13300`) via `POST /v1/systemone` (or `/upstream/<id>/v1/systemone`) with `-c = -b = -ub`. Verify `<arch>.decision.type` with `maintenance/gguf-decision-check.py` before downloading (`docs/decision-models.md`, `docs/decision-toolkit.md`).

## Context Pointers

- **Homelab ops wiki (KPC drives, mounts, L3MS endpoints, services):** `~/repos/homelabbr/wiki/` - read `~/repos/homelabbr/wiki/AGENTS.md` before editing.
- **Offline Wikipedia for served models (Kiwix on FX505):** clients of `qwen4-35b-a3b` can call a local Wikipedia ZIM over MCP (`kiwix-mcp`, 8 tools, `nopic` archive only) plus a `maxi` human viewer on `http://100.81.22.64:8099`; the forced citation prompt lives at `~/repos/homelabbr/wiki/raw/services/kiwix-citation-system-prompt.md`, service record at `wiki/services/kiwix.md`, disk-exhaustion lesson at `wiki/incidents/2026-12-17-kiwix-disk-exhaustion.md`.
- **Qwen3.8-Flash-Next tiers, Strata sweeps & tuning matrix:** `docs/qwen38-flash-next-internal.md`, `docs/strata-tuning-matrix.md`, `docs/strata-lean.md`, `docs/strata-perf-next-steps-2026-10.md`, `docs/incidents/2026-11-09-strata-kv-grow-oom.md`.
- **Inkling 2 Mini PolyStrata sweeps, 5-engine shootout & silicon roofline:** `docs/inkling-2-mini-optimization.md`, `docs/rtx4070-inference-ceilings.md`.
- **Benchmarks & CPU power state:** `docs/bench-runbook.md`, `bench-models/bench-env.sh`, `maintenance/cpu-power-state.sh`.
- **Blog posts & charts (`docs/*post*.md`, `carteakey.dev`):** Read `~/repos/carteakey.dev/.agents/skills/human-writer/SKILL.md`, `dataviz/SKILL.md`, and `sketches/SKILL.md`. Zero em dashes (`—`), first-person voice, use build-time SVG charts over pasted images/raw tables, and run `npm run check:content && npm run check:design` in `carteakey.dev` before pushing.
- **Classifier triage (Jev / pi codemode):** `docs/pi-jev-classifier-workflow.md` (`maintenance/codemode/`, `/jev-bench`, `/jev-log`).
- **NSFW prompts & grading:** Sibling checkout `~/repos/l2m2-nsfw` (uses `L2M2_ROOT`). Keep explicit strings out of this repo.

## Engineering Rules

- **adastrata Anti-Bloat Policy:** `carteakey/adastrata` (`vendor/polystrata-lean`, branch `polystrata-lean`, pruned Ada `sm_89` cut of upstream PolyStrata main (`3649b66fa`, `v0.2.20-poly.12+73`, re-sliced 2026-12-10) with Metal/SYCL removed; previous poly.6 cut tagged `polystrata-lean-poly6`, binaries in `build-poly6/`) is the sole lean engine repo building both `strata` (Qwen3.8-Flash-Next) and `strata-poly` (Inkling 2 Mini). Never blindly rebase onto upstream bloat; keep `vendor/strata-lean` untouched as historical fallback (`v0.1.45`). Headroom hierarchy: 1. runtime switches; 2. isolated CUDA kernel cherry-picks; 3. deliberate clean cuts only when upstream ships verified Ada wins.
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

## Active Primary Tiers (Summary)

Model weights live on `/mnt/dev/models` (`ext4`, `nvme2n1p1`); smaller models/ComfyUI weights live in `~/models` (`~/models/SC117` and `~/models/unsloth/UD-IQ2_XS` symlink into `/mnt/dev/models/`).

- **`qwen4-35b-a3b` (Primary, startup preload):** `vendor/strata-q4-next` (Strata `0.1.82` control + `0.1.81` `q4_lite` unified `strata` engine, `strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json`), `ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS` + `Q8_0` PLE + calibrated `STRP` v1 expert profile (`qwen4_strp_ranks.bin`, `v0.2.33` CUDA default; `0.1.83` binary itself has no `sm_89` delta) + DFlash 2 (`q4_0-selq4.pack`, `--spec 6 --draft-conf 0.35 --draft-tap block-input`), 256k K8V4 elastic `--kv-grow`, `--pcie-frac 0.55`, PR `#9141` `0-ULP` Tier-1 env (`STRATA_GR_NORM_FAST=1`, `STRATA_NATIVE_DENSE_ARENA=1`, `STRATA_CUDA_STACK_BYTES=256`, `STRATA_ROPE_TABLE_SKIP=1`, `STRATA_EVICT_VRAM_PAGE_CACHE=1`, `STRATA_HC_SOA128=1`, `STRATA_GDN_PIPE_T8=1`, `STRATA_SLOT_KV_ELASTIC=1`; `STRATA_NV8211=1` and `STRATA_PCIE_FAST_LINK=1` verified regressions on Ada 12 GB). Reclaims **+655 MiB VRAM** (`6,793` resident experts vs `6,193`, `97.2%` cold req #1 / `99.0%` warm decode hit rate, `9.2 GiB` host page cache evicted), **+9.9% greedy / +6.2% sampled** vs `0.1.77` controls (`240.5` greedy / `229.8` sampled on `qwen4-quick-suite.py`, `3,444 / 3,488 t/s` pp8k/pp16k; calibrated `STRP` adds **3.2x fewer cold PCIe misses**, `+1.6%` sampled, `+1.5–2.1%` pp8k/16k in `logs/results/qwen4-strp-20261216/`). Peers: `qwen4-35b-a3b-vision`, `qwen4-35b-a3b-loop`. Fallbacks: `qwen4-35b-a3b-q4` (`vendor/strata-q4`, `UD-Q4_K_XL` + MTP `--spec 4`, **117.8 t/s** sampled / **122.1 t/s** greedy) and `qwen4-35b-a3b-llama` (`vendor/llama.cpp-master` `b13300`, `cache7g`, **83.7 t/s** greedy / **71.5 t/s** sampled). Quality: Strata `0.1.81` Tier-1 `k8v4` + calibrated `STRP` hits **95.33%** top-1 vs same-GGUF `llama.cpp` f16 (`4/4,088` outside top-5) and **67.76%** next-token accuracy (within `-0.29 pp` of `68.05%` ref / `67.96%` `UD-Q4_K_XL`, `logs/results/qwen4-strp-20261216/`); prior gates in `logs/results/qwen4-strata0181-20261215/`, `logs/results/qwen4-iq3xxs-kld-20261211/`, and `logs/results/qwen4-kld-20261209/`.
- **`qwen38-flash-next-plat` (`strata`, Deep Reasoning):** `vendor/polystrata-lean` (`build/strata` `0.1.66`, `strata-ud-iq2_xs-ple_q8.json`), Unsloth `UD-IQ2_XS` + external `Q8_0` PLE on NVMe, 128k `--kv-grow`, K8V4, MTP Q2_0 (`--spec 4`, verified faster than DFlash 2 on 12 GB), `--pcie-frac 0.30` (plus 4x ASPM warmup in `probe_pcie_h2d_gbps()`), 15 default Ada `sm_89` exact switches, layer-major fused-IQ prefill, `STRATA_HC_Q8=1`, `STRATA_ADAPT_FETCH=1`, `STRATA_PREFILL_CPU_SHARE_MAX=3072`, `STRATA_PREFILL_LEND_PCT=40`. **76.3–76.7 t/s** steady decode (`599 MiB` free VRAM post-capture, zero `#2065` warnings), **1,231 / 1,784 / 1,849 t/s** pp2k/pp8k/pp32k. Vision peer: `qwen38-flash-next-plat-vision`. Fallback `llama.cpp` tiers: `gold`, `exp`, `vision`.
- **`qwen38-flash-next-plat-abliterated` (`abliterated` / `abliterated-vision`, Uncensored Reasoning & Vision):** `vendor/polystrata-lean` (`build/strata` `0.1.66`, `strata-sc117-iq3_xxs-ple_q8.json` / `strata-sc117-vision-ple_q8.json`), `SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-IQ3_XXS` + external `Q8_0` PLE on NVMe, 128k context (`~62–76 t/s` decode). Dedicated uncensored reasoning and multimodal tier.
- **`gemma-4-26b-qat-mtp` (Primary VLM / Fast General):** `llama-server`, `gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf` + `mtp-gemma-4-26B-A4B-it.gguf` (`--spec-type draft-mtp --spec-draft-n-max 2`) + `mmproj-BF16.gguf`, 128k context (`--fit on --fit-target 1536`, **~101 t/s** decode). Best and fastest VLM for image reading; non-MTP peer: `gemma-4-26b-qat` (`~69 t/s`).
- **`inkling-2-mini` (`inkling-2-mini-128k`, Optional Prose / Second Opinions):** `vendor/polystrata-lean` (`build/strata-poly`, upstream main re-slice (DFlash 2, `#373` `cover()` fix and main's promoted CUDA defaults) + `STRATA_FORCE_BLOCK_DRAFT=1`, `polystrata-inkling2-iq3s-256k.json`), `Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf` (`99.2%` base task avg, `2,567 / 3,072` experts in VRAM) + `dflash2-Inkling-2-Mini-Q8_0.gguf`, 256k elastic `--vram-pool --kv fp8 --loop-bf16 --prompt-batch 2048 --window 4 --lookup 3`, `STRATA_PREFILL_NVFP4=w4a8`, `STRATA_PREFILL_IQ1S=int8`, `STRATA_INK_FAST_CTRL=1`, `STRATA_INK_PRESTAGE=0`, `STRATA_FORCE_BLOCK_DRAFT=1`, `STRATA_POLY_ASYNC_RETURN=0` (main's default costs ~4% pp2k on the 4070), pure-CPU `strata-vision`. **113.0 t/s** steady decode vs 105.7 on the poly.6 cut in the same harness, **2,379 / 2,477 t/s** pp2k/8k (`logs/results/lean-v2-ab-20261210-1049.log`); older shootout figures: 109.6 fresh / 112.5 edits / 100.2 post-20k. Quality vs the poly.6 cut: 97.5% top-1, KLD 0.005, next-token within noise (`logs/results/inkling-quality-20261210/`).

## Engine & Bench Gotchas

- **Vendor clones:** Check `git status` before trusting or rebuilding (`vendor/llama.cpp` is a **symlink** to `vendor/llama.cpp-master` (`b13300`), so refreshing master also moves Gemma 4, gold, fallback, humanizer and embeddings; stage new master builds in `vendor/llama.cpp-master-next` and A/B before promoting; `vendor/llama.cpp-exp-stack-v2` holds both `llama-server` MTP and `llama-server-exp`).
- **PLE SSD rule:** Keep Qwen3.8 PLE table on NVMe via mmap (`-ot "per_layer_token_embd\.weight=CPU"`, never `--no-mmap` or `--mlock`).
- **Bench hygiene:** Gate on `maintenance/cpu-power-state.sh check` (`performance` governor via `cpupower.service`), capture frontmatter via `bench-models/bench-env.sh`, use `TG_WARMUP=6` / `TG_PROBES=4` (read `tg_steady_mean`), isolate `--expert-profile` per A/B arm, verify `PCIe probe:` >= `20 GB/s` (guards against Gen1 ASPM cold-probe `-15 t/s` dips), and verify SSD spill with `/proc/<pid>/io read_bytes` (not zram). Greedy output on Strata is non-deterministic across boots/passes.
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
