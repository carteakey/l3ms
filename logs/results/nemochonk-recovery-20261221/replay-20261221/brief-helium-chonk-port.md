> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/brief-helium-chonk-port.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Task: Design & Patch RAM-Safe Partial Host Pinning + Group Split on chonk.cpp v1.2.2 + PR #35314

You are a Helium worker (`--model gemini-helium-high`) in `<L3MS_ROOT>`.

## Goal
Enable **RAM-safe partial `CUDA_Host` MoE layer pinning** on top of `chonk.cpp v1.2.2` + `PR #35314` (`mm-small-k`) so that when a user has 24–38 GiB `MemAvailable` (browser open, target leaving 5–6 GiB RAM free), NemoChonk 95B-A7B can pin as many complete MoE layers (1,632 MiB/layer) as fit into real `CUDA_Host` (`cudaMallocHost`) and run **in-graph GPU lookup + async DMA + prefetch + CUDA graphs** on those pinned layers, while the remaining layers stay memory-mapped (`mmap`) in a separate host-path MoE cache group — instead of falling all the way back to 100% unpinned `--load-mode auto` (~29.5 t/s).

## Primary Sources to Read First
1. `.local/nemochonk-recovery/next-20261219/pinning/design.md` (prior Wave 10 architecture audit — explains `supports_in_graph`, `CUDA_Host` vs `mmap`, 1,632 MiB/layer, group formation).
2. Target source tree (DO NOT edit directly — read-only, generate isolated patch against it!):
   - `.local/nemochonk-recovery/replay-20261221/llama/src/llama-model.cpp` (around `load_tensors`, `LLAMA_LOAD_MODE_AUTO`, `buft_host` / `CUDA_Host` buffer assignment for MoE expert tensors)
   - `.local/nemochonk-recovery/replay-20261221/llama/src/llama-model-loader.cpp` (`use_mmap`, `load_tensors`)
   - `.local/nemochonk-recovery/replay-20261221/llama/src/llama-moe-cache.cpp` (group formation around lines 1290–1450, `init_dev` / `supports_in_graph` around lines 2250–2420, slot budget splitting across multiple groups, and `begin_prefill` / `end_prefill` compatibility!)
   - `.local/nemochonk-recovery/replay-20261221/llama/src/llama-context.cpp` (`skipping MoE cache borrowing because pp graph has splits = %d > 1` around line 1097 — check whether `LLAMA_MOE_CACHE_BORROW=1` works or why it skipped!)
   - `.local/nemochonk-recovery/replay-20261221/tiny.patch` (clean upstream PR #35314 `mm-small-k`)

## Required Design & Patch (`partial-pin-split-group.patch` against `.local/nemochonk-recovery/replay-20261221/llama`)
1. **Default-OFF opt-in env switches** (100% inert when unset):
   - `LLAMA_MOE_PIN_RESERVE_MIB=<int>` (e.g. `5632` = leave >= 5.5 GiB `MemAvailable` free after pinning; activates partial `CUDA_Host` pinning under `--load-mode auto` when `> 0`)
   - `LLAMA_MOE_PIN_LAYERS=<int>` (optional hard cap on number of MoE layers to pin, `0..28`; if set alongside `LLAMA_MOE_PIN_RESERVE_MIB`, take `min(layers_from_reserve, LLAMA_MOE_PIN_LAYERS)`)
   - `LLAMA_MOE_PIN_ORDER=front|back` (default `front`, optional `back` to pin late MoE layers first for A/B comparison)
2. **Safe `CUDA_Host` allocation for selected MoE layers (`llama-model.cpp`):**
   - Only applies when `--load-mode auto` (i.e. `ml.use_mmap` is true!) AND `LLAMA_MOE_PIN_RESERVE_MIB > 0` or `LLAMA_MOE_PIN_LAYERS > 0`.
   - Identify all MoE layers (layers containing `ffn_gate_exps` / `ffn_up_exps` / `ffn_down_exps` / `ffn_gate_up_exps` on CPU).
   - Measure live `/proc/meminfo` `MemAvailable` at load time, compute safe layer count `K` such that `K * layer_bytes <= max(0, avail_bytes - reserve_bytes)` (with a clean log line `[chonk-partial-pin] avail=... MiB reserve=... MiB -> pinning K/N MoE layers (~... MiB) into CUDA_Host, keeping (N-K) mmap`).
   - For the selected `K` MoE layers ONLY: assign their expert tensors (and any expert scales/biases if applicable — keep both `w1`/`gate_up` and `w2`/`down` together per layer!) to the device's `CUDA_Host` pinned buffer type (`ggml_backend_dev_host_buffer_type(dev)`), and load those tensors via direct read into `CUDA_Host` (NOT `mmap`!), while the remaining `N - K` MoE layers stay on normal `mmap` CPU buffer!
   - Guard against `cudaMallocHost` failure cleanly (if allocation fails, log a clear WARN and fall back cleanly to `mmap` without crashing!).
3. **Split MoE cache groups by pinned-host eligibility (`llama-moe-cache.cpp`):**
   - In group formation (`llama_moe_cache::impl` constructor), separate layers whose expert tensors are in `buft_host` (`CUDA_Host`) from layers whose expert tensors are pageable `mmap` (`CPU`), so they form **two distinct groups**:
     - Group A (the `K` pinned `CUDA_Host` layers): `supports_in_graph()` succeeds -> gets full **in-graph GPU lookup + async DMA + prefetch + CUDA graphs**!
     - Group B (the `N - K` `mmap` layers): stays on normal host-path cache (with optional `direct_io` / staged H2D).
   - Verify VRAM cache slot budget splits cleanly proportionally by `host_bytes` across Group A and Group B (confirm how existing `llama-moe-cache.cpp` distributes `buf_size` across multiple groups — fix if one group would starve the other!).
   - Verify `LLAMA_MOE_PREFILL_STREAM` / `begin_prefill` does not crash or misbehave when there are 2 groups (if `begin_prefill` assumes 1 group or all-pinned, guard it cleanly and document!).
   - Verify `LLAMA_MOE_CACHE_STATS=1` prints clear per-group/total stats so we can verify both Group A (in-graph) and Group B (host-staged) executed cleanly.
4. **Also audit `LLAMA_MOE_PREFILL_STREAM` & `n_splits_pp > 1` borrow guard** in `replay-20261221/llama` and include a crisp note in `README.md` on what flags enable prefill streaming on RTX 4070 (`-b 512 -ub 512` vs `-ub 4096`).

## Deliverables (ONLY under `.local/nemochonk-recovery/replay-20261221/chonk-v122-port/`)
1. `partial-pin-split-group.patch` — clean unified diff (`-p1`) against `.local/nemochonk-recovery/replay-20261221/llama`, verified with `patch --dry-run -p1 -d .local/nemochonk-recovery/replay-20261221/llama`.
2. `README.md` — exact design explanation, RAM math at 24/34/56 GiB `MemAvailable`, verification commands (including checking `[chonk-partial-pin]`, `init_dev` in-graph group log, `MOE_CACHE_STATS`, and `MemAvailable` floor), plus the prefill-streaming & borrow-guard audit note.

## Strict Guardrails
- Do NOT edit `.local/nemochonk-recovery/replay-20261221/llama`, `vendor/`, or any tracked repo file. Write ONLY under `.local/nemochonk-recovery/replay-20261221/chonk-v122-port/`.
- Do NOT run builds, GPU workloads, services, commits, or subagents (supervisor owns building & GPU testing).
- When done, write a compact factual report to `.local/nemochonk-recovery/replay-20261221/chonk-v122-port/status.md` and run `orcherd done --result-file .local/nemochonk-recovery/replay-20261221/chonk-v122-port/status.md`, then end your turn.
