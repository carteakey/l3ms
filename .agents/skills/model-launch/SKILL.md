---
name: model-launch
description: >
  End-to-end onboarding, inference optimization, and task benchmarking for launching a new
  local LLM on L3MS (RTX 4070 12 GB sm_89 + i5-12600K + 64 GB DDR5). Use when a new model
  drops and needs quant/engine selection, download, Strata/llama.cpp setup, speed hill-climbing,
  llama-swap wiring, and head-to-head task evaluation against incumbent tiers.
---

# Model Launch Workflow (L3MS)

Use these five stages when onboarding a model onto `yeti-cachy` (`RTX 4070 12 GB` + `64 GB DDR5`). For a benchmark-only request, report the evidence from stage 3 and leave serving unchanged.

## Optional Orcherd workers

Run solo by default. When the user requests Orcherd (for example, `$model-launch NemoChonk with Orcherd Vibe workers`), follow the `orcherd` skill and its version-matched parallel-start guide. Check the repo's team and preflight the requested agent. Use distinct model-specific seats with `--agent vibe --worktree current` for read-only Vibe tasks. Give each seat its own brief and result path.

| Worker | Evidence to return before choosing a build |
| --- | --- |
| Quant and memory | Inspect local shard headers first. Count bytes by tensor type, active experts and KV, then compare host and device needs with available memory and disk. |
| llama.cpp | Compare the installed revision with upstream architecture support. Identify a pinned candidate, template, baseline flags and one tuning variable. |
| Specialized engine | Verify architecture and quant support separately. Distinguish released builds from open PRs and check the loader's host allocations and draft requirements. |

Keep downloads, builds, service changes and GPU work with the supervisor. Reconcile the reports against local weights and source, then run llama.cpp first and specialized engines serially. Follow the GPU handoff skill, wait for active jobs to drain, and use `require_heavy_slot` and `require_router_down` from `bench-models/bench-env.sh`. Restore the prior router state and verify health. The same quality gate applies in both modes.

Give workers concrete deliverables as soon as the inputs are available. For example, one worker can write a results summarizer and another can prepare a standalone PCIe diagnostic while the supervisor benchmarks. Use the current tree for disjoint files and child worktrees for overlapping edits. Include ownership, verification commands, a time budget, and a local-only push policy in each brief.

For a new harness, write a brief such as the following to a unique scratch file, then pass its path as `$brief` to the resolved Orcherd CLI.

```text
Own bench-models/nemochonk-ab.sh and its maintenance/scripts-manifest.json entry.
Add a dry run that prints the control, candidate and repeat control commands.
Leave GPU jobs, weights and serving untouched. Work locally for up to five minutes.
Run bash -n bench-models/nemochonk-ab.sh and python3 maintenance/check-serving-configs.py --local-paths.
Report the diff, checks and remaining risks through orcherd done. Do not push.
```

```bash
orcherd spawn --seat nemo-harness --agent vibe --worktree new-child --spec-file "$brief" --json
```

After measurements, give the same seat the actual run paths and a testable follow-up, such as flagging incomplete runs and excluding warm-up samples. Reopen the same deliverable with `orcherd task reopen "$task_id" --spec-file "$followup"`. For a separate deliverable, spawn a new task on that seat to reuse its session. Review the diff and rerun the checks before integrating it.

### Custom engine development with parallel Orcherd workers

When an upstream engine is still in an open PR or leaves major RTX 4070 12 GB headroom on the table, run iterative CPU-only worker waves (e.g., Vibe / DeepSeek V4.1 Flash seats) while the supervisor owns builds, integration, and serialized GPU A/Bs:

1. **Freeze one interface contract first.** Before spawning parallel seats on one engine, write one shared contract file (flags, env vars, byte layouts, stride/null conventions, dump formats, file-ownership boundaries). Require every worker to prove its side with a standalone CPU-only test that fails loudly; never assume a shared convention matches.
2. **Verify reachability before editing a kernel or branch.** Grep the dispatcher's `T ==` / `T >` / shape gates and record the exact `(token_count, flags)` tuple that reaches the edited code. Compile-clean says nothing about reachability (e.g., `T == 1` vs `T > 1` batched vs grouped expert splits).
3. **Gate kernel changes on isolated bitwise GPU microbenches, never static SASS.** Write a standalone `kbench` timing the exact decode shape with a `memcmp`/tolerance check. Static instruction-count drops can regress `+100%+` at `cnt=1`, and short 20–45-token end-to-end probes cannot resolve `<10%` effects.
4. **Audit async host->GPU buffers, alignment, and signal paths.**
   - Any pinned host staging buffer read by `cudaMemcpyAsync` more than once per step MUST be an N-slot ring with a per-slot `cudaEvent_t`; a single shared buffer silently corrupts weights in flight.
   - Never cast unaligned quant strides (e.g. 17-byte MXFP4 blocks) to `uint4*` in CUDA (`cudaErrorMisalignedAddress`).
   - Never capture local stack containers by reference in spawned worker-pool thread lambdas.
   - Check for `SIGINT`/`SIGTERM` handlers before trusting destructor-written artifacts (`.eprof` profiles, traces); harnesses terminate servers with `SIGTERM`, which skips destructors.
5. **Inspect startup receipts on arm 0 before letting a sweep run.** Every new opt-in env switch (`off` by default) must print a single-line startup receipt showing exact counts/bytes (slots, evicted GiB, hit rate, promotions). Verify on arm 0 that it neither disables existing fast paths (e.g. LRU promotion guards) nor evicts active CPU-expert page cache.
6. **Check host RAM and steady-state noise before tuning.** Measure `free -m` and `zram` usage before benchmarking large MoEs; page-cache eviction swings decode by `>2x`. Use `>= 384`-token steady probes after warm-up, establish a base-vs-base spread first, and isolate candidate builds in separate worktrees/directories when workers edit the main candidate tree.

## 1. Research & Hardware Fit

1. Inspect the model's `config.json` on Hugging Face (`architectures`, `model_type`, layer count, active params, expert count, PLE/engram tables, MTP/DFlash drafter, `mmproj` vision tower).
2. Check local disk headroom with `df -hlT /mnt/dev/models ~` (never plain `df` — avoids hanging on stale NFS mounts).
3. Check engine support before downloading weights:
   - **`adastrata` & external Strata packages**: check `docs/engine-map.md` and `docs/adastrata-consolidation.md`. Source-built Ada `sm_89` targets live in `carteakey/adastrata` (`vendor/polystrata-lean` baseline for Qwen3.8/Inkling, `vendor/adastrata-integration` `develop` adding `strata-nemochonk`). Packaged Strata releases (`vendor/strata-q4-next`, `vendor/strata-glimmer`, or a new model family in `vendor/strata-<family>/`) keep their paired control packages separate and are validated with `vendor/adastrata-integration/tools/ada_profile.py`.
   - **`llama.cpp`**: check `ggml-org/llama.cpp` releases; if newer than `vendor/llama.cpp-master`, add an isolated worktree (`git -C vendor/llama.cpp-master worktree add ../llama.cpp-<family> origin/master`) and build with `-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 -DGGML_CUDA_FA_ALL_QUANTS=ON -DGGML_NATIVE=ON`.
4. Confirm quant + PLE precision, storage drive (cleaning unused models only with user approval), and engine scope with the user before downloading large weights.

**Done when:** architecture, engine binaries, and quant/storage plan are confirmed.

## 2. Download & Prepare Runtime Artifacts

1. Reuse complete local weights in place. For missing artifacts, download via `./.venv/bin/python ./model_downloader/download_hf_model.py --repo-id <org/repo> --allow-patterns ... --local-dir /mnt/dev/models/... --max-workers 4`.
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
5. **Measure prefill with a warm-up pass inside the same process, and check what the runtime picks for you.** Arms in separate processes are not comparable on prefill: the first prompt of a process is 2-3.4x slower than its second (NemoChonk pp512: 54 t/s then 237 t/s), because the VRAM expert LRU ramps 55% -> 72% and page cache is cold. Use `--bench --repeats 3` and read pass 2/3, never pass 1. Measured properly on NemoChonk (`logs/results/nemochonk-20261218/sweep/prefill-ab/`): steady prefill is ~237-247 t/s at `--chunk 512`, chunks above 512 are worse (-39% at chunk 4096 vs 512 on pp4096), and the auto-selected PCIe->WMMA-TC cold lane (`cold-expert GPU prefill ON`, chosen by itself at 10 threads / 24.7 GB/s) is a -66% regression that must be turned off for serving. A staged lane can win its microbench and lose the engine; `nc_unit_test` numbers are evidence about kernels only. When prefill is host-bandwidth-bound, compute the implied GiB/s (non-resident expert bytes per chunk / seconds) before optimising anything else.
6. **Mandatory Quality Gate (before promotion):** Run teacher-forced top-1/KLD on identical token IDs (`llama-perplexity --kl-divergence-base` on the same GGUF with `f16` KV + `qwen4-strata-kld.sh` `--spec-follow --window-hashes`, gating every heavy arm on `free -m >= 12 GB`). Record `logs/results/<name>-<date>/{README.md,kld.jsonl}` with `profile`, `reference`, and `floor`; confirm next-token accuracy is within binomial SE and KLD is explained.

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
2. **CRTBench / MarioBench (`xhigh` unbounded):** `~/repos/qualms/tasks/build/mario_detailed.txt` with `reasoning_effort: "xhigh"` and `max_tokens` omitted (unbounded so `xhigh` reasoning never truncates HTML); check `finish_reason == "stop"`, `</html>`, `node --check` JS syntax, zero external CDNs, mechanics coverage, and end-to-end tok/s.
3. **Prose (`human-writer`):** evaluate against `~/repos/carteakey.dev/.agents/skills/human-writer/SKILL.md` targets (zero em dashes, contraction rate, first-person voice, zero banned AI-slop words).

**Done when:** comparison table with latency, throughput, and task quality across all 3 models is recorded and reported to the user.
