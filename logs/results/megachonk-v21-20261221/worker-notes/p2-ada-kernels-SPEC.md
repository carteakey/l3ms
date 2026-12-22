# MegaChonk v2.1 — P2: Ada `sm_89` `wide_mxfp4` (`mmq-few.cu`), GGUF `relu_clamp`, & Fused `CLAMPED_RELU2`

## Context & Goal
Read `docs/nemochonk/mistral-vllm-fork-audit-20261221.md` §1.2, §2.2, and §6 (P2).
Three surgical Ada `sm_89` kernel/math wins inside `vendor/llama.cpp-chonk` (`b6a31fc`):
1. **Ada `sm_89` `wide_mxfp4` gate (`ggml/src/ggml-cuda/mmq-few.cu:2055-2056`):**
   - Currently restricts non-verify `wide_mxfp4` strictly to `cc == GGML_CUDA_CC_AMPERE_GA10X` (`sm_86`), completely skipping `GGML_CUDA_CC_ADA_LOVELACE` (`sm_89` RTX 4070)!
   - Audit `mmq-few.cu` around line 2055 (and the full `wide_mxfp4` kernel implementation, shared-memory footprint, register pressure, `zero_skipped` interaction, and why GA10X was singled out).
   - Enable `GGML_CUDA_CC_ADA_LOVELACE` cleanly (gated behind an env toggle e.g. `LLAMA_CHONK_ADA_WIDE_MXFP4=1` or default-on with `=0` killswitch so coordinator can run an exact paired A/B + KLD gate!).
2. **Dynamic `relu_clamp` from GGUF metadata (`src/models/nemochonk.cpp:87`):**
   - Stop hardcoding `16.0f`; read `nemochonk.squared_relu_tanh_clamp_scale` (or verify exact GGUF KV key in `src/llama-model.cpp` / `src/llama-hparams.h` / `conversion/nemochonk.py`) with safe fallback to `16.0f` for existing GGUFs without the key.
3. **Fused `CLAMPED_RELU2` CUDA op (eliminating 4 extra elementwise passes per dense/shared FFN):**
   - Inspect `src/llama-graph.cpp:2271-2276,2893-2894` and `ggml/src/ggml-cuda/fusions.cu` (or `unary.cu`) to see how `scale -> tanh -> scale -> relu -> sqr` is currently executed for dense and shared FFNs (and whether MoE already fuses it inside MMQ/kernel!).
   - Implement a clean fused CUDA kernel matching exact FP32 math (`s * tanhf(x / s)`, then `max(0, y)^2`, gated by `LLAMA_CHONK_FUSED_CLAMPED_RELU2=1` or clean fusion pass) so it preserves 0-ULP / identical KLD!
4. **Bonus quick audit (design note only, don't bloat patch):** Briefly inspect `ggml/src/ggml-cuda/fattn-vec.cuh` / `llama-kv-cache.cpp` to confirm feasibility & effort of P2b (FP8 Indexer K + factored-scale FP8 MQA KV cache for `~666 MiB` VRAM savings at 128K) and include a 10-line blueprint in `STATUS.md`.

## Isolated Workspace Rules (STRICT)
- Clone `vendor/llama.cpp-chonk` (`HEAD = b6a31fc`) with `git clone --shared vendor/llama.cpp-chonk .local/nemochonk-recovery/v21-20261221/p2-ada-kernels/src` and checkout branch `v21/p2-ada-kernels`.
- Do NOT edit `vendor/llama.cpp-chonk`, do NOT run GPU jobs, do NOT touch `llama-swap.service`, do NOT commit to `/home/kchauhan/repos/l3ms`.
- Do NOT run a full CUDA `nvcc` build (coordinator will build CUDA once). You MAY verify single-TU syntax (`nvcc -c`) on touched `.cu` files or CPU-only compile (`-DGGML_CUDA=OFF`) for `.cpp` files!

## Deliverables (under `.local/nemochonk-recovery/v21-20261221/p2-ada-kernels/`)
- Clean `git format-patch` series against `b6a31fc` (e.g., `0001-ada-wide-mxfp4.patch`, `0002-gguf-relu-clamp.patch`, `0003-fused-clamped-relu2.patch` — modular so coordinator can A/B each independently!).
- `STATUS.md`: exact analysis of `mmq-few.cu:2055` (`GA10X` vs `ADA_LOVELACE`), fused `CLAMPED_RELU2` launch/bandwidth savings, P2b FP8 KV blueprint, and exact A/B + KLD commands for coordinator.
- Report completion via `orcherd done`.
