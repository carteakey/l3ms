---
name: model-launch
description: >
  End-to-end onboarding, inference optimization, and task benchmarking for launching a new
  local LLM on L3MS (RTX 4070 12 GB sm_89 + i5-12600K + 64 GB DDR5). Use when a new model
  drops and needs quant/engine selection, download, Strata/llama.cpp setup, speed hill-climbing,
  llama-swap wiring, and head-to-head task evaluation against incumbent tiers.
---

# Model Launch Workflow (L3MS)

Use this repeatable 6-step workflow when onboarding a new model onto `yeti-cachy` (`RTX 4070 12 GB` + `64 GB DDR5`).

## 1. Research & Hardware Fit

1. Inspect the model's `config.json` on Hugging Face (`architectures`, `model_type`, layer count, active params, expert count, PLE/engram tables, MTP/DFlash drafter, `mmproj` vision tower).
2. Check local disk headroom with `df -hlT /mnt/dev/models ~` (never plain `df` — avoids hanging on stale NFS mounts).
3. Check engine support before downloading weights:
   - **Strata / PolyStrata**: check `Niko1221/Strata` releases and `vendor/polystrata-lean/` (keep `vendor/polystrata-lean` pinned for QFN/Inkling; isolate new engine releases in `vendor/strata-<family>/`).
   - **`llama.cpp`**: check `ggml-org/llama.cpp` releases; if newer than `vendor/llama.cpp-master`, add an isolated worktree (`git -C vendor/llama.cpp-master worktree add ../llama.cpp-<family> origin/master`) and build with `-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 -DGGML_CUDA_FA_ALL_QUANTS=ON -DGGML_NATIVE=ON`.
4. Confirm quant + PLE precision, storage drive (cleaning unused models only with user approval), and engine scope with the user before downloading large weights.

**Done when:** architecture, engine binaries, and quant/storage plan are confirmed.

## 2. Download & Prepare Runtime Artifacts

1. Download via `./.venv/bin/python ./model_downloader/download_hf_model.py --repo-id <org/repo> --allow-patterns ... --local-dir /mnt/dev/models/... --max-workers 4`.
2. For split GGUFs pairing a quantized trunk with a higher-precision PLE shard (e.g., `UD-Q4_K_XL` shard 1 + `Q8_0` shard 2), symlink `<quant>-00002-of-00002.gguf` to the `Q8_0` shard.
3. For Strata GGUF builds (e.g., Qwen4):
   - Split trunk: `tools/qwen4_split_gguf.py --gguf <shard1> --out <trunk40.gguf>`
   - Pack + tokenizer: `tools/iq_pack.py --gguf <trunk40.gguf> --out <pack> --compat-bf16`
   - MTP runtime: `tools/mtp_qwen4_rt.py --gguf <mtp.gguf> --out <mtp-rt>`
   - Expert profile: `write_uniform_profile(<expert-profile.bin>, n_layers, n_experts)`

**Done when:** weights, `mmproj`, drafter runtime, and `llama.cpp` / Strata binaries are on disk and pass `--version` / `--help`.

## 3. Baseline & Hill-Climb Inference

Follow `.agents/skills/inference-optimisation/SKILL.md` and `.agents/skills/strata-tuning/SKILL.md`:

1. Gate on `./maintenance/cpu-power-state.sh check` (`governor=performance`) and stop `llama-swap.service` (`systemctl --user stop llama-swap.service`) for full-VRAM runs.
2. Measure the `llama.cpp` baseline first (`llama-bench` with semicolon-separated `-ot`, e.g. `-ot "per_layer_token_embd\.weight=CPU;blk\.[0-9]+\.ffn_.*_exps\.weight=CPU"`).
3. Create the Strata run config (`vendor/strata-<family>/strata-<model>.json`) and run controlled A/B ladders (`base` at start and end) via `bench-models/bench-strata-tuning-ab.sh` (`TG_WARMUP=6`, `TG_PROBES=4`, `PP_SIZES="2048,8192"`).
4. Test high-payoff levers one at a time (e.g., `GSQ-RCO` low-bit quant + `Q4_0` DFlash 2 drafter to free ~1.55 GiB from MTP into the expert cache, `--pcie-frac 0.55` to prevent Gen1 ASPM cold-probe dips and prefill CPU-share clamps, `--spec`, `STRATA_GR_NORM_FAST=1`, `--kv k8v4 --kv-grow`, `--ple-io mmap`, `--aux-cpus auto`). Promote only winners that beat both flanking controls without regressing prefill or needle checks.
5. **Mandatory Quality Gate (before promotion):** Run teacher-forced top-1/KLD on identical token IDs (`llama-perplexity --kl-divergence-base` on the same GGUF with `f16` KV + `qwen4-strata-kld.sh` `--spec-follow --window-hashes`, gating every heavy arm on `free -m >= 12 GB`). Record `logs/results/<name>-<date>/{README.md,kld.jsonl}` with `profile`, `reference`, and `floor`; confirm next-token accuracy is within binomial SE and KLD is explained.

**Done when:** winning config is locked in `vendor/strata-<family>/strata-<model>.json` with `tg_steady_mean`, `pp2k`/`pp8k`, `needle_4k`, peak VRAM, and passing quality-gate row recorded.

## 4. Wire `llama-swap.yaml` & Verify Serving

1. Snapshot `llama-swap.yaml` to `.local/backups/llama-swap.yaml.bak-$(date +%Y%m%d-%H%M%S)`.
2. Add macros and model entries for primary (`<model>`), vision (`<model>-vision`), and fallback (`<model>-q4` / `<model>-llama`, `unlisted: true`). Keep `"reasoning_budget_tokens": 0` (never cap thinking with a token budget; let `reasoning_effort` govern it).
3. Regenerate schemas and validate with `python3 maintenance/gen-serve-schema.py && python3 maintenance/gen-serve-schema.py --check && python3 maintenance/check-serving-configs.py --local-paths`.
4. Deploy with `~/services/l3ms/deploy-from-repo.sh` (or `systemctl --user restart llama-swap.service`) and verify `./maintenance/l3ms-ctl.sh health`, `./maintenance/l3ms-ctl.sh ui-check`, and `./maintenance/l3ms-ctl.sh smoke <model>` (plus both default thinking-ON and `home-assistant` thinking-OFF aliases).
5. **Sync Pi configs:** Back up `~/.pi/agent/models.json` to `~/.pi/agent/models.json.bak-$(date +%Y%m%d-%H%M%S)`, update `providers.llama-swap.models` with the new descriptions, context windows, and endpoints/fallbacks (preserving the local `apiKey`), mirror the sanitized model list into `~/repos/agentk/configs/pi/models.json` (keeping `"apiKey": "${LLAMA_SWAP_API_KEY}"`) and update `defaultModel` in `settings.json` if the primary changed, then verify with `pi --list-models`.
6. **Sync `carteakey.dev` benchmark surfaces:** When publishing or updating a companion post in `~/repos/carteakey.dev/src/posts/local-inference/`, update ALL data surfaces — not just an appended section/table — including the top `{% progression_chart %}` (or headline `{% chart %}`), frontmatter `title`/`description` (keeping `description <= 120` chars), `~/repos/carteakey.dev/src/_data/benchmarks.yaml`, and `## Changelog`, then run `npm run check:content && npm run check:design` before committing.

**Done when:** `gen-serve-schema.py --check` and `check-serving-configs.py --local-paths` pass, `ui-check` returns HTTP 200, thinking/non-thinking smoke tests return `OK`, `pi --list-models` reflects the new tiers, and any updated `carteakey.dev` post passes `check:content` and `check:design`.

## 5. Head-to-Head Task Evaluation

Run the new model against incumbent daily drivers (`inkling-2-mini`, `qwen38-flash-next-plat`) through `http://127.0.0.1:8080/v1/chat/completions` on real workloads:

1. **Agentic / Tool Calling (Hermes + Home Assistant):** multi-entity scenes, `--user` systemd shell diagnostics, conditional state-before-act checks, and critical-switch refusal.
2. **CRTBench / MarioBench (`xhigh` unbounded):** `~/repos/qualms/benchmarks/crtbench/prompts/super_mario_detailed.txt` with `reasoning_effort: "xhigh"` and `max_tokens` omitted (unbounded so `xhigh` reasoning never truncates HTML); check `finish_reason == "stop"`, `</html>`, `node --check` JS syntax, zero external CDNs, mechanics coverage, and end-to-end tok/s.
3. **Prose (`human-writer`):** evaluate against `~/repos/carteakey.dev/.agents/skills/human-writer/SKILL.md` targets (zero em dashes, contraction rate, first-person voice, zero banned AI-slop words).

**Done when:** comparison table with latency, throughput, and task quality across all 3 models is recorded and reported to the user.
