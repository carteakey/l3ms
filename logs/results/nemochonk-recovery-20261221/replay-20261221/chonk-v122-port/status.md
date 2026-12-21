> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/chonk-v122-port/status.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Status: `partial-pin-split-group.patch` (chonk.cpp v1.2.2 + PR #35314)

- **Outcome:** done (read-only against `replay-20261221/llama`, no builds/GPU/services/commits/subagents).
- **Deliverables:**
  - `.local/nemochonk-recovery/replay-20261221/chonk-v122-port/partial-pin-split-group.patch` (530 lines, unified `-p1` diff across 4 files)
  - `.local/nemochonk-recovery/replay-20261221/chonk-v122-port/README.md` (design, RAM math at 24/34/56 GiB, verification commands, prefill-streaming & borrow-guard audit)
- **Patch diff summary (`0` file overlap with `tiny.patch`):**
  - `src/llama-model-loader.h` (+7): `<unordered_set>` + `partial_pin_buft`, `partial_pin_layers`, `partial_pin_order`
  - `src/llama-model-loader.cpp` (+30/-3): redirect selected layers' MoE expert weights to `partial_pin_buft` under `use_mmap`, preserve `keep_partial_pin`, direct file read (`is_pinned_host`) in `load_all_data` while keeping reverted/unselected tensors on `mmap`
  - `src/llama-model.cpp` (+264/-2): env parsing (`LLAMA_MOE_PIN_RESERVE_MIB`, `LLAMA_MOE_PIN_LAYERS`, `LLAMA_MOE_PIN_ORDER=front|back`), `MemAvailable` budget math via `llama_get_memory_available()`, skip whole-file mmap prefetch when active, per-layer `ggml_backend_buft_alloc_buffer_n` with silent-CPU-fallback detection & clean revert-to-mmap rollback
  - `src/llama-moe-cache.cpp` (+65/-11): split groups by `pinned_host` (`dev_buft_host`), preserve `pinned_host` in `borrow_create`, add `pinned_host`/`in_graph` init tags, track & log per-group `dev`/`host` stats under `LLAMA_MOE_CACHE_STATS=1`, keep `group_stats_*` aligned across `borrow_create`/rollback, log once in `begin_prefill` when refusing multiple non-borrowed groups
- **Verification run:**
  - `patch --dry-run -p1 -d .local/nemochonk-recovery/replay-20261221/llama < partial-pin-split-group.patch` — PASS (4/4 files clean, 0 fuzz)
  - `git -C .local/nemochonk-recovery/replay-20261221/llama apply --check ../chonk-v122-port/partial-pin-split-group.patch` — PASS (`OK`)
  - Target tree untouched (no edits under `replay-20261221/llama`, `vendor/`, or tracked repo files).
- **Not run (owned by supervisor):** build, unit tests, GPU benchmarks, `MemAvailable` floor runtime validation.
- **Key audit notes / risks:**
  - `prefill_head()` needs `>= 1,348` slots (`~4,300 MiB`) in one non-borrowed group; partial pinning splits into 2 non-borrowed groups so `begin_prefill` cleanly falls back to normal host-path copies with an info log.
  - `borrow_create` is enabled by default unless `LLAMA_MOE_CACHE_BORROW=0` or `n_splits_pp > 1` or headroom is too small; on RTX 4070 run3, `-ub 512` skipped borrowing (`952.72 < 1023.19 MiB`) while `-ub 4096` borrowed `8-9` layers (`621-631` slots).
  - Unverified until compiled/run: CUDA graph capture behavior across contiguous Group A -> split Group B boundaries and actual `MemAvailable` delta from non-expert buffers on top of `LLAMA_MOE_PIN_RESERVE_MIB`.
