# Changelog

## [Unreleased]

- Promoted `nemochonk-95b-a7b-nimble` (NimbleChonk `pr-all` `0abacb9`, native MXFP4, `--gdp-nvfp4 off`, GPU-borrowed vision, `/dev/shm` tmpfs radix chat cache with zero SSD wear) as the default `nemochonk` and `local/mistral-5-0-nano` alias after the five-engine matched parity shootout (`104.2 t/s` daily-sampled / `87.1 t/s` @ 122K, `0.0077` full-vocab KLD, `0.43 s` 16K switchback, `5.21 s` `1288×728` vision, `16.9 GiB` free RAM). Kept `nemochonk-95b-a7b-iq3s-vision` (`adastrata` `develop` `90a1ee765` with Strata `v0.2.47` prefetch + `NCX_IQ_PP_INT8`) as the fast-swap 3-bit fallback; retired MegaChonk profiles and reclaimed ~51 GiB GGUF shards; evaluated Basalt-Ada `v0.12.0-ada.2` (not served due to `0.0240` KLD and 64 GB RAM spill cliff). Results: `logs/results/nemochonk-matched-parity-20261231/`, `logs/results/nimblechonk-eval-20261230/`, `logs/results/basalt-ada-eval-20261230/`, `logs/results/ncx-0247-ports-20261230/`.

- Linked the public dashboard to the gallery and six matching model cards. The native MXFP4 profile stays separate from IQ3_S.

- Updated the public L3MS dashboard with light and dark palettes, model provider marks and the typography and GPU illustration from the carteakey.dev model cards.

- Pinned Inkling and NemoChonk binaries by SHA-256, added local integrity checks and blocked identical source comparisons. Corrected the Inkling baseline count to four cold starts in six. The original NemoChonk comparison used automatic KV because ncx does not recognize `fp16`. See [independent verification](logs/results/nemo-independent-20261229/README.md).

### Changed (adastrata first maintenance pass, Inkling & NemoChonk promotions, 2026-12-29)

- Promoted `nemochonk-95b-a7b-iq3s-vision` to `vendor/adastrata-releases/<sha256>/strata-nemochonk` (`carteakey/adastrata` `develop` `e48a72cf4`, with paired `vendor/strata-ncx-0244` Python control) and enabled `--conversation-cache-ckpts 3` after closing every qualification gate: full-vocabulary (262,144-token) KLD `0.002378` vs the candidate’s automatic KV mode (`5.5×` under `0.013`) + ablations + `4,094/4,094` exact live-binary parity (`logs/results/nemo-adastrata-qualify-20261229/`), `GPU-borrowed` image `STOP` cancellation + exact text/image recovery (`logs/results/nemo-stop-gpu-20261229/`), and `-244.2 MiB/chat` (`-61.4%`) parked RAM + `2.0–3.8×` faster park/restore (`logs/results/ncx-conv-ckpts-20261229/`). Rollback binary stays untouched in `vendor/strata-ncx-0244/build-ada/`.
- Promoted `inkling-2-mini` to `vendor/adastrata-releases/<sha256>/strata-poly` (`carteakey/adastrata` `develop`, `bff707d4d` bounded 1.5 s cold PCIe probe retry) after passing full-vocabulary teacher-forced KLD inside the live noise floor (`0.00271 / 0.00370` vs `0.00420`, `1,024` positions, `--loop-bf16`) and recovering `24.6 GB/s` / `63` swaps (`122.6 tok/s`) where live `polystrata-lean` fell to cold links (`3.3` & `6.7 GB/s`, `111.7–117.6 tok/s`). `vendor/polystrata-lean/build/strata-poly` stays on disk for rollback (`logs/results/inkling-adastrata-qualify-20261229/`).
- Integrated [`docs/adastrata-consolidation.md`](docs/adastrata-consolidation.md) and the reviewed RTX 4070 integration and tuning evidence (`logs/results/adastrata-integration-20261229/`, `logs/results/nemo-4070-20261229/`, and linked campaign logs) without changing live serving defaults.
- Reconciled `AGENTS.md`, `docs/engine-map.md`, `docs/strata-lean.md`, `docs/strata-tuning-matrix.md`, `docs/README.md`, and model pages (`qwen38`, `inkling`, `nemochonk`) around `carteakey/adastrata` (`polystrata-lean` baseline, `develop` three-target integration, external Qwen4/Glimmer packages, and `archive/2026-12-29/*` tags).
- Renamed `.agents/skills/strata-cherry-pick` to `adastrata-cherry-pick` (with matching `.claude/skills/` link) and rebuilt its scripts (`audit_upstream.sh`, `build_ada.sh`, `bench_ada.sh`) around `vendor/adastrata-integration` and `maintenance/gpu-slot.sh`.
- Updated dependent skills (`strata-engine-refresh`, `strata-tuning`, `inference-optimisation`, `inkling-refresh`, `qwen4exp-refresh`, `chonk-refresh`, `strata-tokens`, `model-launch`, `model-inventory-manager`) and added `adastrata-upstream-audit` and `adastrata-qualify` skills.

### Changed (Qwen4 on Strata 0.1.97, 2026-12-29)

- `qwen4-35b-a3b` runs Strata engine and Control `0.1.97` (v0.2.45): long prompts read 10 to 16% faster, writing speed and quality unchanged. It includes the upstream fix for a long-prompt crash that hit `0.1.89` on 2026-12-28 (Strata #10724). Results: `logs/results/qwen4-strata0197-20261229/README.md`.
- Unsloth `UD-IQ3_XXS` (Dynamic v3.5) tested and not adopted: about 10% slower writing, next-word accuracy tied.
- Updated Gemma sampled speeds and Q8 KV quality guidance; rejected extra Qwen4 warm-up after switching from Gemma ([#74 results](logs/results/q4-switch-20261226/README.md)).

### Changed (NemoChonk on Strata 0.2.44, Qwen4 reads pictures, 2026-12-25)

- `nemochonk-95b-a7b-iq3s-vision` runs Strata v0.2.44 plus PRs 11638, 10932 and 10758 (`vendor/strata-ncx-0244`): reads 24 to 27% faster, writes about 5% faster, same quality. The text-only fallback stays on v0.2.42. Results: `logs/results/nemochonk-iq3s-strata-0244-20261225/README.md`.
- The daily `qwen4-35b-a3b` now accepts images, with the vision encoder on the CPU. Text speed is unchanged. Pi's model list is updated. Results: `logs/results/qwen4-vision-default-20261225/README.md`.

### Added (NemoChonk IQ3_S on Strata ncx, 2026-12-24)

- New profile `nemochonk-95b-a7b-iq3s`: ISTA-DASLab `GSQ-RCO-IQ3_S` on Strata v0.2.42 `ncx` with DMTP-5 drafting, 128K, text only. The `nemochonk` alias points to its vision version (below); this one is the text-only fallback. The MXFP4 profile keeps its id `nemochonk-95b-a7b` and gains the alias `nemochonk-mxfp4`; the vision profile is unchanged.
- Writes about 1.5 times as fast as MXFP4 and leaves about 14 GiB of RAM free. Quality is slightly lower: same top token as MXFP4 92.8% of the time, KLD 0.042, perplexity about 3% higher. Results: `logs/results/nemochonk-iq3s-strata-20261224/README.md`.
- Engine tree `vendor/strata-ncx-topk` (server files from `vendor/strata-ncx-patched`): four upstream PRs plus a local fix for the PCIe speed being measured before the idle link wakes up. PR 11136 raised writing after a 120K prompt from 58.3 to 61.4 t/s.
- Router alias `local/mistral-5-0-nano` for the daily: Mistral Vibe 3.2.9 picks its Mistral 5 summary instructions by the model name after the slash. Added to Pi and Vibe; both fixed the same small bug-fix task.
- Dashboard: `IQ3_S` joins the main models list next to MXFP4.
- New profile `nemochonk-95b-a7b-iq3s-vision`, now the daily behind `nemochonk`: the same model with images at the same text speed, on `vendor/strata-ncx-vision` (upstream PRs 10758 and 10932). A 1288x728 screenshot takes 2.0 s instead of 58.6 s on the CPU; pictures returned by tools work. Results: `logs/results/nemochonk-iq3s-vision-20261224/README.md`.
- New skill `finish-change`: the closing checklist for docs, site, clients and posts. All skills are now linked in `.claude/skills/`, and the commit hook reminds when a serving change has no docs.

### Fixed (NemoChonk vision mtmd OOM: encoder back on host RAM, 2026-12-23)

- `nemochonk-95b-a7b-vision` switched from `--mmproj-on-demand` to `--no-mmproj-offload`, and `-fitt 768` to `-fitt 512` (now matching the text profile, about 1,181 expert slots). A 72.6K-token three-image pi request OOMed the GPU encode graph (647 MiB alloc against ~594 MiB free VRAM, surfaced as `failed to process mtmd chunk`); with the encoder on host RAM the encode runs on the CPU and spends no GPU VRAM. Router smoke passed: exact known-answer image, VRAM flat (+48 MiB). Evidence: `logs/results/nemochonk-vision-ram-20261223/`; model page updated. Live re-qual and speed row done the same evening: the resumed 72.6K three-image chat completed (HTTP 200, VRAM flat), and the router bench measured 985 t/s pp4096, 1,016 t/s pp16k, 44.6 t/s decode, ~5 s CPU encode per 512px image idle; dashboard tps/pp updated to 44.6 / 985.3.

### Added (Overview GPU telemetry: VRAM headroom alert, top consumers, PCIe link, 2026-12-23)

- The Overview VRAM tile now warns on free VRAM, not just percent used: Warn under 1,024 MiB free, Critical under 768 MiB, with the free number appended to the tile detail while alerting (an image encode graph needed 647 MiB against ~594 MiB free in the mtmd OOM).
- The hero line shows the PCIe link (gen/width) and warns when it is degraded under load; the Gen1 drop at idle under ASPM stays dim, as before.
- The router line lists the top two GPU compute processes by VRAM, polled every fifth telemetry tick.
- All `nvidia-smi` calls in `src/telemetry.rs` now run under a 5 s timeout so a wedged driver cannot stall the telemetry thread.
- The bottom of the Overview gains a history-graph strip when height allows: used VRAM over the last 60 s (columns colored by the free-VRAM alert levels, warn/crit marks on the scale row), plus GPU util and CPU graphs — half-block resolution, one column per telemetry sample, ASCII-mode fallbacks, and "collecting" placeholders when no GPU is reporting.

### Changed (docs and archive, 2026-12-23)

- Restored the 2026-09-14 code review and the TUI redesign sketch into `docs/.archive/` from personal notes (privacy pass on restore; originals unchanged), and cross-linked them from the 2026-09-28 review and `docs/workbench-design.md`.
- Added `docs/deepseek-v41-flash-1214-internal.md`: parked on storage, nothing downloaded; preferred build and comparison notes recorded.
- Parked the Muse Glimmer outside-work read in `docs/muse-glimmer-1-5-30b-internal.md` section 8: YURI 1M not adopted (does not fit 12 GB as published), KVQSA worth testing at 53k/122k, glimmer-turbo idea only.
- Regenerated `docs/generated-models.js` after the `--reasoning-effort high` change to both NemoChonk profiles.
- Added the missing NemoChonk recovery fixtures (calibrated and per-arm `profile.eprof` copies, `ref-nemo-f16.kld`) under `logs/results/nemochonk-recovery-20261221/`.

### Fixed (Pi thinking levels reach the local models, 2026-12-23)

- Pi sent Strata models only thinking on or off; it now sends the level (`~/.pi/agent/models.json`, copy in agentk `configs/pi/`). The default level is `high`, was `xhigh`. Checked live on Qwen4 only. `docs/model-onboarding-playbook.md` section 9 has the new setup.

### Fixed (NemoChonk says why it did not start, 2026-12-23)

- When there is too little free RAM, clients now get the reason (needed, free, what to free, biggest users) as one HTTP 400 instead of repeated `500: upstream command exited prematurely`. Pi shows it once and does not retry. New `maintenance/refuse-start-server.py`, used by `maintenance/nemochonk-chonk-serve.sh` only when llama-swap starts it; by hand the launcher still prints the reason and exits 1.
- `maintenance/l3ms-ctl.sh wake` prints the server's reason when loading fails.

### Fixed (NemoChonk Pi thinking truncation, default effort, and loading-banner replay, 2026-12-23)

- Raised `maxTokens` from `16384` to `32768` for `nemochonk-95b-a7b` and `nemochonk-95b-a7b-vision` in `~/.pi/agent/models.json`, with `reasoning_budget_tokens: 24576` on `medium`/`high`/`xhigh`/`max` so `max`-effort thinking closes `[/THINK]` with 8,192 tokens of answer room instead of truncating mid-thought (and getting dropped by Pi's thinking-only message filter).
- Changed the `llama-swap.yaml` CLI fallback for both NemoChonk profiles from `--reasoning-effort low` to `--reasoning-effort high` (matching the template default for callers that omit `reasoning_effort`; Pi continues overriding per request).
- Set `sendLoadingState: false` in `llama-swap.yaml` so llama-swap stops injecting loading banners into `reasoning_content`, where coding harnesses preserve and replay them inside turn-1 `[THINK]` blocks.
- Updated `docs/nemochonk-95b-a7b-internal.md` with the Pi thinking/budget details and marked `--chat-template-file` (`mistralai-NemoChonk.jinja`) live.
- Added a Pi integration gotchas section (`models.json` `thinkingFormat`/`thinkingLevelMap`, thinking budget answer-room headroom, `sendLoadingState: false`, and inspecting real `[THINK]` traces) to `docs/model-onboarding-playbook.md`.

### Fixed (NemoChonk crashes in long replies, 2026-12-23)

- NemoChonk no longer runs out of GPU memory about 5,000 tokens into a reply: `LLAMA_CHONK_GRAPH_CACHE` is off.
- NemoChonk refuses to start unless the whole model fits in RAM (52,340 MiB free, 55,640 with images). `maintenance/inference-mode.py status` uses the same limit.

### Fixed (TUI queue and readings, 2026-12-23)

- Jobs shows `waiting` with who holds the GPU slot, and `refused`, instead of `running` and a plain failure. One read-only check can run beside another job.
- Retrying a job that changes something asks again, quitting while a job runs asks first, and a stopped job has 30 seconds to clean up instead of 3.
- Staged llama.cpp builds run at the lowest priority on 4 threads (`L3MS_BUILD_JOBS`).
- Overview no longer shows the embedding model as the main one, reads its disk use, calls loading "expert spill", or counts dropped requests (499) as errors.
- The chat model picker key is `Ctrl+T`; most terminals send `Ctrl+M` as Enter.
- Usage view (`5`) and Overview tiles: requests, tokens in, cached and out, speed and busy time for today, 7 days, 30 days or all, per model and per day. `l3ms --usage-record` with `l3ms-usage.timer` keeps the history across router restarts.
- Chat shows how full the model's context is (amber at 80%, red at 95%), and asks for a second Enter before a message unloads the running model.
- The Jobs list (`n`) is five entries instead of 14: `maintenance/health-check.sh` runs the read-only checks side by side and prints one result.
- The engine version on Overview comes from the binary a profile runs; it showed `0.1.74` while `0.1.89` was serving.
- The serve/bench drift check also reads the `run-*.sh` runners; it reported `-ngl` and `--override-tensor` as missing when they were not.
- Chat no longer offers or preselects models that cannot chat (embeddings, music, speech, decisions, engines).
- Chat has a one-line header; the address and system prompt show only when changed.
- Overview shows who holds the GPU slot, when the model unloads and the model's newest bench beside its speed.
- Key hints appear once, on the message line; each view gets a row back for content.
- ASCII mode no longer draws the three-line logo; the toolbar badge names the app.
- Added the [TUI review](docs/tui-review-2026-12-23.md) and put the Overview screenshot in the README.

### Added (headless TUI, telemetry and operations, 2026-12-23)

- The TUI now has explicit `--ascii` / `L3MS_ASCII` / `L3MS_GLYPHS` controls, automatic Linux-VT detection, an ANSI-16 palette, and a whole-frame ASCII sanitizer. Overview, the status bar and Jobs report both headless and desktop states, including installed L3MS and `desktop-back` timers.
- Overview adds live and recent prefill speed, prompt progress, CPU temperature, Strata PCIe receive bandwidth and expert-cache statistics. Memory and disk now includes reclaimable model RAM, physical zram usage, `/tmp` tmpfs usage and low-headroom warnings.
- Engine quality badges distinguish `no-kld`, `kld stale` and `kld regressed`, including mixed-state counts instead of the old opaque `unchecked` / `kld?` labels.
- Errors and panics persist to rotated JSONL, job stdout/stderr has bounded per-job logs and a Jobs viewer, and router, metrics, telemetry and non-2xx inference failures feed the unread error badge and error filter.
- Jobs has a curated Ops launcher with read-only hygiene checks, two-step confirmation for mutating actions, GPU-slot-gated staged llama.cpp builds and systemd timer templates. Staged builds never promote the live engine; a staged `--smoke` is refused rather than testing the live router by mistake.
- Terminal captures for the Unicode Overview, ASCII Overview and Jobs Ops launcher are in `docs/screenshots/`.

### Removed (nine model profiles and FLUX.2 Klein, 2026-12-23)

- Removed `qwen4-35b-a3b-q4`, `-vision`, `-loop` and `-llama`, both `qwen38-flash-next-plat-abliterated` profiles, and the llama.cpp fallbacks `qwen38-flash-next`, `-exp` and `-vision`. FLUX.2 Klein's weights and setup are gone too; FLUX.3 Klein stays.
- Profiles, configs, speeds, scripts and download sources are kept in `docs/.archive/retired-2026-12-23/`.
- `qwen38-flash-next-plat-vision` reads an 11 MB header file instead of a 44 GB model for its image encoder. The encoding is byte-identical.

### Changed (model storage, 2026-12-23)

- The Qwen4, `vllm-d3-27b` and `liquid-d1-2b` files moved from `/mnt/media/models` to `/mnt/dev/models`. Which drive holds what: `docs/model-storage.md`.
- The media setup scripts no longer look for models under `/run/media/kchauhan/Games`.

### Changed (NemoChonk on chonk.cpp v2.1.0, 2026-12-23)

- `nemochonk-95b-a7b` and `-vision` now run MegaChonk on chonk.cpp v2.1.0 (`carteakey/megachonk`, branch `megachonk-v2.1.0-ada`). Speed and quality are level with before. A new question after the same long system prompt starts in about 0.23 s instead of 2 to 3 s. `NEMOCHONK_ENGINE=vendor/llama.cpp-chonk` goes back.

### Added (inference mode, 2026-12-23)

- `maintenance/inference-mode.py` and the `inference-mode` skill free RAM before a large model runs: what uses it, safe cleanup of `/tmp`, closing desktop apps, and headless mode. Nothing changes without `--yes`.

### Changed (l3ms.carteakey.dev layout, 2026-12-23)

- The public page now opens with the six models in use: speed, memory, context, a guide link and a setup to copy. Images, speech, music and the rest follow in a second table. Engines, speed limits, hardware and retired models keep their tabs.
- The Engines tab now shows one line per engine. Build notes, fallback engines and the settings that helped are closed until opened.
- Each front-page model lists the exact files to download, and "Copy setup" starts with the matching `hf download` commands. Files were matched to the ones in use by size, or by hash where uploads share a size.
- Front-page speeds come from the measured profiles (`mainModels` in `docs/dashboard-meta.json` holds only wording and guide links), so they can no longer disagree with the full list.

### Changed (Qwen4 engine, GPU slot and secret checks, 2026-12-23)

- `qwen4-35b-a3b` now runs Strata engine `0.1.89` with Control `0.1.90` and the engine's own defaults: about 6% faster prompt reading, quality gate passed. `-q4`, `-vision` and `-loop` stay on `0.1.81`. Details: `docs/qwen4-35b-a3b-internal.md` §3.5.
- Added `maintenance/gpu-slot.sh`: one shared GPU slot with a log of who took it and why.
- Added `bench-models/qwen4-engine-upgrade.sh` to compare a new Strata release with the live one.
- Added `maintenance/check-secrets.py`, a pre-commit hook in `.githooks/` and a CI step.
- Moved speeds out of `AGENTS.md` and `llama-swap.yaml` to the model pages; old text is in `docs/serving-tiers.md`. Added `docs/gemma-4-26b-internal.md`.

### Changed (NemoChonk CPU/PCIe miss split, 2026-12-22)

- `nemochonk-95b-a7b` now computes half of its missing experts on the CPU (4 threads) while PCIe copies the rest: about 24% faster writing on short prompts, less at 20K and beyond. The CPU math is approximate; KLD 0.0033 against 0.0030 without it, limit 0.013. Off for the image profile. `NEMOCHONK_CPU_SPLIT=0` turns it off.
- Moved the engine to `5355c51`: the CPU threads now sleep while the model is idle (0.01 cores instead of 4).
- Tested and not adopted: tlwu's DFlash 2 drafter (no gain on top of the split) and chonk.cpp v2.1.0 (same text, not faster). Results: `logs/results/nemochonk-dflash2-20261222/`.
- Added the `chonk-refresh` skill, and removed speeds from the NemoChonk entries in `llama-swap.yaml`.

### Fixed (Local transcription restored on `/mnt/media`, 2026-12-22)

- Reinstalled `cohere-transcribe-2.0` and `nemotron-3.5-transcribe`, deleted by mistake in the 2026-12-18 disk cleanup, under `/mnt/media/models/asr/{cohere,nemotron}`. The installers, server defaults and `llama-swap.yaml` use the new paths (`COHERE_ROOT` / `NEMOTRON_ROOT` override the install location).
- `maintenance/cohere-asr-server.py` now sets `use_kernels=False`. Current `transformers` otherwise fetches Hub kernels at startup and the server exits when the publisher cannot be verified.

### Fixed (TUI request log error, 2026-12-22)

- The Overview request log now says when it cannot connect to `llama-swap` and when a request timed out, with the address, instead of "llama-swap metrics request failed" for both.

### Added (Muse Glimmer 1.5 30B, 2026-12-22)

- Added the optional `muse-glimmer-1.5-30b` profile: dense 30B, GSQ-RCO IQ3_XXS, text only, 64k context, not preloaded. It runs on `strata-glimmer` 0.1.90 with an 887 MiB DFlash 2 drafter and q4_1 KV: 51 to 84 t/s on short prompts and 35 to 43 t/s at 53k tokens, against 34 to 37 on `llama.cpp`. Reading a 53k prompt takes 54 s against 48 s.
- Raised its prefill chunk from 512 to 1,024 tokens: a 53k prompt now reads in 48 s instead of 54 s, level with `llama.cpp`. The quality gate passed again (KLD 0.0062 and 0.0072).
- Added `docs/muse-glimmer-1-5-30b-internal.md`.
- Passed the quality gate against `llama.cpp` f16 KV: next-token accuracy within noise, KLD 0.0066 (1k chunks) and 0.0079 (6k), top-1 96.7% and 95.7% (`logs/results/muse-glimmer-kld-20261222/`). Speed comparison: `logs/results/muse-glimmer-20261222/`.

### Changed (NemoChonk chat parser and plain-text input, 2026-12-22)

- Moved both NemoChonk profiles to `megachonk-v21-p0` (`e9ecaac`) with `LLAMA_NEMOCHONK_PARSER=1` and `--no-chat-input-special`. Fixes `tool_choice: none` and tools combined with a JSON schema, and keeps control text in user messages and tool results as plain text. KLD is identical and speed matches the previous build at equal pinned layers (`docs/nemochonk/V21-20261221.md`).

### Changed (NemoChonk single-bank streaming prefill, 2026-12-22)

- Set `LLAMA_MOE_PREFILL_STAGE_OVERLAP=1` in `maintenance/nemochonk-chonk-serve.sh` for the text and vision profiles. Streaming prefill had always fallen back at 128K for lack of cache slots. Prefill is 23 to 29% faster at pp4k to pp41k with flat decode and identical KLD (`docs/nemochonk/V21-20261221.md`).

### Changed (NemoChonk main & vision upgraded to MegaChonk v2.0 `b6a31fc` · `-ub 2048` 128K + GPU `--mmproj-on-demand`, 2026-12-21)

- Upgraded `vendor/llama.cpp-chonk` to **MegaChonk v2.0** (`carteakey/megachonk @ megachonk-v20-ada`, tag `v2.0.0-ada`, commit `b6a31fc`; pre-upgrade backup in `.local/backups/llama.cpp-chonk-v1-20261221-*/`): `V3sr/chonk.cpp v2.0.0` (`2f2ac13` on `ggml-org/llama.cpp 80ca635e`) + `#35176` sparse attention (`V3sr/chonk.cpp#14`) + B1-fixed RAM-safe partial `CUDA_Host` MoE pinning (`V3sr/chonk.cpp#15`) + mixed-group `PREFILL_STREAM=1` + `V3sr/chonk.cpp#13` `--mmproj-on-demand` (with our `#35356` VRAM-fit fix `18bb55f`) + CUDA cherry-picks `#35314/#33995/#34667/#35356/#35301`.
- Promoted `nemochonk-95b-a7b` to **128K `-ub 2048` (`--moe-cache-fit -fitt 512`, `BORROW=0`)** with automatic B1-fixed partial `CUDA_Host` pinning (`NEMOCHONK_PIN_MIN_MIB=55000`, `6,144 MiB` free-RAM reserve, direct I/O off): **`29.3 s`** startup, **`671.8 t/s`** `pp4096`, **`791.5 t/s`** `pp16k` (`2.4x` faster than `-ub 512`'s `324-333 t/s`), **`42.33 t/s`** steady decode (`44.25 t/s` peak), `11,605 MiB` peak VRAM, zero swap. Mandatory 4,088-pos KLD gate passed identically to 6 decimals in full-pin and `24/28` partial-pin: **`0.002763 ± 0.000109`** / **`98.043 ± 0.217%`** top-1 vs `llama.cpp` f16 (beating stock `v2.0.0`'s `0.002872` / `97.896%`). Receipt: `logs/results/megachonk-v20-20261221/`.
- Promoted `nemochonk-95b-a7b-vision` to **128K `-ub 2048` + GPU `--mmproj-on-demand` (`--moe-cache-fit -fitt 768`)** with `9,444 MiB` free-RAM reserve (`6,144 + 3,300` for host `mmproj`). Skipping resident `mmproj` VRAM reservation in `--moe-cache-fit` when `--mmproj-on-demand` is active recovered `~930` MoE slots (`171 -> 1,101` slots), cutting 512x512 PNG vision encode from `~50 s` (CPU) to **`2.18 s`** on GPU with **`39.55 t/s`** warm decode, `11,383 MiB` peak VRAM, `7,522 MiB` min free RAM, and zero swap.
- Closed both `docs/nemochonk/IMPLEMENTATION-GAPS-20261221.md` engineering items: flipped `LLAMA_MOE_CACHE_BORROW` default to `0` (`+0.70 t/s` / `+1.7%` at 128K did not justify holding open upstream Issue #9 risk) and proved the `24` vs `26` essay hash diff was a harmless near-tie FP rounding flip at token #100 (`' di'` `0.1633` vs `' dial'` `0.1601`; receipt `logs/results/nemochonk-borrow-div-20261221/`).
- Opened three upstream PRs on `V3sr/chonk.cpp`: `#14` (sparse-attention `#35176` backport), `#15` (B1-fixed RAM-safe partial `CUDA_Host` MoE pinning), and `#16` (community RTX 4070 12 GB `v2.0` + MegaChonk benchmarks).

### Changed (NemoChonk main and vision promoted to 128K on MegaChonk `76a8362`, 2026-12-21)

- Advanced the clean `vendor/llama.cpp-chonk` tree to `carteakey/megachonk@76a83626ab2398bd6254b1deda8966ebfb08fe6c`, adding the PR `#35176` `indexer_top_k` / `n_kv_max` sparse-attention fix to the prior stack (ten functional commits plus the `fc700c9` documentation commit). Promoted `nemochonk-95b-a7b` to `-c 131072 -b 4096 -ub 512 --cache-ram 0` with forced partial 24/28 CUDA_Host pinning and direct I/O off. The 4,094-position gate passed with KLD `0.002889 ± 0.000155` and Same top p `98.290 ± 0.203%`, identical to control; isolated 129,999-token retrieval measured `323.7 t/s` prefill / `39.5 t/s` decode with `10,266 MiB` minimum RAM. Receipt: `logs/results/nemochonk-kld-20261221-megachonk-128k/`.
- Promoted `nemochonk-95b-a7b-vision` to the same 128K shape with the CPU BF16 mmproj, `--no-mmproj-offload`, and a 9,444 MiB reserve (6,144 MiB base + 3,300 MiB mmproj). Isolated 129,992-token retrieval at 98.06% returned exact `ORBIT-5529` at `314.26 / 36.08 t/s` prefill/decode, `11,357 MiB` peak VRAM, `9,210 MiB` minimum RAM, and zero scoped swap. Live 21,999-token retrieval also returned exact `ORBIT-5529` at `310.69 / 43.74 t/s`; isolated and live image tests both returned exact `ZEBRA-7241` text on red. Receipt: `logs/results/nemochonk-vision-128k-20261221/`.
- Regenerated dashboard metadata and preserved repo/deployed YAML snapshots before the vision edit. Serving config, local-path, dashboard, and all serve-schema checks passed. The previous 6K recipes remain faster for short prompts; these profiles trade that speed for long-context reach, and 256K+ remains unqualified.
- Restarted `llama-swap.service` after the isolated tests and restored `nemochonk-95b-a7b` after live vision verification. Final router health is `OK`, the unit is `active`, main smoke returned `content: OK`, and journal evidence confirms 131,072 context with 24/24 pinned layers.

### Changed (NemoChonk 95B-A7B promoted to MegaChonk `fc700c9`, 2026-12-21)

- Promoted **MegaChonk** (`carteakey/megachonk @ megachonk-ada`, commit `fc700c9`) into `vendor/llama.cpp-chonk` for `nemochonk-95b-a7b` (aliases `nemochonk`, `nemochonk-chonk`, `megachonk`), launched via `maintenance/nemochonk-chonk-serve.sh` (`NEMOCHONK_PIN_MIN_MIB=52000`; pre-promotion backup in `.local/backups/llama.cpp-chonk-pre-megachonk-20261221-*/`).
- Stack (`V3sr/chonk.cpp v1.2.2` base `b16e589` + 9 functional commits): 7 upstream `ggml-org/llama.cpp` cherry-picks (`#35314`, `#34768`, `#33995`, `#34667`, `#35206`, `#35356`, `#35301`), RAM-safe partial `CUDA_Host` MoE layer pinning (`LLAMA_MOE_PIN_RESERVE_MIB=6144`, split-group `in_graph=1`), and `LLAMA_MOE_CACHE_BORROW=1` split-graph override (`19+9` = `2,075` slots) plus `sched_graph_realloc` wipe fix (`15` fills vs `62`).
- Clean-RAM benchmark (`MemAvailable >= 54 GiB`, `ardia=0`, `MemorySwapMax=0`, `swap_peak=0`): **`27.8 s`** boot (`-29%` vs `39.2 s`), **`49.6-54.3 t/s`** short decode (`6/6` exact), **`51.59 t/s`** steady (`54.41 t/s` peak), and **`328.3 / 1,029.4 / 1,209.8 t/s`** `pp512 / pp2048 / pp4096` (`+1.0% / +24.6% / +31.8%` vs prior live). At `16/28` partial-pin (`--load-mode auto`, `LLAMA_MOE_CACHE_DIRECT_IO=0`): `19.3 s` boot, **`39.28 t/s`** steady (`43.03 t/s` peak) decode, and **`827.3 t/s`** `pp4096` leaving `26,495 MiB` (`26.5 GiB`) free RAM (vs the `8.3 t/s` `O_DIRECT` cliff).
- Mandatory 4,088-position teacher-forced KLD gate passed identically to 6 decimal places in both full-pin and `16/28` partial-pin modes (`KLD 0.002763 ± 0.000109`, `median 0.000619`, `max 0.263418`, `98.043 ± 0.217%` top-1 vs same-GGUF `llama.cpp` f16 KV; `4.7x` below the `0.013` yardstick). Receipt: `logs/results/nemochonk-kld-20261221-megachonk/`.
- Added the side-by-side MegaChonk vs Strata patch, quality, and upstream-readiness matrix to `docs/nemochonk-patch-catalog-20261221.md`.

### Changed (NemoChonk 95B-A7B promoted PR #35314 `mm-small-k`, 2026-12-21)

- Promoted `ggml-org/llama.cpp` PR #35314 (`36f1f5f94`, `mm-small-k`) into `vendor/llama.cpp-chonk` for `nemochonk-95b-a7b` and updated `llama-swap.yaml` (`51.8 t/s` steady decode, `920 t/s` `pp4096`, `KLD 0.0028 / 98.04% top-1` over 4,088 positions; pre-promotion backup in `.local/backups/chonk-pre-tinyk-20261221-095618/`).
- Controlled same-binary A/B/A on the live pinned recipe (`--load-mode none`, `q8_0` KV, `--moe-cache-mib 4608`, `MemorySwapMax=0`, drift `< 0.18%`): **`51.78 t/s`** steady decode (`+4.60%` vs `49.50 t/s`, peak `54.40 t/s`), **`919.55 t/s`** `pp4096` (`+8.08%` vs `850.83 t/s`), `pp512` `+2.97%`, `pp2048` `+7.23%`, peak VRAM `-14 MiB` (`11,441 MiB`).
- Mandatory 4,088-position teacher-forced KLD gate passed identically in pinned and auto load modes (`KLD 0.002763 ± 0.000109`, `median 0.000619`, `max 0.263418`, `98.043 ± 0.217%` top-1 vs same-GGUF `llama.cpp` f16 KV; control `0.002740 / 97.750%`, ref floor `0.000000 / 99.976%`). Receipt: `logs/results/nemochonk-kld-20261221-chonk-tinyk/`.
- Regenerated stale serve schemas for `polystrata-lean-strata` and `polystrata-lean-strata-poly`, and recorded finalized 2026-12-21 patch outcomes plus a read-only `d_slot` audit of `vendor/strata-nemochonk-ab/` in `docs/nemochonk-patch-catalog-20261221.md`.

### Added (llama-swap maintenance mode tooling, 2026-12-19)

- `maintenance/l3ms-ctl.sh` gains `maintenance status|on|off`: read-only sanitized status, confirmed stop+mask and unmask+start workflows, `--dry-run`, optional audit reasons, KillMode/listener/GPU preflights, post-stop verification, router `/health` waiting, and stop+re-mask rollback after start or health failure. Transitions and partial failures append `outcome=ok|fail` records to the gitignored `.local/maintenance/l3ms-ctl.log`; client services are not paused and failed jobs are not replayed.
- Documented the maintenance workflow and client pause/recovery contract in `docs/llama-swap-runbook.md`, linked from `README.md` and `maintenance/README.md`. Lytte job production must be paused separately; Lytte failed-job self-healing remains Lytte-side work, while Hermes, Pi, embeddings, digests, and dashboard recovery keep their documented client-side behavior.
- Added `maintenance/test_l3ms_ctl.py` with 31 mocked lifecycle tests covering dry-run, confirmation, unsafe KillMode, stop/mask/start ordering, realistic listener output and query failures, exact GPU exceptions, foreign GPU processes, start/health rollback and rollback failure, health retry, idempotent-path verification, audit outcomes, secret/argument redaction, and the existing restart command. Tests execute the real script against fake systemd/router/GPU commands and never touch live services.

### Moved (feed-filter docs out to the `rotk9` fork, 2026-12-16)

- Moved `docs/decision-cascade.md` and `docs/feed-filter-bases.md` out of this repo into the `rotk9` fork (`~/repos/rotk9`, forked from `imbue-ai/bouncer` at `ea8bd3e`), which owns the feed-filter client. This repo owns the models, not the client; the docs describe thresholds, prompt templates and browser-extension base options, so they belong beside the code they describe.
- What this repo still owns and should keep current: the four decision profiles (`liquid-d1-2b`, `vllm-d3-flash`, `cloudflare-clef-flash`, `vllm-d3-27b`), `/v1/systemone` behaviour, the Jev Decision Index numbers, and the same-scale comparison. The measurements that matter for serving are unchanged by the move: `cloudflare-clef-flash` separates entertainment bait from genuine posts at gap `+0.716` on text with `~420` input tokens and `146 ms`/post through the router, and `liquid-d1-2b` co-resides at `0 MiB` VRAM (`5.0 s/post` at 3 questions). Recorded here because the cascade thresholds (`0.70` hide / `0.25` keep) are calibrated against this box's models, so a serving-side change to any of those four profiles invalidates them.

### Changed (Qwen4-35B-A3B upgraded to Strata 0.1.81 / Control 0.1.82 + PR #9141 0-ULP Tier-1, 2026-12-15)

- Upgraded primary `qwen4-35b-a3b` and fallback/peer profiles (`qwen4-35b-a3b-q4`, `qwen4-35b-a3b-vision`, `qwen4-35b-a3b-loop`) in `llama-swap.yaml`, `vendor/strata-q4-next/`, and `vendor/strata-q4/` onto unified Strata Control `0.1.82` / `q4_lite` `0.1.81` (`0.1.78`/`0.1.77` and `0.1.74` binaries retained for rollback) and regenerated `schemas/serve/strata-q4-next-strata.json`. On `UD-Q4_K_XL` fallbacks, PR `#9141` Tier-1 expanded GPU expert slots from `2,161 -> 2,853` (`+1.35 GiB` VRAM reclaimed, `6.30 GiB` page cache evicted); all four profiles passed live `l3ms-ctl.sh smoke` checks. Added internal reference [docs/qwen4-35b-a3b-internal.md](docs/qwen4-35b-a3b-internal.md) comparing GSQ-RCO IQ vs scalar K-quants, PLE precision, and `0.1.81` Before/After receipts.
- Enabled PR `#9141` `0-ULP` Tier-1 CUDA switches (`STRATA_NATIVE_DENSE_ARENA=1`, `STRATA_CUDA_STACK_BYTES=256`, `STRATA_ROPE_TABLE_SKIP=1`, `STRATA_EVICT_VRAM_PAGE_CACHE=1`, `STRATA_HC_SOA128=1`, `STRATA_GDN_PIPE_T8=1`, `STRATA_SLOT_KV_ELASTIC=1`, plus existing `STRATA_GR_NORM_FAST=1`) while keeping `--pcie-frac 0.55`: reclaims **+655 MiB VRAM** (`6,193 -> 6,776` resident expert slots, `98.7%` hit rate) and evicts `9.20 GiB` of duplicate host page cache, yielding **+9.9% greedy / +6.2% sampled** decode across the 16-prompt A/B (`240.5 / 229.8 t/s` vs `218.9 / 216.4 t/s` `0.1.77` controls) with higher fidelity than `0.1.77` (**95.28%** top-1 vs same-GGUF `llama.cpp` f16, `1/4,088` outside top-5, **67.91%** next-token acc; `logs/results/qwen4-strata0181-20261215/`). Excluded `STRATA_NV8211=1` (`-31.6%` on Ada 12 GB) and `STRATA_PCIE_FAST_LINK=1` (`-7%` and exposed to Gen1 ASPM cold-probe drops).
- Added `bench-models/qwen4-quick-suite.py` and an optional `SUITE=` override to `bench-models/bench-qwen4-speed-ab.sh` so Qwen4 16-prompt A/B runs work standalone without `vendor/qwen4_fast`.

### Changed (Separate supported harnesses from experimental one-off scripts, 2026-12-14)

- Separated maintained `supported` workflows from historical/one-off `experimental/` investigations and retired `archive/` scripts across `bench-models/` and `maintenance/` (#56): moved 31 one-off benchmark scripts to `bench-models/experimental/`, 18 legacy builders/probes/downloaders to `maintenance/experimental/`, and 3 retired-model build/sweep scripts to `maintenance/archive/` (fixing internal checkout-root relative paths so moved scripts remain runnable).
- Added checked manifest [`maintenance/scripts-manifest.json`](maintenance/scripts-manifest.json) and enforced directory boundaries, manifest completeness, `bash -n`, `bench-env.sh` usage, and heavy-slot/router invariants on supported scripts in `maintenance/check-serving-configs.py` (covered by new `ScriptManifestTests` in `maintenance/test_serving_guardrails.py`).
- Updated `.github/workflows/rust.yml` to enforce `shellcheck -S error` across all supported `bench-models/*.sh` and `maintenance/*.sh` (`maintenance/colab/*.sh`), while syntax-checking `experimental/` and `archive/` scripts separately with `bash -n`.
- Documented the split in `bench-models/README.md`, `bench-models/experimental/README.md`, `maintenance/README.md`, `maintenance/experimental/README.md`, `maintenance/archive/README.md`, `docs/README.md`, and `docs/bench-runbook.md`, and updated doc/dashboard links (`docs/dashboard-meta.json`, `docs/generated-models.js`).

### Changed (Every heavy harness onto one heavy-job slot and one router lifecycle, 2026-12-14)

- `bench-models/bench-env.sh` gains `require_router_down` and `bench_router_restore` (#52): a full-VRAM harness stops `llama-swap.service` only when it is active, records that, and restores exactly that state from a single `EXIT` trap. The restore chains any handler the caller already installed, is idempotent, and is chained only once; a stop that fails or never takes effect refuses, clears the restore flag so `EXIT` does not start the unit, and leaves the next call free to retry. `L3MS_ROUTER_UNIT`, `L3MS_ROUTER_STOP_WAIT` and `L3MS_ROUTER_SETTLE` override the unit, the wait for the unit to go inactive and the post-stop VRAM grace.
- Every active harness that stopped the router itself now calls that helper instead of hand-rolling `trap 'systemctl --user start llama-swap.service' EXIT` or a stop-only block: `bench-qwen4-speed-ab.sh`, `bench-llama-qwen4-fallback.sh`, `bench-qwen4-dflash2-direct.sh`, `inkling-quality.sh`, `inkling-quality-run.sh`, `bench-inkling-bisect.sh`, `bench-inkling-main-confirm.sh`, `bench-inkling-main-rollbacks.sh`, `bench-lean-v2-ab.sh`, `bench-polystrata-main-ab.sh`, `bench-sanity-5200.sh`, `run-strata-tuning-dark.sh`, and the `ik`/PR-28243/plain `llama.cpp` comparison harnesses. `bench-qwen4-speed-ab.sh`, `inkling-quality.sh`, `bench-llama-qwen4-fallback.sh`, `bench-qwen4-dflash2-direct.sh` and the `llama.cpp` comparison harnesses take `require_heavy_slot` per arm or chunk, so the last ad-hoc `awk '/MemAvailable/'` loop and every ungated heavy arm are gone. `FORCE=1` still means "run with the router up" where it did before.
- `bench-models/test-heavy-slot.sh` covers the router helper with a mocked `systemctl` (stop only when active, prior inactive state preserved, one stop and one start per run, a failed stop refuses and is retried rather than silently skipped, a stop that never takes effect does not start the unit, explicit restore is not repeated, an existing `EXIT` handler still runs, a spawned arm leaves the stopped unit alone) and scans the supported harnesses for a re-introduced own gate or an `EXIT` trap installed after `require_router_down`; `.github/workflows/rust.yml` now runs it and shellchecks `bench-env.sh` and the self-test.
### Changed (llama.cpp b13300 refresh, graph-opt cleanup & decision-lane unification, 2026-12-14)

- Promoted `vendor/llama.cpp-master` from `b13148` (`3a4d30417`) to `b13300` (`f5b4584c7`), rebuilt `llama-server` and `llama-bench`, and regenerated `schemas/serve/llama.cpp.json` and `schemas/serve/llama.cpp-master.json`.
- Removed `GGML_CUDA_GRAPH_OPT=1` from `gemma-4-26b-qat`, `qwen38-flash-next`, `qwen38-flash-next-exp`, `qwen38-flash-next-vision` in `llama-swap.yaml` and `bench-models/bench-qwen38-gold-ab.sh` after bracketed A/B (`logs/results/graphopt-ab-20261214.jsonl`) showed unsetting it unlocks `#34122` (`RMS_NORM*w -> q8_1` scratch fusion) with parity/gains (`gemma-4-26b-qat`: `+1.18%` greedy / `+4.35%` sampled; `qwen38-flash-next`: `20.04` vs `18.70` greedy); kept `GGML_CUDA_GRAPH_OPT=1` on `gemma-4-26b-qat-mtp` (`-2.62%` greedy vs `+3.45%` sampled).
- Unified `vllm-d3-flash` and `cloudflare-clef-flash` onto `llama_master_server` (`b13300`), verified live `POST /v1/systemone` text and image responses (`vllm-d3-flash`: `161.8 ms` text / `253.8 ms` image; `cloudflare-clef-flash`: `144.8 ms` text / `167.9 ms` image), retired `vendor/llama.cpp-d3` and `schemas/serve/llama.cpp-d3.json`, and updated `docs/decision-models.md`, `decision-runtimes.json`, `docs/README.md`, and `AGENTS.md` (including `clef-2` and `Nemotron 3.5 Decision 8B` header/leaderboard evaluations).

### Added (Cohere Transcribe 2.0 ASR under llama-swap, 2026-12-11)

- Added `maintenance/install-cohere-transcribe.sh`, `maintenance/cohere-asr-server.py`, and the `cohere-transcribe-2.0` entry (`unlisted: true`, `ttl: 300`) in `llama-swap.yaml`, serving 2B bf16 Cohere Transcribe 2.0 on CUDA with CPU `speech.cpp` (`silero-vad` + `nemotron-3-diarization`) speaker diarization and exclusive GPU swapping alongside `nemotron-3.5-transcribe` and local LLMs.
- Documented installation, server behavior, verification, and language coverage in `docs/cohere-transcribe.md` and `docs/README.md`.

### Added (Shared heavy-job slot gate, 2026-12-11)

- `bench-models/bench-env.sh` gains `require_heavy_slot` (#42): one shared gate so only one heavy bench/KLD job runs at a time. It takes an exclusive `flock` on `${L3MS_HEAVY_LOCK:-/tmp/l3ms-heavy-job.lock}` (held until the caller exits), waits for `MemAvailable >= MIN_AVAIL_MIB` (default 12000) then refuses, and refuses while a non-L3MS compute process holds the GPU (`nvidia-smi --query-compute-apps`; desktop compositors and L3MS engine names/repo-owned processes are allowed, `L3MS_GPU_ALLOW`/`L3MS_GPU_IGNORE`/`L3MS_SKIP_GPU_CHECK` override). `qwen4-strata-kld.sh`, `bench-qwen38-gold-ab.sh` and `bench-strata-tuning-ab.sh` now use it instead of their ad-hoc memory gates; `bench-models/test-heavy-slot.sh` self-tests the gate with a mocked `nvidia-smi` (12 cases, no live services touched).

### Added (Chat usability overhaul, 2026-12-11)

- Chat composer is now a multiline editor (`ChatComposer`): submission history with draft preservation, word and line editing (`Ctrl+W`/`Ctrl+U`/`Ctrl+K`), `Shift+Enter` or `Ctrl+J` for a newline, and bracketed paste that inserts without sending. Slash commands run from the composer (`/model`, `/think`, `/temp`, `/max`, `/sys`, `/clear`, `/new`, `/save`, `/sessions`, `/prompts`, `/connect`, `/detect`, `/overview`, `/models`, `/jobs`, `/help`) with Tab completion while typing the command.
- `Ctrl+M` opens a fuzzy model picker modal (ranked by query, loaded state and current model; `Ctrl+L` loads the highlighted model, `Ctrl+R` refreshes, `Ctrl+U` clears the query) instead of cycling models.
- Replies stream reasoning and content separately: `<think>` blocks show as collapsible thought blocks (`v` to toggle) with per-turn model, tok/s and elapsed badges, Markdown rendering, and live TTFT and token counts while waiting. Loaded sessions split stored `<think>` blocks into the same per-turn reasoning display.

### Changed (Qwen4-35B-A3B primary promoted to GSQ-RCO-IQ3_XXS + DFlash 2, 2026-12-11)

- Promoted `strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json` (`vendor/strata-q4-next`, Strata `0.1.78` control + `0.1.77` `q4_lite` engine) as the primary `qwen4-35b-a3b` tier in `llama-swap.yaml`: `ISTA-DASLab/GSQ-RCO-IQ3_XXS` + `Q8_0` PLE + DFlash 2 (`--spec 6 --draft-conf 0.35 --draft-tap block-input`), 256k elastic `k8v4` KV, and `--pcie-frac 0.55`. Reaches **218.2 t/s** sampled (**240.0 t/s** greedy) on the 16-prompt A/B suite (`logs/results/qwen4-speed-20261211/`), up from `117.8 / 122.1 t/s` on the previous `UD-Q4_K_XL` + MTP setup, with **95.25%** top-1 agreement against same-GGUF `llama.cpp` f16 KV and next-token accuracy within binomial SE (`67.59%` vs `68.05%` / `67.96%` `UD-Q4_K_XL`, `logs/results/qwen4-iq3xxs-kld-20261211/`).
- Preserved the previous `UD-Q4_K_XL` + MTP Strata `0.1.74` config as unlisted fallback `qwen4-35b-a3b-q4` (`qwen4-q4`).

### Changed (YuE2 standalone path retired, 2026-12-10)

- YuE2 now runs only through ComfyUI's native YuE2 nodes. The `yue2-music` profile is marked `unverified` (no weights installed; #23). Removed the standalone runtime: `maintenance/setup-yue2.sh`, `media-models/yue2_runner.py` and its test, the `install-yue` command in `setup-media-runtimes.sh`, and the YuE2 step in `download-media-stack.sh`. `generate-yue2.sh` now prints the ComfyUI route and exits, because every media profile must declare a script. `docs/yue2-setup.md` keeps the model notes. ACE-Step 1.5 and HeartMuLa cover local music.

## [1.2.0] - 2026-12-10

### Changed (polystrata-lean re-sliced onto upstream main, 2026-12-10)

- **`polystrata-lean` now cuts from upstream PolyStrata main** (`3649b66fa`, `v0.2.20-poly.12+73`) plus the PLE-shard/ASPM and `STRATA_FORCE_BLOCK_DRAFT` patches and a fresh Metal/SYCL prune (#20). Inkling 2 Mini decodes **105.7 -> 113.0 t/s** (+7%) with prefill up 1-2%; Qwen3.8 plat is even. Both Inkling configs set `STRATA_POLY_ASYNC_RETURN=0`, main's one default that costs prefill on the 4070. Quality checked with full-vocab teacher-forced logits: 97.5% top-1 against the old cut, next-token accuracy within noise (`logs/results/inkling-quality-20261210/`). The old cut is tagged `polystrata-lean-poly6` with its binaries in `build-poly6/`.
- New harnesses: `bench-inkling-bisect.sh`, `bench-inkling-main-rollbacks.sh`, `bench-inkling-main-confirm.sh`, `bench-lean-v2-ab.sh`, and `inkling-quality{.sh,-run.sh,.py}` (`poly_logits_dump` rows, KL over the full vocab). `bench-strata-tuning-ab.sh` gains `c:<arm>` arms on a third binary (`ENGINE_C`) and shortens long arm labels in file names.

### Changed (repo hygiene & mirror reconciliation, 2026-12-10)

- `.gitignore` now covers agent-local stubs (`.aws/`, `.cursor/`, `.muse/`, `.sl/`, `.hg/`, `.husky/`, `.gemini`, `.eden/`, `.claude/settings.json`, `.envrc`, `.mcp.json`), loose root images (`/*.jpg`, `/*.png`; none tracked at root), and future large log binaries (`logs/**/*.bin`, `logs/**/*.png`). Already-tracked log evidence stays tracked; policy in `logs/README.md`.
- CI gains a ShellCheck error gate for `maintenance/**/*.sh` only (`shellcheck -S error`); `bench-models/` stays ungated. `maintenance/llama-sweep.sh` gained its missing shebang (the gate's first catch).
- `ARCHITECTURE.md` sources of truth now name GitHub Issues on `carteakey/l3ms` as authoritative (Linear retired 2026-11-07).
- Closed #13, #17, #18 on GitHub with the dated TODO evidence and dropped their TODO lines. Restored the missing `1.0.0` and `0.8.0` changelog headers so versions read 1.1.0, 1.0.0, 0.8.0, 0.7.0 (#29).
- `src/app.rs` split by mechanical moves (16,337 to about 12,750 lines, no behaviour change): direct-native predicates into `control::direct_run`, task form editor into `control::task_form`, tuning-agent spawn into `commands`, and script, download, chat, serve-config and direct-run method clusters into `src/app/*.rs`.
- Legacy Python exit checklist (`docs/migration/legacy-python-exit.md`, #26); stray `sortling.py` archived to `_archive/` (the `~/repos/sortling` copy is newer).
- Home disk-pressure report (`docs/incidents/2026-12-10-home-disk-pressure.md`): 44.4 GiB of low-risk reclaim identified, nothing deleted.

### Added (Model view build & quality rows, 2026-12-09)

- Model view `build` row: the engine checkout's `git describe`, commit date and commits behind its upstream ref (with the last fetch's age; `BUILD.json` version for bundles). Read on refresh, never fetched.
- Model view `quality` row: the newest teacher-forced top-1 for the profile from `logs/results/*/kld.jsonl`, always shown with its reference and noise floor. `qwen4-strata-kld.sh` takes `PROFILE=`/`FLOOR=` to write such rows.
- Bench history gains a `BUILD` column: llama.cpp's build number (`b13119-29-g…` reads `b13148`), else a short commit, preferring the row's `engine_build` (#46).
- Bench history also reads the paired A/B rows in `logs/results/*.jsonl` (steady decode, pp2k mean); an arm joins a profile's history only when it names it with `"profile"`, which also lets Strata profiles (no `-m` in the yaml) show runs at all (#40). `bench-qwen38-refresh-probe.py` writes `profile`/`engine_build`; `bench_engine_build` in `bench-env.sh` fills them.
- Wrapped Model view facts hang under the value instead of the label column (`widgets::fact_wrapped`, #47).
- Bench results: a `.json` file is read as one document (object or array of rows), not line by line; the pretty-printed sweep files had produced 1,378 bogus "invalid JSON" issues.
- `bench-strata-tuning-ab.sh`: `env:STRATA_X=1,...` arms, `b:<arm>` arms on a second binary (`ENGINE_B`), and a per-arm `MemAvailable` gate. `bench-polystrata-main-ab.sh` pairs served `polystrata-lean` against upstream PolyStrata main.

### Changed (llama.cpp b13148 refresh & Strata quality check, 2026-12-09)

- **llama.cpp gold tree `b13043` -> `b13148` (`3a4d30417`)**, staged in `vendor/llama.cpp-master-next` and A/B'd on the served command lines (governor `performance`, interleaved old/new/old/new): `qwen38-flash-next` **23.2 -> 24.2 t/s** (+4.4%, spreads 0.3), `qwen4-35b-a3b-llama` **80.1 -> 83.7 t/s** greedy (+4.4%), sampled prose and prefill flat, same VRAM, needle passes. Smoke-tested through the router: `qwen4-35b-a3b-llama`, `qwen38-flash-next`, `embeddinggemma-2` (768-dim). `vendor/llama.cpp` (Gemma 4) stays on `b13043`. New `bench-models/bench-qwen38-gold-ab.sh` (memory-gated).
- **Strata 0.1.74 preserves Qwen4-35B-A3B within its structural gap:** 94.3% top-1 agreement with llama.cpp f16 on the same `UD-Q4_K_XL` and token ids (noise floor 99.7%, llama.cpp q8_0 KV 95.3%), next-token accuracy 67.8% vs 68.0%, and no served switch (`k8v4`, `GR_NORM_FAST`, prefill CPU share, `ADAPT_FETCH`, the 17 Ada switches) moves it outside noise. For scale, Unsloth puts `UD-Q4_K_XL` itself at 93.2% top-1 vs BF16. Harness: `bench-models/qwen4-strata-kld.sh` / `qwen4-strata-kld.py` (`--spec-follow` teacher forcing + `--window-hashes`, since the native pack has no logits dump); results in `logs/results/qwen4-kld-20261209/`.

### Changed (Construct theme & UI pass, 2026-12-09)

- **Construct theme:** near-black surface with `#00FF41` phosphor, digital rain (half-width katakana, deterministic per tick) in unused Overview, hero and Model-view space, a scanline across the wordmark, and a decode effect on the status line when the router state changes. Rain beside data on the Overview is faint and sparse, and all rain holds still while a model reads or generates. `L3MS_RAIN=off` disables the rain; `L3MS_RAIN=ascii` avoids katakana.
- **Overview:** the router state shows as one bracketed label (`[● Serving]`) instead of a full row of states; VRAM is a tile again (with the prompt-cache share folded into Speed); a 401/403 from the router reads as `[✕ Key rejected]` with a pointer to `LLAMA_SWAP_API_KEY`; blank tiles drop while the router is down; PCIe below full speed turns red only while the GPU is working; request token counts use `25.8k` like the totals; the busy status line keeps its `…` beside the spinner; `?` help is in the key hints.
- **Two-press actions** (`L×2` load, `D×2` delete and purge, `R×2` reload) show an amber `D again` badge in the message line, and Help lists them.
- **Chat** shows streaming once, in the conversation heading, with live tok/s. **Model view** adds a `fit` line (fits in VRAM, or how much streams from RAM/NVMe) and a bench trend with the best run.

### Fixed (config trash, 2026-12-09)

- Deleting a model config no longer wipes the trash when `.local/deleted-configs.json` is unreadable; the delete stops instead.
- Purging a trash entry takes two presses of `D`, like deleting.
- Deleting a model no longer leaves its trailing indented comments behind, where they joined the previous entry's `cmd: |` block.
- Undelete updates the trash before writing `llama-swap.yaml` and rolls both back on failure, so a restored entry cannot stay listed; a failed purge keeps its row.

### Changed (TUI polish & Chat kit migration, 2026-12-07)

- **Overview streamlined to a 2×4 tile grid** (`Speed`, `Cache`, `GPU load`, `GPU temp`, `Power`, `PCIe`, `CPU`, `Disk read`); VRAM now lives once in `Memory and disk` with free MiB shown, reclaiming five rows for `Recent requests`. Overview and Jobs now support toolbar shortcuts (`R`, `b`, `t`, `d`) and `r` refresh, with key hints pinned at the bottom of Overview.
- **Chat migrated onto the borderless widget kit (`src/ui/chat.rs`)** with a `state_strip` connection header, compact settings bar, full-history conversation stream with auto-scroll and `PgUp`/`PgDn`/`End` scrollback, inline endpoint/system-prompt editing, and accurate cursor tracking.
- **Models & Jobs polish:** Models shows a horizontal rule between the table and detail pane, keeps `/` filtering inline on the full-width Models header, and labels `ttl: 0` accurately as `"never unloads"`. Jobs rendering moved to `src/ui/jobs.rs` with a rule separating the jobs table from the activity log.
- **Unified modals & live status bar:** Command Palette, Help, Serve-Config Editor, Chat Sessions/Prompts, Script Snapshots, and Quit Confirmation now share rounded borders (`widgets::modal_block`), `CommandId::Tune` (`t`) is enabled in the toolbar and palette, `draw_chat_sessions` uses `theme::title()` instead of a raw `.yellow()` call (enforced by `colours_are_only_chosen_in_the_theme`), and the status bar renders live `tok/s` beside the resident model with level-colored VRAM/RAM gauges.
- **Modal surface, Herdr tuning launch & config delete/undelete:** Fixed `theme::block()` and `widgets::modal_block_styled` to repaint `theme::surface()` after `Clear` so modals keep the dark surface and full-width selection highlights; fixed `spawn_tuning_agent` to launch `herdr agent start` then deliver the brief with `herdr agent prompt` so it no longer times out waiting for an interactive prompt; and added two-press `D` delete (backed up to `.local/backups/` and checked via `check-serving-configs.py`) and `u` trash modal to undelete or purge deleted `llama-swap.yaml` model entries.
- **Media quant/size resolution, L3MS ASCII art & Chat loading icons:** Extended `CatalogProfile`, `quant_of`, `swap_yaml::disk_size` (directory bundles), and `resolve_media_serve_files` (ComfyUI workflows, `audiocpp-*.json`, and `~/models/media` bundles) so media and decision profiles show quantization (`INT8`, `Q8_0`, `Q4_K_M`) and on-disk bundle sizes; added `src/ui/brand.rs` with the 3-line L3MS wordmark, animated signal waveform on the Overview hero header, empty-state Chat emblem, and braille loading/thinking/streaming spinners across Chat and `Chat sessions`.

### Added (serve-config editor, 2026-12-07)

- **`e` on a Models row opens the serve-config editor**: the model's llama.cpp flags from its `llama-swap.yaml` `cmd` block, or its Strata JSON `args` and `STRATA_*` env, grouped as in `schemas/serve/overlay.json`. Enter opens a dropdown of the build's allowed values (or the overlay's suggestions plus a custom value) ending with the engine default; toggles flip in place; `i` types a value, `x` removes a setting, `u` undoes one. The side panel shows aliases, the engine default, help, the overlay note and the tuning matrix's verdict for that setting.
- **Saving shows the diff first**, then backs the file up to `.local/backups/`, writes it, and runs `check-serving-configs.py --local-paths`; a failed check puts the old file back. It refuses to save if the file changed on disk since it was opened. After a save, `a` restarts llama-swap and smoke-tests the model with a 64-token request (both through `l3ms-ctl.sh`), and `u` restores the backup.

### Added (serve-config schemas, 2026-12-07)

- **Every engine build now describes its own flags.** `maintenance/gen-serve-schema.py` runs `--help` on each `llama-server` and Strata engine that `llama-swap.yaml` serves with and writes `schemas/serve/<build>.json`: flags, aliases, `--no-` negations, type, allowed values (including `--load-mode`'s bullet list), default, env name and help, stamped with the binary and git rev. Strata leaves some parsed flags out of `--help` (`--pcie-frac`, `--expert-cache` on `strata-q4`), so the generator also reads flag names from the binary and marks them `documented: false`. `--check` reports stale schemas after a rebuild.
- **A curated overlay, `schemas/serve/overlay.json`,** picks the settings the config editor shows, with groups, labels, suggested values, AGENTS.md notes and the `STRATA_*` switches from the tuning matrix (about 1,300 exist in the source; only measured ones are listed).
- **`check-serving-configs.py` now checks flags against the schemas**: a flag the build does not parse (`--ctx-szie`), or a value outside its allowed list (`-ctk q9_0`, `--kv q9`, `STRATA_HC_Q8=2`), fails the check. Builds without a schema are skipped. All current entries pass.
- **The TUI's serve-config core loads these schemas** instead of hardcoded lists, and knows per build which settings exist (`--moe-cache-mib` is missing from `llama.cpp-exp-stack-v2`; `--window`/`--lookup` are `strata-poly` only).

### Changed (Qwen4-35B-A3B tuning, Loop add-on tier, fallback fix & eval harness, 2026-12-04)

- **`qwen4-35b-a3b` now serves `--spec 3` (was 5) and `min_p 0.0` (was 0.05, the official Qwen4 value).** Interleaved A/B (`logs/results/qwen4-spec-loop-ab-*.log`, new opt-in sampled prose probes at temperature 1.0): `--spec 3` **118.9 / 110.5 t/s** greedy code / sampled prose vs `--spec 5` 117.1 / 107.5, draft acceptance 77% vs 72%.
- **Added unlisted `qwen4-35b-a3b-loop` (`qwen4-loop`)**: Strata 0.2.26's 147 MB Loop adapter (2-pass recurrent depth) with MTP kept on, **80.6 / 74.8 t/s** (Strata's own Loop mode turns MTP off: 65.2 / 64.9; 3 passes: 61.3 / 56.9). The server silently strips Loop flags unless `model_name` is exactly `qwen4-35b-a3b-ud-q4_k_xl` (`strata_control/qwen4_family.build_of_model_name`).
- **Fixed `qwen4-35b-a3b-llama`, which could not load:** this llama.cpp build aborts `--fit` when `-ngl` (or any `-ot`) is set and then OOMs on a 22.7 GB allocation. Dropped `-ngl 99`, added MTP depth 2: **56.4 t/s** code / 49.5 sampled (depth 3: 51.1 / 40.2). `bench-models/bench-llama-qwen4-fallback.sh`.
- **Added `maintenance/eval/l3ms_eval.py`**: n-sample, resumable quality evals through `llama-swap` (multi-turn fake Home Assistant + shell graded on final state and safety, prose gates + blind review page, headless-browser game grading, 32k/128k needle). `bench-strata-tuning-ab.sh` gained `spec3`/`spec4`/`loop*` arms plus `--drop:` and `--cfg:` overlays.

## [1.1.0] - 2026-12-07

### Changed (TUI Overview dashboard, 2026-12-06)

- **Models is a table.** Every profile is one row: state dot, id, lane, engine, quantization, size on disk, context, source (publisher folder or Strata pack) and bench tok/s, with the selected model's facts and bench history below. Strata entries are read through their JSON config (`--native`, `--max-context`), so their weights and context show too. Enter opens Chat for chat models; `/` filters, `g`/`G` jump, `L`/`U` load and unload, and the sidebar no longer shows unless Tab asks for it.
- **Cache on the Overview.** A Cache tile shows the share of prompt tokens served from cache. For Strata it also shows the expert-cache hit rate and draft acceptance, read from the server's own `GET /metrics` on `:8089` (the feed its web Monitor uses; never through the router, so it cannot start a load). For llama.cpp it is computed from the router's request log. The header shows "generating N tok/s" or "reading prompt" while Strata is busy, and the requests table's CACHE column is now a percentage.
- **`A` on a language model opens a tuning agent.** It creates a herdr tab in the repo and starts Claude Code there, briefed to tune that model with `strata-tuning` (Strata) or `inference-optimisation` (llama.cpp), check the tuning matrix first, gate on the CPU power state, and report a verdict table. It does not edit `llama-swap.yaml` or engine configs until you approve a winner.
- **The TUI now opens on an Overview dashboard (F1 / Alt+1), which replaces the System view.** It shows router state (Idle, Loading, Serving, Offline), eight stat tiles with meters or sparklines (speed, GPU load, VRAM, GPU temp, power vs limit, PCIe link, CPU and governor, server disk read), memory and disk bars, and a recent-requests table (prompt, cached, output, PP/S, TOK/S, draft acceptance, duration). The requests come from llama-swap's `/api/metrics/activity` and `/api/metrics/stats`; these are plain reads that never route to a model, and they are polled only while the Overview is on screen. The Overview uses the full width; Tab brings the model list over it.
- **One visual language, written down and enforced.** `docs/tui-design-language.md` holds the principles, tokens, widget rules and a dated decision log. `src/ui/widgets.rs` is the shared kit (state strip, section, fact, meter, sparkline, bar, stat tile, borderless table, key hints); the Overview, Model and Jobs views are built from it. Golden text renders in `tests/golden/` catch visual drift (`UPDATE_GOLDEN=1 cargo test golden` after an intended change), and a lint test keeps colour choices inside `theme.rs`.
- **Four views instead of nine: Overview, Models, Chat, Jobs** (keys `1`–`4`, also F1–F4 / Alt+1–4; bare digits work whenever no text field has the keyboard, since terminals often swallow F-keys). Bench, Download, Model files and Maintenance are now utility screens opened from the toolbar, a model row or Ctrl+P, shown as a `› Bench` crumb and left with Esc. The activity log moved into Jobs (`C` clears it). The model list sits beside the Models view only; Tab brings it over the others.
- **Fixed language models showing as "engines".** Every model on the fixed port 8089 declares `proxy:`, so gemma, inkling, qwen and others were grouped as media engines with almost no facts. Engines are now only what media profiles route to (ComfyUI, audio.cpp, ACE-Step, kokoro). The Model view also no longer cuts off facts when a long description wraps.
- **The Speed tile counts only the resident model's requests** (or the last model that answered, when idle) and shows the median; it no longer averages across models. Sparklines with one sample show a meter instead of an empty line, and Disk read says `measuring…` until its second reading.
- **Media profiles with their own router entry (co-resident `kokoro-82m`) show their own state** in the sidebar and Model view, not their engine's.
- **Fixed GPU temperature reading 0 °C:** current drivers report a fractional value (`48.52`). The SSD-spill reading now also finds Strata servers (`strata-host`), not just `llama-server`.

### Changed (PolyStrata Lean Consolidation, Multi-Piece KV OOM Fix PR #373 & Qwen3.8 0.1.66 Upgrade, 2026-11-28)

- **Fixed `no VRAM for the attention cache (2 MiB more)` on multi-piece cold prompts in `strata-poly` and submitted upstream [PolyStrata PR #373](https://github.com/simplexai-labs/PolyStrata/pull/373).**
  Root cause: switching away from a 201K Inkling conversation with images evicted its live KV; cold replay split the prompt around images into separate `read()` / `eval()` calls, where `read_groups()` -> `carry_take()` mapped multi-GiB `carry_map_` out of `vpool_` and left it mapped across pieces while `Engine::cover()` only shrunk `arena_`. Updated `Engine::cover()` to reclaim idle `carry_map_` (and narrow `stage_map_` if still short) while preserving `*_cut_` for `end_read()` cache refill, plus `engine.end_read()` on serve error recovery. Verified green on a full cold `201,216`-token prompt with images (`1,286 t/s` prefill, 0 errors).
- **Consolidated primary Qwen3.8-Flash-Next (`strata` `0.1.66`) and Inkling 2 Mini (`strata-poly`) onto a single pruned Ada `sm_89` repo: [`carteakey/polystrata-lean`](https://github.com/carteakey/polystrata-lean) (`vendor/polystrata-lean`, 215,736 LOC of Metal/SYCL pruned).**
  - Paired A/B (`logs/results/qwen38-v0220-ab-20261128-125635`) verified `strata 0.1.66` (15 default Ada `sm_89` exact switches + layer-major fused-IQ prefill + strict `STRATA_ROUTE_PRIOR=0` / `STRATA_ROUTE_TAIL_SKIP=0`) beats `strata-lean 0.1.45` on `UD-IQ2_XS` + external `Q8_0` PLE: **76.3–76.7 t/s** steady decode (`+1–2 t/s`), **1,231 / 1,784 / 1,849 t/s** pp2k/pp8k/pp32k (`+24.2%` pp8k), and `599 MiB` free VRAM post-capture (eliminating `#2065` driver-paging warnings).
  - Evaluated `incoai/Qwen3.8-Flash-Next-DFlash2` (`Q4_0` 324 MiB and `Q8_0` 726 MiB packs, `logs/results/qwen38-df2-ab-20261128-130735`): native MTP Q2_0 (`76.30 t/s`, 75.3% acceptance) beat DFlash 2 (`72.37 t/s` Q4 `--spec 6`, `71.17 t/s` Q4 `--spec 7`) on 12 GB because Qwen3.8 only caches 11% of experts in VRAM; removed unused DFlash 2 files (~2.2 GB).
  - Diagnosed and fixed intermittent `55–61 t/s` Qwen3.8 cold-boot regressions: idle PCIe ASPM Gen1 (`3.4 GB/s`) tripped `probe_pcie_h2d_gbps()` (`5.9–8.5 GB/s`), clamping `pcie_frac` to `0.10` instead of `0.30`. Added 4x warmup copies + sync before timing in `probe_pcie_h2d_gbps()` and pinned `--pcie-frac 0.30` in all Qwen3.8 serving configs.
  - Updated `llama-swap.yaml` (snapshot in `.local/backups/`), validated with `maintenance/check-serving-configs.py --local-paths`, and smoke-tested live switching between `qwen38-flash-next-plat` and `inkling-2-mini`.

### Changed (Inkling 2 Mini GSQ-RCO IQ3_S + PolyStrata v0.2.20-poly.6 + DFlash 2 Promotion, 2026-11-28)

- **Promoted `ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf` + `DFlash 2` (`dflash2-Inkling-2-Mini-Q8_0.gguf`) on `PolyStrata v0.2.20-poly.6` + PR `#358` + `STRATA_FORCE_BLOCK_DRAFT=1` as primary `inkling-2-mini` (`polystrata-inkling2-iq3s-256k.json`).**
  Full 13-arm RTX 4070 12 GB bracketed shootout (`docs/inkling-2-mini-optimization.md`) compared `PolyStrata poly.5 / poly.6 / poly.6+PR#358` against upstream `Strata v0.2.23` (`strata-inkling 0.1.71`) on both `UD-Q4_K_XL` and `GSQ-RCO IQ3_S` (`3.50 bpw`, `99.2%` base task avg, `10.50 GB` GPU footprint). `PolyStrata poly.6 + PR #358` with `--window 4 --lookup 3` and `STRATA_FORCE_BLOCK_DRAFT=1` (overriding `engine.hpp:381`'s `all_cached()` gate so DFlash 2 runs at `2,567 / 3,072` GPU experts) plus `STRATA_PREFILL_IQ1S=int8` swept every metric: **109.62 tok/s** fresh coding (peaks `128.66`, `+39.6%` over `UD-Q4_K_XL`), **112.49 tok/s** code edits, **2,219 / 2,431 / 2,297 tok/s** pp2k/8k/20k (`2.2–2.5×` faster than `Strata 0.1.71`), and **100.20 tok/s** post-20K decode (`1.65×` faster than `Strata 0.1.71`'s `60.76 tok/s`, which offloaded KV to host RAM) inside `11,714 MiB` peak VRAM at 256K elastic FP8 KV.
- **Preserved near-lossless `UD-Q4_K_XL` as `inkling-2-mini-q4`** (`polystrata-inkling2-256k.json`), upgraded onto `v0.2.20-poly.6` (`78.55 tok/s` fresh, `95.82 tok/s` post-20K via PR `#299`, `2,285 tok/s` pp8k).

### Changed (PolyStrata v0.2.20-poly.5 upgrade, /mnt/dev ext4 & Tailscale port 8089, 2026-11-25)

- **Upgraded `vendor/polystrata` (`polystrata-4070`) onto `v0.2.20-poly.5` (`d62dfacb`) + PR `#313` (`f2578edf`), keeping fixed `--prompt-batch 2048`.**
  Bracketed 4-arm RTX 4070 A/B (`docs/inkling-2-mini-optimization.md`) verified `+14.5%` faster `pp2k` (`1,833` vs `1,601 tok/s`), faster cold load (`7.8 s`), parity on fresh decode (`77.47` vs `77.38 tok/s`), `pp8k` (`2,296`), and `pp20k` (`2,270`), plus PR `#343` (Inkling 2 system-prompt prefix cache fix + `strata_pin`), the `vram_ahead()` staging race fix, and temp-0 tool-call JSON fixes. Rejected PR `#320` (`--prompt-batch auto`, `-27%` decode / `-25%` pp8k due to 2 GB expert-cache eviction churn under `w4a8`). Deleted unused `mtp.safetensors` (`607 MB`).
- **Added `.agents/skills/inkling-refresh/` skill** (`audit-upstream.sh`, bracketed `bench-inkling-ab.py`), standardized all 32 LLM profiles on `0.0.0.0:8089` with Tailscale `allowed_hosts`, migrated `/mnt/dev` from `ntfs-3g` to `ext4` with consolidated model storage, and added `maintenance/check-serving-configs.py` + `maintenance/l3ms-ctl.sh`.

### Added (Inkling 2 Mini Unbound v2.1 setup, 2026-11-25)

- **Installed `nokeepai/Inkling-2-Mini-Unbound-GGUF` v2.1 (Q4_K_M, 17.78 GB) as a non-startup `inkling-2-mini-unbound-v2.1` profile on `vendor/llama.cpp-inkling2-lean`.**
  120 attention tensors differ from ggml-org's original (every expert, router, embedding and head tensor byte-identical). Download verified against the card's SHA-256 and wired into `llama-swap.yaml` (snapshot before edit) with the same llama.cpp-inkling2-lean params as `inkling-2-mini-llama`, sampling per the card (`temp 0.6 / top_p 0.95`, no DRY) and reusing the original `mmproj-F16.gguf`. Not benchmarked on this stack yet; vision not measured for v2.1; no draft model (the DSpark drafter is not verified against the patched attention weights). Local use with your own content policy - not for public deployment.

### Added (Inkling 2 Mini & Nemotron 3.5 Bolt setup, 2026-11-23)

- **Promoted zero-VRAM n-gram speculative lookup (`--window 6 --lookup 3`) on `inkling-2-mini` after sweeping DSpark PR `#311` + `STRATA_DS_CTX` (2026-11-24).**
  Tested DSpark across `--window 3 / 4 / 5 / 6 / 8` with PolyStrata PR `#311` (51 MB INT8 Markov fold) and a 16K drafter KV cap (cutting eviction to 154 GPU experts): DSpark still lost on fresh coding (`65.6-69.3` vs `72.6-73.2 tok/s`) and post-8K decode (`40.6-50.0` vs `51.4-53.8`). Zero-VRAM n-gram prompt lookup (`--window 6 --lookup 3`, lossless exact verification, only 7 GPU expert slots used) held **75.6 tok/s** on fresh coding while jumping code edits to **99.7 tok/s** (+37% over plain `70.5-75.3`, beating every DSpark window). Promoted into `polystrata-inkling2-256k.json`.
- **Unlocked Ada INT8 Tensor Core prefill on `inkling-2-mini` (`STRATA_PREFILL_NVFP4=w4a8` + `STRATA_INK_FAST_CTRL=1`, 2026-11-24).**
  Found all 44 NVFP4 visits (`blk.0-19`) were defaulting to FP16 halves on Ada `sm_89` in `vendor/polystrata/engine/src/poly/mmq_own.cu`. Paired-control A/B (`ctl_1 -> w4a8+fast_ctrl -> ctl_2`, isolated profiles) jumped prefill from `632/751 -> 1,483 tok/s` (`pp2k`, +97%), `1,090/1,135 -> 2,036 tok/s` (`pp8k`, +79%), and `1,193/1,234 -> 2,153 tok/s` (`pp20k`, +74%) - now faster on prefill than Qwen3.8-Flash-Next (1,439-1,888 tok/s) with zero decode or VRAM penalty (`71.63 tok/s` steady, `55.8 tok/s` post-20k, `11,622 MiB`). Promoted into `polystrata-inkling2-256k.json`.
- **Installed `.agents/skills/inference-optimisation/`, measured RTX 4070 roofline ceilings (`docs/rtx4070-inference-ceilings.md`), and ran a 3-way Inkling 2 Mini shootout (2026-11-24).**
  Adapted `sybil-solutions/inference-optimisation-skill` into `.agents/skills/inference-optimisation/` wired to `llama-swap` handoff and `cpu-power-state.sh`. Measured real `yeti-cachy` silicon (`455.8 GB/s` VRAM D2D, `25.0 GB/s` PCIe H2D, `60.0 GB/s` DDR5, `60.5 TFLOPS` FP16 GEMM) and computed exact byte-per-token ceilings (`3.92 GB/tok` -> `114 tok/s` all-in-VRAM fantasy ceiling, `~83-95 tok/s` real 12 GB ceiling). Merged PolyStrata PRs `#296`, `#297`, `#301` (CUDA graph OOM retry), and `#313` (streaming Inkling 2 tool headers) into `vendor/polystrata` and ran an apples-to-apples shootout against Project Maya PR `#1208` (locally patched for `inkling2_loop`) and Strata `v0.2.21` (`strata-inkling 0.1.67`): PolyStrata won cleanly (**71.93 tok/s** coding decode, **1,194 / 1,317 tok/s** 5K/20K prefill vs Maya `#1208` **63.77 / 874 / 824** and Strata `v0.2.21` **46.83 / 833 / 818**).
- **Bumped `inkling-2-mini` to elastic 256k context (`262144`), wired into Pi (`~/.pi/agent/models.json`), and documented 256k/512k/1M scaling (2026-11-24).**
  Because Inkling 2 Mini is natively 1M-trained with only 8 full-attention KV slots (~16.5 KiB/tok FP8) and PolyStrata's `--vram-pool` grows KV on demand, raising `--max-context` to `262144` (`vendor/polystrata/polystrata-inkling2-256k.json`) adds only ~13 MiB static score buffer at boot while keeping short-context speed (~75 t/s) and fitting full 256k (~4.12 GiB KV + ~4.1 GiB GPU experts) cleanly in 12 GB VRAM. Documented the 512k/1M path (`--kv q4_0` / `--kv-resident` host-RAM KV streaming) in `docs/inkling-2-mini-optimization.md` §5.
- **Promoted `inkling-2-mini` (128k elastic) to `vendor/polystrata` (`strata-poly`, branch `polystrata-4070`, `docs/inkling-2-mini-optimization.md`).**
  After building custom elastic borrowed-cache prefill + visit-weighted loop budget + PR `#264` in
  `vendor/llama.cpp-inkling2-lean` (68.66 t/s decode, 819.6 / 726.5 t/s prefill at 32k; kept as
  `inkling-2-mini-llama` fallback), evaluated `jesdga95/basalt` (`sm_120` Blackwell-only) and built
  `simplexai-labs/PolyStrata` (`strata-poly`) natively for Ada `sm_89` + AVX-VNNI with 4 merged
  bit-exact Inkling 2 PRs (`#284` warp-per-row MMVQ, `#288` 6 fewer launches/layer, `#291` eager
  kernel load, `#271` opt-in prestage kept off) plus pure-CPU `strata-vision`. On the exact same
  full 4-bit `Inkling-2-Mini-UD-Q4_K_XL.gguf` with CUDA VMM `--vram-pool`, `--kv fp8`, `--loop-bf16`,
  `--prompt-batch 2048`, `--lock-experts`, and no draft model (verified faster than DSpark on 12 GB),
  `inkling-2-mini` now serves **full 128k context** at **74.65 t/s steady decode** (peak 76.9 t/s,
  post-8k 75.7 t/s) and **1,135.6 t/s `pp2k` / 1,301.6 t/s `pp8k`** inside 11,620 MiB peak VRAM.
  `vendor/strata-lean` remains strictly untouched for Qwen3.8-Flash-Next.
- **Evaluated and rejected porting Strata `v0.2.20` `strata-inkling` into `strata-lean`.** Built the
  standalone `strata-inkling 0.1.66` Ada `sm_89` binary from upstream `v0.2.20` and tested it on the
  exact same `UD-Q4_K_XL` GGUF: prefill was strong (665.5 t/s at 2k, 685.6 t/s at 8k) with zero-cost
  128k Auto Host KV Offload, but decode sat at 25.7 to 25.8 t/s (4.03 GB trunk leaving only 1,411 of
  3,072 experts on GPU, plus GGUF DSpark tensor-name mismatch). Unsloth `b12651` is **2.56x faster on
  decode**, so `vendor/strata-lean` stays strictly focused on Qwen3.8-Flash-Next.
- **Evaluated and rejected upstream Strata `3a0e346db` (`STRATA_L2_PF=1`, 2026-11-21).** Ported and
  bracket-benchmarked next-layer L2 prefetch in `vendor/strata-lean`: uncapped (139.1 MiB/layer into
  the RTX 4070's 36 MiB L2) regressed to 69.43 t/s vs 73.10 t/s base, and an 8 MiB cap read 70.90 t/s.
  Reverted from `vendor/strata-lean` and logged in `docs/strata-tuning-matrix.md`.
- **Staged `nemotron-3.5-bolt` (74B-A9B 24GB VLM + `mmproj` + `LiLiCorr` drafter)** on `/mnt/media/models/`
  with rebuilt `vendor/llama.cpp-master` (`b12621`, `e50c254a2`), download scripts in `maintenance/`,
  and bench scripts in `bench-models/`.

### Changed (tracker and shared context)

- **GitHub Issues is now the tracker.** Linear was retired on 2026-11-07. The eight
  `migrated-from-linear` issues (#5 to #12) are the only surviving tickets from it;
  `CAR-*` identifiers in older notes are historical references, not live tickets.
- **Filed the open backlog as issues #13 to #30**, with a `p0` to `p3` priority
  scale, `lane:*` labels and the `Operations backlog completion` milestone: nine
  Strata tuning items (the blocking `kv_grow` ladder first), both blocked acceptance
  gates, Blender acceptance, the abliterated-vision measurement, source
  consolidation, the publication and accessibility audits, `_retired` cleanup, and
  the crate-version/changelog reconciliation.
- **Notion is the shared context layer**, not the tracker. The `Forge` workspace
  holds the Agent Operating Guide, the L3MS project row and the cross-repo
  `Open Work — GitHub` view. `AGENTS.md` now points agents at it and forbids
  mirroring the repository or its backlog into Notion.
- `TODO.md` is the in-repo index that mirrors the open issues; every open item
  links its issue number.

### Changed (Strata plat prefill, upstream v0.2.12 intake)

- **Raised the plat tier's CPU prefill share limit to 3,072 tokens.** `strata-ud-iq2_xs-ple_q8.json`
  now carries `STRATA_PREFILL_CPU_SHARE_MAX=3072` in its `env` block. Measured on 2026-11-07:
  prefill at 2,048 tokens went from 939 to 1,116 t/s (+19%) with no change at 8,192 tokens and no
  change in decode. The old limit was 1,024 (`kStreamAllMinDefault`); upstream raised it to 3,072
  (`share_rules::kShareLimitNew`). Quality note: first-token KL about 0.011 after a 1.1 to 2.8K
  prompt against 0.004 at the old limit, with top-1 unchanged.
- **Audited and rejected a wholesale re-slice onto upstream v0.2.12.** Branch
  `4070-main-lite-0.2.12` at `vendor/strata-v0.2.12` (engine 0.1.58) loads the UD-IQ2_XS pack and
  is kept as a reference arm, not served: decode was equal (62.59 against 62.60 t/s paired) and
  8,192-token prefill was 12% worse, because upstream reserves 256 MiB more and holds 184 fewer
  expert slots (2,527 against 2,711). Most of the fork's own commits were already upstream: the
  `sm_89` MMVQ tables, `STRATA_QSA_FUSE_NR`, `STRATA_GR_NORM_FAST`, the hyper-connection fold, the
  Q5_0 offset fix and `iq_pack.py` v4. Only the external PLE shard and the serve thinking wrap
  needed picking. Measurements: `docs/strata-perf-next-steps-2026-10.md` §10.
- `bench-models/bench-qwen38-refresh-ab.sh` gained an optional env JSON on `strata_arm_cfg`, plus
  the arms `strata_lean_ud`, `strata_v0212`, `strata_v0212_pf0` and `strata_lean_share3072`.

### Added (Strata plat decode: `STRATA_HC_Q8` promoted)

- **Promoted `STRATA_HC_Q8=1` into production Plat tier serving** (`vendor/strata-lean/strata-ud-iq2_xs-ple_q8.json`):
  Quantizes hyper-connection down/up weights on GPU to Q8_0 (`native_dense.cpp`). Frees 0.39 GiB of device memory,
  which `--expert-cache auto` and `--kv-grow` reallocate into **+238 GPU expert slots (`2,711 -> 2,949 slots`, 4.72 GiB)**.
  Measured on 2026-11-09: sustained decode jumps from 67.87 to **73.00 t/s (+5.13 t/s / +7.6%)**, decode cache hit rate
  rises from 68.2% to **72.4%**, and 2k prefill increases from 1,114 to 1,136 t/s (+22 t/s), with 4k needle passing and
  greedy identity probe matching `base` on 4/7 fixed prompts (matching `base`'s own intra-boot noise floor).
- **Completed comprehensive opt-in runtime switch sweep (Sweep 4)** across prompt, I/O, CPU topology, decode, speculation,
  and residency levers using `bench-models/bench-strata-tuning-ab.sh`:
  - `aux_ecores` (`--aux-cpus auto` with `taskset -c 0-15`): **rejected (-9.8 t/s decode)**; exposed E-cores 12-15 were recruited into `pool_workers` (9 workers instead of 5 P-cores), creating CPU synchronization stragglers.
  - `ple_mmap` (`--ple-io mmap`): **rejected**; speed matched `direct` during its run, but mmapping 30.5 GB of PLE tables flooded the Linux page cache and caused hot expert arena pages to refault from SSD (`0.1756 MB/token`) on subsequent runs.
  - `route_resident` (`STRATA_ROUTE_RESIDENT=4`): measured 78.33 t/s (+10.5 t/s decode, 81.4% hit rate) but **failed identity gate** with 7/7 intra-boot divergence and stop token failure (`json_strict` exceeded 84 tokens).
  - `lookup` (`--lookup-chain 5`): **rejected (-11.4 t/s decode)**; captured 8 CUDA graphs, causing verify latency regression.
  - `no_suffix` (`--suffix-draft 0`): **rejected (-2.1 t/s decode)**; draft acceptance dropped from 80.5% to 78.6%.
  - `gr_up75` (`STRATA_GR_UP75=1`): **rejected (-9.7 t/s decode)**; Turing kernel regressed Ada sm_89 decode.
  - `fuse_wait2` (`STRATA_FUSE_WAIT=2`) and `df_ple` (`STRATA_DF_PLE=1`): **neutral** (within 0.3 t/s of base).
  - `imma` (`STRATA_PROMPT_ATTN_IMMA=1`): **neutral** (bypassed on `--kv k8v4`).
  - `prefill_alias` (`--prefill-head-alias`): incompatible with default configuration; requires `--short-read 0`.

### Added (Strata plat decode: `STRATA_ADAPT_FETCH` ported)

- **Ported upstream `24c6c2f6` into the lean fork as `20c19b89`** (252 insertions, 7 files): the
  PCIe share's fetched misses, which already cross into VRAM, are copied into the slot of a
  resident expert the window does not route instead of being dropped. `RouterLookahead::submit`
  now copies the residency rows into `res_` so an admission can write the table the lookahead
  reads. Conflicts kept the fork's simpler lookahead and its verify call; the Metal stub is not
  in the tree. `=1` and `=2` are both wired.
- **Served as `STRATA_ADAPT_FETCH=1`** in `strata-ud-iq2_xs-ple_q8.json`'s `env`. Measured on the
  ported fork: switch off 55.63 t/s, `=1` **70.43**, `=2` 70.80, with the decode hit rate moving
  from 46.6% to 67.2% in the same window and a live session's second window at 81.5%. Prefill is
  unchanged (8k 1,884 against 1,880 with the switch off), so the fork keeps its advantage over the
  0.2.12 tree. Isolated on the reference tree first: +9.42 t/s, +16.0%, pair deltas 1.87 and 0.17.
  `=1` is served as the conservative choice, not as a proven cleaner one: upstream's only quality
  evidence is a token-forcing divergence test at 2.73% against 2.53% for two unset arms (+0.19 pt,
  90% CI -0.02 to +0.42, PASS), the row does not name which switch value that arm used, and it was
  measured on IQ3_S rather than UD-IQ2_XS. The quality gate on this box is open. Measurements: `docs/strata-perf-next-steps-2026-10.md` §10.
- New arms `strata_lean_af0`, `strata_lean_af1`, `strata_lean_af2` (the ported worktree at
  `vendor/strata-adapt-fetch`, switch off and on) and `PP_SIZES` on the refresh harness.

### Added (Unsloth Dynamic V3.1 audit & Strata v0.2.11 intake analysis)

- **Audited Unsloth Dynamic V3.1 Qwen3.8-Flash-Next Quants**:
  - Analyzed the 2026-11-04 Dynamic V3.1 release across agentic benchmarks (Terminal Bench 2.1, DeepSWE v1.1, LiveCodeBench v6).
  - Clarified iso-size alignment: Unsloth compares against GSQ-RCO by total file size rather than nominal bit name. At 75.8 GB total file size, `UD-IQ2_XS` matches the exact 43.8 GB non-PLE fast RAM footprint of GSQ-RCO `IQ3_XXS` while scoring +11.5 points higher on DeepSWE (58.4 vs 46.9).
  - Identified that `UD-IQ3_XXS` (83.7 GB total, ~54.9 GB non-PLE RAM) is an iso-size peer to `IQ3_S`, which pushes 64 GB host RAM into swap and SSD expert re-fault thrashing.
  - Documented findings in `docs/strata-evaluation-internal.md` (§18) and updated `docs/qwen38-flash-next-variant-ranking.md`.
- **Integrated and Verified Unsloth `UD-IQ2_XS` Serving on Strata Platinum Tier**:
  - Downloaded `UD-IQ2_XS` Shards 1 and 2 to `/mnt/dev/models/unsloth/UD-IQ2_XS/` and paired with existing full-fidelity `Q8_0` PLE table (54.4 GB on NVMe).
  - Resolved split validation across `tools/iq_pack.py`, `gguf_reader.hpp`, and `native_dense.cpp` for external PLE shards, allowing seamless 3-shard Unsloth weights to pair with 2-shard unquantized PLE tables.
  - Generated Strata pack at `vendor/Strata-data/packs/ud-iq2_xs` (1.5 GB `dense.bin`, 92 KB index).
  - Wired into `llama-swap.yaml` as primary Platinum tier `qwen38-flash-next-plat` (and alias `qwen38-flash-next-plat-ud-iq2`).
  - Empirical verification: 39.38 GiB fast RAM, 2,711 expert slots in 4.33 GiB VRAM, 73.4% to 78.6% MTP draft acceptance, ~55 to 68 t/s decode, and zero SSD expert refaulting (~3.4 KB/token pure PLE traffic).

  - Ported commit `aa678f10` (`Q5_0` expert dot activation offset fix: `d5 * d8 * (sumi - 16 * sumu)`) into `carteakey/strata-lean` (branch `strata-lean`), resolving expert error on `Q5_0` down layers.
  - Updated `tools/iq_pack.py` with upstream v4 shard handling to parse the modular engram layout without full de-sharding.
  - Successfully recompiled lean Ada `sm_89` binary (`vendor/strata-lean/build/strata`, 73 MB).
  - Updated skills (`strata-cherry-pick`, `qwen4exp-refresh`) and documented benchmark protocols for `UD-IQ2_XS` evaluation.

### Added (Strata Lean fork rename and QSA fusion)

- **Fork Renamed to `carteakey/strata-lean` with Default Branch `strata-lean`**:
  - Renamed GitHub repository from `carteakey/Strata` to `carteakey/strata-lean`.
  - Created and set default branch to `strata-lean` (retiring `4070-main-lite`).
  - Updated all repo remotes, documentation (`AGENTS.md`, `README.md`), and skills (`strata-cherry-pick`, `qwen4exp-refresh`).
- **Ported `STRATA_QSA_FUSE_NR` (QSA Single-Pass Fused RMSNorm + RoPE)**:
  - Fuses the 3 separate passes (`split_q` + `rms_rows` + `rope`) for queries and keys into a single CUDA kernel (`rms_rope_rows`).
  - Slashes memory traffic from ~1.1 GB to ~0.4 GB per QSA layer at 8k tokens.
  - Includes device register arithmetic fix (`asm volatile("" : "+v"(ss));`) to guarantee bitwise mathematical equivalence with zero output drift.
- **Strict Mathematical Routing Preserved (`STRATA_ROUTE_TAIL_SKIP=0` Default)**:
  - Defaulted `STRATA_ROUTE_TAIL_SKIP` to OFF (0) in `strata-lean` to avoid output quality shifts or teacher-forced KL drift from skipped expert misses. Opt-in via `STRATA_ROUTE_TAIL_SKIP=7`.
- **Documentation & Upstream Separation**:
  - Created `docs/strata-lean.md` documenting performance progression, cherry-picks, and precision trade-offs; linked from `README.md`.
  - In `vendor/strata-lean`, separated upstream base documentation into `UPSTREAM_README.md` to keep the fork's `README.md` lean and focused.


### Added (bench instrument: the CPU power state)

- `maintenance/cpu-power-state.sh`: `show`, `check`, `apply-cpupower --yes`, `install-tuned`,
  `apply-tuned --yes [--ppd]`, `revert`. Writes are dry-run unless `--yes`, every write snapshots
  its target first (`*.bak-<stamp>`), and the apply modes print the `sudo` line when not root.
  `maintenance/tuned/l3ms-bench/tuned.conf` copies upstream tuned's `throughput-performance`
  CPU block (`governor=performance`, `energy_perf_bias=performance`, `min_perf_pct=100`,
  `energy_performance_preference=performance`, `boost=1`, read from the upstream file 2026-10-29)
  and drops `[acpi] platform_profile`, which this firmware does not expose.
- **The measured state, because it is not what this repo's docs claimed.** Boot 2026-10-29 05:19:
  `scaling_governor = powersave` on all 16 logical CPUs, `energy_performance_preference = performance`,
  `intel_pstate` active with `min_perf_pct = 17`, `max_perf_pct = 100`, `no_turbo = 0`,
  `hwp_dynamic_boost = 0`. power-profiles-daemon 0.30 is running with `Profile=performance` and does
  not write the governor; `cpupower.service` is installed (cpupower 7.2.11-1) and disabled with the
  packaged all-commented `/etc/default/cpupower-service.conf`; `intel-lpmd` ran at boot, found no
  config for this CPU and exited; tuned is not installed at all. The governor is the kernel default,
  and a governor choice does not survive a reboot, which is how the 2026-08-31 "governor=performance"
  reading was lost. Consequence, stated plainly: every Strata row in this repo, sweep 1 and sweep 2
  included, was measured with `powersave` / `min_perf_pct = 17` before 2026-10-29 14:35:35.
- `bench-models/run-strata-tuning-dark.sh` now runs `cpu-power-state.sh check` before it stops the
  router and refuses with `rc=3` unless `FORCE_CPU=1` (a separate variable from the harness's own `FORCE=1`
  router-is-up override; verified: it exits before the grace delay, the unit
  stays active, 11,694 MiB untouched on the card). It also pipes the run through `tee` into its own
  `$LOG`: the sweep-2 ladder log that went missing, taking each arm's args/env line with it, was never
  written in the first place.
- `bench-models/bench-env.sh` records `governors_all`, `hwp_status`, `hwp_min_perf_pct`,
  `hwp_max_perf_pct`, `hwp_no_turbo`, `hwp_dynamic_boost` in every run's frontmatter, and warns about
  the governor plus the HWP floor with the fix command in the warning text.
- `docs/bench-runbook.md` (snapshot `bench-runbook.md.bak-20261029-140438`) now carries the fix
  routes, the tuned profile block, and a 2026-10-29 state block that supersedes the 2026-08-31 one.
- **Applied by the user at 14:35:35, route 1, no new packages.** `sudo ./maintenance/cpu-power-state.sh
  apply-cpupower --yes` wrote `GOVERNOR='performance'` and `EPP='performance'` into
  `/etc/default/cpupower-service.conf` (snapshot `/etc/default/cpupower-service.conf.bak-20261029-143535`)
  and enabled `cpupower.service`: `enabled`, `active (exited)`, `ExecStart=/usr/lib/systemd/scripts/cpupower`,
  and that packaged helper reads the EnvironmentFile at boot (`cpupower frequency-set -g "$GOVERNOR"`,
  `cpupower set -e "$EPP"`). Boot-persistence is the point, after finding out a hand-set governor does not
  survive one. `check` returns 0.
- **Measured after the fix, because `min_perf_pct` stayed at 17.** governor and EPP read `performance` on
  all four cpufreq policies. A 4-core P-core busy loop held `scaling_cur_freq` at 4,499,954 to 4,500,045 kHz
  from the first sample, no ramp, `cpuinfo_avg_freq` 4.50 GHz; idle samples on policy4 fell to 800,821 kHz,
  matching `scaling_min_freq` 800,000 and about 17% of that core's 4,900,000 kHz max. So on intel_pstate active mode the 17 floor describes how
  deep HWP may idle with no load, it is not a cap on a loaded core, and `cpupower frequency-set -g
  performance` reaches the bench state without tuned writing `min_perf_pct=100`. That is why the gate
  reports the floor as a note when the governor is right. tuned stays available for the case where a row
  does show a ramp, since only tuned pins the floor.
- **A passwordless route, at the user's call (`sure why not`).** `maintenance/l3ms-cpu-power-helper.sh`
  installs as a root-owned `/usr/local/bin/l3ms-cpu-power` with four fixed verbs (`status`, `apply`,
  `tuned`, `revert`), and `maintenance/sudoers/l3ms-cpu-power` grants NOPASSWD for exactly those four
  command lines (`visudo -cf` on the repo copy: parsed OK). Everything the helper writes is a literal
  inside it, including the tuned `[cpu]` block, which is embedded rather than read from the repo: a tuned
  profile can write `[sysctl]` and `[bootloader]` state, so it must not be agent-supplied text. The
  grant deliberately excludes `cpupower *` (wildcards let flags through), `systemctl *` (even
  unit-restricted, `systemctl edit <unit>` writes a drop-in that systemd then runs as root, which is a
  full escalation, not a restricted verb list), `tuned-adm *`, and any path inside `~/repos`, because a
  grant on a repo file is a grant on root. The read side needed no grant: sysfs,
  `systemctl is-active/is-enabled` and `cpupower frequency-info` are unprivileged, which is why `show`
  and `check` never needed sudo. `cpu-power-state.sh` now prints the helper command and exits 4 when it
  is not root and the helper is installed.

### Added (speech)

- Added a llama-swap entry for Nemotron 3.5 Transcribe using the IQ4_NL
  speech.cpp model, with Vulkan and CPU expert offload. The installer downloads
  and verifies the runtime, transcription model, VAD and diarization models.
  A live 11-second sample returned speaker-labeled text through the router.
  On this RTX 4070, speech.cpp placed 12 expert layers on the GPU and 11 on the CPU.

### Changed (serving)

- **`--kv-grow` is served on all four Strata tiers.** Added to the `args` of
  `vendor/strata-lean/strata-iq3_xxs-ple_q8.json`, `strata-vision-ple_q8.json`,
  `strata-sc117-iq3_xxs-ple_q8.json` and `strata-sc117-vision-ple_q8.json` (snapshots
  `*.bak-20261028-191525`), hot-reloaded with `kill -HUP $(pgrep '[l]lama-swap')` at 19:15:37, smoke-tested
  19:19:39 against `qwen3.8-flash-next-plat-vision`. No `llama-swap.yaml` edit: the run config carries the
  flags and `serve/server.py:2867` forwards its `env`. The served vision tier's own log records the effect:
  expert cache 2,581 slots / 4.23 GiB became **3,276 slots / 5.35 GiB**, `elastic K/V: 16384 of 131072
  cells in VRAM (0.21 of 1.32 GiB)`, and during my own session `K/V grown to 114688 cells (1.17 GiB); the
  expert cache gave 634 slots for it ... (2642 of 3276 slots hold experts)`. The whole 128k K/V is 1.32 GiB,
  so this is a 1.11 GiB / 694-slot loan that the cache pays back as a context grows, floor 128 slots
  (`src/program/generate.cpp:7350-7372`). IQ4 vision tiers (`strata_vision_iq4_config`) were not changed.

### Measured (second Strata tuning sweep, 2026-10-28 17:05:50 to 17:36:34)

- Eleven arms, all stacked on `--kv-grow`, 2 min 26 s to 2 min 32 s each, run dark through
  `bench-models/run-strata-tuning-dark.sh`: `kv_grow kg_attn kg_rows kg_mmvq kg_side kg_wide kg_exact1
  kg_expdec kg_adapt kg_set kv_grow`. Same slots in every arm (3,277, 5.35 GiB, 2,468 auto), `needle_4k`
  true everywhere, `io_mb_per_token` 0.0127 to 0.0802 (no SSD thrash).
- **Nothing is promoted from these decode rows.** The paired control read 77.07 and 69.43 t/s (all three
  probes), 80.60 and 70.55 on the last two, a spread of 7.63 to 10.05 t/s, so the two best-looking arms
  (`kg_exact1` 81.70, `kg_side` 79.80) are undecided rather than fast. Cause: with 3 warm-ups most arms
  were still climbing at their last measurement probe, throughput and draft acceptance together (opening
  control 70.0, 76.1, 85.1 t/s with acceptance 0.680, 0.715, 0.828). Not RAM pressure: `mem_available_mib`
  12,807 to 14,306 with no trend across the ladder.
- **Prefill signal, the one thing that survived:** `kg_wide` (`STRATA_DEQUANT_WIDE=1`, bit-exact per
  upstream, default-on upstream only for cc 6.1, off here) measured 1,978 t/s at 8k and 1,992 at 32k
  against the controls' 1,938/1,950 and 1,932/1,933, with the flat probe sequence of the ladder (69.5,
  70.1, 70.7); `kg_set`, which contains it, 1,972 and 1,979. Re-test queued as `kv_grow kg_wide kg_wide
  kv_grow`.
- **The identity gate could not certify anything, including the control.** Two boots of the same
  `--kv-grow` config differed on 4 of 7 greedy prompts, two passes inside one boot of the served tier
  differed on 3 of 7, always at the same token count. With 3,277 of 24,576 expert pairs cached, residency
  changes between passes and the cached and streamed expert paths are not bitwise the same arithmetic, so
  upstream's Exact rule (`v0.2.7:docs/DETAILS.md:1031`) is unmeetable by any arm on this box. The gate is
  comparative from now on: `identity_diff_n` against the ladder reference, `intra_diff_n` as each arm's own
  noise floor, and only a divergence beyond the control pair's counts as a quality signal. Closest to
  clean in this ladder: `kg_expdec` (2 diffs) and `kg_wide` (3), against the control pair's 4.

### Added (harness)

- `bench-models/strata-identity-probe.py`: seven fixed greedy prompts (code small, code fix, strict JSON,
  short explanation, 384-token code generation, 4K and 20K document replays with a `lantern-42-kestrel`
  marker) at `temperature 0`, `top_k 1`, `seed 42`, `cache_prompt false`. Per prompt: token counts, finish
  reason, full sha, and hashes of the first 240 and 960 chars so a divergence reports where the two runs
  parted. `--compare` gives `identity_sha`, `identity_diff_n`, `identity_diffs`. One pass is ~30 s.
- `bench-models/run-strata-tuning-dark.sh`: the blackout wrapper for a ladder that measures the model it is
  being served by. Grace delay (default 75 s), stop the user unit, wait for the card to read under 300 MiB,
  run the ladder, start the unit, then confirm the restart by the engine's own `/health` on its freshly
  assigned port. Writes `logs/strata-dark-<stamp>.log` and `.status`. Used for the 17:04:28 launch, back at
  17:37:51 with `Health check passed` in the journal.
- `bench-models/bench-strata-tuning-ab.sh`: eleven `kg_*` arms on the `--kv-grow` baseline (attn, rows,
  mmvq, side, wide, exact1, expdec, adapt, upmix, set) for the switch pool this fork has never measured on
  sm_89; identity gate run twice per arm before the speed probes; engine logs kept in
  `logs/results/strata-tune-<stamp>/` instead of `/tmp` (last sweep's raw evidence was destroyed by tmp
  cleanup); `TG_WARMUP` (default 6, was 3), `DEEP_SIZES`, and diag columns `identity_*`, `intra_diff_n`,
  `slot_values_seen`, `kv_grown_cells`, `expert_slots_held`.
- `bench-models/bench-qwen38-refresh-probe.py`: `--deep-sizes` deep-context decode probe (decode throughput
  with a 98k prompt live, which is where an elastic K/V repays what it borrowed), `deep` field in the row,
  `tg_steady_mean` and `tg_steady_spread` (last three probes), default `--warmups` 3 to 6.

### Measured (first Strata tuning sweep, 2026-10-28 13:16:51 to 13:39:49)

- Nine arms, 2 min 26 s to 2 min 37 s each, the production config run at both ends as the paired
  control: **70.70 and 71.55 t/s**, pair mean 71.13, peak probes 76.7, needle_4k true in every arm.
- **`STRATA_ROUTE_PRIOR=1.5` measured 102.23 t/s (97.4 to 109.3), +31.1 over the pair mean.** The engine
  explains it: expert-cache hit rate **93.0%** against 57.4 and 57.7 in the two control arms, PCIe share
  **1.3%** against 9.9%, at unchanged slots (2,583) and draft acceptance where the control sat (decode-probe
  `draft_acc` 0.752 against 0.737 and 0.732). Accepted
  on speed, **not served**: the kernel header and the call site both say it changes the output, and
  upstream's own `docs/release-notes-0.2.7.md` (line 7, in the tree) flags agent-task completion at 1.5 -
  4.5 of 10 agent tasks over 4 runs at 1.5 against 5.6 over 7 runs with it off, their off runs ranging 4
  to 6 - after 80 tasks showed no copy or code errors. Upstream defaults 1.5 on a discrete NVIDIA card at
  or under 13 GiB and moved off 2.0 because 2.0 "did show copy and code defects". The gate here is an
  agent-task read on my own sessions, not a needle probe.
- `--kv-grow` 73.53 (+2.40, inside the ~2 t/s spread): slots 2,583 to **3,277**, hit rate 62.1%, the run's
  worst disk traffic (0.0998 MB per generated token) and a 32k prefill dip (1,928 against 1,950 and 1,948).
  Needs `kv_grow base kv_grow` in one boot before it is served.
- `--vram-reserve-mib 832` 68.75 (-2.38) while doing its job: 410 to 544 MiB free at request start, window
  capture floor 276 to 410, at the cost of 77 expert slots. Insurance, not speed.
- Rejected with numbers: `--spec 5` 61.00 (-10.13) losing twice over, decode-probe acceptance 0.652 against
  0.735 and a wider verify window on top; `STRATA_GR_NORM_FAST=1` 64.85 (-6.28), which closes the
  AGENTS.md tier claim as an Ada
  loss; `--mtp-draft-vocab data/draft_vocab_en.bin` 65.78 (-5.35) with the draft head 178.4 to 68.0 MiB.
- `--prefill auto:16384` dead neutral (70.60; 1,877 at 8k and 1,946 at 32k): `--prefill auto` is not
  bounded by the 8,192 chunk ceiling on this card, so the flat prefill is not a chunk-size problem.
- Rows: `logs/results/strata-tuning-ab.jsonl`; engine telemetry: `logs/results/strata-tuning-diag.jsonl`.

### Added (serving)

- **`bench-models/bench-strata-tuning-ab.sh`**, a Strata plat-tier tuning sweep that changes
  only flags, `STRATA_*` env and the taskset mask. Each arm is an overlay on the production run
  config (`vendor/strata-lean/strata-iq3_xxs-ple_q8.json`), so a winner is one config line from
  being served instead of a cherry-pick. 19 arms in the default ladder (`base reserve832 kv_grow ctx64k
  routeprior15 routeprior_kv draft_en grnormfast spec5 specprob no_suffix lookup prefill16k
  prefill_alias imma hcq8 ple_mmap aux_ecores base`), two opt-in arms outside that ladder (`routeprior10` at `STRATA_ROUTE_PRIOR=1.0`, `route_resident` at `STRATA_ROUTE_RESIDENT=4`), and `--arms` and `DRY_RUN=1` print the ladder
  without touching the card, and the script refuses to run while `llama-swap.service` is active
  (verified: it exits 1 with the stop/start recipe, because a mid-sweep model swap invalidates
  every row). Probe rows go to `logs/results/strata-tuning-ab.jsonl`; engine self-reporting goes
  to `logs/results/strata-tuning-diag.jsonl` (expert slots, decode hit rate, PCIe share, VRAM
  free at request start, the `#2065` warning, pool worker placement, the arena page-backing note,
  draft head token count, window-capture floor, and `read_bytes` per generated token from
  `/proc/<pid>/io`, the ground-truth spill check AGENTS.md asks for). The diag parser was tested
  against the real boot log: it returns 2,583 slots, 4.24 GiB, 58.6% hit rate, 3.8% PCIe, 410 MiB
  free with the warning set, 5 pool workers on `2,4,6,8,10`, 106,299 draft tokens, a capture floor
  of 282 MiB, `HugePages_Total 0`, and the arena line naming the 20,464-page hugetlb shortfall.
- **`docs/strata-perf-next-steps-2026-10.md`**, the audit that backlog came from: fork status
  against upstream `v0.2.7.1` (2,252 commits since the merge base `477ac13c`, 193 in `src/core`,
  `src/kernels/cuda` and `src/spec`; only 8 commits still ours, two of them absorbed upstream),
  the bench history table with the same-day repeat (69.60 against 67.88, so about 2 t/s of spread),
  a ranked P0 to P3 list with the exact flag or env for each item, and the measurement rules I
  will hold any arm to. It was written before any arm ran (a plat-tier bench evicts the model this
  repo's agents run on); section 7 of that doc now records the first sweep and the upstream quality
  evidence found next to it.
- **`.agents/skills/strata-tuning/SKILL.md`**, a new skill for the no-rebuild half of the loop
  (flags, `STRATA_*` env, taskset masks, expert profiles, draft vocab files). It carries the three
  patterns worth keeping: arms overlay the served config rather than rebuild it, the engine's own
  self-report is read as a measurement next to the speed row, and a win is not believed until
  `read_bytes` per token is inside the PLE band (about 5 KB/token here). It also records how to
  promote a winner (snapshot, one config line, `kill -HUP`, a 64-token smoke test, and why a
  reasoning model returning empty `content` is not a failure), how to judge a row (paired `base`,
  the ~3 t/s threshold against 2 t/s of spread, discard the first probes, fresh pp text, never
  compare across governors), and the shape of benching the tier you are being served by
  (`PI_MODEL=qwen38-flash-next-plat-vision` here, 12,282 MiB card against 11.5 to 11.7 GiB
  resident, ~44 MiB as the idle-VRAM signal, detached launch with a delay, restart and health
  check afterwards).

### Changed (scripts)

- **`.agents/skills/strata-cherry-pick/scripts/bench_strata.sh`** follows the gpu-handoff rules instead of
  `pkill -f`: it records the llama-swap, llama-server, Strata and runner pids before stopping the unit,
  kills leftover stack processes by pid (SIGTERM, then SIGKILL for the stragglers), refuses to bench when
  the card is not idle (over `MAX_MIB=200` in use) or when the router unit is masked, prints card state
  before and after, and on exit reports `systemctl --user is-active`, the journal's `listening` /
  `Health check passed` lines and the VRAM we landed on. `MODE=tune` (default `code`) runs the tuning
  ladder through the same handoff, with `TUNE_ARMS` to name the arms.
- `bench-models/bench-env.sh`: comment recording that `pcie_link` is sampled once and an idle card reads
  Gen1 because of ASPM (Gen4 16x confirmed under load with `nvidia-smi -q` on this box).

### Changed (documentation)

- **`AGENTS.md` plat tier description corrected on two claims it had wrong.** It listed
  `STRATA_GR_NORM_FAST=1` as a tier feature; on CUDA that switch is opt-in
  (`vendor/strata-lean/src/kernels/cuda/fused_gr.cu:1179-1180`), the served run config has no
  `env` block and `llama-swap.yaml` sets no `STRATA_*` for any tier, so the tier runs with it off.
  It also described "StrataGP 2 MB Transparent Huge Page (`MADV_HUGEPAGE`) kernel acceleration",
  which traced back to a 17-line uncommitted local patch in the stale `vendor/strata` v0.1.30
  checkout; the live engine says `MAP_HUGETLB unavailable (needed 20464 2 MiB pages,
  vm.nr_hugepages=0) ... MADV_HUGEPAGE not requested`, and upstream stopped asking for it under
  THP `always` (#771, #2126). The numbers line now reports 69.60 t/s with its 65.4 to 76.1 range,
  the 67.88 repeat, pp 1,876 to 1,891, the 410 MiB free / `#2065` warning and the 58.6% cache hit
  rate. `llama-swap.yaml` tier text ("74.8 t/s steady, 90.2 t/s peak") is untouched pending
  approval, since editing a tier triggers a hot reload and a model swap.
- **`.agents/skills/strata-cherry-pick/SKILL.md`** now leads with a switch-first policy and points
  at the new sweep, compares against the newest tag instead of the tag the fork was cut from, lists
  what a re-slice onto `v0.2.7` unlocks, records `--mtp-q4 head` as a rejected experiment, and
  corrects its PR table: llama.cpp #31037 is real and open, **#30790 does not exist**, #29887 is
  merged, and our own sm_89 MMVQ table (Strata #3453) is already in `v0.2.7` even though the PR
  still shows open.
- **`.agents/skills/strata-cherry-pick/scripts/audit_upstream.sh`** rewritten to answer "how far
  behind are we, what is still ours, and is the thing I want to port already upstream": newest tag
  (`v0.2.7.1` at fetch time), commit counts by path, `git log $NEWEST..HEAD` for our own commits, a
  symbol-level upstream check (`STRATA_SPEC_COST`, `STRATA_KVA`, `STRATA_ROUTE_PRIOR` ...), and the
  218 new `STRATA_*` switches a re-slice would bring in. `pipefail` was dropped: `| head` closes a
  pipe, and a closed pipe is not an error in an audit script.
- **`.agents/skills/qwen4exp-refresh/SKILL.md`**: script paths corrected from
  `~/.gemini/config/skills/...` (which does not exist here) to `.agents/skills/qwen4exp-refresh/scripts/`,
  the tier table given measured numbers, the Experimental tier's PR list updated (#29887 merged), the
  served **MTP** tier named as the tree that has actually fallen behind (`vendor/llama.cpp-exp-stack-v2`,
  b11268 from 2026-09-28 against master's b11913), the Strata audit pointed at `vendor/strata-lean`
  instead of the stale `vendor/strata` v0.1.30 checkout, and a warning that a 16 KB `llama-server`
  is llama.cpp's thin launcher against `libllama-server-impl.so`, not a broken build (verified with
  `--version` on all three trees).
- **`.agents/skills/strata-cherry-pick/SKILL.md` Step 1c: the five merge shapes I actually use**,
  cheapest first, with the acceptance rule for each: switch-only promote (no git history changes),
  single-commit cherry-pick gated on `git show "$TAG:path"` first, re-slice (apply engine code,
  then the build gate, then the backend prune so the prune runs against the new tree, then tooling
  fixes), re-implement over upstream's rewrite when they reworked the same file (and prove the
  6-to-4 dispatch fold survived, because a merge can silently drop it), and reject-with-evidence so
  a lost experiment does not come back. Hard rule stated once: upstream backends never come in.
- **Two tool commands I had published were wrong, in the skill and in the new doc.** In the lean
  tree `--reorder`, `--base` and `--no-base` belong to `tools/make_profile.py`, not
  `tools/make_profile_mix.py` (which takes `TRACE[:WEIGHT] ... --out/--n-expert`); and the CUDA
  trace path is `tools/collect_profile_traces.py CONFIG.json OUTDIR --mode routing` run under
  `vendor/strata/.venv` (the default `usage` mode is the SYCL device counter, and plain `python3`
  fails in `tools/strata_tokenizer.py:24` with `ModuleNotFoundError: No module named 'regex'`,
  reproduced here). Same section also fixes the assumption that trace collection is CPU-only prep:
  it boots the engine per prompt, so 45 prompts is about 30 minutes of card time.
- **`vendor/strata-lean/README.md` prefill caveat made explicit** about which probe it quotes: the
  table cells are the higher of each run's two pp8192 probes, the pairs span 1,869 to 1,883 (fork
  plus table), 1,911 to 1,926 (v0.1.45) and 1,908 to 1,914 (v0.1.44.1), so the means are 1,876 /
  1,919 / 1,911.
- **`docs/strata-self-tuning-local-post.md`**, a draft blog post (`draft: true`,
  `authored_by: ai-assisted`) about tuning the inference stack that serves the agent writing it:
  the fork-distance numbers, the bench table with its same-day repeat and flat prefill, the engine's
  own boot log as the map, the two tier features my AGENTS.md claimed that were never switched on,
  and the 16 KB `llama-server` I misread as a broken build. Sweep results are held in an explicit
  `{% pending %}` block so nothing unmeasured reads as a result.
- **`docs/strata-perf-next-steps-2026-10.md` §6: paste-ready Linear ticket text** for P0-1, P0-2,
  P0-3, P0-8, P2-10 and the stale tier description, each with the harness that measures it and a
  "done when" clause. This session has no Linear tool exposed, so they are text for you to paste
  into project `L3MS` rather than issues I created.
- **`vendor/strata-lean/README.md`**: the candidate backlog replaced with the measured list, the
  tier's own load-time self-report added as a table, and two stale items retired (MMVQ-IL merged
  and default-on for sm_89; the draft head is already trimmed to 106,299 tokens, so the question is
  which subset, not whether to trim). The progression table now says prefill did not improve (1,883
  against 1,926 on plain v0.1.45).

### Added (media)

- **`--sampler` and `--scheduler` on the Qwen Image 2.1 generator**
  (`media-models/qwen_image_21.py`). The KSampler pair was hardcoded to ComfyUI's stock
  `euler`/`simple`, which is what every render in the image lane has used so far. LoRA cards
  written against this base (`thesealpacas-v2`, `genitalia-anatomy`) specify `er_sde` + `beta`
  and warn that other samplers degrade the result, so the knobs have to be reachable from a pack
  row. `er_sde` and `beta` both exist in the vendored ComfyUI (`comfy/samplers.py:975` and
  `:1371`), verified before wiring. Defaults are unchanged and both values are validated by two
  new graph tests (9 green). `runners/run-probe.sh` and `runners/run-regime-ab.sh` in the sibling
  NSFW checkout now say the sampler is a default rather than asserting `euler/simple` for every
  row.
- **`configure_api` now defaults to the router when only a key is present.** Agents in this tree
  get `LLAMA_SWAP_API_KEY` but not `LLAMA_SWAP_URL`, so the old fallback to a direct `:8188`
  endpoint made `check_gpu_exclusive` refuse a card that llama-swap actually owns: measured
  2026-10-27, the guard saw the resident language server holding 11,558 MiB and aborted a
  six-row image batch with "GPU is busy" before the router could evict it. `LLAMA_SWAP_API_KEY`
  with no URL now means `http://127.0.0.1:8080/comfyui`; `L2M2_COMFY_URL` and an explicit `--url`
  still win. One endpoint-resolution test added (10 green).
- **Keyframes and frame anchors on the MiniMax-H3 video generator**
  (`media-models/minimax_h3_video.py`): `--first-frame PATH`, `--last-frame PATH` and
  `--guide-image PATH[:FRAME_IDX]` chain `MiniMaxH3AddGuide` nodes onto the reference conditioning,
  each anchoring one image at a frame index (negative counts from the end, up to 9 anchors). The
  guide node is used instead of `MiniMaxH3ImageToVideo` because both nodes emit
  `(conditioning, latent)` and only one can feed `BasicGuider`: the keyframe node would replace the
  nine-reference conditioning rather than add to it, and only `AddGuide` takes an arbitrary frame
  index. Guide frames are staged into `vendor/ComfyUI/input` under a `l2m2-h3-guide-` prefix, and a
  frame index is checked against the normalized clip length before anything is submitted: measured,
  `--guide-image a.png:999` on a 73-frame clip is refused with `lands on frame 999, outside the
  clip's 73 frames (0..72, or negative to count from the end)`, while `:72` and `:-1` are accepted.
  A graph with no guides keeps the original node ids and the original guider wiring, which the
  regression test asserts. `media-models/generate-minimax-h3-video.sh` wraps the module the way
  `generate-qwen-image-2.1.sh` wraps the image generator, so a batch runner can use it as a
  generator.
- **The ComfyUI endpoint rule now lives in one place** (`media-models/comfy_endpoint.py`).
  `minimax_h3_video.py` and `qwen_image_21.py` both delegate to `resolve_endpoint()`, same
  precedence as the bullet above with one fix: the API key is returned whenever it is set, so a
  routed `L2M2_COMFY_URL` no longer drops its Authorization header. `flux_3_klein.py`, `krea_2.py`
  and `qwen_image_21_turbo.py` still resolve `L2M2_COMFY_URL` or a direct `:8188` only, because
  those three lanes send no Authorization header yet; each now says so at its `api_url()` instead of
  leaving the next reader to diff the branches. Table-driven tests for the rule (13 cases) plus the
  bare-key case added to the MiniMax endpoint test: 84 green across the 10 `media-models` test
  files.
- **`models/minimax-h3-turbo-comfyui-files.txt` pins the Turbo LoRA, and the lane's first measured rows.**
  The pin records Hugging Face repo `lightx2v/Minimax-h3-Turbo` at revision
  `30f485ed874aa44c8183348ad361c5eabad318da` and the file
  `minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors`: 1,956,193,000 B, sha256
  `5b9ab5ade15d0775676d01a907268a69a1468dc6033b3b0d3ded5502f3ebb84c`, installed under that name in
  `loras/`. Same filename and strength 1 as the official graph's `LoraLoaderModelOnly` node
  (`workflows/minimax-h3/video_minimax_h3_r2v-official.json`, node 145). In
  `media-models/minimax_h3_video.py` the `--turbo-lora NAME[:STRENGTH]` flag is append-mode and empty by
  default, which reproduces the official ComfySwitchNode default - no LoRA, 20 steps - so the probe rows
  below ran **without** it, and `MiniMaxH3SigmaShift` is opt-in too (`--sigma-shift VIDEO:AUDIO`, absent
  from the official graph). Measured cost of that lane, 2026-10-27 23:01: a 124-frame 0.2 MP row (608x352,
  20 steps, `simple` scheduler, `res_multistep`, audio on) ran 109.1 s and 132.4 s warm (0.88 and 1.06
  s/frame) and 117 s for the 73-frame row that carried the cold path, 1.60 s/frame. The 34.0 GiB checkpoint set (20,970,379,616 B
  int8 DiT + 15,683,129,587 B NVFP4 text encoder + 266,733,757 B video VAE + 61,272,409 B audio VAE =
  36,981,515,369 B) is why a video row is never cheap; a 243-frame 10 s row is the same weights plus 1.96x
  the steps. Details: `l2m2-nsfw` `docs/experiments/h3-motion-and-keyframes.md`.
- **A measured exception to the ~246 s cold start, recorded in `AGENTS.md`.** A `/system_stats` call issued
  with the first submit of that session reported ComfyUI ready 7.14 s after the router selected it, with
  `torch_vram_total: 0` meaning the card had just been taken back from the evicted language model. The 246 s
  figure stays as the budget (measured 2026-10-15/17, never reproduced on this lane, and the row above still
  took 117 s end to end), but the boot is not what dominates a video row's wall time.

### Added (serving)

- Strata `4070-main-lite` (`carteakey/Strata`): created lean Ada-focused fork branch
  rooted on tag `v0.1.45`, cherry-picking hyper-connection launch reduction (`8645328d`, folding
  inject into down GEMV and merging gate/mean, cutting launches from 6 to 4 per HC read) and
  `STRATA_GR_NORM_FAST=1` register-split norm (`7ce60ad3`). Cherry-picked reasoning loop recovery
  fix (`9aafcbf0`, wrapping thinking into answer on repeated tokens inside `<think>`). Gated unreleased
  Qwen3.5 engine code (`src/qwen35/`), defaulted tests to `OFF`, set default CUDA arch to `89`, and
  stripped 172,853 lines of unused backends (Metal, SYCL, and ROCm tuning headers). Delivers 65.08 t/s
  steady decode and 72.9 t/s peak with a 73 MB binary (down from 78.7 MB), matching upstream v0.2.6
  performance without cross-architecture bloat. Switched `llama-swap.yaml` to serve this lean binary for
  the Platinum tier.

### Added (documentation)

- `docs/qwen38-flash-next-variant-ranking.md`: ranked architectural pitch and compatibility
  matrix comparing 30 community and upstream `Qwen3.8-Flash-Next` model variants against our
  RTX 4070 12 GB + 64 GB DDR5 rig, evaluating PLE isolation, GSQ-RCO routing, Strata dynamic
  VRAM caching, and llama.cpp serving constraints.
- Qwen3.8-Flash-Next refresh benchmark evaluation: refreshed Gold master to b11913 (22.77 t/s
  mean, 24.82 t/s peak, +77.3% decode jump over b11619), Experimental stack to b11923 with
  PR #30966 CPU-shared MoE cache misses (24.53 t/s mean, 26.99 t/s peak), and evaluated Strata
  v0.2.6 (65.53 t/s) against production v0.1.45 (63.83 t/s), retaining v0.1.45 for daily serving.

### Added (media lane)

- `media-models/minimax_h3_video.py`: MiniMax-H3 Ref2VA graph builder for the ComfyUI engine
  (`comfyui_auto` through llama-swap), plus `test_minimax_h3_video.py` (20 tests). It builds the API
  graph in Python (int8 ConvRot DiT via `UNETLoader`, `CLIPLoader` type `minimax`, video and audio
  `VAELoader`s, `MiniMaxH3ReferenceToVideo` with up to 9 `--ref-image` values addressed by their dotted
  finalized ids, `RandomNoise`/`BasicScheduler`/`KSamplerSelect`/`SamplerCustomAdvanced`/`BasicGuider`,
  then `VAEDecode` + `VAEDecodeAudio` + `CreateVideo` + `SaveVideo`) because the two shipped
  `workflows/minimax-h3/*.json` files are one 29-node UI document that differs only in the LoRA
  loader's `mode` field. It enforces the engine's own contracts instead of trusting the tooltip:
  frame counts must be `5 + 17k` at 24 fps (video VAE temporal compression; `--seconds 5` = 124 frames,
  `--seconds 10` = 243), dimensions are multiples of 32, `--ref-image-size` is `match|max`, and there is
  no negative prompt (the node outputs positive conditioning plus latent and `BasicGuider` takes one
  input, so wording is a content lever and not a veto lever). Other flags: `--turbo-lora
  NAME[:STRENGTH]`, `--sigma-shift VIDEO:AUDIO`, `--no-audio`, `--scheduler`, `--sampler`, `--te`,
  `--megapixels/--aspect` (default 0.2 MP = 608x352), `--check`, `--dry-run`, and `--warm-timeout`,
  which budgets the measured 246 s router cold boot.
  Measured on the RTX 4070 with this box's weights: 121-147 s per 5.17 s clip (124 frames, 0.2 MP,
  20 steps, warm engine, no Turbo LoRA), 96 s for a 39-frame clip when it is a session's first row
  (that row pays the 19.53 GiB DiT and 14.61 GiB text-encoder load), and holding the lane open costs
  ~22 GiB system RAM for the offloaded DiT plus 10.5 GiB VRAM. The identical 124-frame config measured
  136 s and 175 s in two sessions, so single-run deltas under ~30% are noise. Both installed
  text-encoder filenames (`qwen3vl_32b_minimax_h3_nvfp4_awq` and
  `qwen3vl_32b_heretic_minimax_h3_nvfp4`) resolve to the same inode on `/mnt/dev`, i.e. there is one
  uncensored encoder here, so `--te` has no stock counterpart to switch to until a 15.7 GB download
  lands. The harness, prompt packs, contact-sheet and motion-metric tools and the measured write-up
  live in the sibling `l2m2-nsfw` checkout: `runners/run-h3-ab.sh`, `tools/clip-sheet.py`,
  `tools/clip-motion.py`, `docs/experiments/h3-reference-to-video.md`.

### Changed (media lane)

- `media-models/qwen_image_21.py` budgets the router's cold start instead of reading it as a
  dead engine: the health check and the `/prompt` POST now wait like a boot (measured 246 s
  before `/system_stats` answered cold; the router holds `/prompt` open while it swaps - 5m45s
  observed, and a client that hangs up leaves a `499`, which is not an engine failure), and a
  slow `/history` round-trip is retried because the deadline, not one request, is the contract.
  `AGENTS.md` and `docs/migration/media-through-llama-swap.md` record the ComfyUI-through-the-
  router facts: cold boot, no LLM request while a batch runs (it evicts ComfyUI mid-render),
  dotted autogrow reference ids (`images.image_1`), input dir `vendor/ComfyUI/input/`, and
  `systemctl --user` for the router unit.

### Changed (breaking workflow)
- The TUI is now one workbench frame instead of eight fixed tabs: a toolbar row,
  a sidebar (Models by lane with router state dots, then Jobs), one pane for the
  current view, a message line and a status bar. `Tab` moves focus between the
  sidebar and the pane; below 100 columns only the focused side is shown. L3MS
  opens with the sidebar focused. The Download view keeps `Tab` for its fields;
  `Esc` on its table returns to the sidebar. See `docs/workbench-design.md`.
- Views replace tabs, with new function keys: `F1` Model, `F2` Chat, `F3` Jobs,
  `F4` Bench, `F5` Download, `F6` Model files, `F7` Maintenance, `F8` System,
  `F9` Log (`Alt+1`–`Alt+9` likewise).
- The Workbench and Model Ops tabs are removed. Their commands moved: model
  selection, filter (`/`), refresh (`r`), load (`L`) and unload (`U`) to the
  sidebar; bench scripts to the Bench view; GPU detail to the System view; the
  Activity box to the Log view; its layouts (`v`, `1`–`6`) to views. A test maps
  every former Workbench and Model Ops command to its new home.
- Enter on a model opens it (Chat for a language chat profile, the task form
  otherwise) and never loads it. Loading is `L`, which first names the model the
  load would evict and needs a second `L` to confirm; any other key cancels.
- Jobs `s` no longer unloads the resident model when nothing else is running;
  unloading is `U` in the sidebar.

### Added
- Full-precision `Q8_0` Per-Layer Embedding (PLE) n-gram table evaluation for `Qwen3.8-Flash-Next`
  (qwen4exp): added `qwen38-flash-next-plat-ple-q8` (Strata v0.1.45) and `qwen38-flash-next-ple-q8`
  (llama.cpp master b11718) router entries with zero VRAM overhead streaming from NVMe SSD.
- Upgraded all Platinum tiers (`qwen38-flash-next-plat`, `qwen38-flash-next-plat-vision`,
  `qwen38-flash-next-plat-abliterated`, and `qwen38-flash-next-plat-abliterated-vision`) to default to
  Strata v0.1.45 with the unquantized `Q8_0` PLE table and 4-slot conversation cache.
- Cyberpunk 3D Train generative acid test suite (`bench-models/challenge_3d_train.py` and
  `docs/challenges/`) establishing a 4-way generative matrix across Strata and llama.cpp:
  - Strata Q8_0: 74.8 t/s decode (+31.7%), 78.3% MTP draft acceptance, 1,023 lines Three.js r160.
  - llama.cpp Q8_0: 20.54 t/s decode (+143%), 660s wall clock (2.43× speedup), 1,009 lines Three.js.
  - Dedicated technical deep dive published at `docs/qwen3-8-flash-next-ple-precision.md`.
- Status bar: resident model, VRAM and RAM gauges, CPU usage, the fullest of
  `/home`, `/mnt/dev` and the models root, CPU governor and router endpoint, with
  warning and critical thresholds kept in one tested table (`src/ui/statusbar.rs`).
- Sidebar model rows show the newest bench decode rate for a llama-swap entry
  whose `-m` GGUF path exactly matches a bench result (and, when several entries
  share that GGUF, whose bench key names the entry), or "not benched".
- On launch the sidebar selects the resident model once the router reports it.
- The Model view shows what a profile is: the yaml entry's name and description,
  the server build (the `vendor/` checkout behind its `${…_server}` macro), GGUF
  file and size, notable flags (ctx, ngl, ncmoe, KV types, draft), Strata
  config, idle TTL, tasks, and up to five matching bench runs. Native task and
  result panels appear only for profiles that run foreground tasks.
- Sidebar rows take one line (rate right-aligned, `off` for disabled entries);
  the selected row adds a detail line. Engine entries (`proxy:` in
  `llama-swap.yaml`: ComfyUI, audio.cpp) get their own `engines` group, and media
  profiles show their engine's router state.
- The message line clips a long status instead of dropping its key hints.
- Router state (sidebar dots, status bar, the load warning) refreshes every 5 s
  from `GET /v1/models`, which never loads a model, so swaps by other clients
  show up; the router is authoritative for the resident model. Background
  refreshes leave the message line alone and log a failure once.
- Toolbar buttons come from the command registry; Tune is listed but dim until
  built (workbench plan step 2).
- Reload router (`R` in the sidebar, or the palette): the first press names the
  resident model it evicts and the `hooks.on_startup.preload` model it starts, a
  second `R` sends SIGHUP and runs as a Jobs entry. Any other key cancels. The
  job succeeds once the router answers with the resident model gone, and fails
  if the router journal reports `failed to reload config` (the old config keeps
  serving then). The preview uses the cached router listing; llama-swap's
  `/running` exposes no in-flight request count, so none is shown. It is blocked
  during Load/Unload and foreground native work. `l3ms do reload-router` and
  registry-level preconditions are deferred.
- `media-models/qwen_image_21.py` gained reference-image conditioning and a swappable
  encoder: `--ref-image PATH` (repeatable, up to 16) stages the file into ComfyUI's
  `models/input/` under a content-hashed name and feeds `TextEncodeQwenImage21`'s
  `image_1..16` slots, so the text encoder sees the reference and its VAE latents ride
  through every sampling step; the node's own `latent` output (sized to the first
  reference) then replaces `EmptyLatentImage`. `--ref-resolution` sets the reference
  pixel budget (default 1024, `0` keeps each reference's own size). Also `--extra-lora
  NAME[:STRENGTH]` (repeatable, chained through `LoraLoaderModelOnly`), `--te NAME`
  to swap the text encoder for A/B, and `--url`.
- The same generator now speaks llama-swap's language: with no `--url` and no
  `L2M2_COMFY_URL` it targets `$LLAMA_SWAP_URL/comfyui` and authenticates with
  `Authorization: Bearer $LLAMA_SWAP_API_KEY`, because ComfyUI is the router's
  `comfyui_auto` engine. GPU exclusivity is therefore skipped in router mode (the
  router arbitrates the swap itself); direct-ComfyUI runs still refuse a busy card.
  The no-reference, no-LoRA workflow graph is byte-for-byte the stock one.

### Removed
- Param Builder commands are hidden from the palette and help: their tab was
  removed earlier and they did nothing. The Tune utility replaces them.
- The layered stack-settings layer: `media_toolkit_root`, `decisions_toolkit_root`,
  `artifact_root`, `gpu_policy` and `task_defaults`, with `L3MS_MEDIA_TOOLKIT_ROOT`,
  `L3MS_DECISIONS_TOOLKIT_ROOT`, `L3MS_ARTIFACT_ROOT`, `L3MS_GPU_POLICY` and
  `L3MS_TASK_DEFAULT_*`. Nothing in production read the last three; both manifests
  now always load from the repository root. An old `settings.json` with a `stack`
  key still loads (unknown fields are ignored) and drops it on the next save.

### Changed
- Flatter, denser chrome: the boxed three-row tab strip is now a single row of
  numbered chips (selected tab filled), returning two rows to every screen, and
  the header shows the currently loaded model. Model and router states carry a
  dot (`● loaded`, `◐ loading`, `○ unloaded`), and the GPU panel shows VRAM and
  RAM gauges.
- The Activity log pane fits its content (3 to 5 rows) instead of always taking 5,
  returning working space to every tab while the log is short.
- Maintenance tab: the script list and editor now end on the same row (the editor's
  hint line no longer misaligns them). Chat's header shows `system: —` for an empty
  system prompt, matching `model: —`.
- Stack tab gains a **Router** column with the live llama-swap state (`loaded`,
  `loading`, `unloaded`) for profiles the router serves, and `—` for everything
  it does not list (never guessed). `r` now refreshes the router state as well as
  the manifests, so one screen shows what is loaded across lanes.
- Command palette (`Ctrl+P`) lists the current screen's commands and global ones
  first instead of one flat list of all 102, keeps every other command searchable,
  and is wide enough that descriptions no longer truncate at 80 columns.
- Reconcile pending main-checkout media changes: retain FLUX.3 support and its
  shared ComfyUI pin while preserving LTX/YuE2 workflow routing and the Turbo
  downloader fix. Preserve unrelated VAE aliases during FLUX.3 setup.
- Prefer shared engines: LTX and YuE2 use the existing ComfyUI workflow runner
  instead of root Python executors. ComfyUI defaults to llama-swap's `/comfyui`
  route, preserving confirmed TUI credentials and isolating custom-endpoint keys.
  Add native API workflow recipes and MP4 output compatibility; real-model
  acceptance remains pending. Expand the shared audio.cpp label beyond Breeze.
- HeartMuLa and H3 audio tasks use llama-swap's native audio.cpp task route;
  H3 video keeps its MP4 post-processing path. Validate routed output directories
  before synthesis. Real-model acceptance for these paths is tracked in TODO.
- Dashboard: profiles declared in `llama-swap.yaml` but with no measured throughput
  (`"tps": null` in `docs/dashboard-meta.json`) are listed under "Declared, not yet
  measured" and never ranked; the generator no longer needs invented figures.
  `qwen38-flash-next-plat-abliterated-vision` is the first such profile, which also
  unblocks regenerating `docs/generated-models.js`.
- Declare `audiocpp_auto` and `comfyui_auto` in `llama-swap.yaml` so llama-swap owns
  speech and image engines (`/audiocpp/`, `/comfyui/`); add
  `toolkits/l2m2/maintenance/test-audiocpp-via-llama-swap.sh` and a CPU-verified
  four-mode Breeze run. CUDA verification is pending an approved GPU window.
- TUI adopts the Signal / 03 palette from `docs/interface-direction.md`: ink-graphite
  surface fill, phosphor-mint focus and selection, readable secondary text
  (contrast-tested at 4.5:1), and a header that shows the language, media and
  decisions lane signatures. Remove the unused falling-trail boot animation.
  The Stack tab now colours each profile's lane (language mint, media cyan,
  decisions amber) and its selected-profile panel border, and no longer advertises
  the removed `o observe` key; README and palette keywords no longer describe the
  deleted coordinator commands.

### Breaking changes
- **Fold the `l2m2` and `l3ds` toolkits into the repository root** (`toolkits/` is
  gone). Same relative layout, so wrapper scripts and manifests keep working:
  `media-runtimes.json`, `decision-runtimes.json`, `audiocpp-server.json`,
  `media-models/`, `decision-models/`, `workflows/`, `suites/`, `maintenance/`,
  `prompts/`, `runtime-locks/`, `requirements/`, `models/*-files.txt`; the media
  downloads config is `model_downloader/media_models_config.json`; l2m2's docs are
  flat in `docs/` (start at `docs/media-models.md`, `docs/decision-toolkit.md`).
  The two standalone Rust CLIs (`l2m2`, `l3ds`) and their CI job are removed: use
  `l3ms --list stack`, `l3ms --run-profile …`, the wrapper scripts directly, and the
  new `decision-models/bench_profile.py` (replaces `l3ds --bench`). The decisions
  Python environment is now `.venv-decisions` (the root `.venv` belongs to the
  downloader). Python and shell checks for both lanes run in the root CI. Their old
  CHANGELOGs, AGENTS and READMEs are archived in `docs/migration/history/`. Retired
  with the fold: the `l3ds` Nagi coordinator probe and its test.
- Retire two more direct lanes from the root workbench (standalone toolkit scripts
  are untouched): CUDA Nagi/Laya local decisions (`nagi-smol`, `nagi-big`, `laya-en`;
  use `vllm-d3-flash` or `cloudflare-clef-flash`, or `nagi-smol-cpu`) and H3
  **video** (H3 music/tts stay routed through llama-swap). Removes the CUDA
  decision executor, the H3 script executor and its RGB24/MP4 validators, and the
  TUI's CUDA concept. Blender headless is now the only profile that needs the
  idle-GPU window.
- Remove the HeartMuLa direct-script executor and recipe (and their tests): HeartMuLa
  music runs through llama-swap's `/audiocpp/` route, so it no longer counts as a
  GPU-window profile. Only H3 video, CUDA Nagi/Laya decisions and Blender still use
  the idle-GPU window.
- CUDA Breeze-TTS-2 speech (`media:breeze-tts-2`) now runs through llama-swap's
  `/audiocpp/` route from both the CLI and the TUI instead of the shell script and
  an idle-GPU window: standard, design, clone and streaming (`breeze-tts`,
  `breeze-clone`, `breeze-stream` in `toolkits/l2m2/audiocpp-server.json`). It needs
  `LLAMA_SWAP_URL`/`LLAMA_SWAP_API_KEY` (CLI) or a confirmed Chat connection (TUI)
  and no `L3MS_NATIVE_GPU`. Output files and validation are unchanged. The CPU
  profile still runs its script.
- Remove the opt-in resident llama-swap pause/restore handoff
  (`resident_llama_swap` in `L3MS_NATIVE_GPU`; `L3MS_NATIVE_GPU` documents that
  member as unknown now, so existing configs that set it are refused). llama-swap
  swaps speech and image engines itself (`audiocpp_auto`, `comfyui_auto`; CUDA
  verified on the live router). The idle-GPU check for direct scripts, the KDE
  desktop baseline and the recovery marker remain. `resident_unit.rs` becomes
  `desktop_gpu.rs`. Net `src/` change: about -1,670 lines.
- Remove the retained-ID coordinator clients: the CLI flags
  `--coordinator-status`, `--coordinator-cancel`, `--request-results`,
  `--request-output`, `--artifact-chunk` (with its `--artifact-*`, `--request-lane`,
  `--after-cursor`, `--result-page-bytes` options) and `--coordinator-socket-dir`,
  the Stack tab's observe (`o`) mode and retained-ID panel, and the `ipc`,
  `local_ipc`, `result_buffer`, `result_consumer`, `client` and
  `coordinator_workbench` modules. Stack `c` now cancels the active foreground
  native task. Net `src/` change: -11,123 lines (68,873 to 57,750).
- Remove the `coordinator_socket_dir` stack setting, its CLI override and the
  `L3MS_COORDINATOR_SOCKET_DIR` variable. Existing `settings.json` files that
  still contain the key load normally; the key is ignored.
- Retire the branch-added `--coordinator-managed-session` server and hidden
  engine/job helper entrypoints, with their private transport, ownership stores
  and duplicate chat implementation. Native CLI/UI execution, the actual Chat
  client, legacy retained-result queries and existing disk records remain.
  Remove the two prototype isolation probes; their history and snapshots remain
  recoverable. No installed runtime or original checkout is removed.
- Router-native d3/Clef decisions now require llama-swap v262+ and use its
  `/v1/systemone` endpoint with the model in JSON. Remove the legacy per-model
  passthrough path; no fallback or inference retry is introduced.
- Remove the unused generic runtime-switching protocol and simulated adapters.
  Keep the cancellation, deadlines and cleanup bounds used by actual workflows;
  no live GPU guard or service control is removed.
- Retire the branch-added Stack coordinator task-form submission fallback and
  its envelope builder. Supported forms use the foreground native runner;
  unsupported profiles refuse without dispatch. Keep retained-ID observation,
  cancellation, results/history and original standalone commands. No external
  engine or stored request is changed; no replacement daemon is introduced.
- Remove the retired CPU coordinator's dispatch loop, worker module and their
  private helpers. Direct CPU execution and original tools remain. This removes
  code rather than disabling tests for a still-supported workflow.
- Retire branch-added `--coordinator-cpu-daemon` and its CPU-only configuration/
  launcher. CPU-local decisions already share the direct CLI/UI native runner;
  no listener or daemon is needed. Retain native workflows and original
  standalone tools; no running service or stored history is changed.
- Retire branch-added `--coordinator-http-gateway`, its launcher and custom HTTP
  transport. Direct workflows use native engine endpoints; retained private
  coordinator actions and original standalone tools are unchanged. No proxy
  replacement, service change or permanent cutover is introduced.
- Retire branch-added generic `--request-submit` envelope-file submission and
  the Stack Catalog `s` action. Use typed forms (`f`) or `--run-profile` for
  supported native tasks. Keep retained-ID observe/cancel,
  native tasks and original standalone workflows. The historical file-submit
  Nagi probe now refuses `--run` before any daemon/model work.
- Extracted image/audio/video tooling into the standalone `l2m2` repository.
  Removed `--media` and `--list media`; `--list all` no longer needs a media
  manifest. Moved Qwen Image/Edit and LTX download entries and media docs.
  Vision-capable LLMs and embeddings remain in L3MS.
  Use `l2m2 --media FILTER --extra ARGS` for extracted generation workflows.

### Added
- **Serving TTL, Cold-Boot Retries & Compaction Anti-Thrashing (2026-10-15)**:
  - Replaced `ttl: 0` (pinned) with **`ttl: 3600`** (1-hour idle timeout) across all Platinum tiers in `llama-swap.yaml`, preventing perpetual ~30W GPU idle power draw and 47 GB RAM lock-in while preserving a generous active pairing runway.
  - Added 35-second cold-boot retry loop with backoff and graceful abort handling to `no-thinking-compaction.ts`, eliminating `Connection error` failures during on-demand Strata cold starts (~25s load).
  - Configured `"supportsFinishReason": false` for the `llama-swap` provider in `models.json` and `no-thinking-compaction.ts`, resolving `Stream ended without finish_reason` during Strata SSE generation completions.
  - Eliminated compaction thrashing on 128k context by scaling `keepRecentTokens` from default 20k down to **`8192`** and `reserveTokens` to **`16384`** in `settings.json`, slashing post-compaction context from ~60k down to ~12k–15k tokens and expanding working runway from ~38k to **~100k tokens**.
  - Injected clean distillation instructions into `no-thinking-compaction.ts` (*"Condense completed tasks into high-level bullet points under 1.5k tokens; drop resolved debugging steps and intermediate tool output"*) to prevent summary snowballing.
  - Integrated `remote-pi` (v0.7.0) mobile extension with QR pairing and camera attachment directly routed into `abliterated-vision`.
  - Documented 128k context ceiling architecture and 256k VRAM/RAM penalty in `docs/strata-evaluation-internal.md` §11.1 and `agentdex`.
- **Qwen3.8-Flash-Next Refresh & Strata v0.1.44.1 Promotion (2026-10-14)**:
  - Upgraded Strata from `v0.1.40.2` to `v0.1.44.1`, delivering **62.20 t/s steady decode** (probes: 59.6–64.8 t/s, peak burst up to 90.2 t/s) under verified `performance` governor (vs 58.08 t/s for v0.1.40.2; +31.8% under powersave) with expert cache hit rates reaching 75–78% while maintaining 100% needle-in-a-haystack retrieval accuracy and full 128k context support in 11.7 GB VRAM.
  - Upgraded llama.cpp Gold from master `b11475` to `b11619` (`683bbc0dc`), delivering **+30.2% decode speedup** (12.84 vs 9.86 t/s) and **+27.8% prefill speedup** (526.0 vs 411.5 t/s @ 8k prompt), natively incorporating upstream `llama-moe-cache.cpp` and kernel fusions.
  - Standardized before/after A/B benchmark suite executed and recorded in `logs/results/qwen38-refresh-ab.jsonl`.
  - Promoted Strata v0.1.44.1 in `llama-swap.yaml` across Platinum (`qwen38-flash-next-plat`, `strata`, `plat`), Platinum Vision (`qwen38-flash-next-plat-vision`, `strata-vision`), and Platinum IQ3_S tiers.
  - Added abliterated / uncensored tier **`qwen38-flash-next-plat-abliterated`** (alias **`abliterated`**) based on `SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF` (IQ3_XXS). Identified byte-identical PLE Shard 2 (`316b46f3a2db...`) to save 28.8 GB disk/transit. Automated runtime pack generation via `maintenance/download-abliterated.py`.
  - Added abliterated multimodal tier **`qwen38-flash-next-plat-abliterated-vision`** (alias **`abliterated-vision`**) combining SC117 unaligned weights with CPU-offloaded `strata-vision` (`mmproj-F16.gguf`) image encoder and conversation caching, exposed through `llama-swap` and tracked in `pi` `models.json`.
- **Humanizer 12B (`humanizer-12b`, alias `humanizer`, 2026-10-13)**: fine-tuned
  `google/gemma-4-12B` text-rewriting model from `jialinyyzz/humanizer` for transforming
  AI drafts into natural human prose while strictly retaining all facts, numbers, dates,
  and names. Downloaded `humanizer-12b-Q6_K.gguf` (10.0 GB) and verified `prompt_format.json`
  (sha256 fingerprint `cc51d66b4c593fbe`). Served via `llama-swap` with full GPU offloading
  (`-ngl 99`, ~10.5 GB VRAM), `--jinja` chat template support, 8k context, and author-specified
  sampling parameters (`temp=1.0, top_p=0.95, top_k=0, min_p=0.0, repeat_penalty=1.0`).
  Added benchmark script `bench-models/bench-llama-humanizer.sh` and verification self-test
  `maintenance/test-humanizer.py`.
- **Post-v0.1.40.2 Qwen3.8-Flash-Next optimization campaign (2026-10-13)**:
  documented the next Strata/llama.cpp experiment queue and promotion gates in
  `docs/strata-evaluation-internal.md` §16. Added
  `bench-models/bench-strata-lookahead-ab.sh` for an interleaved, environment-
  captured `STRATA_LOOKAHEAD` on/off A/B using the production IQ3_XXS, MTP and
  K8V4 configuration. The first campaign targets avoidable router-prediction CPU
  contention after the expert complement is fully resident in GPU/RAM.
- **vLLM-SR Decision 3.0 endpoint (`vllm-d3-flash`, 2026-10-12)**: d3-flash 9B
  (Q8_0 + mmproj-BF16, `ggml-org/vllm-d3-flash-GGUF`) served by a new
  `vendor/llama.cpp-d3` worktree pinned at master `efe3626b1` (#30383 vllm-d3
  support), macro `d3_server`. Text + image choice/noul/score decisions with
  probabilities via `POST /upstream/vllm-d3-flash/v1/systemone` (llama-swap
  v247 does not route `/v1/systemone` directly). Non-causal model, so the
  whole prompt must fit one ubatch: `-c 8192 -b 8192 -ub 8192`, 11.5 GB VRAM.
  ~0.45 s text, ~1.8 s with a 1024x768 image.
- **Cloudflare Clef-Flash endpoint (`cloudflare-clef-flash`, 2026-10-12)**: Clef-Flash 9B
  (Q4_K_M + mmproj-BF16, `ggml-org/Clef-Flash-GGUF`) on the same `d3_server` build.
  Joint decision head, so the image is read once per request: warm ~0.09 s text,
  ~0.5 s with an image + 4 questions (1.1k prompt tokens vs 3.4k for d3), 8.9 GB VRAM.
  `POST /upstream/cloudflare-clef-flash/v1/systemone`. d3-flash description corrected
  to warm figures (~0.11 s text, ~1.7 s image).
- **Decision model docs and GGUF decision check (2026-10-12)**: `docs/decision-models.md`
  (served models, warm latency, why d3 image requests cost about N× Clef's, Jev Decision
  Index snapshot, header-checked GGUF list, untested candidates).
  `maintenance/gguf-decision-check.py` range-reads a remote GGUF header and reports
  whether it carries `<arch>.decision.type`.
- **`/add-decision-model` workflow (2026-10-12)**: `.claude/commands/add-decision-model.md`
  covers decision-type support check, `llama.cpp-d3` worktree build, VRAM sizing,
  standalone and router smoke tests (`/upstream/<id>/v1/systemone`), and L3DS
  catalog registration.
- **Jev Classifier Triage Workflow (2026-09-30)**: Wired TypeSafe `jev-latest` into
  pi through the `codemode` tool (`~/.pi/agent/auth.json` credential,
  `defaultTools: ["+codemode"]`). Added `maintenance/codemode/jev-bench-triage.js`
  (steady-state / evidence-strength / comparability / memory-spill judgment over
  `bench-models/logs/results/*.jsonl` plus bench-log system frontmatter) and
  `maintenance/codemode/jev-log-triage.js` (serving-ready, failure class, and
  llama-swap action choice over server logs, router journal, and a GPU/RAM
  snapshot), exposed as the `/jev-bench` and `/jev-log` project prompt templates.
  Workflow, verified runs, and limits documented in
  `docs/pi-jev-classifier-workflow.md`.
- **Strata Platinum Tier (`qwen38-flash-next-plat` / `strata`) Integration (2026-09-30)**:
  - Downloaded and verified ISTA-DASLab GSQ-RCO IQ3_XXS quant (`Qwen3.8-Flash-Next-GSQ-RCO-IQ3_XXS`, 71.2 GB across 2 shards).
  - Built native SM89 Ada Lovelace `strata` engine (v0.1.30) linked against master GGML in `vendor/strata`.
  - Configured native MTP draft layer (`mtp-q2_0.gguf`, 0.889 GB) and dynamic expert VRAM caching (3,086 hot experts cached in VRAM, 5.04 GiB).
  - Deployed `qwen38-flash-next-plat` (and alias `strata`) to `llama-swap.yaml` on port `${PORT}` with 65k context and K8V4 KV cache.
  - Benchmarked live throughput: **53.5–62.6 t/s steady decode on real-world code and complex reasoning**, **90.2 t/s peak decode** (97.0% MTP acceptance), and **1,138–1,821 t/s prefill** (5x–10x faster than llama.cpp).
  - Verified exact output equivalence against `llama.cpp` under greedy decoding, and verified probabilistic sampling sensitivity across temperatures ($T=0$ to $T=1.2$).
  - Authored comprehensive architecture and empirical report: `docs/strata-evaluation-internal.md`.

### Changed
- **Strata Output Clamping & Context Safeguards (2026-10-07)**:
  - Enabled `--fit-max-tokens` (PR #545) across all Platinum tiers (`qwen38-flash-next-plat`, `plat`, `strata`, `qwen38-flash-next-plat-vision`, `plat-vision`, `strata-vision`, `qwen38-flash-next-plat-iq3s`) in `llama-swap.yaml`.
  - Added `"fit_max_tokens": true` in `vendor/strata-latest/strata-iq3_xxs.json` and `vendor/strata-latest/strata-vision.json`.
  - Eliminates `400 invalid_request_error` exceptions on near-capacity prompts by dynamically shortening `max_tokens` to fit available context headroom (`max_new = max(1, room)`).
- Moved the `model-inventory-manager` Codex skill to [skillrex](https://github.com/carteakey/skillrex/tree/main/skills/model-inventory-manager) (history preserved); dropped the stale May `.skill` bundle and the now-empty `codex-skills/` directory.
- **Unified QSA Sparsity Stack V2 & MTP Refresh (2026-09-29)**:
  - Refreshed gold master binary (`vendor/llama.cpp-master`, macro `qwen38_master_server`) to tag `b11241` (commit `1c4729414`). Delivers steady prefill increase of 148.8 → 179.8 t/s (+20.8%) via GDN RMS_NORM+SCALE CUDA fusion (#29393) and causal attention fixes (#28751), reaching up to 22.11 t/s peak decode.
  - Assembled and deployed **Unified QSA Sparsity Stack V2** in `vendor/llama.cpp-exp-stack-v2` (`build 11268`, commit `f382a59e3`) onto `llama-swap.yaml` for both `qwen38-flash-next-mtp` and `qwen38-flash-next-exp`:
    - Core PRs: Daniel Han PR #28243 (updated Sept 28, 2026), Rhonstin #28699 (incremental pooled-key cache), Abdel Darwish #28213 (gather-based sparse decode), Akio Nishimura #29166 (multi-sequence block bias indexing).
    - Cherry-picks: Aman Gupta PR #29599 (`madvise` row prefetching for PLE tensors on NVMe), Inovello PR #28671 (radix-select TOP_K for CUB fallback), kh0pper PR #28569 (`-sm tensor` multi-GPU scheduler fix).
    - Reverted PR #28118 (`LLAMA_STATE_SEQ_FLAGS_ON_DEVICE`) due to prompt checkpoint abort (`state_seq_set_data`) during non-speculative queries.
  - Sized MTP tier (`qwen38-flash-next-mtp`) with `-ncmoe 46` under 11,025 MiB VRAM (>1.25 GB headroom), achieving **25.32–27.06 t/s aggregate decode** (+26% to +31% over previous 20.65 t/s MTP) with **97.4%–100% draft acceptance** (2.76–2.93 tokens/round).
  - Upgraded Gold tier (`qwen38-flash-next`) context window to **96k context** (`-c 98304 --parallel 1 --fit on --fit-target 512`), consuming 11,302 MiB VRAM with 896 MiB safe headroom and delivering steady 20.5–22.1 t/s decode.
  - Characterized context scaling ladder across context depths (16k vs 32k vs 48k vs 64k vs 96k): identified the symmetrical draft context bottleneck where MTP excels under 16k (+33% over Gold), while Gold takes the lead past 32k (+25% at 48k, +15% at 64k) by dedicating slack VRAM to packing 4 MoE layers on GPU.
  - Evaluated ISTA-DASLab GSQ-RCO GGUF quantizations (`Q2_0`, `IQ2_XS`, `IQ3_XXS`, `IQ3_S`): documented that `IQ3_XXS` (3.0 bpw, 47.0 GB weights) retains 99.4% task recovery and could save 7.5 GB host RAM vs AtomicChat AD-4.27bpw if disk space allows (currently gated on 15.4 GB free NVMe space).
  - Documented technical comparisons between Autoregressive MTP (Daniel Han PR #28243 with `ctx_other` tensor borrowing) and block-parallel DFlash, and mathematically analyzed KV cache quantization asymmetry (`-ctk q8_0 -ctv q4_0` vs `-ctk q4_0 -ctv q8_0`).
  - Confirmed 3x faster cold prefill (135.2 vs 32.9–49.8 t/s) via Aman Gupta's PR #29599 `madvise` row prefetching on SSD-offloaded PLE layers.
- Reconcile the current upstream-first checklist and record real standalone
  Blender GUI/MCP scene round-trip evidence, separately from its software-Wayland
  shutdown crash and still-open root/GPU acceptance. No installed runtime change
  or new execution layer is introduced.
- Exclude explicitly advertised decision models from Chat's default and picker,
  while preserving them for native decision forms and general model actions.
  Apply the same filter to explicitly non-text media/embedding outputs; retain
  text-output vision models and unknown/older-server capabilities. No model probe
  or separate registry is added.
- Add bounded optional image data URLs to native d3/Clef decisions in CLI, UI
  and standalone L3DS, refusing unsupported profiles without dispatch. Account
  for the complete input envelope and preflight Clef's required instructions.
- Handle a closed stdout pipe locally in `--list stack`; preserve other output
  errors and leave inference/process signal behavior unchanged.
- Prepare opt-in native Comfy serving guidance without changing the live config
  or adding a launcher. Verify existing job-client proxy-prefix/auth behavior
  offline; passthrough remains distinct from GPU and real-job acceptance.
- Revise the simplification plan toward llama-swap-native routing and lifecycle
  ownership. Prioritize a v265 compatibility/gap audit and caller-first deletion
  over expanding custom switching infrastructure; no live service is changed.
- Port d3-flash and Clef-Flash decision recipes and standalone profiles. Shared
  CLI/UI decisions reuse the configured authenticated llama-swap connection,
  native typed responses and remote-uncertainty handling without a new worker.
  The site lists them under Decisions, not token-generation rankings. No live
  model, service, installation or download is changed; live acceptance is pending.
- Show speech artifact filenames before long absolute paths so completed WAVs
  remain identifiable in narrow terminals; retain the full path and metadata-only
  history behavior.
- Bind the opt-in KDE baseline to the actual packaged wrapper executable and
  its direct compositor child, not argv[0] alone. Document the cooperative local
  session trust assumption; no privilege escalation or desktop restart.
- Add explicit verified-KDE desktop baseline support to the existing native GPU
  observation. Pin the fixed packaged unit and native compositor identity;
  preserve idle-memory bounds, unknown-claimant refusal and default-off behavior.
  No desktop stop/restart, arbitrary PID exemption or automatic service change.
- Show retained decision answers before optional native metadata in bounded
  result panels, and explicitly direct uncertain remote completions to endpoint
  verification before retrying. Admission safety and observer precedence stay
  unchanged.
- Run toolkit CI on root Rust toolchain changes and smoke-test the documented
  root stack listing without starting models or services.
- Compact native decision JSON in the Stack result panel so a short terminal
  shows the answer immediately instead of only opening array/object brackets.
- Verify Comfy job snapshots against the toolkit's exact native setup pin rather
  than only synthetic terminal envelopes. Clarify that its scoped job contract
  requires no custom server patch; pending cancellation can still be unconfirmed
  because dequeued jobs leave no terminal history. No endpoint or service change.
- Keep all eight tab labels visible in narrow terminals and show native/Chat
  guidance by default in Stack, with retained-ID observation still explicitly
  configured. No new worker, dispatch mode or daemon is introduced.
- Refresh Nagi readiness documentation to distinguish cached offline CPU
  execution from clean installation, CUDA, accuracy and explicit SemIf demos.
- Add an explicit fixed resident llama-swap pause/restore opt-in to the shared
  native GPU owner. Capture configured state and ready model IDs, stop/start at
  most once, verify whole-cgroup/device release, restore ready models through
  bounded native routes, and retain the recovery marker on uncertainty. Default
  idle-window behavior is unchanged. No new daemon, unit installation, durable
  crash journal or live GPU acceptance claim.
- Prepare resident-service handoff safety: the shared NVIDIA probe can verify
  only caller-checked service claimants without claiming GPU idle, and the
  branch's llama-swap unit template stops its whole control group. No live unit
  was installed/reloaded; automatic handoff/restoration remains pending.
- Wire Blender headless Python/render/image tasks through the shared CLI/UI
  foreground runner and idle-GPU admission. Keep scene-selected backends and
  external GUI/MCP ownership; do not fabricate CUDA selection or code artifacts.
  Render results have private bounded PNG-header checks. Real rendering remains
  unverified; no installs, service changes or new worker/daemon.
- Prepare Blender's existing wrapper for single-action headless integration
  without changing default standalone GUI/MCP commands. Keep Python failures
  nonzero and render targets predictable; shared root dispatch and real Blender
  acceptance remain pending. Reconcile the next-work index without losing gates.
- Run prepared LTX-2.5 video/music through the shared script-media owner and
  explicit idle-GPU window, retaining native synchronized audio/video and image
  conditioning. Pin its MP4 output and require its existing Python environment
  offline; no automatic setup, service takeover or live quality claim.
- Run native H3 music/TTS/video through the same script-media foreground owner
  and explicit idle-GPU window. Pin WAV/raw-video/MP4/temp outputs to the private
  job directory, validate RGB24 metadata/payload and optional MP4 headers, and
  retain native raw-only success when muxing tools are absent. Do not reinterpret
  H3 input as Breeze speech or a Comfy graph. No install, service takeover or
  live CUDA/codec/quality acceptance claim.
- Run declared HeartMuLa music through the existing native recipe, foreground
  CLI/UI owner and explicit idle-GPU window. Keep native argv/prompt/lyrics
  ephemeral, pin both output controls to a private job directory, and validate
  its final WAV with the existing audio checks. No service takeover, implicit
  download, simulation, inference retry or live music-quality claim.
- Route declared CUDA-local Nagi/Laya and Breeze tasks through the existing
  foreground native owner. Require explicit operator-managed idle GPU config,
  reuse advisory locks and bounded pre/post idle probes, and retain one recovery
  marker after interruption/uncertain release. No automatic service takeover,
  inference retry, device fallback or live GPU acceptance claim.
- Correct native model controls for the pinned llama-swap contract: unload only
  the selected model through its scoped route, rather than the unload-all route
  with an ignored JSON body. Load through one routed native health request;
  encode model identifiers, preserve endpoint prefixes and refuse redirects.
  These actions do not prove GPU release or idle work and are not auto-retried.
- Run hosted TypeSafe Jev/SystemOne decisions through the existing native recipe
  and foreground worker using an explicitly prepared hosted interpreter. Disable
  SDK retries for this path and preserve remote uncertainty after child cleanup;
  return native answers/usage without payload history. Correct the provider model
  identifier to `jev-latest`; keep profile IDs and standalone retry defaults.
- Extend direct CPU Breeze to cloning with required reference audio/transcript
  and optional chunked TTS mode. Reuse the recipe, worker, WAV/chunk validation
  and private result paths; keep hidden form inputs out of unrelated modes.
  Chunk retrieval after completion is not live UI audio playback.
- Route declared Comfy workflow forms and CLI tasks through the existing native
  adapter and foreground worker, without coordinator submission. Record a fresh
  job ID before one submission, cancel only that job, and privately download
  terminal outputs. Require explicit scoped-server compatibility; do not manage
  services, retry inference or equate terminal state with GPU release. Live
  transport/media acceptance remains pending.
- Extend the existing CPU Breeze CLI/form/runner to offline voice design with
  strict text/instruction input, shared WAV output validation and CPU-only backend.
  Reuse one route predicate, worker and artifact path; keep cloning/streaming gated.
  Verify a real cached-weight CPU run and process release, without service changes.
- Restore dashboard manifest/display consistency for explicit CPU Breeze and
  Nagi profiles. Label CPU speech as standard-only, preserve separate native
  latency versus whole-CLI speech evidence, and link a portable setup/evidence
  summary without host paths. Preserve language ranking; no publication is made.
- Run native embedding batches through the existing language adapter from CLI
  and the shared foreground UI owner, without coordinator IPC/caller IDs.
  Reuse committed Chat endpoint credentials, validate exact model selection,
  return bounded vectors/native usage, and persist metadata only. Distinguish
  remote completion uncertainty from local process cleanup; block overlapping
  Chat sends while embedding completion is unconfirmed. Transport acceptance
  remains pending because this session forbids local socket operations.
- Open Stack language chat profiles in the existing Chat tab with exact model
  selection and the current committed connection. Preserve drafts/conversations;
  do not connect, send or load automatically. Retire the duplicate raw-turn chat
  form while keeping embedding/media forms and coordinator observation controls.
- Extend the shared direct CPU operation and foreground UI job owner to standard
  Breeze speech. Add strict `--task tts` text input and private `--output-dir`
  artifact delivery, without a socket or daemon. Declare a separate CPU profile;
  preserve CUDA defaults and standalone exact-profile selection. Verify a real
  offline CPU run and validated WAV; GPU switching remains unfinished.
- Add direct, bounded Linux CPU-local Nagi/Laya decision execution shared by
  the native task form and `--run-profile --task --input`, without a coordinator
  socket. Add an explicit `nagi-smol-cpu` profile; preserve existing CUDA profiles
  and require installed runtimes/weights rather than implicit fallback/downloads.
- Reorient monorepo delivery around a smaller native-engine wrapper, shared
  operator workflows and substantial control-code reduction. Defer hardened
  daemon/IPC/crash-recovery infrastructure as required delivery scope; retain
  current gated code until replacement workflows pass and displaced code can
  be removed safely. Record the revised plan, LOC baseline, parallel dependency
  audit and caller-first replacement/deletion sequence.
- Preflight the complete retained-service batch before startup cleanup sends
  any Stop, preventing partial cleanup when a later intent is unsupported or
  unverifiable. Keep mixed-runtime recovery gated pending durable Stop stages
  and exact job/history association.
- Deliver completed managed Comfy/Breeze artifacts through additive v3,
  read-only coordinator chunks and an explicit `--artifact-chunk` CLI command.
  Pin published files behind exact request/reference matching, require durable
  success and retained results, bound reads to 64 KiB, and require version-token
  continuity. Preserve v1/v2 and standalone behavior; do not restore file access
  from history, retry inference, or expose arbitrary paths/static directories.
- Wire opt-in managed Comfy workflows through the worker/main-thread durable
  candidate handoff and separately verified backend acknowledgments. Use fresh
  private per-job output/user directories, exact owned-engine release before
  output publication, and pinned no-follow artifact reference validation.
  Preserve language-only defaults and standalone paths; full artifact-client parity,
  crash-safe multi-runtime recovery and real mixed-runtime acceptance remain open.
- Preserve verified Comfy virtual-environment interpreter invocation through
  isolated supervisor handoff, rechecking its filesystem association before
  execution. Keep ordinary launch semantics unchanged and reject unsupported
  model-path arrays/expansion instead of passing invalid configuration to Comfy.
- Persist managed Comfy candidate UUID and exact payload-free supervisor
  generation atomically before a distinct non-restorable dispatch permit.
  Add an exact-generation native session with fixed peer-verified submit,
  status and one-shot scoped cancel operations, preserving legacy adapter paths
  and health-response limits. Tighten exact cgroup leaf/PID metadata validation.
  Concrete worker dispatch, artifact integration and live acceptance remain open.
- Require and validate exact native decision metadata in the bounded CPU Nagi
  acceptance harness; retain one-submit/no-replay and verified process cleanup.
  A real offline CPU rerun passed, without service-manager or GPU changes.
- Show optional native decision metadata in the explicitly observed private
  TUI result panel and include it separately in bounded CLI JSON exports.
  Preserve absent-field compatibility and answer shapes; keep native timing
  distinct from coordinator timing and provider usage distinct from chat tokens.
- Bind native health connections to an opaque exact owned-service generation,
  revalidating retained intent/manager state after verified socket connection.
  Restored Stop-only handles cannot produce this identity; it is comparison
  evidence, not replay or dispatch authority. Comfy permit persistence remains
  a separate integration gate.
- Retain optional native decision latency and provider-specific usage in one
  transactional result append for CPU and managed local jobs. Answer-only pages
  stay unchanged; new metadata events require upgraded clients. The consumer
  exposes typed metadata separately, without inventing metrics or changing the
  answer-only output export. TUI display remains follow-up work.
- Add explicit shutdown-accounting regression coverage: resident-router cleanup
  cannot stand in for unproven local-job cleanup or release its reservation.
- Compose opt-in allowlisted Breeze/local Nagi/Laya jobs with the managed
  language worker and coordinator admission. Finalization retains one exact
  Stop receipt, freshly checks cgroup/device release and artifacts on retries,
  and retires the service intent before publishing. Preserve native failure
  categories and legacy language-only configuration defaults. Crash recovery,
  Comfy worker integration and real mixed-runtime acceptance remain unfinished.
- Add pinned private request/result packets and durable one-shot execution
  claims for owned Breeze/local-decision jobs. Bind payload-free job metadata
  to exact runtime launches, preserve legacy intent schemas and restore new
  job intents as Stop-only. Internal helpers retain unpublished results until
  Stop; multi-runtime daemon dispatch and live acceptance remain unfinished.
- Add fresh Breeze artifact revalidation for the owned-job post-stop handoff;
  reject output mutated after a native result candidate. The caller still must
  prove exact-service/cgroup cleanup before final publication.
- Select one canonical physical NVIDIA UUID for opt-in owned engine launches
  and accepted CUDA Breeze/Nagi/Laya execution. Offline child fixtures verify
  exact visibility and reject CPU-route substitution/catalog drift; this does
  not establish GPU isolation, runtime release or real-model acceptance.
- Persist Comfy dispatch candidates separately from verified backend IDs and
  issue move-only permits bound to the exact accepted workflow. Joined fixtures
  check persistence before POST and no replay after an uncertain acknowledgment.
  Reject malformed, duplicate-key or truncated coordinator history before
  normalization can discard unresolved work; standalone loading stays compatible.
- Declare Breeze's CUDA device in its native manifest and verify catalog
  discovery without inferring device requirements from descriptive text.
- Add an opt-in concrete managed-language foreground session with explicit
  private configuration, listener-shared host ownership, exact router activation
  and readiness, fresh accepted routes, bounded native results and conservative
  shutdown/quarantine. Keep CPU launcher behavior unchanged; cross-runtime media/
  TTS/GPU-decision dispatch and real managed acceptance remain unfinished.
- Bind language/Comfy native operations to the full accepted route and reject
  refreshed route drift before dispatch; require object-shaped native Comfy
  acknowledgments/status and preserve uncertain one-shot activation outcomes.
- Retain exact-generation stop receipts across read-only cgroup observation
  retries, with retained-intent and manager revalidation; cancellation and a
  foreign intent ledger cannot cause a repeated Stop or discard the receipt.
- Establish the Signal / 03 dashboard style: graphite instrument panels,
  restrained phosphor/mineral/amber accents, slanted branding, explicit keyboard
  focus and reduced-motion support. Record a separate GPUI frontend direction;
  no backend rewrite, native dependency or live-service change.
- Add an opt-in real Firefox dashboard probe for native click/keyboard/focus,
  desktop/mobile lane layouts and console-error capture, with isolated profiles
  and conservative process-cleanup verification; no website publication.
- Raise dashboard secondary-text contrast on every dark panel and add an
  offline contrast regression; visual/browser acceptance remains separately
  recorded from model/runtime acceptance.
- Preserve incremental native chat deltas, token usage and stream completion
  separately from durable job completion, with bounded transactional result
  publication. Explicit workbench observations resume their verified cursor
  without inference replay or automatic polling.
- Verify owned llama-swap readiness using router liveness and the selected
  model's exact `/running` ready state, not the ambiguous model-list loaded
  status. Bound chunked router responses and reject malformed native shapes.
- Add an opt-in bounded native Breeze acceptance harness and CI-only safety
  fixtures, preserving exact service/config state and refusing unsafe cleanup
  or unknown GPU claimants; live preflight refusals are not inference passes.
- Preserve the full accepted Breeze route through bounded speech preparation
  and execution; refreshed device/runtime/entrypoint/task drift now rejects
  before spawning instead of substituting a new route for an old reservation.
- Add an opt-in offline CPU Nagi coordinator acceptance harness with bounded
  output, one-shot submission, durable caller-ID verification and conservative
  cleanup. Real native coordinator execution passed; GPU switching and routing
  quality remain separate gates.
- Pass an explicit canonical, bounded `L3MS_ROOT` to owned engine backends when
  selected, keeping legacy helper arguments unchanged and rejecting malformed
  launch metadata; no arbitrary environment or credential forwarding is added.
- Make staged Nagi Python environments relocatable so activation and console
  commands survive the final rename; preserve dependency pins and existing envs.
  Record real offline native CPU execution and bounded benchmark evidence,
  separate from routing quality, GPU latency and full-port acceptance.
- Add bounded native embedding requests, vectors/usage, one-shot language HTTP
  execution, transactional paged results and keyboard text-batch forms while
  preserving existing chat envelopes. General managed language dispatch remains
  gated; archived embedding profiles are not activated.
- Add instance/generation-bound per-runtime admission closures and targeted
  drain reservations, conservative interrupted-history accounting and
  persistence-failure quarantine; these do not prove native/GPU release.
- Add bounded fixed-route owned-engine health checks with supervisor peer
  verification; Comfy inspection is not model readiness, and llama-server health
  is deliberately distinct from llama-swap router/model readiness.
- Keep long native form inputs visible around the Unicode-safe cursor and
  refuse malformed Unicode command indentation without panicking.
- Add explicit revision-pinned minimal Nagi-Smol/ModernBERT acquisition with
  checksum verification, without downloading training checkpoints or claiming
  real inference acceptance.
- Preserve manifest-derived embedding task discovery without activating
  archived profiles or enabling embedding inference dispatch.
- Replace the unaccepted two-unit namespace-joining scaffold with one isolated
  engine supervisor, durable launch identity, actual kernel namespace checks and
  exact-generation stop-only recovery after coordinator loss. The bounded
  model-free live probe passed; native engine/GPU acceptance remains gated.
- Add bounded native keyboard task forms for chat, workflows, script argv,
  speech modes and decisions, with explicit caller IDs/tasks, refreshed-profile
  validation and lost-acknowledgment submission guards. Embeddings remain gated.
- Synchronize committed original serving configuration at `ed7538a` without
  reloading services; regenerate the three-lane dashboard with source-reported
  Qwen3.8 metadata, portable engine placeholders, cache busting and active-profile
  coverage tests. Missing source benchmark harnesses remain explicitly unverified.
- Add explicit authenticated loopback HTTP gateway sessions with strict private
  configuration, bounded framing/IO, shared scoped shutdown handlers and one IPC
  exchange per request; failed/lost Submit replies never trigger automatic retry.
- Add explicit foreground `--coordinator-cpu-daemon` startup from a strict,
  private, bounded configuration file, with cooperative SIGINT/SIGTERM cleanup.
  Only native profiles explicitly declaring CPU-local Nagi/Laya execution are
  admitted; normal startup, CUDA profiles and standalone services are unchanged.
- Connect opt-in serial CPU dispatch to durable acceptance, responsive private
  status/cancel/result queries, quota-before-acknowledgment and bounded shutdown.
  Lost acknowledgments and restart never replay inference.
- Add one-shot `--request-submit` from a bounded strict native request envelope;
  share the nofollow file reader between clients and preserve caller-owned IDs.
- Add bounded transactional native result reassembly for clients, preserving
  chat reasoning separately, canonical decision answers and relative media refs.
- Add explicit `--request-output` with lane selection and bounded native page
  assembly, plus Stack Catalog keyboard submit/observe/cancel actions with
  retained caller IDs and a private output panel; no automatic inference replay.
- Add explicitly selected private Unix HTTP transport to language and Comfy
  adapters, checking socket replacement/ownership and refusing TCP/proxy fallback.
- Add an explicit retained-intent retirement operation that freshly verifies
  stopped generation/cgroup state, deletes only the matching secure record and
  syncs the directory; failures retain metadata and distinguish uncertain durability.
- Add an isolated-engine Unix byte transport pinned to the coordinator's live
  process and retained network-namespace descriptor. This is transport only;
  managed launch, admission/drain and GPU switching remain gated.
- Add a bounded CPU-only local-decision worker with checked accepted routes,
  offline/CUDA-disabled execution, cancellation and typed cleanup outcomes.
  Default profiles are unchanged; execution requires explicit opt-in foreground
  startup with a native CPU profile and no-GPU binding.
- Reserve result-output quota before execution so other jobs cannot consume a
  dispatching job's allowance; terminal results retain their actual quota use.
- Explicitly disable HTTP client retry policies in language and Comfy adapters.
- Retain active reservations after uncertain completion until explicitly
  verified cleanup is acknowledged; preserve interrupted outcomes and closed
  admission instead of treating a terminal record as released ownership.
- Include declared native devices in accepted routes and revalidate them during
  command preparation, rejecting device-only manifest changes before dispatch.
- Added bounded, reconnectable native result pages over IPC v2 while preserving
  v1 control operations. Output cache availability is separate from durable job
  status; restart never replays inference. Native dispatch remains gated.
- Added read-only `--request-results` with cursor/page-budget options, shared
  socket settings, bounded compact JSON and fixed errors; no runtime is started.
- Persist managed runtime lane/name with owned launch intents and verify the
  binding during reconciliation, retaining compatibility with unbound records.
- Added dashboard JavaScript behavior fixtures and CI coverage for native data
  contracts, lane rendering, tab clicks, arrow/Home/End navigation, focus and
  HTML escaping. Browser visual/mobile acceptance remains a separate gate.
- Added a generation-bound stop receipt and fixed-root cgroup-v2 observation
  with bounded, no-symlink reads. An empty or removed cgroup is only a
  point-in-time observation; live GPU switching and admission remain gated.
- Connected owned stop and cgroup observation, retaining the receipt after an
  observation failure so reconciliation can inspect without repeating stop.
- Revalidate the full accepted inference request, native route, resource binding,
  history association and deadline before the durable running transition.
  Inconsistent tickets close admission without releasing their reservation.
- Connected transient-service launch to a durable, private write-ahead intent
  store under retained host ownership. Restart observes without replay; failed
  persistence refuses launch and preserves records for reconciliation.
- Runtime service recipes now pin their working directory and disable systemd
  environment expansion, preserving literal arguments and repo-relative paths.
- Added an internal transient-service ownership controller with persistable,
  single-use start intents and generation-matched inspection/stop. Startup
  uncertainty retains its intent; no live service or admission is enabled.
- Coordinator startup now rejects history-directory aliases and linked history
  files, keeping its single-writer store separate from standalone UI/bench jobs.
- Added a bounded internal NVIDIA idle-observation probe with explicit device
  identity/memory limits and fail-closed compute-claimant checks. It is not a
  runtime lease, admission fence or live GPU-release acceptance.
- Shared Linux coordinator exchange validation between clients; CLI status/cancel
  may use an opt-in shared socket setting, with an explicit flag taking precedence.
  Missing configuration remains an error; no service is started automatically.
- Added opt-in shared coordinator socket and artifact-root settings with layered
  path resolution; portable profile exports strip both host-local paths.
- Added Linux coordinator request status/cancel CLI commands with explicit
  private socket selection, bounded IPC, typed reply validation, and no fallback.
- Added bounded Breeze speech execution with explicit per-job outputs, validated
  PCM/float WAV artifacts and streaming chunks, and retained cleanup dispositions.
  Inference dispatch and real-model acceptance remain gated.
- Fixed native Nagi Smol/Big loading to honor the manifest's repository ID on
  both the requested device and CPU fallback, rather than silently using defaults.
- Replaced a confirmed documentation-only API-key example with an unmistakable
  placeholder; active credentials and service configuration are unchanged.
- Added an internal Linux control-daemon owner with serial bounded peer serving,
  listener-before-history locking, closed startup admission, and cleanup on exit.
  Runtime dispatch and service installation remain disabled.
- Connected internal IPC submit/status/cancel handling to the durable coordinator
  queue with typed, redacted rejection codes and reconnect-safe acknowledgments.
  Persistence failures close admission; no daemon or inference dispatch is enabled.
- Added internal Linux private Unix-socket IPC transport with peer UID checks,
  lifetime ownership locks, bounded cancellable IO, and single-exchange framing.
  No coordinator service is installed or exposed through CLI/UI yet.
- Added an internal bounded ComfyUI jobs adapter with single-use submission
  tokens, native status/artifact validation, and owned-job scoped cancellation.
  Public run/switch actions remain disabled pending lifecycle acceptance.
- Added an optional bounded `--input-stdin` mode to the L3DS native runner so
  coordinator decision payloads need not appear in process arguments. Existing
  `--state`/`--question` and benchmark commands remain available; invalid
  one-shot input is rejected before model loading.
- Added a read-only Stack Catalog tab (F8/Alt+8) for language, media/TTS, and
  decision profiles, using the same configured toolkit roots as `--list stack`.
  Profile details show declared tasks, runtime, device, and source; installation
  and runtime health remain separate checks.
- Imported L2M2 and L3DS source histories under `toolkits/` while keeping
  their manifests, lockfiles, standalone commands, and runtime state separate.
  Added an offline `l3ms --list stack` catalog and the first shared settings/job
  contracts; model execution still uses the native runtimes.
- Extracted shared filesystem utilities (`atomic_write`, `write_unique_snapshot`, `safe_stamp`, `format_utc_seconds`, `resolve_allow_missing`, `ensure_single_component`) into `src/fs_util.rs` to deduplicate ~300 lines of identical logic across `config_store` and `script_store`.
- Added typed `ModelState` enum and `SwapModel::model_state()` to `llama_swap.rs` for compiler-checked model lifecycle states.
- Marked compile-time `repository_root()` and `versions_root()` in `config_store` and `script_store` as deprecated with clear guidance to use runtime-resolved root paths via `_in()` functions.
- Refreshed gold tier binary (`vendor/llama.cpp-master`, macro `qwen38_master_server`) from commit `ce8caa6e6` (tag `b11065`) to upstream master `84e76d8a2` (tag `b11171`, +108 commits). Brings upstream graph capture fixes (#29390), token_id grammar parsing fixes (#29382), CONV_2D_DW F16 CUDA kernels (#29064), and latest ggml sync (#29396).
- Updated default reasoning effort from `medium` to `xhigh` across all Qwen3.8 Flash Next tiers (`qwen38-flash-next`, `qwen38-flash-next-exp`, `qwen38-flash-next-mtp`, `qwen38-flash-next-vision`) in `llama-swap.yaml` and `chat-template.jinja`. Extended `param_registry.rs` `--reasoning-effort` choice set to support `xhigh` and `max`.

### Fixed
- Coordinator guards explicitly unlock before closing their descriptors so
  concurrent fork/exec activity cannot prolong a released ownership lock.
- Native process supervision now rejects truncated stdin delivery, even when
  the child exits successfully, rather than accepting misleading output.
- Integrated **PR #29166** (`qwen4exp: fix per-block bias indexing when a unified cache holds several sequences` by Akio Nishimura) into the Unified QSA Sparsity + MTP stack (`vendor/llama.cpp-pr-test-28770-28699-28213`). Resolves block bias mask corruption during multi-sequence / concurrent slot requests where `set_input_qsa` indexed `bid_cell` by block position rather than entry index. Validated live multi-turn / MTP serving with 88.0% draft acceptance and 11,868 MiB peak VRAM.
- Capped filename collision retry loop in `swap_yaml::snapshot()` at 10,000 attempts to avoid unbounded busy-loops under filesystem anomalies.
- Hardened `swap_yaml::atomic_write()` with temporary-file collision retries and monotonic nonce counters matching the storage modules.

- Deployed **QSA Sparsity Stack** (#28770 CUDA sparse Flash Attention + #28699 incremental pooled-key cache + #28213 gather-based sparse decode) to experimental tier `qwen38-flash-next-exp` in `llama-swap.yaml`. Cleanly merged and compiled into `vendor/llama.cpp-pr-test-28770-28699-28213/build/bin/llama-server`. Broke through 20 t/s on plain decode without MTP (20.11 t/s @ 4k ctx, 20.08 t/s @ 8k ctx) and surged 1k context prefill throughput by 3.85x (223.3 vs 58.0 t/s) with a negligible +6 MiB VRAM footprint. Documented complete benchmark matrices in `docs/qwen38-flash-next-internal.md` §9.11.
- Promoted the **Unified QSA Sparsity + MTP Stack** to production speculative tier `qwen38-flash-next-mtp` in `llama-swap.yaml`. Merged Daniel Han PR #28243 onto the QSA Sparsity Stack branch, raising draft acceptance to 87.0% (+10.2 pt) and delivering a +5.5% aggregate throughput improvement across the 6-prompt unique corpus (+14.3% on pathlib, +9.9% on rust-lru) with only +8 MiB peak VRAM delta.
- Evaluated **Direct Reads PR #29030** (`--lazy-mode on-direct`): broke 400 t/s prefill at `ub 2048` (400.6 t/s @ 2k tokens), but characterized and documented a ~31% decode slowdown caused by per-token POSIX `pread()` calls in `llama_lazy_reader::gather`. Production remains on `--lazy-mode on` for interactive decode.
- Added prioritized Qwen3.8 Flash Next research next steps, source links, benchmark acceptance criteria, and community-evidence qualifications to the internal operations doc (§12).
- Integrated community field telemetry and independent validations into `docs/qwen38-flash-next-internal.md` §11: physical tensor offset breakdowns across quants, symlinked PLE multi-drive storage topology, empirical DDR4 vs DDR5 bandwidth ceiling comparison matrix, high-core CPU thread scaling, and context-scaling decay curves.
- Added `keywords` and `categories` metadata to `Cargo.toml`.
- Updated public dashboard (l3ms.carteakey.dev): updated Qwen3.8-Flash-Next tiers (Master baseline at 19.35 t/s steady state, MTP tier with compact shared-Q4_K_M head breaking 20 t/s across all tasks at 20.65 t/s, and multimodal Vision tier with mmproj-F16 at 18.4 t/s). Added task-level A/B benchmark comparison table to the dashboard.
- Standardized benchmark system environment capture and preflight verification
  (`bench-models/bench-env.sh`). Automatically logs hardware state as YAML
  frontmatter in log headers and embeds a structured `"sys"` object in
  `bench-models/logs/results/<model>.jsonl`. Captures actual RAM speed & topology
  (via `inxi -c 0 -m`), memory footprint (`MemAvailable`, `Active(anon)`), ZRAM
  swap usage, CPU governor, EPP, PPD power profile, CPU/GPU temperatures,
  baseline VRAM, and PCIe link generation. Integrated into `run-llama-bench.sh`,
  `run-ik-llama-bench.sh`, `run-llama-fit-bench.sh`, and `log-result.sh`, with
  preflight warnings for non-performance governors, active router instances,
  elevated VRAM usage, or memory pressure.
- Evaluated prompt processing (prefill / `pp`) benchmark matrix across Old Gold (`9d817213a`),
  Refreshed Master (`b78a39a2f`), layer offloads, and micro-batch scaling. Refreshed master
  improves prefill across all prompt lengths, achieving 244.2 t/s mean PP (+17.3% over Gold),
  widening to +33.7% on 2k-token prompts (285.8 vs 213.8 t/s) via fused CUDA MoE reductions.
  Micro-batch `-ub 2048` unlocks a massive prefill leap, delivering 303.1 t/s @ 1k tokens and
  356.8 t/s (peak 385.2 t/s) @ 2k tokens (+38.0% over gold) in a single CPU expert pass under
  10,798 MiB VRAM. Thread analysis confirms `--threads-batch 12` optimal on i5-12600K (16 threads
  onto E-cores introduces core sync jitter and regresses throughput by ~2%).
- Added `qwen38-flash-next-vision` multimodal serving tier in `llama-swap.yaml` using
  `mmproj-F16.gguf` (863 MB) on refreshed master `b78a39a2f`. Configured at `-ncmoe 45`
  (3 MoE layers on GPU), 16k context, 10,460 MiB VRAM (1.8 GB free headroom for image
  embeddings and KV expansion), delivering 18.2–18.6 t/s decode with full image reasoning.
- Analyzed Qwen3.8-Flash-Next GPU layer fitting: each MoE layer costs 1,138 MiB VRAM.
  At 16k context, `-ncmoe 45` (3 MoE on GPU, 9,934 MiB) and `-ncmoe 44` (4 MoE on GPU,
  11,072 MiB) fit cleanly. At 64k context, `--fit on --fit-target 512` packs 10,714 MiB
  and beats static `-ncmoe 46` by +0.64 t/s.
- Evaluated compact `mtp-Qwen3.8-Flash-Next-shared-Q4_K_M.gguf` (1.78 GB): saves ~870 MiB
  VRAM vs Q8_0, allowing `-ncmoe 45` (+1 MoE layer on GPU) to fit within 11,786 MiB VRAM.
  Achieved 20.65 t/s aggregate on the 6-prompt unique corpus (>20 t/s on every prompt,
  up to 21.88–22.42 t/s on SQL/code), outperforming original gold by +9.5% and ik_llama
  MTP-2 by +27.9%. Promoted to the active `qwen38-flash-next-mtp` tier in `llama-swap.yaml`
  via PR #28243 (`qwen38_mtp_server`).
- Upstream plain master refreshed to `b78a39a2f` (175 commits newer than September 1
  gold `9d817213a`) and promoted to the new Gold serving baseline for Qwen3.8-Flash-Next.
  Controlled 6-task unique-corpus benchmark confirms aggregate decode improved from
  18.86 to 19.35 t/s (+2.6%), code decode improved by +10.9% on pathlib (19.64 vs 17.71),
  and VRAM footprint decreased by 52 MiB (8458 vs 8510 MiB). Refreshed plain master
  outperforms `ik_llama` base (18.00 t/s) by +7.5% and `ik_llama` MTP-2 (16.15 t/s) by
  +19.8%, completely eliminating the performance case for ik_llama MTP on fresh traffic.
- PR #28243 retest (`d1a92352c` merged onto master at `6d54aa023`) with shared-Q8_0 head:
  at `n_max=1`, decode regressed to 17.88 t/s (-7.6% vs plain master); at `n_max=2`, it
  achieved 19.65 t/s (+1.5% vs plain master) at the cost of 11518 MiB VRAM (+3060 MiB
  over master), leaving only 764 MiB headroom on the RTX 4070 and precluding 32k/64k
  context scaling. Plain master remains the production default.
- Reproducible `ik_llama.cpp` Qwen3.8-Flash-Next MTP A/B harness
  (`bench-models/bench-llama-qwen38-flash-next-ik-mtp.sh`). Current ik_llama
  main `1a2a860` loads the existing AtomicChat AD-4.27bpw target and
  agentionai Q4_K_M head successfully on the RTX 4070. At 16k / ncmoe 46,
  warm code improved from 20.2-20.5 to 22.0-23.1 t/s (93.9% acceptance),
  while warm story slipped from 20.2-20.4 to 19.3-19.6 (73.6% acceptance),
  so the path remains opt-in. Full result and command rationale are recorded
  in `docs/qwen38-flash-next-internal.md` §9.5.
- Follow-up ik_llama campaign runner and six-task unique-prompt corpus. The
  clean repeated-prompt result favored MTP-2 (22.06 vs 19.51 t/s) and
  ngram+MTP (26.07), but neither generalized: on 1,152 fresh tokens, plain
  decode won at 19.24 t/s versus MTP-1 16.51, MTP-2 15.96, ngram+MTP-1
  12.05, and ngram+MTP-2 17.96. `-muge` is rejected because it disables mmap
  and deferred PLE, producing an 83.3 GiB CPU allocation. Results and the
  remaining placement/context checklist are in the internal doc §9.5.
  Placement is now bracketed: ncmoe 45 leaves the MTP draft compute buffer
  510 MiB short, ncmoe 46 is the minimum working placement, and ncmoe 47
  works but incurs the known extra CPU expert-layer penalty.
  Pinned-memory mode is rejected: without `GGML_CUDA_NO_PINNED=1`, ik_llama
  tried to pin an 83.3 GiB CPU mapping and exhausted RAM plus zram. The fresh
  harness now enforces no-pinned and explicitly prefetches expert pages.
  The residency-controlled rerun confirms plain decode as the fresh-traffic
  winner at 16k (18.26 t/s; speculative arms 14.67-16.35). MTP-2 approaches
  parity at 32k (16.61 vs 17.26) but CUDA-OOMs at 64k with ncmoe 46; the
  safe ik_llama MTP context cap remains 32k on the RTX 4070.
- Flexible LLM Workbench & Live Hardware Performance Monitor:
  - Six customizable Workbench layouts toggled sequentially via `v` (`WorkbenchCycleLayout`) or directly via number keys `1`–`6`:
    - `1`: Dashboard (4-pane command center: Models Table + Live Hardware Monitor + Fast Actions & Profile + Quick Benchmarks & Ops)
    - `2`: Split Vertical (2-column: Models Table + Hardware Monitor & Trend Charts)
    - `3`: Classic (2-column: Models Table + Fast Actions & Profile)
    - `4`: Focus Benchmarks (Full-width Bench scripts list and inline script editor)
    - `5`: Focus Jobs (Full-width supervised process execution history and live output)
    - `6`: Focus GPU Monitor (Full-screen hardware & host performance analyzer)
  - Non-blocking background telemetry sampling in `src/telemetry.rs` querying GPU (`nvidia-smi`), system RAM and zram swap (`/proc/meminfo`), and llama-server cumulative read bytes + bandwidth rate (`/proc/<pid>/io`). Includes automatic detection of SSD NVMe thrashing / hot expert page faults for SSD-offloaded models (>1 MB/s warning vs <100 KB/s normal PLE traffic).
  - Real-time Ratatui `Sparkline` rendering 60-second rolling trends for GPU Core Utilization (%) and VRAM allocation (MiB), accompanied by VRAM allocation `Gauge` and thermal/power readings.
  - Direct benchmark launch with `b` shortcut directly from the workbench.
- Param Builder tab (F3/Alt+3, new `src/param_registry.rs` + `src/param_builder.rs`): interactive, keyboard-first construction of a `llama-server` flag set with a live `cmd:` preview. Left pane lists a curated 48-flag registry grouped by category (Context & batching, GPU & offload, KV cache, CPU & threads, Load & memory, Sampling, Server) with per-flag control kinds — integer spinners (`-c`, `-ngl`, `-b` with `+`/`-` stepping and bounds clamping), toggles (`--jinja`, `--no-warmup`), on/off/auto tri-states (`--flash-attn`, `--fit`), option pickers (`--load-mode`, `--cache-type-k/v`, `--split-mode`), and free-text fields (`--override-tensor`, floats) — plus a free-form custom-flags section for build-specific flags the registry does not model (`--lazy-mode on`, `--spec-*`); the selected flag's description renders in a strip under the list. Right pane previews the exact generated cmd block (binary + `-m` + flags + `--port ${PORT}`). Four built-in presets (Alt+P): 12 GB full-VRAM house baseline, PLE-on-SSD unsloth offload, MoE n-cpu-moe hybrid, and a max-VRAM cold bench ladder. `Ctrl+I` imports an existing `llama-swap.yaml` entry's cmd block into the builder (quote-aware tokenizer keeps multi-word quoted values like `--alias "… QAT + MTP"` and `--chat-template-kwargs '{"preserve_thinking": true}'` intact; unknown flags land verbatim in custom lines so nothing is dropped); `Ctrl+S` writes the built flags back into a picked entry's `cmd:` block — text-level edit preserving name/description/env/ttl byte-for-byte, with the mandatory pre-write `llama-swap.yaml.bak-*` snapshot and router SIGHUP, while the entry's binary line and `-m` path stay the entry's identity. Tab toggles list/preview focus; all actions are palette-addressable (`param-builder.*` command ids). Round-trip property tested (`import → export → import` value-identical) against both synthetic fixtures and the live host yaml (ignored test, `cargo test import_real_yaml -- --ignored`).

- llama.cpp PR #28243 test (danielhanchen shared-modules MTP on fresh master `67a17c17c`, via `maintenance/llama-test-pr.sh 28243` → `vendor/llama.cpp-pr-test-28243` @ `d6d782585`): the embed/lm_head borrow does not shrink the sidecar shared-Q8_0 head's footprint — ncmoe 46 OOMs at load by the exact 274.03 MiB the #144 build was short (and OOMs at decode with `-ub 512`); ncmoe 47 + plain p-min 0.7 ties the proven `0b7d6d57d` baseline within noise (code 21.4 vs 20.7, acceptance 0.94 vs 0.95, warm-pool protocol). Tier stays on `0b7d6d57d`; results table in `docs/qwen38-flash-next-internal.md` §9.1. `llama-test-pr.sh` fresh clones now need repo-local `user.name`/`user.email` (set `kchauhan`/`kchauhan@local` matching the other vendor clones) or the merge step fails. Fit-mode follow-up (2026-09-03): with `-ngl 99` set the fitter silently aborts and `--fit on` is a no-op; with `-ngl` omitted, fit-target 512 works on the base build (draft head loads around placement) but loses ~16% code to static `-fit off -ngl 99 -ncmoe 46` (17.4 vs 20.7, packs ~440 MiB less) and OOMs at load on the #28243 shared-head stack — `-fit off` stays in the yaml MTP entry; details in the internal doc §9.1.
- GGUF inventory shard-set grouping (new `ShardSet`/`group_shard_sets` in `src/gguf.rs`): the browser collapses multi-part GGUFs (`-00001-of-000NN.gguf`, same directory + name prefix + declared total) into one row anchored at shard 1 — the path llama.cpp actually loads — with summed size, a `×N` shard-count marker, and params/arch/modified taken from shard 1 metadata. Filter matches any member path; details pane lists per-shard file names, sizes, and parse warnings, and incomplete sets (missing/duplicate shard indices vs the declared `-of-N`) render a warning-styled `incomplete` marker instead of silently collapsing. Scan status now reports files-per-entry counts.
- Qwen3.8-Flash-Next MTP param sweep on the warm-pool protocol (new `bench-models/bench-llama-qwen38-flash-next-mtp144-sweep.sh`, `SWEEP_ARMS=1` + args to override the arm list): 8 arms comparing the proven `0b7d6d57d` build vs unsloth PR #144 (`586b15ef8`, preserved as `llama.cpp-pr-test-28023-28068-27941/build/bin/llama-server-mtp144`, worktree removed) across p-min 0.5/0.7/0.75, n-max 2/3, p-split 0.10, plain vs ngram-mod combo. Verdict: like-for-like plain draft-mtp is a dead tie (~20 t/s code / ~22-23 counting both builds — the old build's "25-45" numbers are the ngram-pool multiplier on identical/repeated prompts, mean draft len 45 vs 4 on the #144 base); p-min 0.7 stays the right gate (0.5 drops code acceptance to 0.67); n-max 3 and p-split 0.10 are neutral-to-negative; #144 + shared-Q8_0 at ncmoe 46 OOMs again (geometry closed). Full table in `docs/qwen38-flash-next-internal.md` §9.1. Also repaired the MTP tier binary: the exp clone's `build/bin/llama-server` had been left on the broken mtp-ondevice build; rebuilt at `0b7d6d57d` (copy kept as `llama-server-mtp0b7d`), tier smoke-tested through the router.
- Models table ops expansion (new `src/swap_yaml.rs`): the workbench/ops model table gains Name, Size (GGUF bytes on disk, shard sets summed), and Updated (age of the `/v1/models` `created` stamp) columns, `c` cycles the sort key (id → name → state → size, indicator in the table title), and `d` disables/enables the selected model — llama-swap v247 has no runtime toggle API, so the action edits `disabled: true` in `llama-swap.yaml` with a pre-write snapshot (`llama-swap.yaml.bak-YYYYmmdd-HHMMSS`) and SIGHUPs the router for hot reload (no router running → reload skipped with a note; the reloader is injected in tests). Disabled models show a warning-styled `disabled` state cell; the Fast actions pane shows size and the new keymap. `/v1/models` parsing now also carries the `created` stamp.
- Matrix-style boot animation (new `src/boot_anim.rs`): falling green glyph rain (halfwidth katakana + digits, bright-head/dim-trail gradient) for ~1.4 s, then a 5-row block-glyph `l3ms` logo centered and flashing (green-on-black ↔ black-on-green LED badge) before the workbench takes over. Any key press skips it; `L3MS_NO_BOOT_ANIM=1` disables it entirely; skips automatically on tiny terminals. Runs after terminal init in `run_tui`, drains queued input, and clears before the first App frame.
- Winamp-classic skin for the Rust TUI (0.8.0): new `src/theme.rs` palette module — playlist green (#00FF00) body text on black, dim-green borders/titles, classic dark-blue (#0000C6) selection bars with white bold rows, amber accents/warnings, red errors, and an inverted LED badge style (black-on-green) for the header logo, footer status bar, and focused download fields. All inline `Color::Cyan`/`Yellow`/`DarkGray` styling in `src/app.rs` (34 sites, 27 blocks) rewired through the theme helpers; chat user lines render amber and assistant lines playlist green.

### Changed
- Tab bar is now eight tabs: Params slots in at F3 (Chat moved to F4, Model Browser F5, Download F6, Jobs F7, Maintenance F8; Alt+1–8 updated to match).
- Model inventory reconciliation (2026-08-31 storage cleanup follow-up), via `codex-skills/model-inventory-manager`: 11 serving entries referencing deleted files commented out of `llama-swap.yaml` (gpt-oss-120b ×3, qwen3-coder-next ×3, nomic-embed, qwen3-6-mtp + vision, gemma-4-26b-qat-mtp-vision, sarvam-30b; pre-edit snapshot `llama-swap.yaml.bak-20260831-<ts>`); 7 orphan files deleted (~24 GB — Ridge 3.7bpw 13 GB superseded by IQ3_XXS, 4 spare qwen38 MTP heads, unsloth Qwen3.8 MTP head dir, gemma QAT Q8_0 head). Audit script fixed: model store path fell back from the dead `/mnt/lab/models` mount to `/home/kchauhan/models`, sharded-GGUF false orphans (a served `-00001-of-N` shard now covers its set), `--spec-draft-model` path extraction, and media models (MiniMax/HeartMuLa/LTX) excluded per the skill's preservation rules. Router restarted clean with 7 active models (`/v1/models` verified).
- Dashboard (l3ms.carteakey.dev) restored to regenerable state and history preserved: `docs/dashboard-meta.json` was stale (generator hard-failed — missing qwen3.8 family + qwen3-8-27b, still listing the retired gemma-4-12b trio). Active set now matches the 7 served entries exactly (added qwen38-flash-next gold/exp/MTP with the internal-doc measurement ledger as evidence fields, and qwen3-8-27b-iq3-xxs @ 262k); 11 retired profiles moved to the `archived` section **with their last measured tps preserved** (gemma-12b 120.8, QCN 39.6, gpt-oss-120b 28.5, Qwen3.6 Q4 60.3, Gemma vision 39.0, Sarvam 15.0); system block corrected to 64 GB DDR5 @ 5000 MT/s; `index.html` archive card now renders tps/quant/profiles with an explicit "archived numbers are not reproducible" caveat; generator + tests pass, `generated-models.js` regenerated.
- Bench docs split (was a 1260-line `docs/bench-runbook.md`, now three docs with verified no-loss migration — all 939 non-blank source lines accounted for, 934 verbatim, 5 justified rewordings: two "section above" → explicit doc reference after the move, three headings re-leveled under the new structure; a stray unclosed ` ``` ` fence artifact at EOF was dropped):
  - `docs/bench-runbook.md` (639 lines): operational core only — overview, prerequisites, system-state check, CPU power layering, script layout, experiment sequence, reading results, known constraints, adding a new model, generic quick reference.
  - `docs/bench-results.md` (new, 521 lines): per-model measured results (Qwen3-Coder-Next, Gemma-4-26B-A4B stub, Gemma/Qwen3.6 MTP, Qwen3.6-35B, Qwen3.5-122B, gpt-oss-120b), per-model quickstarts, winner cheatsheet, KV cache quant recommendation. This is where `/add-bench-result` writes now.
  - `docs/bench-troubleshooting.md` (new, 152 lines): tg-variability root cause, archived 22-item checklist, common troubleshooting table, GGML CUDA memory pools (VMM growth, fit headroom, mid-session OOM fixes).
  - Cross-references updated in: `llama-swap.yaml` model descriptions (§8 → `docs/bench-results.md`; pre-edit snapshot `llama-swap.yaml.bak-20260831-203159`), `.claude/commands/{add-bench-result,new-model-config,model-status,bench-model,optimize-model}.md`, `docs/model-onboarding-playbook.md`, `docs/qwen38-flash-next-internal.md`. `.bak-*` snapshots and `thread.md` transcript left untouched (historical record).
- Bench runbook: added a "CPU power layering" section (docs/bench-runbook.md) disentangling governor vs EPP vs HWP vs profile managers — on `intel_pstate` the governor name is mostly a label and EPP is the knob that matters (`powersave` + EPP=performance is a valid high-perf setup); Tuned is not a CachyOS default (PPD is; tuned-ppd is the shim bridging them) and its `throughput-performance` profile is functionally equivalent to the manual setup; I/O scheduler noted as an unrelated block layer. Recorded current box state (2026-08-31): PPD 0.30 active at `performance` profile, tuned/tuned-ppd not installed (tuned-ppd swap reverted), governor/EPP=performance verified live; added a status-update note to the historical root-cause section.

### Fixed
- Atomic writes & snapshot portability (`src/swap_yaml.rs`): `swap_yaml::atomic_write` ensures atomic write + rename for `llama-swap.yaml` modifications; `swap_yaml::snapshot` replaces child-process `date` invocation with a zero-dependency pure-Rust UTC timestamp and unique collision handling; router reload verifies `pid > 1` before signaling. Fixed duplicate step 6 numbering in CLI quickstart (`src/cli.rs`).
- llama-swap v247 API alignment (src/llama_swap.rs): model state now parses the nested `status.value` field from `/v1/models` (top-level `state`/`status` strings still honored for older routers) — states no longer show "unknown"; model load switched from the nonexistent `POST /models/load` to `GET /upstream/{model}/load` (verified live: triggers the on-demand startup path and holds until health-check); per-model unload moved to `POST /api/models/unload` with the existing `{"model": id}` body (verified live: `DELETE /upstream/{model}` does not evict a still-starting process, the API endpoint does).

- Model Browser auto-scan: entering the Browser tab (F4, palette, or tab cycling) now scans the GGUF path automatically when it has never been scanned or changed since the last scan (mirrors the Chat tab auto-connect); manual `r` rescan unchanged. Previously the table sat empty until a manual scan.

## [1.0.0] - 2026-09-14

- Version bump in `39dc3542` ("CAR-97 media: extract media runtimes into standalone
  l2m2; bump v1.0.0 with Param Builder and live telemetry"). No dedicated changelog
  section was written for this release; its entries sit in the Unreleased material
  later folded into [1.1.0] above. Header restored 2026-12-10 (#29); no tag exists
  for this version.

## [0.8.0] - 2026-09-01

- Version bump in `2ee5a221` (CAR-97, 2026-09-01). No dedicated changelog section
  was written for this release; its entries sit in the Unreleased material later
  folded into [1.1.0] above. Header restored 2026-12-10 (#29); no tag exists for
  this version.

## [0.7.0] - 2026-08-31

The Rust port remains in progress under `CAR-97`; these entries describe
implemented slices and do not assert full legacy parity or a fully green
verification matrix.

### Added
- CPU power profile switched to `performance` on the serving box and documented (`docs/qwen38-flash-next-internal.md` §5/§9.4): ~+3% on the ngram-mod spec-warm path (25.7-26.3 vs 24.8-25.4 t/s — ramp penalty between speculative verify rounds), neutral on sustained prose (19.5 t/s floor unchanged, memory-latency bound). Reboot checklist gained a governor-verification step; internal doc also records that a single cold speculation-pool reading is pool state, not a regression.
- Three-tier qwen3.8-flash-next layout (gold = master, exp = stack, MTP = exp+MTP), all smoke-tested through the router (content "OK", reasoning intact): `qwen38-flash-next` now runs plain upstream master (`vendor/llama.cpp-master`, 85c55223c — dedicated clone; the shared `vendor/llama.cpp` is a stale bisect checkout and was left untouched); new `qwen38-flash-next-exp` entry runs the exp stack (e1748dbd5) as `build/bin/llama-server-exp`; `qwen38-flash-next-mtp` rebuilt as exp+MTP (0b7d6d57d) by cleanly merging #27836 onto the stack and finally committing the previously-uncommitted 57-line detached-head patch from the pr-test-27836 working tree (saved at /tmp and applied; that clone is now obsolete). Flag rename applied everywhere on master-based builds (`--tensor-read-lazy` → `--lazy-mode on`); the A/B bench harness updated to prod=master vs stack=exp. Maintenance note: the stack clone's `build/bin/llama-server` is the MTP binary and `build/bin/llama-server-exp` the exp binary — branch switches in that clone require rebuilding both.
- Unsloth-quant evaluation for Qwen3.8-Flash-Next, concluded without adopting (bench-models/bench-llama-qwen38-flash-next-build-ab.sh repurposed as a binary A/B harness): remote-parsed UD-IQ4_XS and UD-Q4_K_XL shard headers (PLE = 29.8 GiB at ~4.7 bpw in both; non-PLE weights 62.5 GiB / 74.7 GiB) and cross-checked KLD tables — UD-IQ4_XS (0.0836) is a lateral move vs AtomicChat AD-4.27bpw (0.0842), and the only quality step up (UD-Q4_K_XL, 0.0469) needs ~78 GiB fast memory vs ~72 GB available (60 RAM + 12 VRAM), leaving zero headroom for long-conversation KV growth, so expert paging would degrade decode (the exact Reddit failure mode). The `-ot "per_layer_token_embd\.weight=CPU"` + mmap technique (replicates AtomicChat's separate-shard PLE offload on unsloth quants; mmap is load-bearing) is documented here for a future bigger-RAM box. Dangling router entry removed; no unsloth download retained.
- PR-stack test build for Qwen3.8-Flash-Next (`vendor/llama.cpp-pr-test-28023-28068-27941`, built with `maintenance/llama-test-pr.sh` convention): current master (qwen4exp is upstream now; TENSOR_READ_LAZY landed via #27794 so production flags are safe) + #28023 (indexer heads summed by slices, approved) + #28068 (GDN l2norm max→rsqrt correctness fix across delta-net models) + #27941 (kvu NaN-collapse + indexer restore fixes; test-file conflict vs master's newer test suite resolved by taking master's side — test file is not in our build targets). To be A/B'd against the production pr-test-27742 binary via `bench-models/bench-llama-qwen38-flash-next-build-ab.sh`; #27977 (tg slowdown as ctx grows) and #27992 (O(log n) n-gram lookups) deferred to a second stack.
- Binary A/B run (`bench-llama-qwen38-flash-next-build-ab.sh`, AtomicChat AD-4.27bpw, fit64, 64k, q8 KV, ngram-mod spec): production pr-test-27742 (tg 25.0/25.4, hot pp 198) vs master+stack e1748dbd5 (tg 25.1/20.2, hot pp 200) — speed is a wash within noise; the stack's value is correctness (#28068 GDN l2norm, #27941 NaN-collapse/restore fixes). Note for future stacks: upstream renamed `--tensor-read-lazy` to `--lazy-mode on|auto|off`, and qwen4exp itself is upstream via the #27742 squash merge (6c84c7d5d), so PR-branch vendoring is only needed for PRs not yet merged. Router restarted after the full-VRAM experiment. Production macro swap pending a long-context tg probe and/or quality sign-off.
- Production swap: `qwen38_server` macro now points at the PR-stack build (`pr-test-28023-28068-27941`, e1748dbd5) and the `qwen38-flash-next` entry's `--tensor-read-lazy on` became `--lazy-mode on` (upstream flag rename; the pr-27836 MTP build keeps the old flag and is untouched — gold still speculates with ngram-mod only, no MTP). tg-variance follow-up on the stack build: fresh-load tg 13.3 → 15.2 → 24.4 → 24.8 → 24.8 t/s — the A/B dips were the ngram-mod pool warm-up transient, not a regression; steady state 24.8 t/s ≈ prod 25.0-25.4, hot pp 200 ≈ 198. SIGHUP + router smoke test passed (content "OK", reasoning trace intact). Rollback: restore `pr-test-27742` macro from `llama-swap.yaml.bak-*`.
- Prefill (pp) investigation for Qwen3.8-Flash-Next (`bench-llama-qwen38-flash-next-pp.sh`): first prompt after model load pays ~7.5 s of expert-page NVMe fault-in (SN770 Gen4, ~6 GB/s); repeat prompts hit KV prefix reuse (prompt_n collapses — bench probe fixed to force full prefill and print prompt_n); true warm full-prefill pp measured at ~200 t/s (fit-on, 64k, THP=always) on a fresh quiet boot. THP=always + `defrag=defer+madvise` kept (neutral-to-positive). Also added `maintenance/gguf_tensor_types.py` (pure-python GGUF tensor-type dump) after finding the AtomicChat file's routed experts are actually IQ2_XS + Q2_K_S.
- Attribution 2×2 for Qwen3.8-Flash-Next (`bench-llama-qwen38-flash-next-graphopt.sh`): `GGML_CUDA_GRAPH_OPT=1` is a no-op on current master (graphs already reused without it); `--fit on --fit-target 512` gives +2.8% tg over `-ncmoe 46` at 64k — base router entry switched to fit-on. Warm ngram-mod pool measured at 18.9 → 35.9 t/s (+90%) on repeated identical prompts; novel-content decode ~20 t/s.
- Benchmarked Qwen3.8-Flash-Next MTP via llama.cpp PR #27836 (+ detached-head patch): sidecar Q4_K_M draft head (requantized from Q8_0) fits 12 GB VRAM at 32k ctx. Ungated dn=2 is net-negative (prose −12..−22%); with `--spec-draft-p-min 0.7` gating code tg +15..26% at prose parity, acceptance 0.81–0.97. Wired as a separate `qwen38-flash-next-mtp` router entry (32k ctx cap) plus `bench-models/bench-llama-qwen38-flash-next-mtp.sh` A/B harness.
- Benchmarked Gemma 4 26B QAT (UD-Q4_K_XL) with external MTP drafter: tg 69.1 t/s (vs 45.03 no-MTP fit, ~1.5x). Placement derived via llama-fit-params (fit with external draft loops in 571d0d5). Logged in `bench-models/logs/results/gemma-4-26b-qat-mtp.jsonl`; runbook §8 updated.
- Benchmarked Qwen3.6-35B-A3B UD-Q6_K with self-drafted MTP (`--spec-type draft-mtp --spec-draft-p-min 0.75 --spec-draft-n-max 2`): tg 51.3 t/s (vs 26.92 no-MTP fit, ~1.9x). Logged in `bench-models/logs/results/qwen3-6-mtp-q6.jsonl`; runbook §8 updated.
- Added a bounded benchmark result browser with JSONL/Markdown parsing,
  deterministic sorting, and `--compare-results` metric diffs.
- Added persisted operator settings, atomic non-secret profile import/export,
  and a bounded Chat system-prompt library with a TUI picker.
- Added paged model inventories, Hugging Face progress/ETA feedback, optional
  shellcheck-on-save diagnostics, serving/bench flag drift checks, and a safe
  explicit action to stop a freshly detected external llama-server.
- Added disk-free and network byte counters to runtime telemetry.
- Added `maintenance/run-l3ms-kpc.sh` to launch the deployed Rust binary with
  the existing KPC llama-swap service and downloader environment.
- Added the initial Rust `0.7.0` application: a Clap launcher, authenticated
  llama-swap client, typed configuration/script stores, and seven-view Ratatui
  workbench.
- Added atomic, collision-safe configuration and script snapshots with strict
  validation, traversal protection, runtime-root-aware storage, and Unix mode
  preservation.
- Added supervised bench, download, and maintenance processes with bounded
  output, in-session jobs, and process-group shutdown.
- Added streamed chat with bounded SSE parsing, system/temperature/token and
  thinking controls, token-rate feedback, and authenticated requests.
- Added a typed command registry, executable `Ctrl+P` palette, and contextual
  help generated from the same command metadata.
- Added live process-tree CPU/RAM telemetry with optional NVIDIA memory
  reporting.
- Added tested standalone modules for bounded GGUF v2/v3 metadata parsing and
  legacy-compatible atomic job/chat-session persistence.
- Added reusable bench, maintenance, and download editor state with validation,
  dirty tracking, safe selection, and snapshot save/reload/restore operations.
- Added inline UTF-8 bench and maintenance script editors with persistent
  viewports, dirty-change guards, snapshot browsing, and explicit save/reload
  controls.
- Added the current keyboard-driven Download editor surface: config-path and
  runtime controls, model CRUD and all typed fields, validation, atomic save,
  snapshot restore, dedicated logs, disk-space feedback, and supervised
  selected/enabled launches.
- Added a schema-versioned Hugging Face dry-run estimator and a strict Rust
  preflight boundary with bounded output, timeout/cancellation, child cleanup,
  cache-aware byte totals, and platform-aware target disk probing.
- Added a reusable Unicode-safe text buffer with character-boundary editing,
  terminal-cell cursor positioning, and vertical/page navigation.
- Added a pinned Rust toolchain, locked dependencies, unit coverage, strict
  Clippy checks, and GitHub Actions verification.
- Added an on-demand `nomic-embed-text-v1.5` llama-swap profile with
  authenticated `/v1/embeddings` routing and a five-minute idle unload TTL.
- Added an enabled targeted downloader profile and embedding deployment checks.
- Added Rust Chat endpoint editing, authenticated Connect/Detect, independent
  model selection, request-ID guarded streaming, and responsive cancellation.
- Added declarative media-generation profiles and an argv-safe `--media` CLI
  for MiniMax-H3 and HeartMuLa through audio.cpp plus the LTX-2.5
  DistilledPipeline.
- Added Yeti-focused media setup and readiness checks, including the audio.cpp
  MiniMax-H3 Q4_K and HeartMuLa Q8_0 installers plus the gated LTX-2.5
  bootstrap.
- Added explicit still-image conditioning to the LTX-2.5 media profile while
  keeping H3's audio.cpp input surface text-first and shell-safe.
- Documented LTX-2.5 quantization compatibility: BF16 plus runtime FP8 for
  the Ada Yeti target, rather than the ComfyUI-only INT8 or Blackwell-only
  NVFP4 files.
- Added prompt-file inputs and playable MP4 muxing for H3 video output when
  the host provides ffmpeg, while retaining the raw RGB24 artifact for
  inspection and recovery.
- Added a local HeartMuLa music profile through audio.cpp using the published
  Q8_0 GGUF package, with prompt/tag, lyrics-file, instrumental, duration, and
  memory-saver controls.
- Added an explicit LTX-2.5 transformer checkpoint override so a future
  loader-compatible pre-quantized artifact can be selected without changing
  the wrapper.

- Added a reproducibility evidence record to every published local profile,
  including explicit historical gaps for PP, tested context, cache state,
  draft acceptance, llama.cpp commit, and benchmark command.
- Added a validated community-run schema, submission guide, generator tests,
  and a separate unranked dashboard view for non-local hardware.
- Added keyboard and palette-backed Bench script filtering with stable editor
  and run selection mapping plus an explicit no-results state.

### Changed
- Kept community runs structurally separate from the local RTX 4070 ranking
  and updated the dashboard methodology to make that boundary visible.
- `qwen38-flash-next` router entry now caps thinking by default: `--reasoning-effort medium --reasoning-budget 4000 --reasoning-preserve` (Qwen3.8 ships xhigh thinking; the cap trades a small quality delta for large effective-throughput gains in agentic use).
- Made the Rust launcher use llama-swap for `--run` and `--list run`, while
  preserving `bench-*.sh` files as the benchmark entry points and retaining the
  Python downloader as a compatibility child process.
- Made media prompts, lyrics, and output paths travel through a shell-free
  process boundary; media runtime scripts remain the editable upstream-facing
  layer.
- Replaced the hosted MiniMax Music/mmx profile with offline HeartMuLa Q8_0
  generation through the same pinned audio.cpp CUDA runtime used by H3.
- Connected jobs and chat sessions to their legacy-compatible persistent state,
  including stale-job reconciliation, bounded history, safe retry reconstruction,
  and saved-session browsing.
- Replaced the Rust GGUF view's filename-only inventory with bounded metadata
  scanning, recursive/top-level modes, filtering, deterministic sorting, file
  details, and per-file parse warnings.
- Made explicit global download workers override per-model workers, with the
  per-model value taking precedence over the slow preset when no global value
  is supplied.
- Made Rust downloader launches construct argv without a shell and select
  Python from `L3MS_DOWNLOADER_PYTHON`, the platform repository venv, or
  `python3`, in that order. The downloader script now has a portable
  `#!/usr/bin/env python3` shebang for direct CLI use.
- Made Download launches preflight the immutable selected/enabled command off
  the rendering thread, report cached/remaining size against free space, allow
  `Esc` cancellation, and preserve legacy launch behavior when estimation is
  unavailable.
- Made the Download view responsive across wide, compact, and focused-pane
  terminal layouts while keeping the active field and cursor visible.
- Isolated new Download histories with stable path-hashed snapshot namespaces
  while retaining list and restore compatibility with legacy snapshot
  directories.
- Added repeat-action confirmation before dirty Download reload or restore, and
  reported post-operation snapshot-list failures as secondary warnings rather
  than failures of completed load, save, or restore operations.

### Fixed
- Treat llama-swap load and unload HTTP failures as failed operations instead
  of successful jobs.
- Correct selected-download handling for multiple allow/ignore patterns and
  `base_models_dir`.
- Validate Download snapshots before mutation and save the exact displaced
  config bytes as an undo snapshot before atomic restore, preventing invalid or
  non-undoable replacements and the post-restore disk/memory split-brain window.
- Prevent dirty-quit confirmation from being hidden behind the command palette
  and prevent large-script cursor placement from disagreeing with Ratatui's
  rendered scroll window.
- Apply batch download slow/global worker controls when normalized model rows
  contain `max_workers: null`.
- Prevent synchronous disk probing and stale preflight events from blocking or
  mutating the active Download view, and reap canceled estimator descendants on
  Unix even when they retain inherited output pipes.

## [0.6.0] - 2026-07-03

### Added
- Added a Workbench-first llama-swap launcher with live model filtering, load,
  unload, chat, bench, browser, download, and jobs actions on the first screen.
- Added `LLAMA_SWAP_API_KEY` support for authenticated llama-swap model and
  chat requests.

### Changed
- Replaced the static Start hub with the Workbench tab as the default entry
  point.
- Routed Workbench model loads through Model Ops so job history and resource
  telemetry stay consistent.
- Reordered top-level shortcuts around the fast path: F1 Workbench, F2 Ops,
  F3 Chat, F4 Browser, F5 Download, F6 Jobs, F7 Maintenance.
- Simplified Model Ops run mode by hiding bench-only binary, extra-args,
  version, and script-save controls until bench mode is active.

## [0.5.3] - 2026-06-17

### Added
- Added `maintenance/systemd/nanobot-gateway.service` to manage and run the
  `nanobot gateway` command persistently.
- Added `maintenance/setup-nanobot-gateway-service.sh` to install, start,
  stop, restart, enable, disable, and monitor the gateway service.

## [0.5.2] - 2026-06-22

### Added
- Added a machine-testing handoff for n-gram speculation, target/draft KV precision, CUDA graphs, ubatch sizing, prompt-cache reuse, imatrix quants, and future multi-GPU work.

### Changed
- Removed the inactive `LLAMA_SET_ROWS` environment variable from current serving profiles, benchmark scripts, and Windows launchers, then regenerated the dashboard commands.
- Marked its appearance in an older benchmark result as historical context rather than an active recommendation.

## [0.5.1] - 2026-06-21

### Fixed
- Corrected the dashboard test GPU from RTX 4070 Super 12GB to RTX 4070 12GB.

## [0.5.0] - 2026-06-21

### Added
- Expandable served-profile details with portable, copyable `llama-server`
  commands generated from `llama-swap.yaml`.
- Direct links from each profile to its serving config and benchmark source.
- A compact methodology note explaining the difference between profile-level
  throughput and task-level MTP benchmark runs.
- CI validation that rejects stale generated dashboard data.

### Changed
- Rebuilt the public dashboard around generated data instead of a handwritten
  duplicate of the active model catalog.
- Replaced the static online indicator with an honest dated profile snapshot.
- Sorted profile rankings by measured TG and corrected ranks 10–12.
- Replaced the crushed mobile table with stacked model cards and expandable
  command details.
- Clarified benchmark descriptions where headline and task-level measurements
  come from separate runs.

### [2026-06-16]
- **Qwen 3.6 MTP Optimization & Cleanup**:
  - Benchmarked Qwen 3.6 35B MTP configurations on RTX 4070 (`UD-Q4_K_XL` and `UD-Q6_K` variants).
  - Aligned `llama-swap.yaml` and benching scripts with optimal `spec-draft-n-max` parameters (n-max=2 for `UD-Q4_K_XL` yielding **60.3 tok/s**; n-max=2 for `UD-Q6_K` yielding **43.1 tok/s**).
  - Fixed hanging issue in `bench-llama-qwen3-6-reddit-baseline.sh` and `bench-ik-qwen3-6-reddit-test.sh` by adding `-st` (single-turn) flag.
  - Evaluated `nothink` variants (`enable_thinking: false`) and confirmed they generate slightly slower (**58.0 tok/s** on Q4; **40.9 tok/s** on Q6) due to less structured output reducing speculative decoding acceptance rates compared to thinking mode.
  - Safely archived (took version snapshots of) and removed 5 obsolete non-MTP Qwen3.6 bench and run scripts from the codebase.
  - Removed the obsolete `unsloth/Qwen3.6-35B-A3B-GGUF` model download profile from `models_config.json`.

All notable changes to this project will be documented in this file.

The format is based on Keep a Changelog, and this project follows Semantic Versioning.

### [2026-06-12]
- **Gemma 4 QAT & MTP Integration**:
  - Rebuilt mainline `llama.cpp` using the system GCC 16 compiler to resolve segmentation faults in CUDA template compilation.
  - Added new Gemma 4 26B and 12B QAT & MTP profiles to `llama-swap.yaml` (`gemma-4-26b-qat`, `gemma-4-26b-qat-mtp`, `gemma-4-12b-qat`, `gemma-4-12b-qat-mtp`).
  - Deprecated and removed the older, redundant non-QAT Gemma 4 26B profiles (`gemma-4-26b-a4b`, `gemma-4-26b-a4b-vision`, `gemma-4-26b-mtp`, `gemma-4-26b-mtp-vision`, `gemma-4-26b-a4b-q6-k-xl`, and `gemma-4-26b-mtp-q6`) as the new QAT + MTP configurations fully replace them at double the speed.
  - Created blog posts documenting benchmarks for Gemma 4 26B and 12B under QAT and MTP configurations, showing local speeds up to 100.6 tok/s (26B) and 120.8 tok/s (12B) on an RTX 4070.
- **TPS Leaderboard & Dashboard**:
  - Implemented a premium, glassmorphism-based static HTML dashboard (`docs/index.html`) served as a GitHub Page to showcase currently active/served models, performance ranges across tasks, and archived/deprecated models.

### [2026-05-19]
- **MTP Improvements**: Rebuilt `llama.cpp` with [PR #23269](https://github.com/ggml-org/llama.cpp/pull/23269) for enhanced Multi-Token Prediction performance.
- **Qwen 3.6 35B**: Added Q6_K variant and initialized benchmarking to evaluate performance vs Q4_K_XL.
- **Documentation**: Updated MTP-related posts with latest upstream status.


### Changed
- **Qwen 3.6 MTP Mainline**: Updated `llama-swap.yaml` configuration to use the mainline `llama-server` and the updated `--spec-type draft-mtp` flag since MTP support is now merged into `llama.cpp` master.
- **TUI workbench pass**:
  - Added a persistent command bar with context-specific shortcut hints.
  - Reworked the Start tab into a compact workbench hub grouped around
    Operate / Inventory / Command flows.
  - Upgraded the command palette with a shortcut column and token-based
    filtering.
  - Reduced Run/Model Ops table churn by avoiding column rebuilds on every
    filter refresh.
  - Moved repeated shortcut hint rows into a reusable `ShortcutStrip`.
  - Moved llama-swap model refresh onto a named Textual worker and refresh the
    command bar on direct tab activation.
- **Maintenance updater**: new `maintenance/update-llama-stack.sh` snapshots
  the current llama-swap binary and llama.cpp build metadata, updates
  llama-swap, rebuilds mainline llama.cpp, validates `llama-swap.yaml`, and
  restarts `llama-swap.service` only if it was already active.
- **llama.cpp build script**: dropped the removed `llama-sweep-bench` target
  from the default build target list.
- **Bench result logging**: fixed fitted `-ot "..."` placement strings so
  `bench-models/log-result.sh` records JSONL results instead of tripping over
  shell quotes. Structured results now live under `bench-models/logs/results/`
  alongside the raw bench logs.
- **Codex skill**: added `codex-skills/l3ms-prepost` for repeatable
  before/update/after llama-swap + llama.cpp maintenance checks.
- **Serving architecture switched to llama-swap**:
  - New `llama-swap.yaml` is the single source of truth for every servable
    model (28 previous `run-models/*.sh` scripts collapsed into YAML entries
    + aliases + reasoning-effort variants).
  - New `maintenance/systemd/llama-swap.service` user-level unit runs
    `llama-swap -config llama-swap.yaml -listen :8080`.
  - Startup preload is `gemma-4-26b-a4b-vision` (previously the dedicated
    `gemma-vision.service` default).
  - New `docs/llama-swap-runbook.md` covers install, start/stop, curl,
    and how to add a model.
  - **Breaking**: `run-models/` directory removed. Clients previously hitting
    per-model ports (mostly `:8001`) now hit the single `:8080` endpoint and
    pass the model ID in the OpenAI `model` field. Update the TUI Chat tab's
    base URL to `http://<host>:8080/v1`.
- **TUI Model Ops Run mode now talks to llama-swap**:
  - New `l3ms/llama_swap.py` HTTP client (`list_models`, `load_model`,
    `unload_model`, `probe`). `LLAMA_SWAP_URL` env override supported.
  - Run mode table lists models from `/v1/models` (with state column).
    Start (`Ctrl+R`) calls `POST /models/load`; Stop (`Ctrl+S`) calls
    `POST /models/unload`. Editor becomes a read-only detail pane with
    ready-to-copy curl snippets.
  - Bench mode is unchanged: still globs `bench-models/*.sh` and spawns
    subprocesses.
  - Jobs tab retry: for `run` mode, retries now resolve as model IDs
    (not script paths).
  - `l3ms.py --run`: picks a model from llama-swap and POSTs `/models/load`.
    `l3ms.py --list run`: prints models from `/v1/models`.
- **Installer**: `maintenance/install-llama-swap.sh` fetches the release
  binary into `~/bin/` with OS/arch auto-detection and `FORCE` / version
  pinning. Replaces the copy-paste curl snippet in the runbook.

- **Polish pass on the migration**:
  - Fix `--fit-ctx 32678` → `32768` typo in `gpt-oss-120b-legacy` and
    `gpt-oss-120b-low` (copied verbatim from the original shell scripts).
  - Switch `ik-qwen3-5-122b-thinking-coding` to `${ik_server}` (the original
    ik- shell script used the vanilla binary — required the ik fork for
    `-merge-qkv`).
  - `llama-swap.service` now uses `%h` + env vars (`L3MS_ROOT`,
    `LLAMA_SWAP_BIN`, `LLAMA_SWAP_LISTEN`) so the unit runs unmodified on any
    account; documented drop-in override flow in the runbook.
  - RunPanel in run mode now tracks `loaded_model_id` separately from the
    cursor; Ctrl+S unloads the model that's actually loaded, not whatever
    row the user last clicked. Friendly message when nothing is loaded.
  - Run-mode live resource telemetry restored: `_find_llama_swap_pid` +
    `ps --ppid` aggregate CPU/RAM of llama-swap upstream processes, polled
    every 2s. `nvidia-smi` still feeds the GPU column when available.
  - ChatPanel: replaced the read-only model label with a `Select` populated
    from `/v1/models` on connect/detect; requests use the selected model ID
    instead of the hard-coded `"default"` string (which llama-swap rejects).
  - Jobs-tab retry for run mode now carries the model ID through
    `JobStarted.script_path` so "retry" reloads the right model.
- **`gemma-vision.service` retired**:
  - Unit moved to `maintenance/systemd/archive/gemma-vision.service`.
  - Installer helper moved to
    `maintenance/archive/setup-gemma-vision-service.sh`.
  - `maintenance/archive/README.md` explains the migration + disable steps.
  - `docs/bench-runbook.md` no longer documents that flow.

### Added
- **Qwen3.6-35B-A3B workflow support**:
  - `bench-models/run-llama-cpp-qwen3-6-35b-a3b.sh` direct serve helper for local tuning outside llama-swap
  - `bench-models/run-llama-cpp-qwen3-6-35b-a3b-vision.sh` vision preset wrapper (`mmproj-F16`, 64k ctx, safer fit/batch defaults)
  - `bench-models/bench-llama-cpp-qwen3-6-35b-a3b.sh` baseline bench script (safe all-experts-on-CPU default via `-ot`)
  - `bench-models/bench-llama-cpp-qwen3-6-35b-a3b-strategies.sh` strategy sweep bench script (`all-cpu-moe`, `partial-cpu`, `up-down-cpu`, `up-cpu`)
  - `bench-models/bench-llama-cpp-qwen3-6-35b-a3b-fit.sh` fit-based bench script
  - `llama-swap.yaml` model entries `qwen3-6-35b-a3b` (text) and `qwen3-6-35b-a3b-vision` (multimodal)
  - `model_downloader/models_config.json` Qwen3.6 profile now fetches both `UD-Q5_K_XL` and `mmproj-F16`
  - `docs/bench-runbook.md` quickstart + measured pp/tg results (fit winner on RTX 4070 12 GB), including vision serving flow
  - `docs/qwen3-6-35b-a3b-post.md` draft blog post for text + vision setup and benchmark outcomes
- **Start tab + accessibility navigation pass**:
  - `Start` tab now opens by default and provides guided core actions (Download, Model Ops, Chat, Browser, Maintenance, Jobs) plus direct Help/Palette entry points
  - tab navigation fallback keys: `Alt+1..Alt+7` (direct tab switch) and `Alt+←/Alt+→` (cycle tabs)
  - `l3ms.py --quickstart` prints a no-TUI quick-start guide for first-time users or remote terminals
  - Jobs panel now surfaces history load/save status instead of silently swallowing history file failures
  - key-hint copy across panels is standardized around "core actions + ? full shortcuts" to keep dense layouts but improve scanability

- **Gemma-4-26B-A4B workflow support**:
  - `run-models/run-llama-cpp-gemma-4-26b-a4b.sh` run script targeting mainline `vendor/llama.cpp/build/bin/llama-server`
  - `run-models/run-llama-cpp-gemma-4-26b-a4b-vision.sh` dedicated vision preset wiring `mmproj-BF16.gguf`
  - default contexts now aligned to this local profile: text `128k`, vision `64k`
  - `bench-models/bench-llama-cpp-gemma-4-26b-a4b.sh` baseline bench script
  - `bench-models/bench-llama-cpp-gemma-4-26b-a4b-strategies.sh` strategy sweep bench script
  - `bench-models/bench-llama-cpp-gemma-4-26b-a4b-fit.sh` fit-based bench script
  - `model_downloader/models_config.json` profile for `unsloth/gemma-4-26B-A4B-it-GGUF` (`UD-Q5_K_XL` + `mmproj-BF16`)
  - `docs/bench-runbook.md` quickstart section for Gemma-4-26B-A4B on mainline llama.cpp
- **gemma-4-26b-a4b-q6-k-xl onboarding**:
  - `llama-swap.yaml` model entry `gemma-4-26b-a4b-q6-k-xl` using `--fit` defaults for first-pass tuning
  - `bench-models/bench-llama-cpp-gemma-4-26b-a4b-q6-x-l.sh`, `bench-models/bench-llama-cpp-gemma-4-26b-a4b-q6-x-l-strategies.sh`, `bench-models/bench-llama-cpp-gemma-4-26b-a4b-q6-x-l-fit.sh`
  - `model_downloader/models_config.json` disabled profile for `unsloth/gemma-4-26B-A4B-it-GGUF` with `*gemma-4-26B-A4B-it-UD-Q6_K_XL.gguf*`
  - `docs/bench-runbook.md` §1 hardware table placeholder row + §8 benchmark stub for Gemma UD-Q6_K_XL
- **Gemma vision user service support**:
  - `maintenance/systemd/gemma-vision.service` user-level systemd unit for always-on startup
  - `maintenance/setup-gemma-vision-service.sh` helper for `install/start/stop/restart/enable/disable/status/logs`
  - `docs/bench-runbook.md` usage section for managing Gemma vision as a startup service
- **gpt-oss-puzzle-88B workflow support**:
  - `maintenance/build-gpt-oss-puzzle-llama-cpp.sh` wrapper for upstream PR merge build flow (defaults to PR `#21032` via `llama-test-pr.sh`)
  - `run-models/run-llama-cpp-gpt-oss-puzzle-88b.sh` run script targeting puzzle-compatible llama.cpp build output
  - `bench-models/bench-llama-cpp-gpt-oss-puzzle-88b.sh` baseline bench script
  - `bench-models/bench-llama-cpp-gpt-oss-puzzle-88b-strategies.sh` strategy sweep bench script (defaulted to fit-shaped partial split, `ngl=37`, semicolon-delimited `-ot` patterns)
  - `bench-models/bench-llama-cpp-gpt-oss-puzzle-88b-fit.sh` fit-based bench script
  - `model_downloader/models_config.json` profile for `SamPurkis/gpt-oss-puzzle-88B-GGUF` (`*MXFP4_MOE*` primary pattern)
  - `docs/bench-runbook.md` quickstart section + recorded benchmark results (`pp/tg`) for baseline, all-cpu-moe, and fit/fit-shaped partial split
- **Model onboarding playbook**:
  - new `docs/model-onboarding-playbook.md` documenting end-to-end model-family onboarding (build wrapper, downloader profile, run/bench scripts, docs/changelog, validation, and targeted download flow)
- **GGUF Model Browser tab**:
  - New `Model Browser` tab to scan any local directory for `.gguf` files (recursive or top-level)
  - Sortable/filterable table with quantization, size, parameter count, architecture, and modified time
  - Lightweight GGUF header parser for per-file metadata (model name, architecture, tokenizer, tensor count)
  - New keyboard actions: `Alt+R` scan, `Alt+G` focus path, `Alt+J` focus table, and `F7` tab switch
- **Sarvam 30B workflow support**:
  - `maintenance/llama-test-pr.sh` now defaults to PR-specific vendor folders: `vendor/llama.cpp-pr-test-<joined-prs>`
  - `maintenance/build-sarvam-llama-cpp.sh` is now a thin wrapper over `maintenance/llama-test-pr.sh` with default `SARVAM_PR_NUMBER=20275`
  - `run-models/run-llama-cpp-sarvam-30b.sh` updated with cleaner server flags and Sarvam-aligned sampling defaults (`temp=1.0`, `top_p=1.0`, `top_k=20`)
  - `bench-models/bench-llama-cpp-sarvam-30b.sh` for repeatable `llama-bench` runs against the Sarvam build
  - `bench-models/bench-llama-cpp-sarvam-30b-fit.sh` for automatic fit-based benching
  - `bench-models/fit-params-sarvam-30b.sh` for printing fitted `-ngl/-ts/-ot` placement args
  - `model_downloader/models_config.json` entries for `Sumitc13/sarvam-30b-GGUF` (Q6_K) and `limegreenpeper1/sarvam-105B-GGUF` (Q4_K_M default)
  - `docs/sarvam-local-post.md`: first natural-language draft post for running Sarvam locally (30B workflow + 105B download profile)
- **gpt-oss-120b bench suite**: `bench-llama-cpp-gpt-oss-120b.sh`, `bench-llama-cpp-gpt-oss-120b-strategies.sh`, `bench-llama-cpp-gpt-oss-120b-fit.sh`, `bench-ik-llama-cpp-gpt-oss-120b.sh` — full runbook coverage for gpt-oss-120b mxfp4 on 64 GB RAM systems
- **Qwen3.5-122B-A10B bench suite**: `bench-llama-cpp-qwen3-5-122b-a10b.sh`, `bench-llama-cpp-qwen3-5-122b-a10b-strategies.sh`, `bench-llama-cpp-qwen3-5-122b-a10b-fit.sh`, `bench-ik-llama-cpp-qwen3-5-122b-a10b.sh` — full bench coverage; documents shared-expert `(ch|)exps` pattern gotcha
- **`run-llama-cpp-gpt-oss-120b-optimized.sh`**: optimized server run script with static `-ngl 37 --override-tensor` (fit-derived), `--parallel 1`, explicit `--ctx-size 32768`; drops `--fit` startup overhead; confirmed +540 MiB more model weight on GPU and 28 t/s tg vs 27 t/s with original script
- **`maintenance/build-llama-cpp-cublas.sh`**: builds llama.cpp with `GGML_CUDA_FORCE_CUBLAS=ON` + `GGML_CUDA_FORCE_DMMV=OFF` into a separate `build-cublas/` dir; tested against gpt-oss-120b, found slower than default build (GGML MMQ mxfp4 kernel wins at decode-batch sizes)
- **`docs/bench-runbook.md §8`**: bench results for Qwen3.5-122B-A10B and gpt-oss-120b; documents shared-expert OOM root cause, RAM ceiling constraints, cuBLAS/ik_llama findings, static-ot vs fit VRAM breakdown comparison, and active-parameter tg scaling table
- **`2025-09-21-optimizing-gpt-oss-120b-local-inference.md`**: updated TL;DR tg to 28 t/s, pp to 420+; added `llama-fit-params` workflow section; expanded `--override-tensor` section with shared-expert gotcha and RAM ceiling warning; updated run script to static placement + `--parallel 1`; added l3ms repo link; closed out cuBLAS and ik_llama experiments
- Zellij-style `?` help overlay: footer now shows only tab-switch keys (`F1–F7`), `q`, `?`, and `Ctrl+P`; all `Ctrl+*`/`Alt+*` shortcuts moved to a `HelpScreen` modal grouped by context (Global / Jobs / Run / Chat / Download)
- **Command palette** (`Ctrl+P`): fuzzy-filtered `CommandPaletteScreen` modal lists every app action; type to narrow, Enter to run, Esc to cancel
- **Jobs tab stop + retry**: `■ Stop Running` and `↺ Retry Selected` buttons added to Jobs panel; running job shown with `▶` indicator; `s` / `r` key shortcuts when Jobs tab is active; `StopRequest` / `RetryRequest` messages routed through `L3MSApp` to `RunPanel`; `script_path` and `mode` now persisted in job history for reliable retry
- **Chat history persistence**: `save_chat` now writes both `.md` (human-readable) and `.json` (machine-loadable) to `~/.l3ms/chats/`; new `Sessions` / `Load` buttons open `ChatHistoryScreen` modal to browse and restore saved sessions
- **Graceful shutdown** (`action_quit`): on `q`, all running subprocesses are `terminate()`d and async resource/task loops are cancelled before exit — no more orphaned `llama-server` processes on quit
- `run-llama-cpp-nemotron-super-120b.sh`: run script for NVIDIA Nemotron 3 Super 120B-A12B UD-Q3_K_XL (latent-MoE, 12B active params, port 8001, ctx 32768)
- `NVIDIA-Nemotron-3-Super-120B-A12B-GGUF` UD-Q3_K_XL entry added to `models_config.json` (~62.6 GB, 3 split shards, enabled)
- **Mistral Small 4 (119B) script set**:
  - `run-models/run-llama-cpp-mistral-small-4-119b.sh` standard fit-based server script (safe defaults)
  - `run-models/run-llama-cpp-mistral-small-4-119b-optimized.sh` throughput-oriented static-placement script (`-ngl`, `--override-tensor`, `q8_0` KV, `--parallel 1`)
  - `run-models/run-llama-cpp-mistral-small-4-119b-optimized-no-vision.sh` explicit non-vision optimized preset (same tuned defaults as current non-vision path)
  - `run-models/run-llama-cpp-mistral-small-4-119b-optimized-vision.sh` explicit vision optimized preset with `--mmproj` and one fewer GPU layer by default (`-ngl 8`)
  - `bench-models/bench-llama-cpp-mistral-small-4-119b-strategies.sh` strategy sweep script that compares tg across offload presets and reports the best strategy
- **Bench + run script expansion**:
  - Added model-specific strategy/fit benches for Nemotron 120B, Qwen3.5-122B-A10B, Sarvam 30B, and gpt-oss-120B under `bench-models/`
  - Added optimized launch presets `run-llama-cpp-qwen3-coder-next-optimized.sh` and `run-llama-cpp-mistral-small-4-119b-optimized-no-vision-thinking.sh`
  - Added `preflight-check.sh` and maintenance helpers (`llama-sweep.sh`, `llama-test-pr.sh`) for repeatable local validation workflows
- **Docs additions**:
  - Added `docs/vibe_configuration.md` and expanded bench/run workflow guidance for current local model ops

### Fixed
- `MarkupError` crash in `refresh_disk_space`: paths like `/home/user` inside `[…]` were parsed as Rich closing tags; fixed by passing the full `[path]` token through `markup_escape()`
- **Maintenance tab output capture**: `run_script` no longer `await`s its own task — script output now streams live to `maint_log` without blocking the event loop
- `on_run_panel_job_started` and `on_run_panel_job_finished` now forward `mode` correctly to `JobsPanel`
- `ctrl+p` remapped from `run_save_script` (moved to `alt+p`) to `show_command_palette` for consistency with editor convention

- Launcher CLI interactive modes: `--run`, `--bench`, `--list`, `--extra`
- Model Ops runtime status with current model and resource telemetry
- Keyboard-first action scoping to active tab to prevent unwanted tab switching
- Project docs set: `TODO.md`, `AGENTS.md`, and app description updates
- New Qwen3.5 run config scripts for four modes: thinking-general, thinking-coding, instruct-general, instruct-reasoning

### Changed

- Renamed tab label from `Run Models` to `Model Ops`
- Updated docs branding to `L3MS`

### Fixed

- Global shortcut actions no longer force-switch to the Run tab

## [0.4.0] - 2026-02-24

### Added

- Keyboard-first Download controls and shortcuts
- Run script editor with save/restore snapshots in `.toolkit/script_versions/`

## [0.3.0] - 2026-02-24

### Added

- Keyboard-first Run tab with run/bench mode, script filter, start/stop, and live logs

## [0.2.0] - 2026-02-24

### Added

- Renamed toolkit TUI to `L3MS`

## [0.1.0] - 2026-02-24

### Added

- Initial Textual TUI with Download config editor/updater
- Config validation and snapshot history for model config files
