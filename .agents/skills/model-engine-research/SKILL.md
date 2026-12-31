---
name: model-engine-research
description: Deep-research every local inference engine, fork, and runtime available for any LLM, VLM, or ASR model, verify claims against primary source code and host hardware limits, and rank which engines are worth testing. Use when asked to research inference engines for a model, scout faster backends or community forks, check whether a newly claimed engine fits this machine, or survey the serving landscape before onboarding or refreshing a model.
---

# Model Engine Research

Survey every inference engine, fork, and runtime claiming support for a target model, verify each claim against primary source files and the host's real hardware limits, and return a ranked testing shortlist.

## Workflow

### Step 1: Anchor Target Model, Host Limits, and Live Baseline

Read the repo's model page (`docs/<model>-internal.md`) and [`docs/engine-map.md`](../../../docs/engine-map.md) when the model is already served here, or inspect the model card on Hugging Face / GitHub when it is new. Record the exact constraints every candidate must clear:

- **Model identity & aliases:** official repo ID, family name, community nicknames/codenames, parameter/active count, native weight format (e.g., MXFP4, NVFP4, FP8, BF16, GGUF, EXL3), vision/audio encoder, and built-in drafter (MTP, DFlash 2, DSpark, etc.).
- **Host hardware & OS:** GPU architecture (`sm_XX`, HIP `gfx*`, Metal, SYCL) and VRAM cap, PCIe link speed, **CPU SIMD ISA** (explicitly check AVX-512 vs AVX-VNNI/AVX2 — a common silent blocker), system RAM, local disk free space (`df -hlT`), and OS.
- **Live bar to beat:** currently served engine, version, quant, context length, decode tok/s, prefill tok/s, vision/multimodal latency, and KLD/top-1 quality baseline.

**Done when:** Model aliases, host constraints, and the current speed/quality bar are stated explicitly.

### Step 2: Cast a Wide Discovery Net (Parallel)

Run parallel discovery queries so no emerging engine or single-hardware fork is missed:

1. **GitHub repository search (`gh search repos`):** search by official model name, every common nickname/codename, parameter tag (e.g., `95B-A7B`), and active engine families (`Strata`, `Basalt`, `chonk.cpp`, `llama.cpp`, `ik_llama`, `exllamav3`, `ninfer`, `seppia`, `Xolotl`, `QEngine`, `project-maya`, `RustingStrata`, `vLLM`, `SGLang`, `oMLX`, plus model-specific engines). Sort by stars and check `updatedAt`.
2. **Community benchmark aggregators:** look for `*-benchmarks` matrix repos (e.g., `lifeidle/*-benchmarks`) and fetch their full tables — they expose niche 10–100★ engines that rank poorly in generic search.
3. **Web search (`search_web`):** query `r/LocalLLaMA`, GitHub, and Hugging Face for `<model> inference engine benchmark tok/s` and `<model> <VRAM> OR <GPU-arch> tok/s` to catch brand-new announcements and forum-only builds.
4. **Incumbent upstream delta:** check latest releases (`gh release list`) and recent open PRs (`gh search prs`) on the engines already serving the model.

**Done when:** Every mainstream runtime, specialized community engine, benchmark-matrix entry, and incumbent release update is inventoried.

### Step 3: Verify Claims Against Primary Source Code

Treat repo descriptions, Reddit headlines, and benchmark badges as leads, never as facts. For every candidate that could plausibly run on the host, inspect its actual `README.md`, build files (`CMakeLists.txt`, `Cargo.toml`, `Makefile`), kernel dispatch headers, and model-specific docs via `gh api`:

- **GPU architecture:** verify actual `CMAKE_CUDA_ARCHITECTURES` / PTX / cubin / dispatch tables (e.g., whether Blackwell `sm_120` NVFP4 falls back cleanly to `sm_89` or hard-fails).
- **CPU ISA:** grep CPU expert/sampler code for hardcoded `_mm512_*` / AVX-512 vs real AVX-VNNI / AVX2 fallbacks.
- **OS & runtime dependencies:** confirm native Linux vs Windows-only (`start.bat` / PowerShell / WDDM) and required CUDA / driver / cuBLAS versions.
- **Memory & disk fit:** check fixed VRAM floor (dense weights + KV + graphs), host RAM pinning requirements, and whether a new 40–60 GiB packed artifact is required vs reading existing GGUFs/safetensors.
- **Benchmark hygiene & quality:** flag whether headline tok/s used a different GPU tier, greedy vs sampled decoding, multi-stream aggregate vs single-stream, lossy routing/pruning shortcuts, abliterated/derivative weights, or self-only KLD vs an independent reference.
- **Feature & license parity:** check vision, tool calling, OpenAI/Anthropic API, context length, and license (MIT/Apache-2.0 vs source-available BUSL/custom).

**Done when:** Every Tier 1 and Tier 2 engine has source-verified arch, ISA, OS, VRAM, disk, quality, and feature facts, and every rejected engine has a verified blocker.

### Step 4: Rank, Group, and Extract Portable Ideas

Present the findings in four compact sections tailored to the host:

1. **Host & baseline header:** hardware limits and live speed/quality bar.
2. **Tier 1 — Worth testing now (ranked table):** latest release/stars, weight format & disk cost, nearest-hardware claimed speed, why it fits this host, and main caveat.
3. **Tier 2 — Conditional / watch:** promising engines with a clear trade-off (beta status, unverified small-VRAM fit, minor rebase value, or fixable single-file blocker).
4. **Tier 3 — Skip for this host (grouped by hard blocker):** OS-only, VRAM/multi-GPU floor, GPU arch mismatch, CPU ISA blocker, no model support yet, and other-vendor ecosystems (brief catalog for completeness).
5. **Portable ideas & testing order:** highlight bit-exact kernel or memory tricks discovered in blocked engines that can be ported into the repo's own forks, followed by a disk-space-aware testing sequence (zero-new-disk checks first, then highest-upside packed engines).

**Done when:** The user can pick the next test immediately with full visibility into upside, disk cost, and caveats.
