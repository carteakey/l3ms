# MegaChonk v2.1 — P1a: MTP Target `tok_embd` + `output` Weight Sharing (-762 MiB on 12 GB!)

## Context & Goal
On RTX 4070 12 GB at 128K context, we just measured (`logs/results/megachonk-v20-mtp-20261221/README.md`):
- Offloading MTP `token_embd` (`432 MiB`) + `ffn_up/down_exps` (`1,008 MiB`) to CPU (`-otd`) + `LLAMA_CHONK_ROLLBACK_STRIDE=8` + strict gate (`KEEP_P=0.85`, `n_max=2`) reached **`90.2%` pos-0 acceptance** (`mean acc len = 2.23`, `35.82 t/s`), only `4.7 t/s` behind no-draft (`40.49 t/s`).
- Why the remaining gap? Duplicated draft `output.weight` (`330 MiB` in VRAM) + dense MTP layer (`51 MiB`) + rollback still stole **`223` MoE cache slots** (`1,181 -> 958`, dropping cache hit rate `62.9% -> 54.7%`).
- Meanwhile, Mistral's official vLLM fork (`docs/nemochonk/mistral-vllm-fork-audit-20261221.md` §4.1–4.3, `mtp.py:287-288,437`) sets `has_own_embed_tokens = False, has_own_lm_head = False` and **shares the target model's already-resident `tok_embd` and `output` weights with zero extra VRAM/RAM**!

## Isolated Workspace Rules (STRICT)
- Clone `vendor/llama.cpp-chonk` (`HEAD = b6a31fc`) with `git clone --shared vendor/llama.cpp-chonk .local/nemochonk-recovery/v21-20261221/p1-mtp-share/src` and checkout branch `v21/p1-mtp-weight-share`.
- Do NOT edit `vendor/llama.cpp-chonk`, do NOT run GPU jobs, do NOT touch `llama-swap.service`, do NOT commit to `/home/kchauhan/repos/l3ms`.
- Do NOT run a full CUDA `nvcc` build (coordinator will build CUDA once after integrating patches). You MAY do a fast **CPU-only** build (`-DGGML_CUDA=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF`, target `llama-server`) in `.local/nemochonk-recovery/v21-20261221/p1-mtp-share/build-cpu` to guarantee 100% clean C++ compilation!

## Scope of Implementation
Design and implement opt-in (or safe auto-enabled via env var `LLAMA_MTP_SHARE_TARGET_WEIGHTS=1`, default ON or cleanly gated — document clearly!) target weight sharing for MTP draft models (`nemochonk` and general `load_mtp` models where compatible):
1. Inspect `vendor/llama.cpp-chonk/common/speculative.cpp`, `tools/server/server-context.cpp` (where `model_dft` is loaded), `src/llama-model.cpp`, `src/llama-model-loader.cpp`, and `src/models/nemochonk.cpp`.
2. **Avoid loading/allocating `token_embd.weight` (`432 MiB`) and `output.weight` (`330 MiB`) for the draft model** when a compatible target `llama_model` is provided (matching `n_vocab`, `n_embd`, and compatible device/backend):
   - Check how `llama_model_load_from_file` / `llama_model_params` can receive the target `const llama_model *` (or a clean internal/public `share_weights_from` pointer in `llama_model_params` or helper API!) so `llama_model::load_tensors()` skips allocating/reading `token_embd.weight` and `output.weight` from the draft GGUF and instead points `draft_model.tok_embd` and `draft_model.output` (or borrowed tensor views!) at the target model's live tensors!
   - CRITICAL LIFETIME & GGML GRAPH CHECK:
     - Verify `draft_model` NEVER frees target's `ggml_backend_buffer_t` or `ggml_context` on teardown (`~llama_model()`).
     - Verify `ggml_backend_sched` in `ctx_dft` properly recognizes the shared `tok_embd` (on CPU when target uses `-ot token_embd\.weight=CPU`!) and `output` (on CUDA0!) buffers via `ggml_backend_sched_set_tensor_backend` / `ggml_backend_buft_supports_backend` without crashing or copying them back to CPU!
     - Check interaction with `LLAMA_DRAFT_HEAD_ROWS` (can we slice target `output.weight` via `ggml_view_2d` when `LLAMA_DRAFT_HEAD_ROWS` is set, OR fall back cleanly if `output.weight` quant/row-stride needs alignment?) and `output_norm` (note: MTP has its own `blk.40.nextn.shared_head_norm.weight`, NOT target's `output_norm` — verify exact math in `nemochonk.cpp`!).
     - Check `--moe-cache-fit` / `server-context.cpp`: verify the VRAM saved (`-330 MiB` from `output.weight`, or `-762 MiB` total if `tok_embd` was GPU) is ACTUALLY reclaimed by the target MoE cache! (Check initialization order: does target load + size MoE cache BEFORE or AFTER draft loads? If target runs `--moe-cache-fit` BEFORE draft loads, `fitt` was reserving headroom for draft; if AFTER, target automatically gets `+105` more MoE slots! Document exact init order in `server-context.cpp`!).
3. Verify clean C++ compilation with CPU-only build (`cmake --build build-cpu --target llama-server -j`).

## Deliverables (under `.local/nemochonk-recovery/v21-20261221/p1-mtp-share/`)
- `0001-p1-mtp-target-weight-share.patch` (clean `git format-patch` against `b6a31fc`).
- `STATUS.md`: exact memory savings breakdown, lifetime/backend-buffer safety proof, `server-context.cpp` init-order audit, exact test command for coordinator's 12 GB GPU A/B + KLD check.
- Report completion via `orcherd done`.
