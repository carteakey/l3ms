# Inkling 2 Mini — Personal Agent Fine-Tuning Plan

Status: **Stage 0 (planning & audit)** (2026-11-26). Owner: L3MS.

Blueprint for evolving from raw personal agent history (~40B logged/billed tokens across harnesses) to a measured, repeatable **Unsloth QLoRA + DPO** fine-tuning pipeline for **Thinking Machines Lab Inkling 2 Mini** (`thinkingmachines/Inkling-2-Mini`) running on the [Colab burst lane](colab-burst-lane.md) and exporting back to local `PolyStrata` (`polystrata-4070`) serving on the RTX 4070 ([inkling-2-mini-optimization.md](inkling-2-mini-optimization.md)).

---

## 1. Token Math Reality Check ("40B Logged Tokens")

In multi-turn agent loops, **logged/billed tokens != unique trainable tokens**:

- A 60-turn coding session averaging 80k context logs ~5M tokens, of which **95–99% is repeated prompt prefix and raw tool output** (`cat`, `grep`, compiler logs, test stdout).
- After prefix deduplication, dropping dead-end/aborted loops, and masking loss to assistant turns only, ~40B raw agent tokens typically compresses to **~5M–100M unique assistant tokens**.
- **Target scale for Colab QLoRA:** **5M–50M curated assistant tokens** (roughly 2k–25k high-signal trajectories). Training on 40B *unique* tokens is multi-node continued pretraining, not a Colab job; aggressive curation beats raw token volume by an order of magnitude for LoRA adaptation.

---

## 2. Architecture, Colab Compute & Unsloth Constraints

### Inkling 2 Mini Architecture Quirks
- **Size:** 26.4B total / ~3.4B raw (~5.4B effective) active MoE looped transformer.
- **Looped core:** 24 physical blocks (`blk.0–5` prelude 1×, `blk.6–17` core **3×**, `blk.18–23` coda 1× -> 48 logical passes/token), 128 routed experts per layer (8 active).
- **Training implication:** Because `blk.6–17` accumulate gradients across all 3 loop passes per token, keep learning rates conservative (`5e-5` to `1.5e-4`, cosine decay, warmup 3–5%) to avoid routing instability or expert collapse.

### Colab Burst Lane Fit (from `colab-burst-lane.md`)
Unsloth natively supports Inkling 2 Mini QLoRA/LoRA/FFT with optional 4-bit quantized routed experts (~14.4–15.7 GB base weights; ~21–30 GB peak training VRAM depending on sequence length).

| Colab GPU | VRAM | ~CU/hr | Fit for Inkling 2 Mini QLoRA | Role |
| :--- | :---: | :---: | :--- | :--- |
| `T4` | 16 GB | ~1.2–1.8 | **OOM** (weights alone fill VRAM) | Do not use (Kaggle 2×T4 works as slow fallback) |
| `L4` (`sm_89`) | 24 GB | ~1.94 | **Tight** (2k–4k seq len only) | Quick smoke tests, template/export verification (`pro`) |
| **`A100`** | **40 / 80 GB** | **~5–13** | **Primary target** (4k–16k packed seqs) | Pilot & scaled SFT + DPO runs (`pro` / `ultra`) |
| `G4` (`sm_120`) | 96 GB | ~10 | **Best long-context / full LoRA** (confirm availability) | Longer trajectories (16k–32k) or higher-rank sweeps |

### Unsloth Starting Config (Updated with Harness-Adapter Findings)
- **Method:** QLoRA (4-bit quantized base + routed experts) on Colab A100/G4; multi-harness scope extending **beyond Pi** (Pi, OpenCode, Hermes, Antigravity, Claude Code, Codex, ZCode, plus general systems/knowledge work).
- **Targets (Stage 1 default — Attention-Only):** `q_proj, k_proj, v_proj, o_proj` only (`--target-scope attn`). Hugging Face's [Inkling-2-Mini-pi-adapted](https://huggingface.co/harness-hub/Inkling-2-Mini-pi-adapted) demonstrated large agentic gains (`-38%` to `-40%` output tokens, `-22%` to `-33%` tool calls) with MoE experts completely frozen. Keeping experts frozen avoids routing instability across the 3× looped core (`blk.6–17`), cuts Colab training VRAM, and preserves our existing quantized MoE weights. Reserve `--target-scope attn+moe` (`+ gate_proj, up_proj, down_proj`) as a Stage 2 A/B ablation only if personal style/distillation underfits.
- **Rank & Learning Rate:** `r=32`, `alpha=64` (`alpha/r = 2`, matching HF's Inkling recipe), `dropout=0.0`. Keep LR conservative: **`5e-5`** peak cosine (5% warmup) for Stage 1 SFT, and **`1e-5`–`2e-5`** for Stage 3 DPO / any RL pass (HF's LR sweep saw `1e-4` collapse rollouts and `5e-5` destabilize longer RL runs, with `2e-5` as the stable sweet spot).
- **Optimizer & precision:** `adamw_8bit`, gradient checkpointing (`use_gradient_checkpointing="unsloth"`), sequence packing enabled, deterministic round-robin interleaving across `(repo/workspace, source_pool, harness)`.
- **Sequence length:** Start at `4096`–`8192` tokens (expand to `16384` only on A100-80GB/G4). Chunk or distill long agent sessions into clean self-contained task windows rather than padding 64k+ logs.
- **Colab 24h VM hygiene:** Every VM wipes `/content` at 24h. Save LoRA checkpoints periodically, tar them into a single archive (`.tar.gz`) before syncing to Drive (avoids Drive `Errno 5` on >10k loose files), and run via `colab run` so VMs auto-teardown on exit.
- **Export back to L3MS (Zero-Expert-Requantization Merge + Intact Drafter):**
  - **Preferred path for attention-only LoRA:** Export the `~27 MB` F16 LoRA (`convert_lora_to_gguf.py`) and merge it locally via `llama-export-lora` ([export-lora.cpp](../vendor/llama.cpp-master/tools/export-lora/export-lora.cpp)) directly into our existing near-lossless `Inkling-2-Mini-UD-Q4_K_XL.gguf` (whose 96 `attn_{q,k,v,output}` tensors are already `Q8_0`, adding `+424.7 MB` as F16 while byte-copying all `NVFP4` MoE experts untouched) or `Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf` (`+567.7 MB` as F16, byte-copying all `GSQ-RCO` MoE experts untouched) for full-speed `PolyStrata` serving on the RTX 4070.
  - **Speculative drafter survival (verified):** HF empirically proved that an attention-only Inkling LoRA keeps KL drift tiny (`0.002–0.004 nats/tok`) and retains **97–101%** of the frozen base drafter's acceptance length — so our `DFlash 2` (`dflash2-Inkling-2-Mini-Q8_0.gguf`) and `DSpark` drafters keep nearly their full local speedup without retraining.
  - **Fallback path (if `+MoE` ablation wins):** Export merged 16-bit -> `UD-Q4_K_XL` / `Q4_K_M` GGUF on Colab.

---

## 3. Data Pipeline & Hygiene Rules

Data quality accounts for ~80% of fine-tuning lift. Enforce these rules before any Colab run:

1. **Outcome filtering (no raw log dumps):** Agent logs contain hallucinated paths, failed edits, retry loops, and sessions aborted by user pushback. Train SFT **only on clean, successful trajectories** (or trajectories pruned down to the winning path). Quarantine rejected/corrected turns for Stage 3 DPO.
2. **Assistant-only loss masking (`train_on_responses_only`):** Compute cross-entropy loss **strictly on assistant turns** (reasoning + tool calls + final responses). Never compute loss on system prompts, user prompts, or raw tool outputs (`cat`, `rg`, build/test stdout).
3. **Canonical multi-harness tool & chat template alignment:** Our workflow extends **beyond Pi** (Antigravity, Claude Code, Codex, OpenCode, Hermes, ZCode, Pi, plus general ops/knowledge tasks). Map all harnesses into **Inkling 2 Mini's native chat + tool-calling schema** using our canonical tool set (`bash`, `read_file`, `edit_file`, `write_file`, `grep`, `glob`, `web_search`, `subagent`, `todo`) and verify EOS tokens round-trip cleanly. Keep harness diversity rather than overfitting to a single scaffold; if we ever want single-harness sharpening, compose specialist LoRAs orthogonally (Section 4.3).
4. **Reasoning (`<think>`) consistency & anti-leakage:** Frontier API logs often omit or summarize internal chain-of-thought. Training Inkling heavily on direct-answer-only turns can flatten its native reasoning, while training non-thinking RL can induce "reasoning leakage" (pseudo-CoT text emitted before tool calls, observed in [harness-adapters-at-scale](https://huggingface.co/blog/harness-adapters-at-scale)). Keep reasoning-present (`reasoning_effort=0.7`–`0.9`) and direct-mode (`reasoning_effort=0.0`) examples strictly separated and balanced, and never evaluate a `high`-effort adapter at `effort=none`.
5. **Secret, PII & ephemeral scrubbing:** Run automated regex + entropy secret scanning (API keys, bearer tokens, SSH keys, cookies, private credentials) before anything leaves the local machine for Drive/Colab. Drop ephemeral scratch paths and obsolete/broken API usage.
6. **Deduplication, per-repo caps & round-robin interleaving:** Deduplicate near-identical session prefixes, cap contribution per repo/project (mirroring HF's **40 tasks/repo cap**), and **interleave training examples round-robin by `(repo/workspace, source_pool, harness)`** before training so every gradient step mixes diverse projects and domains instead of seeing contiguous blocks of one refactor.
7. **Benchmark contamination & canary firewall:** Never ingest held-out benchmark sets (`Terminal-Bench 2.1`, `SWE-bench Pro`, `automation-adapter-envs` `test`/`eval_frozen`) or evaluation trace buckets carrying canary strings (explicitly exclude [`harness-hub/harness-adapters-trajectories`](https://huggingface.co/buckets/harness-hub/harness-adapters-trajectories) from all training data).

---

## 4. Training Data Mix, Public Datasets & LoRA Composition

Never train 100% on personal agent logs — small-active MoEs overfit quickly and suffer **catastrophic forgetting** (losing general coding breadth or over-triggering tool calls on simple questions).

### 4.1 Recommended SFT Blend (Stages 1–2)
| Slice | Share | Sources & Purpose |
| :--- | :---: | :--- |
| **Curated personal multi-harness trajectories** | **45–60%** | Cartebase 4-machine fleet (`v2-fleet`, ~9.9M assistant tokens across Antigravity, Claude Code, Codex, ZCode, OpenCode, Hermes, Pi). Teaches personal workflow habits, stack fluency, tool sequencing, and engineering taste. |
| **Public verified coding, cyber & knowledge-work agentic data** | **25–35%** | High-signal open trajectories + Harbor-derived tasks formatted into Inkling's exact template (see Section 4.2 below): [`harness-hub/UltraTerminal`](https://huggingface.co/datasets/harness-hub/UltraTerminal), [`SWE-bench/SWE-smith-trajectories`](https://huggingface.co/datasets/SWE-bench/SWE-smith-trajectories) (`resolved=True`), [`nebius/SWE-agent-trajectories`](https://huggingface.co/datasets/nebius/SWE-agent-trajectories), [`interstellarninja/hermes_reasoning_tool_use`](https://huggingface.co/datasets/interstellarninja/hermes_reasoning_tool_use), [`mlabonne/FineTome-100k`](https://huggingface.co/datasets/mlabonne/FineTome-100k). Prevents MoE forgetting and strengthens structured tool discipline across coding, security/policy, and document/spreadsheet workflows. |
| **Direct Q&A, clarification & refusal** | **10–15%** | Local `fx505` `llm_chat_sessions` (`224` sessions / `1,819` messages) + non-tool replay from `FineTome-100k`, tagged `reasoning_effort=0.0`. Preserves concise non-tool answering and teaches when *not* to fire a tool. |

### 4.2 Public Datasets & Runnable Environments to Incorporate

We draw on two complementary classes of public datasets: **(1) ready-to-format SFT trajectory datasets** for Stages 1–2, and **(2) runnable Harbor RL/eval environments** (led by `UltraTerminal`) for rejection-sampled SFT/DPO generation, Tier 2 sandboxed evaluation, and optional Stage 3+ RL:

| Dataset / Repo | Scale & Domains | Format | How We Use It in L3MS | Caveats / Hygiene |
| :--- | :--- | :--- | :--- | :--- |
| **[`harness-hub/UltraTerminal`](https://huggingface.co/datasets/harness-hub/UltraTerminal)** | **2,597** Harbor tasks: `885` coding (`490` SWE-smith Py, `227` SWE-smith Go, `130` SWE-Gym, `38` Tasksmith), `1,000` cyber auth (Cedar/OpenFGA), `502` nine-point knowledge work (contracts, SEC filings, FinQA/spreadsheets), `210` business automation | Runnable Harbor sandboxes (`instruction.md`, `task.toml`, `environment/`, private `tests/`, `solution/`) + `data/*.jsonl` | **Primary external task pool:** (1) Generate clean teacher or rejection-sampled Inkling trajectories for SFT & pass-vs-fail DPO pairs across coding + cyber + knowledge work (note HF found **coding + cyber** beat coding-only on TB 2.1); (2) Run model-specific difficulty qualification on stock Inkling 2 Mini; (3) Source reproducible Tier 2 sandboxed eval tasks. | Mixed per-task licenses (`LICENSES.md`). Only the 502 `knowledge_work` rows have `nine_point_qualified=true`; `coding_baseline` carries `quarantine_only` metadata (and requires Harbor >= 0.22 for the `testbed` `PATH` fix). Keep `tests/` and `solution/` strictly out of training prompts. Keep Cedar `source_group` tasks together across splits. |
| **[`SWE-bench/SWE-smith-trajectories`](https://huggingface.co/datasets/SWE-bench/SWE-smith-trajectories)** | `24,100` `tool`-format coding trajectories (MIT) | Multi-turn messages + `resolved` boolean | **Immediate Stage 1/2 SFT replay:** Filter strictly to `resolved == True`, map tool schema to our canonical Inkling tools, cap per repo, and prune bloated retry loops. | Drop unresolved traces (or quarantine for negative DPO examples). |
| **[`nebius/SWE-agent-trajectories`](https://huggingface.co/datasets/nebius/SWE-agent-trajectories)** | Multi-turn SWE coding agent trajectories | Messages + patch traces | **Stage 2 SFT diversity replay:** Broadens multi-step debugging and edit patterns beyond a single scaffold. | Filter to successful/clean traces and normalize tool calls. |
| **[`interstellarninja/hermes_reasoning_tool_use`](https://huggingface.co/datasets/interstellarninja/hermes_reasoning_tool_use)** & **[`mlabonne/FineTome-100k`](https://huggingface.co/datasets/mlabonne/FineTome-100k)** | General reasoning + function calling + instruction SFT | Chat / tool-call JSON | **Anti-forgetting & non-tool replay:** Anchors general reasoning, structured function calling outside coding, and clean `reasoning_effort=0.0` direct Q&A. | Balance `reasoning_effort` strictly per presence of real thinking traces. |
| **[`harness-hub/automation-adapter-envs`](https://huggingface.co/datasets/harness-hub/automation-adapter-envs)** & **[`ai-and/termgrade-environments`](https://huggingface.co/datasets/ai-and/termgrade-environments)** | `1,397` knowledge-work/automation Harbor tasks; `300` terminal grading tasks | Runnable Harbor tasks | **Beyond-coding expansion:** Use only `train` (`502` nine-point) and `train_automation` (`210` three-test) splits — plus TermGrade — for non-coding agent workflows and terminal verification. | **Never train on `test`, `eval_frozen`, `eval_expanded`, or `test_automation_unvalidated`.** |
| **[`open-thoughts/TaskTrove`](https://huggingface.co/datasets/open-thoughts/TaskTrove)**, **[`SWE-bench/SWE-smith-py`](https://huggingface.co/datasets/SWE-bench/SWE-smith-py)**, **[`SWE-bench/SWE-smith-go`](https://huggingface.co/datasets/SWE-bench/SWE-smith-go)** | Upstream SWE-Gym & SWE-smith task pools | Harbor / SWE task specs | **Upstream source provenance** feeding `UltraTerminal` and custom Tasksmith-style task generation. | Deduplicate against `UltraTerminal` by repo/task ID before mixing. |

### 4.3 Preference Alignment (Stage 3: DPO / ORPO) & Orthogonal LoRA Composition
- **Correction-pair mining:** Every instance where an agent took action `X`, you replied *"no, do Y / keep it simpler / don't touch that file"*, and the follow-up turn succeeded with `Y` yields a high-signal `(context, chosen=Y, rejected=X)` preference pair.
- **Rejection-sampled UltraTerminal pairs:** Running stock Inkling 2 Mini `4–8×` per `UltraTerminal` task at `32k` output budget (model-specific difficulty qualification — HF showed Qwen3.8-27B and Qwen3.8-Flash-Next only overlap on `116/466` mixed tasks, and raising Inkling's cap `8k → 32k` jumped cyber solves from `433 → 842 / 1,000`) naturally yields **verified `(passed_concise, failed_or_bloated)` DPO pairs** at zero B300 RL cost.
- **Efficiency-gated reward rule (for DPO ranking or future GRPO):** Mirror HF's verified reward structure (`correctness + 0.1 * clip(1 - tool_calls / 30, 0, 1) - 0.2 * min(1, tokens / 65536)`), applying the tool-efficiency bonus and length penalty **strictly to verified-passing rollouts** so the model is never rewarded for quitting early.
- **Orthogonal LoRA Composition ("Super-Adapter" pattern):** HF found independent harness LoRAs have layer-wise cosine similarity of only **`0.01–0.02`** and compose cleanly via PEFT `combination_type="cat"` at scaling weight **`~0.5`** (plain sum `1.0` over-shortens trajectories; `1/N` over-dilutes). Because our use case spans **multiple harnesses and domains beyond Pi**, we can keep our personal multi-harness attention-only LoRA modular and optionally compose it via weighted `cat` with external specialist adapters (e.g., [`Inkling-2-Mini-pi-adapted`](https://huggingface.co/harness-hub/Inkling-2-Mini-pi-adapted) or future domain adapters) without retraining from scratch.
- **Expected leverage:** 1k–5k real user-correction + verified UltraTerminal preference pairs run as a light DPO/ORPO pass (`lr=1e-5`–`2e-5`) on top of the best SFT checkpoint typically improves day-to-day perceived quality and token efficiency more than 10× more SFT volume.

---

## 5. Expected Results vs. Hard Ceilings

### High-ROI Gains (What Fine-Tuning Moves)
- **Workflow & tool discipline:** Better first-shot file/command selection, fewer wasted exploration turns, cleaner diffs, and adherence to repo conventions without repeating reminders in every prompt.
- **Style & taste alignment:** Concise responses, preferred idioms (Rust, Linux/systemd, bash, Python, CUDA/llama.cpp tooling), testing habits, and communication cadence.
- **Frontier-to-local distillation:** Transfers stronger debugging and multi-step planning patterns from frontier-model trajectories into a ~75+ tok/s local RTX 4070 model.

### Hard Ceilings (What Fine-Tuning Will Not Fix)
- **Raw OOD intelligence:** A 3.4B/5.4B-active MoE will not match frontier models on novel, deep architectural reasoning far outside its training patterns.
- **Volatile facts & live repo state:** LoRA weights are a poor database for exact file paths, transient flags, or yesterday's refactor.

### Responsibility Split (The Long-Term Rule)
- **Put in weights (fine-tune):** Habits, taste, tool-calling discipline, debugging reflexes, output formatting, frontier reasoning patterns.
- **Keep out of weights (`AGENTS.md`, skills, retrieval):** Volatile repo facts, current configs, operational procedures, exact CLI flags.

---

## 6. Measurement & Evaluation Harness

Never promote a checkpoint on training loss alone. Build and freeze this **4-tier eval suite** and run stock `Inkling-2-Mini-UD-Q4_K_XL` (and `GSQ-RCO-IQ3_S`) first to establish the baseline. Because our workloads extend beyond Pi, test transfer across harnesses (Pi, OpenCode, Hermes, direct CLI/API) and include non-coding OOD checks.

| Tier | Dataset / Scope | Primary Metrics | Gate |
| :--- | :--- | :--- | :--- |
| **1. Held-out Personal Replay** | **50–220 real tasks**, split **strictly by time** (hold out most recent 2–4 weeks; zero leakage; `.local/finetune/v2-fleet/eval_holdout.jsonl`). | Valid tool-call schema rate, first-action accuracy, output tokens/turn, **blind A/B pairwise win-rate** (frontier judge + manual spot-check). | Win-rate > 60% vs base; tool validity >= base; lower/equal bloat. |
| **2. Sandboxed E2E Tasks (Harbor / Tasksmith)** | **15–30 reproducible tasks** combining (a) **Tasksmith-style** ([`Repo2RLEnv`](https://github.com/huggingface/Repo2RLEnv)) tasks extracted from our own merged PRs/commits (`l3ms`, `cartebase`, `tokemon`, `orcherd`) and (b) pinned non-training [`UltraTerminal`](https://huggingface.co/datasets/harness-hub/UltraTerminal) / [`automation-adapter-envs`](https://huggingface.co/datasets/harness-hub/automation-adapter-envs) hold-outs. Every task must pass the 4-gate `openenv validate` bar: `oracle_max` (reference = 1), `floor_gap` (no-op = 0), `canary_floor` (known-wrong = 0), and `episode_determinism` (replay = 1). | **Pass@1**, median turns & output tokens to solve, failed/wasted tool calls per task, cross-harness transfer. | Equal or higher Pass@1; lower wasted turns & output tokens. |
| **3. Anti-Regression & OOD Canary** | **50–100 fixed general prompts** (coding, instruction following, non-tool Q&A, plus non-coding knowledge/automation spot-checks). | General accuracy, false tool-call rate on plain questions, absence of non-thinking "reasoning leakage". | No regression > 2% vs base. |
| **4. Local Serving Sanity (`PolyStrata`)** | Merged F16-LoRA-on-`UD-Q4_K_XL` / `GSQ-RCO-IQ3_S` GGUF in `vendor/polystrata-lean` (`strata-poly`). | EOS termination (no runaway generation), `<think>` tag integrity, long-context needle sanity, **`DFlash 2` draft acceptance parity**, tok/s parity. | Zero EOS/format breakage; tok/s & drafter acceptance within noise of stock. |

---

## 7. Phased Evolution Roadmap

### Stage 0 — Audit, Scrub & Baseline (Local, $0 GPU spend)
- [x] Inventory all local & fleet agent log sources via `tokemon` (live hub `http://100.89.197.43:18787`) and `cartebase` (`importers/agent_trajectories_importer.py`). *(Completed 2026-11-26 — see Section 8 below.)*
- [x] Measure **billed vs. cached vs. assistant-only output token counts** across harnesses and machines: **42.56B total -> 38.98B cached (91.6%) -> 1.70B uncached input (4.0%) -> 146.76M output (0.345%)** across 199,673 events.
- [x] Inspect Inkling 2 Mini's exact GGUF `chat_template`, special tokens, `<|content_thinking|>` delimiters, and tool-call schema *(Completed 2026-11-27 — see Section 9.1 below.)*
- [x] Upgrade Cartebase harvesters (`~/repos/cartebase/importers/agent_trajectories_importer.py`): added secret redaction + protobuf model/workspace extraction to Antigravity, full `message`/`part` + `session_v2` extraction to OpenCode, new Codex (`.jsonl` + `.jsonl.zst`), ZCode (`tool_usage` + `model-only` filtering), and Pi Agent harvesters, plus multi-machine `(source_agent, machine, year)` Parquet partitioning. *(Verified with unit tests + KPC dry-run 2026-11-27.)*
- [x] Run full 4-machine Cartebase harvest (`kpc`, `m1`, `m2`, `fx505` via `scripts/pull_fleet_agent_snapshots.sh` + `scripts/ingest_fleet_agent_snapshots.sh`, including `hermes`): **2,193 sessions / 220,842 turns / 218,518 tool calls / 118.95M assistant output tokens** in `96.90 MB` ZSTD Parquet. *(Note: `fx505` is Cartebase production primary with Nov 15 `llm_chat_sessions`/`llm_chat_messages`; use additive Parquet sync + `ATTACH` upsert of `agent_sessions` — see `~/repos/cartebase/docs/agent-trajectories-sources.md`.)*
- [x] Build local training ETL & Colab runner (`maintenance/finetune/build_inkling_dataset.py`, `eval_inkling_baseline.py`, `colab_train_inkling_qlora.py`, `maintenance/colab/run-job.sh`): generated frontier-only 4-machine pack at `.local/finetune/v2-fleet/` (**4,504 SFT windows / ~9.90M assistant tokens**, **220 frozen temporal hold-out probes**, **31 mined DPO pairs**, **4,504/4,504 passed live Inkling 2 Mini GGUF Jinja2 template verification**, **4,966 second-pass secret redactions**).
- [ ] Run stock `inkling-2-mini` / `inkling-2-mini-q4` through `maintenance/finetune/eval_inkling_baseline.py` on the RTX 4070 and record baseline scores.

### Stage 1 — End-to-End Pilot SFT ("Smoke-Test the Loop")
- [ ] Build Stage 1 mixed pack: **1,000–2,000 cleanest personal trajectories** (~2–5M assistant tokens) + **25–35% public replay** (`SWE-bench/SWE-smith-trajectories` `resolved=True`, `interstellarninja/hermes_reasoning_tool_use`, `FineTome-100k` / `fx505` direct Q&A), round-robin interleaved by `(repo/workspace, source_pool, harness)`.
- [ ] Package dataset + Unsloth training script for `maintenance/colab/run-job.sh` (from `colab-burst-lane.md`).
- [ ] Run 1–2 epochs **attention-only QLoRA** (`--target-scope attn`, `r=32, alpha=64`, `lr=5e-5`, `adamw_8bit`, `assistant_only_loss=True`) on Colab A100 (or L4 at 2k–4k ctx for fast sanity check).
- [ ] Export the `~27 MB` F16 LoRA (`convert_lora_to_gguf.py`), pull back to KPC, and merge locally via `llama-export-lora` into copies of `Inkling-2-Mini-UD-Q4_K_XL.gguf` and/or `Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf` (zero MoE re-quantization).
- [ ] Run Tier 1–4 evals on the RTX 4070 (`PolyStrata` + `DFlash 2`) and verify positive delta, clean EOS stopping, drafter acceptance parity, and intact tool calling.

### Stage 2 — Automated Curation, UltraTerminal Integration & Scaled SFT
- [ ] Ingest/roll out [`harness-hub/UltraTerminal`](https://huggingface.co/datasets/harness-hub/UltraTerminal) (coding + Cedar/OpenFGA cyber + nine-point knowledge work) and [`nebius/SWE-agent-trajectories`](https://huggingface.co/datasets/nebius/SWE-agent-trajectories) into the SFT/DPO pool; run **model-specific difficulty qualification** on stock Inkling 2 Mini at `32k` output budget.
- [ ] Build automated trajectory scorer/filter (e.g., local classifier / Jev triage or cheap batch judge) grading trajectories on **success, cleanliness, reasoning quality, token efficiency, and novelty**.
- [ ] Deduplicate overlapping prefixes, cap per-repo contribution (<=40 tasks/repo for external pools), and interleave across projects/domains/harnesses.
- [ ] Scale SFT dataset to **5k–25k gold trajectories** (~10–40M assistant tokens) + 25–35% public/UltraTerminal/replay mix.
- [ ] Run controlled ablations on Colab A100/G4: `--target-scope attn` vs `attn+moe`, LoRA rank (`r=16` vs `32`), LR (`2e-5` vs `5e-5`), sequence length (`4k` vs `8k`/`16k`), and **orthogonal LoRA composition** (PEFT `combination_type="cat"` @ weight `~0.5` against specialist adapters such as `Inkling-2-Mini-pi-adapted`).
- [ ] Promote best SFT GGUF into `llama-swap.yaml` (guarded by `maintenance/check-serving-configs.py --local-paths`).

### Stage 3 — Correction & Verifier-Driven Preference Alignment (DPO / ORPO)
- [ ] Combine mined personal user-correction turns with **rejection-sampled `UltraTerminal` pairs** (passing concise rollouts vs failed or bloated rollouts, ranked using HF's solved-only efficiency bonus + length penalty).
- [ ] Clean and verify 1k–5k high-contrast preference pairs (remove ambiguous or context-missing corrections).
- [ ] Run lightweight DPO/ORPO pass (`lr=1e-5`–`2e-5`) on top of the Stage 2 SFT checkpoint. *(Note: full 65k-ctx AsyncGRPO on Inkling requires 4× B200/B300 class GPUs; keep Colab focused on SFT + DPO and reserve on-policy GRPO for short-context experiments or cloud burst only if DPO saturates.)*
- [ ] Re-run Tier 1–4 evals (including cross-harness and non-coding OOD checks); confirm blind win-rate gain and token/tool-call reduction without over-refusal.

### Stage 4 — Personal Flywheel
- [ ] Automate monthly/quarterly harvest of new clean trajectories, correction pairs, and Tasksmith-style PR-derived Tier 2 evals from active repos.
- [ ] Keep pipeline base-model-agnostic (normalized intermediate JSONL) so the same dataset + eval harness can be re-baked onto future local models (e.g., next-gen Inkling or Qwen local tiers) in a single weekend.

---

## 8. Stage 0 Inventory: `tokemon` + `cartebase` Fleet Audit (2026-11-26)

Audited against:
- **Tokemon** (`~/repos/tokemon`, live hub `http://100.89.197.43:18787`, `2025-10-01` → `2026-11-26`): **metadata-only** multi-machine usage collector with **8 native provider adapters** + `generic`. Does not store prompts/responses, but encodes exact filesystem discovery paths and formats across macOS/Linux.
- **Cartebase** (`~/repos/cartebase`, `importers/agent_trajectories_importer.py`, `cartebase.db` + `data/lake/agent_trajectories/`): **full-text** trajectory harvester writing SQLite summaries (`agent_sessions`, 199 rows, last updated 2026-11-10) and ZSTD Hive-partitioned Parquet (`19.16 MB` total on KPC).

### 8.1 Verified All-Time Fleet Token Split (Tokemon Hub)
- **Total logged tokens:** **42,556,926,908 (42.56B)** across **199,673 events**
- **Cached prompt reads:** **38.98B (91.60%)**
- **Non-cached input:** **1.695B (3.98%)**
- **Assistant output tokens (raw trainable ceiling):** **146.76M (0.345%)** — after outcome filtering, dedup, and quality scoring, expect **~30M–80M clean assistant tokens** (ideal QLoRA/DPO scale).

### 8.2 Machine Inventory (Top 3 Hosts = 95.1% of Output Tokens)

| Machine | OS / Arch | Status | Tokemon Sources | Total Tokens | Assistant Output | Share of Output | Events |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| `kpc-cachy` *(this host)* | `linux/amd64` | Connected | 353 | 15.53B | **51.93M** | **35.4%** | 85,386 |
| `Kartikeys-MacBook-Air-2` | `darwin/arm64` | Connected | 610 | 12.66B | **46.59M** | **31.7%** | 41,514 |
| `Kartikeys-MacBook-Air` | `darwin/arm64` | Connected | 908 | 12.36B | **41.07M** | **28.0%** | 67,941 |
| `fx505` | `linux/amd64` | Connected | 39 | 1.89B | **5.79M** | 3.9% | 2,430 |
| `raspberrypi` | `linux/arm64` | Offline (Oct 18) | 39 | 0.11B | **1.39M** | 0.9% | 2,441 |

### 8.3 Harness / Importer Coverage Matrix (Top 5 Harnesses = 96.4% of Output Tokens)

| Harness | All-Time Total | Output Tokens | % Output | Exact Source Paths & Format | Local KPC Footprint | Tokemon Adapter | Cartebase Full-Text Harvester | Gaps / Action Needed |
| :--- | ---: | ---: | ---: | :--- | :--- | :---: | :---: | :--- |
| **Antigravity** | 10.43B | **49.69M** | **33.9%** | Full text: `~/.gemini/antigravity-cli/brain/<id>/.system_generated/logs/transcript{_full,}.jsonl`<br>Meta DBs: `~/.gemini/{antigravity-cli,antigravity,antigravity-ide}/conversations/*.db` | 3.6 GB (`brain/`, 51.5k files) | Yes (`antigravity.go`, 815 sources / 4 hosts) | **Partial** (144 KPC rows, 17.68 MB Parquet) | **Fix:** `harvest_antigravity_sessions()` does **not** redact secrets yet, hardcodes `model="gemini-3.8-flash"` and `workspace_dir=REPO_ROOT`. Pull Macs (`Air`: 332, `Air-2`: 281 sources). |
| **Claude Code** | 10.25B | **35.66M** | **24.3%** | `~/.claude/projects/*/*.jsonl` (main chain; skip `isSidechain`) | 127 MB (112 files) | Yes (`claude.go`, 132 sources / 3 hosts) | **Best** (19 KPC rows, 1.47 MB Parquet, redacted) | Refresh KPC (now 33+ sources) and pull `Kartikeys-MacBook-Air-2` (97 sources). |
| **Codex** | 12.02B | **34.74M** | **23.7%** | `~/.codex/{sessions,archived_sessions}/**/*.jsonl` (+ `state_*.sqlite`, `thread_history_1.sqlite` 194 MB) | 191 MB `sessions/` + 2.5 MB `archived/` | Yes (`codex.go`, **949 sources** / 4 hosts) | **Missing** | **#1 new harvester to build:** JSONL parser covering KPC (124), `Air` (573), `Air-2` (230), `fx505` (22). |
| **ZCode** | 5.10B | **13.28M** | **9.0%** | `~/.zcode/cli/db/db.sqlite` (`session`, `message`, `part`, `tool_usage`, `turn_usage`, `model_usage`) | 115 MB SQLite (50 sessions, 10.5k msgs, 32.3k parts) | Yes (`zcode.go`, 4 hosts) | **Missing** | **High-value harvester:** SQLite stores explicit `tool_usage` (`approval_status`, `status`, `destructive`) + `turn_usage` — directly usable for outcome filtering & DPO. |
| **OpenCode** | 3.69B | **8.14M** | **5.5%** | Linux: `~/.local/share/opencode/opencode.db`<br>macOS: `~/Library/Application Support/opencode/opencode.db` | **13.8 GB** SQLite (36 `session` / 58 `session_v2`, 3.2k `message`, 13.2k `part`, 7.2k `session_message`) | Yes (`opencode.go`, 4 hosts) | **Stub only** (36 rows, `turns_json="[]"`) | **Fix:** Extract actual turns from `message`/`part` and `session_message`/`session_part` (currently dropped). |
| **Hermes Agent** | 0.91B | **4.72M** | **3.2%** | `~/.hermes/state.db` & `~/.hermes/profiles/*/state.db` (`sessions`, `messages`) | Not on KPC (`Air` + `fx505`) | Yes (`hermes.go`, 2 hosts) | **Missing** | Medium priority; simple SQLite `messages` reader when pulling `Air`/`fx505`. |
| **Copilot CLI** | 0.16B | **0.48M** | **0.3%** | `~/.copilot/session-state/*/events.jsonl` | Not on KPC (`fx505`: 4) | Yes (`copilot.go`) | **Missing** | Skip for Stages 1–2 (0.3% share). |
| **OpenClaw** | 0.01B | **0.07M** | **0.05%** | `~/.openclaw/agents/*/sessions/*.jsonl` (skip `.trajectory.jsonl` Codex mirrors) | Not on KPC | Yes (`openclaw.go`) | **Missing** | Skip for Stages 1–2 (0.05% share). |
| **Pi Agent (`~/.pi`)** | *(untracked)* | *TBD* | *TBD* | `~/.pi/agent/sessions/` | **167 MB** on KPC | **Missing** | **Missing** | **Bonus local source:** Inspect format during Stage 0; not yet tracked by Tokemon or Cartebase. |

### 8.4 Verified 4-Machine Harvest & Fleet Dataset Yield (2026-11-27)
Pulled `m1` (1.6 GB), `m2` (2.0 GB), and `fx505` (161 MB) via `~/repos/cartebase/scripts/pull_fleet_agent_snapshots.sh` and ingested all 4 machines into `~/repos/cartebase/data/lake/agent_trajectories/` (**96.90 MB ZSTD Parquet**, 12/12 harvester tests passing):

| Machine | Sessions | Turns | Tool Calls | Assistant Output Tokens |
| :--- | ---: | ---: | ---: | ---: |
| `m2` (`Kartikeys-MacBook-Air-2`) | 603 | 49,678 | 46,854 | 38,787,193 |
| `kpc` (`kpc-cachy`) | 464 | 85,566 | 81,371 | 38,686,997 |
| `m1` (`Kartikeys-MacBook-Air`) | 1,038 | 74,920 | 79,063 | 36,549,575 |
| `fx505` | 88 | 10,678 | 11,230 | 4,923,647 |
| **4-Machine Fleet Total** | **2,193** | **220,842** | **218,518** | **118,947,412 (~118.95M)** |

**Built frontier-only Inkling 2 Mini pack (`.local/finetune/v2-fleet/`, excluding `qwen38-flash-next|inkling-2-mini|codex-auto-review`):**
- **SFT train:** `4,504` windows (**98 MB**, **~9.90M assistant tokens**), `4,504 / 4,504` (100%) passed live GGUF Jinja2 template verification (`0` failures), `4,966` second-pass secret redactions.
- **Balanced `reasoning_effort`:** `0.9` (`1,406`), `0.2` (`1,645`), `0.0` (`1,453`).
- **Temporal hold-out eval (`>= 2026-11-13`):** `220` replay probes (`950 KB`, 140 sessions).
- **DPO correction candidates:** `31` raw user-correction pairs (`271 KB`).
- **Bonus source spotted on `fx505`:** `cartebase.db` on `fx505` also holds `224` `llm_chat_sessions` / `1,819` `llm_chat_messages` (Nov 15 Open WebUI / ChatGPT / Claude web exports) — ideal for the 10–15% direct non-tool Q&A replay slice.

### 8.5 Top Frontier Teacher Models Observed in Fleet Logs
Top observed models by total logged tokens (Tokemon Hub, 44 models total):
`claude-opus-5-5` (5.85B), `gemini-3.8-flash` (5.54B), `glm-5.3-flash` (5.42B), `gpt-5.6-luna` (4.39B), `deepseek-v4-1-flash` (3.29B), `gpt-5.6-sol` (2.84B), `claude-sonnet-5-5` (2.83B), `gemini-4-neon` (1.80B), `gpt-6-luna` (1.62B), `gemini-4-hydrogen` (1.40B), `claude-sonnet-5` (1.24B), `gpt-6.1-sol` (1.23B).

### 8.6 Architectural Caveats Caught in Cartebase Before Scaling Multi-Machine
1. **Multi-machine Parquet overwrite bug:** `agent_trajectories_importer.py` runs `COPY ... PARTITION_BY (source_agent, year) OVERWRITE true`. Ingesting a second machine into the same `--lake-dir` without merging will clobber the first machine's partition. Partition by `(source_agent, machine, year)` (or stage per-machine raw snapshots before a unified DuckDB build).
2. **Inconsistent redaction:** Only `harvest_claude_code_sessions()` currently runs `redact_command()` / `redact_json_strings()`. Antigravity (and every new harvester) **must** pass all prompts, thoughts, tool inputs, and tool outputs through a unified secret/PII scrubber before writing Parquet or JSONL.
3. **Safe SQLite reads across machines:** `opencode.db`, `zcode/db.sqlite`, and `hermes/state.db` are live WAL-mode SQLite databases — pull remote copies via `sqlite3 .backup` or `sqlite3_rsync` (see `cartebase/docs/sync.md`), never raw `scp`/`rsync` on active WAL files.

---

## 9. Fine-Tuning Workflow Architecture (Verified Against Inkling 2 Mini GGUF)

### 9.1 Verified Inkling 2 Mini Native Chat & Tool Template Contract
Extracted directly from local `/mnt/dev/models/.../Inkling-2-Mini-*.gguf` (`general.architecture = inkling2_loop`, `tokenizer.ggml.model = gpt2`, `eos_token_id = 200006`, `eot_token_id = 200006`, `padding_token_id = 199999`):

- **Role headers:** `<|message_system|>`, `<|message_user|>`, `<|message_model|>`, `<|message_tool|>`
- **Content blocks:** `<|content_text|>`, `<|content_thinking|>`, `<|content_xml|>` (for `tool_declare`), `<|content_invoke_tool_json|>`
- **Boundaries:** `<|end_message|>` after every block; `<|content_model_end_sampling|>` at the end of every assistant turn (`eos_token_id = 200006`).
- **Native assistant-only loss masking:** The Jinja template already wraps every `role == "assistant"` render inside `{%- generation -%}...{%- endgeneration -%}`. Hugging Face TRL `SFTConfig(assistant_only_loss=True)` / Unsloth natively masks loss strictly to assistant thinking + text + tool calls + EOS without brittle delimiter heuristics.
- **Strict tool-call invariants enforced by the template:**
  1. Tool definitions passed via `tools=[{"type": "function", "function": {"name", "description", "parameters"}}]` render as `<|message_system|>tool_declare<|content_xml|>[...]<|end_message|>`.
  2. `message.tool_calls[*].function.arguments` **MUST be a parsed JSON object (`dict`)**, never a JSON string — the template explicitly raises an exception otherwise. (Cartebase's upgraded harvesters already enforce parsed dicts via `parse_tool_input()`.)
  3. Assistant reasoning goes in `message.reasoning_content` (rendered as `<|content_thinking|>...<|end_message|>`).
  4. Tool results use `role="tool"` with `name` (or matching `tool_call_id`).
- **Thinking-effort calibration rule (CRITICAL):**
  - The template injects `<|message_system|><|content_text|>Thinking effort level: <num><|end_message|>` before the first non-system message (default `0.9`; valid map: `none=0.0`, `minimal=0.1`, `low=0.2`, `medium=0.7`, `high=0.9`, `xhigh/max=0.99`).
  - **Never train thinking-free turns (e.g., Codex encrypted-reasoning turns or direct Q&A) with `reasoning_effort=0.9`**, or Inkling 2 Mini will stop thinking at high effort. Set `reasoning_effort=0.0` on direct/non-thinking samples and `reasoning_effort=0.7`–`0.9` only on turns that contain real `reasoning_content`.

### 9.2 Local ETL Pipeline (`Cartebase Parquet -> SFT / DPO / Eval`)
Keep Cartebase's Parquet lake faithful to raw (redacted) history, and run a separate deterministic training-pack builder (`l3ms` or sibling `training/` workspace):

1. **Read & split by time (zero leakage):** Query `~/repos/cartebase/data/lake/agent_trajectories/**/*.parquet` via DuckDB.
   - `started_at < (max_date - 14d)` → candidate training pool
   - `started_at >= (max_date - 14d)` → frozen **Tier 1 held-out eval pool**
2. **Filter & score trajectories:**
   - Drop trivial (<2 assistant turns), aborted, or runaway error-loop sessions.
   - Prefer trajectories from strong frontier teachers (`claude-opus-5-5`, `claude-sonnet-5-5`, `gemini-4-neon`, `gemini-3.8-flash`, `gpt-6-luna`, `gpt-5.6-luna`, `deepseek-v4-1-flash`, `GLM-5.3`).
   - Use ZCode `exit_code == 0` / `cancelled_by_user == False` and low retry ratios as automatic cleanliness signals; quarantine user-interrupted/corrected turns into `dpo_candidates.jsonl`.
3. **Windowing & canonical tool mapping:**
   - Map harness-specific tool names (`Bash`/`exec`/`run_command`/`shell` → canonical tool schema, `Read`/`read_file`, `Edit`/`edit_file`, `Write`/`write_file`, `Grep`/`rg`) with explicit `tools` declarations in the system turn.
   - Slice ultra-long sessions into clean **4k–8k token windows** (Stage 1) / **8k–16k** (Stage 2) anchored on real task boundaries.
   - Run a second-pass secret/PII scanner (high-entropy key detection + private path anonymization) before writing final training JSONL.
4. **Mix in replay data:** Blend 50–70% curated personal trajectories + 20–30% general coding/tool-use replay + 10–15% direct non-tool Q&A (tagged `reasoning_effort=0.0`).
5. **Pack into a single tarball** (`train_pack_v1.tar.gz`) for Colab upload (avoids Drive multi-file `Errno 5`).

### 9.3 Colab Burst Lane Training Workflow (`maintenance/colab/run-job.sh`)
Built directly on [colab-burst-lane.md](colab-burst-lane.md) and the hard-timeout guardrails learned in `maintenance/colab/smoke-l4.sh`:

1. **Provision & guardrails:** Allocate **A100 (40/80 GB)** or **G4 (96 GB)** via `maintenance/colab/colab-acct.sh <profile> new --gpu A100` (retry on `503` capacity). Always wrap execution in `timeout --kill-after=15` + `trap cleanup EXIT INT TERM` running `colab stop` so a dropped SSH/exec connection can never burn CU idle.
2. **Train with Unsloth (`maintenance/finetune/colab_train_inkling_qlora.py`):**
   - Load `unsloth/Inkling-2-Mini` (4-bit quantized base + routed experts), apply **attention-only QLoRA** by default (`--target-scope attn`, `q/k/v/o_proj`, `r=32, alpha=64`, `dropout=0.0`), `adamw_8bit`, `use_gradient_checkpointing="unsloth"`, `assistant_only_loss=True`, cosine LR `5e-5` (warmup 5%), 1–2 epochs, with round-robin interleaving across `(source_agent, workspace/repo, source_pool)`. Use `--target-scope attn+moe` only for Stage 2 ablations.
   - Save adapter checkpoints every ~100–200 steps, tarball them (`ckpt-step-N.tar.gz`), and sync to Drive/GCS so a 24h VM wipe loses at most one checkpoint interval.
3. **Export LoRA & Merge Locally on KPC (Preferred for Attention-Only):**
   - Pull back the `~27 MB` PEFT adapter (`lora_adapter`), convert to F16 GGUF LoRA (`convert_lora_to_gguf.py --outtype f16`), and merge locally with `llama-export-lora` into a copy of `Inkling-2-Mini-UD-Q4_K_XL.gguf` or `Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf` — keeping all `NVFP4` / `GSQ-RCO` MoE experts byte-identical.
   - *(Fallback for `--target-scope attn+moe` runs: merge to 16-bit and quantize/export GGUF directly on Colab via `--export-gguf`.)*
4. **Local Qualification on RTX 4070 (`PolyStrata`):**
   - Load in `vendor/polystrata-lean` (`strata-poly`) alongside stock `inkling-2-mini` / `inkling-2-mini-q4`.
   - Run Tier 1–4 evals (held-out replay blind win-rate, sandbox pass@1, anti-regression/OOD canary, EOS/thinking/`DFlash 2` drafter acceptance/tok/s sanity). Promote into `llama-swap.yaml` only if all gates pass.

---

## 10. Immediate Next Actions

1. **Record local baseline** by running stock `inkling-2-mini` and `inkling-2-mini-q4` through `maintenance/finetune/eval_inkling_baseline.py` against `.local/finetune/v2-fleet/eval_holdout.jsonl`.
2. **Blend public replay + UltraTerminal data** into the Stage 1/2 training pack (`SWE-bench/SWE-smith-trajectories` `resolved=True`, `harness-hub/UltraTerminal` coding/cyber/nine-point knowledge work, `interstellarninja/hermes_reasoning_tool_use`, `FineTome-100k`, and `fx505` non-tool `llm_chat_sessions`) with repo-interleaved sampling and strict canary/hold-out exclusion.
3. **Run Stage 1 Pilot SFT** (attention-only QLoRA `r=32, alpha=64, lr=5e-5` on Colab A100 via `maintenance/colab/run-job.sh`) and verify the full `Colab -> F16 LoRA -> llama-export-lora -> PolyStrata + DFlash 2 -> Tier 1–4 Eval` loop before scaling to Stage 2 ablations, orthogonal LoRA composition, and Stage 3 DPO.

---

## 11. External References & Prior Art

Reference artifacts informing our attention-only LoRA config, `UltraTerminal` dataset integration, semantic validation gates, and multi-harness super-adapter composition (referenced as prior art — our local target spans multiple harnesses and domains beyond Pi):

### Models, Adapters & Recipes
- **Inkling 2 Mini Pi Adapter (effort `high`, attention-only `r=32, alpha=64`, drafter-retention benchmarks):** [harness-hub/Inkling-2-Mini-pi-adapted](https://huggingface.co/harness-hub/Inkling-2-Mini-pi-adapted)
- **Inkling 2 Mini Pi Adapter GGUF (merged `Q8_0` + `27 MB` F16 LoRA + `llama-export-lora` conversion notes):** [harness-hub/Inkling-2-Mini-pi-adapted-GGUF](https://huggingface.co/harness-hub/Inkling-2-Mini-pi-adapted-GGUF)
- **Inkling 2 Mini Pi Adapter Preview (effort `none`):** [harness-hub/Inkling-2-Mini-pi-adapted-preview](https://huggingface.co/harness-hub/Inkling-2-Mini-pi-adapted-preview)
- **Qwen3.8-27B Multi-Harness Super-Adapter (`combination_type="cat"` @ weight `0.5`):** [harness-hub/Qwen3.8-27B-super-adapter](https://huggingface.co/harness-hub/Qwen3.8-27B-super-adapter)
- **TRL AsyncGRPO Inkling 2 Mini Recipe & Scripts (`pi_adapted_tasks.txt`, `async_grpo_harbor.py`):** [trl-lib/trl-recipes — Inkling-2-Mini](https://huggingface.co/spaces/trl-lib/trl-recipes/tree/main/recipes/harness-adapters/Inkling-2-Mini)

### Methodology, Tooling & Consumer-Hardware Proof Points
- **Harness Adapters at Scale (pipeline, `openenv validate`, difficulty check, LR sweep, super-adapter merging, reasoning leakage):** [huggingface.co/blog/harness-adapters-at-scale](https://huggingface.co/blog/harness-adapters-at-scale)
- **Earlier Harness Adapters Write-up (reward-shaping ablations):** [huggingface.co/blog/harness-hub/harness-adapters](https://huggingface.co/blog/harness-hub/harness-adapters)
- **AsyncGRPO + LoRA across HF Jobs:** [huggingface.co/blog/asyncgrpo-lora-hfjobs](https://huggingface.co/blog/asyncgrpo-lora-hfjobs)
- **Repo2RLEnv / Tasksmith (merged GitHub PRs → verified Harbor RL tasks):** [github.com/huggingface/Repo2RLEnv](https://github.com/huggingface/Repo2RLEnv)
- **SafeAgents (tool-call guardrail proxy during agentic RL):** [github.com/huggingface/safeagents](https://github.com/huggingface/safeagents)
- **Local MLX Consumer-Hardware Harness Adapter (1.7B proof-of-concept on M4 Max 128 GB):** [github.com/brendanboyle87/local-apple-harness-adapter](https://github.com/brendanboyle87/local-apple-harness-adapter)

### Training & Environment Datasets (Verified)
- **UltraTerminal (2,597 runnable Harbor tasks: coding, Cedar/OpenFGA cyber, nine-point knowledge work, business automation):** [harness-hub/UltraTerminal](https://huggingface.co/datasets/harness-hub/UltraTerminal)
- **Harness Adapters Coding Envs (871 baseline coding tasks):** [harness-hub/harness-adapters](https://huggingface.co/datasets/harness-hub/harness-adapters)
- **Automation Adapter Envs (1,397 knowledge-work & business-automation tasks — train splits only):** [harness-hub/automation-adapter-envs](https://huggingface.co/datasets/harness-hub/automation-adapter-envs)
- **TermGrade Environments (300 terminal tasks):** [ai-and/termgrade-environments](https://huggingface.co/datasets/ai-and/termgrade-environments)
- **SWE-smith Trajectories (`24,100` `tool`-split MIT trajectories with `resolved` filter):** [SWE-bench/SWE-smith-trajectories](https://huggingface.co/datasets/SWE-bench/SWE-smith-trajectories)
- **SWE-smith Source Tasks (Python / Go) & TaskTrove (SWE-Gym):** [SWE-bench/SWE-smith-py](https://huggingface.co/datasets/SWE-bench/SWE-smith-py) · [SWE-bench/SWE-smith-go](https://huggingface.co/datasets/SWE-bench/SWE-smith-go) · [open-thoughts/TaskTrove](https://huggingface.co/datasets/open-thoughts/TaskTrove)
- **Additional SFT & Tool-Use Replay:** [nebius/SWE-agent-trajectories](https://huggingface.co/datasets/nebius/SWE-agent-trajectories) · [interstellarninja/hermes_reasoning_tool_use](https://huggingface.co/datasets/interstellarninja/hermes_reasoning_tool_use) · [mlabonne/FineTome-100k](https://huggingface.co/datasets/mlabonne/FineTome-100k)
- **Evaluation Trajectories (INSPECTION ONLY — contains canary strings; NEVER train on this bucket):** [harness-hub/harness-adapters-trajectories](https://huggingface.co/buckets/harness-hub/harness-adapters-trajectories)


