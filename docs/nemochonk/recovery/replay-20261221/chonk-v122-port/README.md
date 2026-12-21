> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/chonk-v122-port/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# RAM-Safe Partial `CUDA_Host` Pinning + Split-Group Patch (`chonk.cpp v1.2.2` + PR `#35314`)

Isolated, default-OFF patch against `.local/nemochonk-recovery/replay-20261221/llama` (`partial-pin-split-group.patch`).
Touches **zero** files overlapping `tiny.patch` (PR `#35314` `mm-small-k`):

| Patch | Files touched |
|---|---|
| `tiny.patch` | `ggml/src/ggml-cuda/mm-small-k.{cu,cuh}`, `ggml/src/ggml-cuda/mm.cu`, `tests/test-backend-ops/gemm.cpp` |
| `partial-pin-split-group.patch` | `src/llama-model-loader.h`, `src/llama-model-loader.cpp`, `src/llama-model.cpp`, `src/llama-moe-cache.cpp` |

## 1. Environment Switches (100% Inert When Unset)

| Env var | Default | Behavior |
|---|---|---|
| `LLAMA_MOE_PIN_RESERVE_MIB=<int>` | unset (`0`) | Activates partial `CUDA_Host` pinning under `--load-mode auto` when `> 0`. Leaves at least this many MiB of `MemAvailable` free after pinning. |
| `LLAMA_MOE_PIN_LAYERS=<int>` | unset | Optional hard cap on pinned MoE layers (`0..N`). Activates partial pinning when `> 0` even without `LLAMA_MOE_PIN_RESERVE_MIB`. When both are set, takes `min(layers_from_reserve, LLAMA_MOE_PIN_LAYERS)`. |
| `LLAMA_MOE_PIN_ORDER=front\|back` | `front` | Selects whether to pin early MoE layers (`0..K-1`) or late MoE layers (`N-K..N-1`) first. Unknown values log a warning and fall back to `front`. |

Activation requires all of:
- `params.load_mode == LLAMA_LOAD_MODE_AUTO` and `ml.use_mmap == true`
- `!ml.no_alloc` (skipped during `--fit` dry-run passes)
- `!params.no_host`
- `LLAMA_MOE_PIN_RESERVE_MIB > 0` or `LLAMA_MOE_PIN_LAYERS > 0`
- `llama_get_memory_available() > 0` (refuses to pin blindly if `/proc/meminfo` cannot be read)

Invalid/negative integers log a warning and are ignored rather than silently pinning all RAM.

## 2. Design Overview

### A. Selection & Safe Allocation (`llama-model.cpp`, `llama-model-loader.{h,cpp}`)
1. **Per-layer byte accounting before `load_arch_tensors`:** scans `ml.weights_map` for main-model MoE expert tensors (`blk.<il>.ffn_{gate,up,down,gate_up}_exps.{weight,scale,input_scale}` with `il < hparams.n_layer()`, excluding `nextn` draft layers) and sums exact `ggml_nbytes(weight.tensor)` per layer `il`.
2. **Budget computation:** reads live `MemAvailable` (cgroup-capped) via `llama_get_memory_available()`, computes `budget = max(0, avail - reserve)`, and greedily selects complete layers in `front` or `back` order up to `min(layers_from_reserve, LLAMA_MOE_PIN_LAYERS)`. Both `w1`/`up`/`gate` and `w2`/`down` (plus any scales via `matmul_weight_bufts`) stay together per layer. Logs:
   ```text
   [chonk-partial-pin] avail=... MiB reserve=... MiB order=front|back cap=... -> pinning K/N MoE layers (~... MiB) into CUDA_Host, keeping (N-K) mmap
   ```
3. **Buffer assignment (`buft_for_tensor`):** for selected layers whose `select_weight_buft` landed on CPU (or `CUDA_Host`, which `use_mmap` normally downgrades to CPU), redirects the expert tensors to `partial_pin_buft` (`ggml_backend_dev_host_buffer_type(dev)`). Unselected layers remain on `CPU` (`mmap`). `ml.get_mapping_ranges()` automatically excludes the `CUDA_Host` context's file ranges from the `CPU` mmap buffer.
4. **Skip whole-file mmap prefetch:** disables `prefetch` (`MAP_POPULATE` / `POSIX_MADV_WILLNEED`) in `ml.init_mappings` when `ml.partial_pin_layers` is non-empty so pinned layers are not faulted into page cache before allocation.
5. **Per-layer `cudaMallocHost` allocation & silent-fallback guard:** `ggml_backend_cuda_host_buffer_type_alloc_buffer` silently returns a pageable `CPU` buffer when `cudaMallocHost` fails (`ggml-cuda.cu:1952`). The patch allocates each selected layer in its own buffer via `ggml_backend_buft_alloc_buffer_n` (1,632 MiB/layer < 4 GiB `get_max_size`, so one `cudaMallocHost` call per layer) and verifies **every** tensor in that layer has `t->buffer != nullptr && ggml_backend_buffer_get_type(t->buffer) == partial_pin_buft`. On failure or silent pageable fallback:
   - frees the fallback buffer immediately (zero wasted heap RAM),
   - clears `t->buffer`/`t->data` for that layer and all remaining layers,
   - logs `[chonk-partial-pin] ... reverting remaining M layer(s) to mmap`,
   - wraps the reverted tensors' merged file ranges in `cpu_dev` `buffer_from_host_ptr` mmap buffers.
   If even layer 0 fails, all layers revert cleanly to `mmap` with no crash.
6. **Direct file load (`load_all_data`):** sets `is_pinned_host` when `cur->buffer->buft == partial_pin_buft` so genuinely pinned layers use `file->seek` + `file->read_raw` directly into `CUDA_Host` (avoiding double-touching page cache), while normal and reverted tensors (`cur->buffer == nullptr`) still bind directly to `mmap` via `ggml_backend_tensor_alloc`.

### B. Split-Group MoE Cache (`llama-moe-cache.cpp`)
1. **Group split by pinned-host status:** `struct group` gains `bool pinned_host`. During `impl` constructor group formation, each layer sets `all_pinned_host` iff all its expert tensors have `ggml_backend_buffer_get_type(t->buffer) == dev_buft_host`. Matching includes `g.pinned_host == all_pinned_host`, producing:
   - **Group A (`pinned_host=1`, `K` layers):** passes `supports_in_graph()` -> gets full **in-graph GPU lookup + async DMA + prefetch + CUDA graphs**.
   - **Group B (`pinned_host=0`, `N-K` layers):** stays on normal pageable `mmap` host-path cache (with automatic `direct_io` heuristic counting **only** the `N-K` unpinned `mmap` layers).
   - Pure `-lm none` (all pinned) and pure `-lm auto` (none pinned) continue to form **1 group** as before.
2. **Proportional VRAM slot budget:** existing formula `budget = size * (d.split / split_sum) * (g.host_bytes / d.host_bytes)` already splits VRAM slots proportionally across groups. For NemoChonk at `4,608 MiB` cache (`~1,444` slots, `51.6` slots/layer, `8` experts/token):
   - Even `K = 1` receives `~165 MiB` (`~51` slots, well above `n_expert_used = 8`).
   - Example `K = 10 / 28`: Group A gets `~1,646 MiB` (`~515` slots), Group B gets `~2,962 MiB` (`~928` slots).
3. **`borrow_create` compatibility:** preserves `gb.pinned_host = gs.pinned_host` and keeps `group_stats_dev` / `group_stats_host` synchronized with `groups` (including rollback `pop_back()` on failure). Existing largest-group selection works cleanly for both pinned (`src_dev_ok = true`) and unpinned (`src_dev_ok = false`) groups.
4. **Per-group stats & load tags:**
   - Init log now prints `pinned_host=<0|1>, in_graph=<0|1>` per group.
   - `LLAMA_MOE_CACHE_STATS=1` exit log now prints one line per active group with `dev hits/misses/MiB` (in-graph) and `host hits/misses/MiB` (host-path), without changing the `MOE_CACHE_STATS {...}` JSON schema.
5. **`begin_prefill` multi-group guard:** `begin_prefill()` already returns `false` cleanly when `p->pool && p->pool != &g` (no crash). Added a once-per-instance `LLAMA_LOG_INFO` note so the fallback reason is visible in logs instead of silent.

## 3. RAM Math (NemoChonk 95B-A7B: 28 MoE layers × 1,632 MiB = 45,696 MiB)

Reserve target: `LLAMA_MOE_PIN_RESERVE_MIB=5632` (**5.5 GiB** free floor after pinning).
(Allow ~300–500 MiB extra for non-expert KV/compute host buffers at runtime.)

| Starting `MemAvailable` | Reserve (`5,632 MiB`) | Usable pin budget | Pinned layers (`K / 28`) | Pinned `CUDA_Host` | Unpinned `mmap` (`28 - K`) | Est. `MemAvailable` after pin |
|---:|---:|---:|---:|---:|---:|---:|
| **24 GiB** (`24,576 MiB`) | `5,632 MiB` | `18,944 MiB` | **11 / 28** | `17,952 MiB` (`17.5 GiB`) | `17` (`27,744 MiB`) | `6,624 MiB` (`6.5 GiB`) |
| **34 GiB** (`34,816 MiB`) | `5,632 MiB` | `29,184 MiB` | **17 / 28** | `27,744 MiB` (`27.1 GiB`) | `11` (`17,952 MiB`) | `7,072 MiB` (`6.9 GiB`) |
| **56 GiB** (`57,344 MiB`) | `5,632 MiB` | `51,712 MiB` | **28 / 28** | `45,696 MiB` (`44.6 GiB`) | `0` (`0 MiB`) | `11,648 MiB` (`11.4 GiB`) |

Note: `K = 28` behaves identically to full-pin (`1` group, all in-graph) without requiring `-lm none`.

## 4. Prefill-Streaming & Borrow-Guard Audit (`replay-20261221/llama`)

1. **Prefill streaming (`LLAMA_MOE_PREFILL_STREAM=1`):**
   - `begin_prefill()` (`src/llama-moe-cache.cpp:3228`) is **off by default** unless `LLAMA_MOE_PREFILL_STREAM=1` is set (`chonk_launch.py` sets `LLAMA_MOE_PREFILL_STREAM=1` + `LLAMA_MOE_PREFILL_STREAM_SELECTIVE=1` only when `profile.selective_prefill_stream` is true).
   - **Hard requirements in `begin_prefill()`:**
     - `ubatch.n_tokens > 65` and `>= LLAMA_MOE_PREFILL_STREAM_MIN_TOKENS` (default `128`)
     - Single GPU, `cpu_share == 0`, `!reader` (direct I/O OFF), `n_copies == 1`, CUDA backend
     - Single non-borrowed MoE cache pool (`p->pool == &g` for all non-borrowed layers) -> **automatically disabled under partial pinning** because Group A (`CUDA_Host`) and Group B (`mmap`) are two non-borrowed groups
     - `prefill_head()` (`src/llama-moe-cache.cpp:3218`) requires `slots - 2*(n_expert + 1) >= 1 GiB / pair_bytes`. For NemoChonk (`n_expert = 512`, `pair_bytes ≈ 3.19 MiB`):
       - Two ping-pong banks lease `2 * 513 = 1,026` slots (`~3,270 MiB`).
       - Minimum remaining `head` for `>= 1 GiB` is `322` slots.
       - **Total single-pool minimum = `1,348` slots (`~4,300 MiB` MoE cache)**.
     - So on RTX 4070 with `4,608 MiB` cache (`1,444` slots), prefill streaming can only run in **full-pin single-group mode** (`cpu_share = 0`, `direct_io = off`, `LLAMA_MOE_PREFILL_STREAM=1`, optional `LLAMA_MOE_PREFILL_STREAM_SELECTIVE=1`, `LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD=1`). Under `-ub 512` vs `-ub 4096`, both exceed the `128`-token threshold, so `ubatch` size mainly affects amortized router/staging overhead and VRAM compute-buffer headroom (below).
2. **`n_splits_pp > 1` borrow guard (`src/llama-context.cpp:1097`):**
   - `LLAMA_MOE_CACHE_BORROW` is **enabled by default** (only disabled by `LLAMA_MOE_CACHE_BORROW=0`).
   - `sched_reserve()` skips borrowing whenever:
     - `n_splits_pp > 1` (`skipping MoE cache borrowing because pp graph has splits = %d > 1`), which occurs if the worst-case `pp` graph (`n_tokens = min(n_ctx, n_ubatch)`) splits across `CUDA0` and `CPU` (e.g. an un-offloaded op or small `n_ubatch <= 32` hitting host `slot_map` lookups),
     - `min(n_ctx, n_ubatch) <= borrow_n_tokens` (`31`) or `n_seq_max > 31`,
     - **insufficient compute-buffer headroom during generation:** on RTX 4070 `run3` (`logs/results/nemochonk-20261218/chonk-ab/run3/`):
       - `-ub 512` (`chonk_cpushare25_ub512.log:245`): **skipped** (`952.72 MiB` free during generation < `1,023.19 MiB` needed for 1 layer!).
       - `-ub 4096` (`chonk_cpushare25_ub4096.log:245`, `chonk_pinned_ub4096.log:188`): **active** (borrowed `8` layers / `621` slots in auto, `9` layers / `631` slots in pinned, for ubatches up to `31` tokens).
   - **Takeaway for RTX 4070:** use **`-b 4096 -ub 4096`** (not `-b 512 -ub 512`) so the `pp` compute buffer is large enough for `borrow_create` to lend `8–9` layers (~621–631 extra VRAM slots) during decode! (`LLAMA_MOE_CACHE_BORROW=1` does not override either the `n_splits_pp > 1` guard or the headroom check.)

## 5. Verification Commands (For Supervisor After Apply & Build)

### Apply check (already verified)
```bash
patch --dry-run -p1 -d .local/nemochonk-recovery/replay-20261221/llama < .local/nemochonk-recovery/replay-20261221/chonk-v122-port/partial-pin-split-group.patch
git -C .local/nemochonk-recovery/replay-20261221/llama apply --check ../chonk-v122-port/partial-pin-split-group.patch
```

### Runtime smoke checks (on built binary)
1. **Default-OFF parity check:** run with `--load-mode auto` and NO `LLAMA_MOE_PIN_*` vars. Expect **no** `[chonk-partial-pin]` lines and 1 group with `pinned_host=0, in_graph=0`.
2. **Partial-pin run (front vs back):**
   ```bash
   LLAMA_MOE_PIN_RESERVE_MIB=5632 \
   LLAMA_MOE_PIN_ORDER=front \
   LLAMA_MOE_CACHE_STATS=1 \
   ./llama-server ... --load-mode auto -b 4096 -ub 4096
   ```
   (Optionally add `LLAMA_MOE_PIN_LAYERS=10` for controlled A/B, and compare `front` vs `back`.)
3. **Log lines to assert:**
   - `[chonk-partial-pin] avail=... MiB reserve=5632.0 MiB order=front ... -> pinning K/28 MoE layers (~... MiB) into CUDA_Host, keeping (28-K) mmap`
   - `[chonk-partial-pin] allocated K/K requested MoE layers (...) in CUDA_Host` (no `WARN ... reverting`)
   - `CUDA_Host model buffer size = 1632.00 MiB` (× `K` layers) alongside `CPU model buffer size`
   - `init_dev: K layers: ubatches of up to ... tokens look up and fill the cache within the graph`
   - `K layers, mxfp4: ... slots (..., pinned_host=1, in_graph=1)`
   - `(28-K) layers, mxfp4: ... slots (..., pinned_host=0, in_graph=0)`
   - Exit `LLAMA_MOE_CACHE_STATS=1`:
     - `group ... (pinned=1, in_graph=1, ...): dev hits=... misses=...` (non-zero `dev` lookups!)
     - `group ... (pinned=0, in_graph=0, ...): ... host hits=... misses=...` (non-zero `host` lookups!)
   - Prefill streaming fallback note (when `LLAMA_MOE_PREFILL_STREAM=1`): `begin_prefill: prefill streaming disabled: multiple non-borrowed MoE cache groups`
4. **`MemAvailable` floor check:** sample `awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo` before load, after load, and at peak decode/prefill; confirm `min_ram >= 5120 MiB` (accounting for ~512 MiB non-expert host buffers against the `5,632 MiB` reserve).
