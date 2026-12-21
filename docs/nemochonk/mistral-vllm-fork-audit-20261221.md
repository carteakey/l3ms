# Audit: `mistral/Mistral5-NemoChonk-Preview` vLLM Fork for MegaChonk & Strata Wins

**Date:** 2026-12-21  
**Target hardware:** RTX 4070 12 GB (`sm_89` Ada Lovelace) + i5-12600K + 64 GB DDR5  
**Audited repos:**
- Mistral vLLM fork: `https://github.com/mistral/Mistral5-NemoChonk-Preview` @ `16916ca` (`NEMOCHONK!!`), cloned at `.local/nemochonk-recovery/mistral-vllm/` (`vllm/models/mistral/mistral_large5/nvidia/`)
- MegaChonk v2.0: `vendor/llama.cpp-chonk` @ `b6a31fc` (`megachonk-v20-ada`, tag `v2.0.0-ada`)
- Strata NemoChonk: `vendor/adastrata-nc/engine/src/nemochonk/`
- Local MTP draft GGUF: `~/models/V3sr/mtp-NemoChonk-Nano-Q3Kout-Q2Kexp.gguf` (1,819.4 MiB / 29 tensors)

---

## Executive Summary

Mistral's vLLM fork implements NemoChonk as **`MistralLarge5`** (`model_type="mistral_large5"`, supporting Nano 95B-A7B and Flash). Most of its kernel engineering targets **Blackwell SM100/SM103** (FlashInfer CuTe-DSL W4A8 MoE, cuDNN Frost GDP prefill, FlashInfer Cake GDP decode, DeepGEMM FP8 MQA logits, TMA `fused_mqa_topk`, FlashMLA sparse MQA) with **Hopper SM90** fallbacks (Humming MoE, Triton sparse MQA). **Ada `sm_89` is explicitly excluded** from ML5's MXFP4 stack (`get_min_capability() == 90`), and vLLM contains **no `clamped_relu2` activation zero-skipping** (an area where MegaChonk `mmq_zero_skipped` is already ahead).

However, the audit uncovered **five high-value wins / concrete fixes** that port cleanly to Ada `sm_89` on 12 GB:
1. **Direct `topk_indices` Sparse MQA + FP8 Indexer/KV Cache** (eliminates `#35176`'s dense `[n_kv, n_tokens]` F16 mask materialization, compaction scan, and 8-query union bloat; cuts 128K indexer + KV VRAM roughly in half).
2. **MTP target weight sharing (`tok_embd` + `output`)** — saves **762 MiB** (42% of the 1.8 GiB MTP GGUF) immediately on 12 GB, combining cleanly with MegaChonk's existing `CHONK_PARTIAL_MTP_HOT` and `LLAMA_CHONK_ROLLBACK_STRIDE`.
3. **Six real bugs/gaps in `llama.cpp-chonk`'s NemoChonk chat/tool/reasoning parser** (`common/parsers/ministral3.cpp` + `models/templates/mistralai-NemoChonk.jinja` + `common/chat.cpp`), including broken `json_schema` injection, bogus ```` ```json ```` code-fence forcing, `tool_choice="none"` leakage, and rigid `reasoning_effort` validation.
4. **Fused GDP decode prep (`conv1d + w_decay_beta`)** and **LiteTopK sampled-gate indexer algorithm** for long-context prefill without materializing `[T, 128K]` FP32 score matrices.
5. **Ada `sm_89` MegaChonk `mmq-few` MXFP4 gate fix + Marlin bit-shift E2M1/UE8M0 BF16 dequant** (`mmq-few.cu:2055` currently restricts non-verify MXFP4 `wide_mxfp4` to `GGML_CUDA_CC_AMPERE_GA10X`, missing Ada `sm_89`).

---

## 1. Model Architecture & Exact Forward Math

### 1.1 Canonical Geometry (`MistralLarge5` / NemoChonk Nano)
From `vllm/transformers_utils/configs/mistral.py:461-621`, `vllm/models/mistral/common/layer_pattern.py:16-125`, `tests/models/mistral/test_mistral_large5.py:48-174`, and our local MTP GGUF header:

| Parameter | Nano (95B-A7B) | Flash | Reference |
|---|---|---|---|
| `hybrid_layer_pattern` | 40 blocks: 32 GDP (`M`), 8 Sparse MQA (`*`); 4 dense (`-`), 28 MoE (`E`), 8 mixer-only | 52 blocks (40 `M`, 12 `*`, 4 `-`, 36 `E`, 12 mixer-only) | `test_mistral_large5.py:48-55,162-174` |
| `hidden_size` / `vocab_size` | `3072` / `262144` (untied) | `5632` / `262144` (untied) | MTP GGUF KV; `test_mistral_large5.py:61,77` |
| Wide residual | `num_residual_streams = 3`, `max_forget = 0.1`, `residual_in_fp32 = True` | Same | `configs/mistral.py:546-548`; `wide_residual.py:165-190` |
| GDP linear attention | `n_qk_heads = n_v_heads = 24`, `d_k = 128`, `d_v = 64`, `conv_k = 4`, `R = 3` Householder | `40` heads, same dims/R | `configs/mistral.py:524-544`; MTP GGUF KV |
| Sparse MQA (`NoPE`) | `n_heads = 16`, `n_kv_heads = 1`, `head_dim = 256`, `NoPE` | `32` heads, same KV/dim | `sparse_mqa.py:725-777`; MTP GGUF KV |
| DSA Indexer | `topk = 2048`, `head_dim = 128`, `n_heads = 8` (MTP: `4`), `norm_eps = 1e-6`, `NoPE`, no SSMax | Same (`n_heads = 8`) | `indexer.py:553-656`; MTP GGUF tensors |
| Latent Shortcut MoE | `512` routed (`top_k = 10`), `1` shared, `latent = 768`, `moe_ffn = 4096`, `routed_scale = 3.16`, `bias_space = "score"` | `latent = 1536`, `moe_ffn = 7168`, `bias_space = "logit"` | `moe.py:290-390`; MTP GGUF KV |
| Activation | Non-gated `clamped_relu2`, `squared_relu_tanh_clamp_scale = 16.0` | Same | `mlp.py:18-50`; `moe.py:166-170` |
| Max context | `1,048,576` (`1M`) | `1,048,576` | `configs/mistral.py:471-474` |

### 1.2 Exact Forward Math Parity vs `vendor/llama.cpp-chonk` & `vendor/adastrata-nc`

1. **Wide Residual (`wide_residual.py:70-195,460-486` vs `conversion/nemochonk.py:149-158`, `nemochonk.cpp:312-322`, `chonk-wide-step.cu:21-120`):**
   - Write: `retention = 1 - max_forget * sigmoid(-retention_logit)`, `write = 2 * sigmoid(write_logit)`, `s' = retention * s + write * update`.
   - Read: `mix = sum_s sigmoid(read_logit[s]) * s`, then `RMSNorm(mix.to(bf16), eps=1e-5)`.
   - **Parity:** MegaChonk pre-bakes `sigmoid(read_logit)`, `2*sigmoid(write_logit)`, and `diag(1 - max_forget*sigmoid(-retention_logit))` at GGUF conversion (`conversion/nemochonk.py:149-157`) and already fuses write + 1–2 reads+RMSNorm in `ggml/src/ggml-cuda/chonk-wide-step.cu:21-120` (`CHONK_FUSED_WIDE_STEP=1`). One minor difference: `mistral-vllm` also fuses MXFP8 activation quantization directly into `_rms_norm_store` (`wide_residual.py:78-112`) — MegaChonk could similarly emit `Q8_1` activations for the subsequent MMQ/MMVQ op to save an extra read/quant pass.

2. **Gated DeltaProduct (`gdp.py:120-200,276-278,672-682,790-797,933` vs `nemochonk.cpp:530-668`, `gated_delta_net.cu:755-1055`):**
   - Width-4 causal conv1d + SiLU on `[q, k(R=3), v(R=3)]`, L2-norm (`eps=1e-6`) on `q` and `k`.
   - Decay `g = clamp_min(-exp(A_log) * softplus(decay + dt_bias), lower_bound)` applied **only on Householder step 0**; steps `1..R-1` have `g = 0` (`gdp.py:128-137`).
   - `beta = sigmoid(beta_logits.float())` in **FP32** (`gdp.py:276-278,933` explicitly warns BF16 snaps `beta > 0.998` to `1.0`).
   - Recurrent state `[H, d_v=64, d_k=128]` in **FP32** (`gdp.py:895-905`).
   - Query read occurs **only after update `R-1`**, scaled by `1 / sqrt(128)` (`gdp.py:132,322`).
   - Output gate: `RMSNormGated(norm_before_gate=False, activation="silu")` = `rms_norm(out * silu(gate)) * weight` (`vllm/model_executor/layers/layernorm.py:364-365`, `gdp.py:790-797`).
   - **Parity:** MegaChonk (`nemochonk.cpp:587-667`, `gated_delta_net.cu:782-1045`) is **100% mathematically exact** (compact `[128, 64]` FP32 state, `scale = 1/sqrt(128)`, FP32 `beta`/`g`, `rms_norm(out * silu(wg @ x)) * ssm_norm`, and `gated_delta_product_megafuse_cuda` already fuses L2-norm + sigmoid + softplus + clamp + direct snapshot write).
   - **Win in `mistral-vllm`:** `gdp_decode_prep.py:1-678` fuses width-4 SiLU `causal_conv1d_update` with the tiny `w_decay_beta` (`N = 24 * 4 = 96`) GEMV/split-K GEMM in a single launch, outputting update-major K/V/beta.

3. **MoE Router & `clamped_relu2` (`moe.py:48-200,302-390`, `mlp.py:18-50`, `humming/activation.py:98-107` vs `nemochonk.cpp:87-95,335-346,440-480`, `llama-graph.cpp:2271-2276,2569,2888-2896`, `nc_kernels.cu:111-122`):**
   - Router GEMM is forced FP32 (`GateLinear(..., out_dtype=torch.float32, force_fp32_compute=True)`, `moe.py:302-308`). Selection keys are `logits + bias` (`"logit"`) or `sigmoid(logits) + bias` (`"score"`); top-10 weights are gathered from **unbiased** `sigmoid(logits)`, renormalized by `sum`, and multiplied by `routed_scale` (`3.16`).
   - **Subtle differences / minor bugs spotted:**
     - **Hardcoded clamp scale in MegaChonk:** `nemochonk.cpp:87` and `conversion/nemochonk.py:24` hardcode `relu_clamp = 16.0f` instead of reading `squared_relu_tanh_clamp_scale` from config/GGUF (`nc_config.hpp:255,489` reads it dynamically).
     - **`clamped_relu2` BF16 rounding point:** `mistral-vllm` computes dense/shared FFN `clamped_relu2` in FP32 before BF16 cast (`mlp.py:33-35`), whereas routed experts round `scale * tanh(x / scale)` to **BF16 before squaring** (`moe.py:166-170`, `humming/activation.py:101-106`). MegaChonk runs all 5 ops (`scale -> tanh -> scale -> relu -> sqr`) in FP32 (`llama-graph.cpp:2271-2276,2893-2894`), and without a dedicated fused `CLAMPED_RELU2` ggml op it pays extra elementwise memory passes on dense/shared FFNs. `adastrata-nc` (`nc_kernels.cu:111-122`) already has both `d_clamped_relu2` (BF16 round) and `d_clamped_relu2_fp32`.
     - **Lookahead prefetch logit-bias mismatch (Flash only):** `nemochonk.cpp:339-341` computes `sigmoid(logits + bias)` for `router_bias_on_logits` in `emit_next_router_prefetch`; harmless for Nano (`bias_space="score"`), minor saturation edge case for Flash (`bias_space="logit"`).
     - **Shortcut MoE overlap:** `mistral-vllm` runs routed MoE on a side CUDA stream overlapping the mixer + shared expert (`model.py:553-680`, `routed_moe_overlap.py`). MegaChonk already exploits this same `shortcut_moe_pos1` property to overlap PCIe cache fills + CPU cold-miss DDR5 GEMV with the mixer + shared FFN (`nemochonk.cpp:375-376`, `llama-graph.cpp:2695-2706`, `chonk-shortcut-overlap.cu`).

---

## 2. MXFP4 / Quantization Kernels (Ada `sm_89` vs Blackwell `sm_100`/`sm_120`)

### 2.1 Architecture Matrix in `mistral-vllm`

| Path | File:Line | Precision | Hardware | Relevant to Ada `sm_89`? |
|---|---|---|---|---|
| ML5 CuTe-DSL MoE | `mxfp4_routed_experts.py:159-396`, `flashinfer_cutedsl_mxfp4_moe.py:222-230` | MXFP4 (`E2M1` + `E8M0` g32) × MXFP8 dynamic (`w4a8`), fused `clamped_relu2` | **SM100 / SM103 only** (`B200`/`GB300`) | **No** (Blackwell block-scaled MMA + CuTe 6D MMA scales) |
| ML5 Hopper Humming | `mxfp4_routed_experts.py:400-496`, `moe.py:224-230`, `humming/activation.py:98-107` | MXFP4 × block-FP8 (g128) or BF16, fused `clamped_relu2` | **SM90 only** (`WGMMA`) | **No** (Hopper WGMMA; `get_min_capability() == 90`) |
| CUTLASS MXFP4 MoE | `csrc/quantization/fp4/mxfp4_blockwise_moe_kernel.cu:395-406` | MXFP4 × MXFP4 (`w4a4`) | **SM100 only** (`100 <= sm < 120`) | **No** |
| MXFP4 Experts Quant | `csrc/quantization/fp4/mxfp4_experts_quant.cu:399-405` | BF16/FP16 -> MXFP4 (`PACK16`, CUDA >= 12.9) | **SM100–SM11x only** | **No** |
| **Marlin FP4 (`W4A16`)** | `csrc/quantization/marlin/dequant.h:392-519`, `marlin_utils_fp4.py:30-31,125-131,403-470` | MXFP4 (`E2M1` + `UE8M0` g32) × FP16/BF16 | **`sm >= 75` (includes Ada `sm_89` & SM120!)** | **Yes** (dequant trick only) |

### 2.2 Zero-Skipping & Fused Dequant/GEMM Findings
- **Zero-skipping:** **Absent across the entire `mistral-vllm` MXFP4 stack** (CuTe-DSL, Humming, CUTLASS, Marlin, Triton). MegaChonk (`ggml/src/ggml-cuda/mmq.cu:169,362-475`, `mmq-few.cu:1859-1898`) is **ahead** of vLLM here with `mmq_zero_skipped` + expert-ID/tile reuse (`wide_mxfp4`) across W1 -> W2, exploiting `clamped_relu2`'s ~85–90% activation sparsity.
- **Ada `sm_89` gap caught in MegaChonk during cross-check:** `vendor/llama.cpp-chonk/ggml/src/ggml-cuda/mmq-few.cu:2055-2056` gates non-verify `wide_mxfp4` strictly to `cc == GGML_CUDA_CC_AMPERE_GA10X`! Extending/benchmarking that predicate for `GGML_CUDA_CC_ADA_LOVELACE` (`sm_89`) is a zero-risk local audit target for MegaChonk.
- **Marlin bit-shift MXFP4 -> BF16 dequant (`csrc/quantization/marlin/dequant.h:425-440,505-516`):**
  - E2M1 -> BF16 in 2 bit-ops per pair (`(q & 0x80008000) | ((q & 0x70007000) >> 6)`) with exponent bias folded into the scale.
  - UE8M0 -> BF16 in 2 bit-ops per pair (`(q & 0xFF00FF00) >> 1` and `(q << 7) & 0x7F807F80`).
  - **Value on Ada `sm_89`:** For decode (`M=1..4`), MegaChonk's `chonk-mxfp4-dot.cuh` (`prmt.b32` E2M1 unpack + INT8 `Q8_1` `dp4a`/MMA) is already optimal because bandwidth dominates and INT8 MMA (`2×` BF16 throughput on Ada) wins. For **high-M prefill** (`M >= 16..64`) in Strata (`adastrata-nc`) or MegaChonk BF16-act kernels, Marlin's branchless E2M1+UE8M0 bit-shift dequant eliminates LUTs and shared-memory tables completely.
- **Scale & mixed-precision loading note (`fp8_scales.py:1-232`, `configs/mistral.py:298-330`):** Mistral's release checkpoints leave GDP mixers (`wo_gate`, `w_beta`, `w_decay`) and latent MoE projections (`routed_expert_down_proj`, `routed_expert_up_proj`) in **BF16** without FP8 scales (and `w_decay_beta` always stays BF16, `gdp.py:739-747`). Keep these projections at high precision (`Q8_0`/`BF16`/`Q6_K`) in any future GGUF quant recipes — matches our existing quality-gate discipline.

---

## 3. Sparse-Attention Kernels & Top-K Indexer vs `llama.cpp#35176`

### 3.1 Exact Indexer Math
Both `mistral-vllm` (`indexer.py:553-704`) and `llama.cpp-chonk` (`nemochonk.cpp:487-527`, `lightning-indexer.cu:160-165,307-313`) compute identical scores:
$$s(t, j) = \sum_{h=0}^{H_{\text{idx}}-1} \frac{w_{t,h}}{\sqrt{d_{\text{idx}} H_{\text{idx}}}} \cdot \mathrm{ReLU}\!\left(\mathbf{q}^{\text{idx}}_{t,h} \cdot \mathbf{k}^{\text{idx}}_{j}\right), \quad j \le t$$
with `q_input_norm` (`LayerNorm`, `eps=1e-6`), `k_norm` (`LayerNorm`, `eps=1e-6`), NoPE, no SSMax, `d_idx = 128`, `topk = 2048`.

### 3.2 Four Major Optimizations in `mistral-vllm` vs `#35176` (`n_kv_max = indexer_top_k`)

| Dimension | MegaChonk (`#35176`, `nemochonk.cpp` + `fattn.cu`) | `mistral-vllm` (`indexer.py` + `sparse_mqa*.py`) | Ada `sm_89` 12 GB Impact |
|---|---|---|---|
| **Dense mask round-trip** | `build_top_k_mask` (`llama-graph.cpp:3895-3927`) writes dense `[n_kv, T]` F16 mask (`128 MiB` @ 128K×512), then `flash_attn_mask_to_sparse_indices` (`fattn.cu:172-286`) scans all `128K` mask entries to re-compact `int32` indices! | Consumes `topk_indices` (`[T, 2048]` `int32`, `-1`-padded) **directly** (`sparse_mqa.py:610-632`, `sparse_mqa_triton.py:86-114`) — **zero dense mask, zero compaction scan**. | **HIGH:** Eliminates 128 MiB scratch + full-context mask write/read pass on every DSA layer! |
| **Prefill query-group union bloat** | For `ncols1 = 8`, `fattn.cu:207-214` unions 8 queries' masks -> `n_kv_max = 8 × 2048 = 16,384`, and `fattn.cu:380` disables sparse FA whenever `n_kv < 2 * n_gather = 32,768`! | Exact per-query `topk = 2048` in `_compute_bf16_tile` / `_compute_fp8_tile` (`sparse_mqa_triton.py:65-194`); sparse path works at **every** `n_kv > 2048`. | **HIGH:** Up to `4–8×` less KV read on 4K–32K prefills and 8× less union bloat at 128K! |
| **FP8 Indexer K & FP8 MQA KV Cache** | Indexer K stored in F16 (`256 B/tok`) or Q8_0; MQA KV in F16 (`1024 B/tok`) or Q8_0 (`544 B/tok`). | Indexer K: **132 B/tok** (`128B E4M3 + 4B UE8M0`, `indexer.py:242-358`). MQA KV (`fp8_ds_mla`): **528 B/tok** (`256B K_e4m3 + 256B V_e4m3 + 4×FP32 pow2 scales`, `sparse_mqa_fp8_cache.py:1-113`), with **scale factored out of 128-dim dot products** (`sparse_mqa_triton.py:173-192`) + BF16 workspace prefill crossover (`sparse_mqa.py:88-115,632-662`). | **HIGH:** At 128K × 8 layers, cuts F16 KV+indexer from `1,341 MiB` -> `675 MiB` (saving ~`666 MiB` VRAM for resident MoE experts!), with native `sm_89` FP8 conversion. |
| **Score-matrix memory (`[T, n_kv]` FP32)** | `ggml_lightning_indexer` materializes `[n_kv, T]` FP32 (`256 MiB` @ 128K×512); `chonk_tiled_indexer` (`src/chonk-indexer.h:9-33`) tiles by `n_ubatch` only when `T > n_ubatch && n_ubatch >= 2048`. | `csrc/attention/dsa/fused_mqa_topk/fused_mqa_topk.cu:1-250` (LiteTopK): persistent sampled-threshold gate + candidate emission + exact rescan — **never materializes `[T, n_kv]` logits**. Decode split-K over `topk` (`sparse_mqa_triton.py:553-570`). | **MEDIUM-HIGH:** `fused_mqa_topk.cu` uses SM100 TMA (not directly copyable), but its **LiteTopK sampled-gate + rescan algorithm** (or smaller-tile fused online top-k) ports cleanly to Ada `sm_89` and eliminates the 256 MiB score buffer. |

*Additional small win:* `indexer.py:617-625` fuses `wk` (`3072 -> 128`) + `weights_proj` (`3072 -> 8`) into a single `wk_weights_proj` GEMM (`3072 -> 136`), and fuses `q` quant + weight scaling + `-1` topk buffer clear (`indexer.py:107-230`).

---

## 4. MTP / Speculative Decoding & 12 GB RTX 4070 Fitting Analysis

### 4.1 Exact ML5 MTP Implementation in `mistral-vllm`
- **Architecture (`mtp.py:1-438`, `configs/mistral.py:854-939`):**
  - **1 shared sequential MTP layer** (`n_layers=1`, `n_predict=1`, `mtp_depth=3`), rolled autoregressively for `num_speculative_tokens` steps (`TargetDependentARSpeculator`, `vllm/v1/worker/gpu/spec_decode/target_dependent_ar/speculator.py:1-250`).
  - **Single residual stream** (`num_residual_streams=1`, NO wide residual).
  - Megatron input projection: `x = eh_proj(cat(RMSNorm(embed), RMSNorm(h)))` (`mtp.py:217-225,263-271`).
  - 1 Sparse MQA (`n_heads=16`, `n_kv_heads=1`, `head_dim=256`, **own DSA indexer with `n_heads=4, head_dim=128, topk=2048`**) + 1 Latent MoE (`512` experts, `latent=768`, `ffn=4096`, `top_k=10`, optional `shortcut_moe` — **verified present on Nano via `blk.40.ffn_pre_exp_norm.weight` in local GGUF**) + final `RMSNorm`.
  - **Zero-copy shared target `embed_tokens` and `lm_head`** (`has_own_embed_tokens = False`, `has_own_lm_head = False`, `mtp.py:287-288,437`).
- **Verification & GDP State Rollback (`gdp.py:422-460,868-888,1255-1285`, `mamba_hybrid.py:100-460`, `gdn_attn.py:176-880`):**
  - **Linear verification only** (no tree verify).
  - **Conv rollback:** stores `conv_kernel_size - 1 + num_spec` (`3 + K`) columns per sequence; next step reads from offset `num_accepted_tokens - 1` (`gdp_decode_prep.py:83-85`).
  - **SSM rollback:** allocates **`1 + num_spec` physical FP32 state slots per sequence** (`state_indices: [B, 1 + K]`), snapshots after each verification token, and indexes directly to `state_indices[:, num_accepted - 1]` on the next step (zero rollback copy, but costs `(1 + K) × 24 MiB` VRAM per active sequence).
  - **Step-0 top-k sharing (`vllm/v1/worker/gpu/spec_decode/mtp/speculator.py:34-63`):** `MTPSpeculator.share_mtp_topk_indices` computes MTP indexer top-k once at draft step 0 and reuses it on steps `1..K-1`, though `configs/mistral.py:614-618` currently raises `NotImplementedError` if `index_share_for_mtp_iteration` is set on ML5.

### 4.2 Local 12 GB MTP GGUF Audit (`~/models/V3sr/mtp-NemoChonk-Nano-Q3Kout-Q2Kexp.gguf`)
Byte-exact breakdown of the 29 tensors (`1,819.4 MiB` total):

| Component | Tensors | Quant | Size (MiB) | Share of File |
|---|---|---|---|---|
| **Duplicated `token_embd.weight`** | 1 (`[3072, 262144]`) | `Q4_K` | **432.0 MiB** | 23.7% |
| **Duplicated `output.weight`** | 1 (`[3072, 262144]`) | `Q3_K` | **330.0 MiB** | 18.1% |
| **Routed MoE experts (`w1` + `w2`, 512 exp)** | 2 (`[768, 4096, 512]` × 2) | `Q2_K` | **1,008.0 MiB** | 55.4% |
| Dense MQA + Indexer + Shared FFN + `eh_proj` + norms | 25 | `Q4_K`/`Q6_K`/`F32` | **49.4 MiB** | 2.7% |

### 4.3 Concrete 12 GB RTX 4070 MTP Strategy (MegaChonk vs vLLM)
MegaChonk already beats vLLM on 12 GB VRAM efficiency via four techniques vLLM lacks:
1. **`LLAMA_CHONK_ROLLBACK_STRIDE`** (`llama-memory-recurrent.cpp:41-74,151-166`, `gated_delta_net.cu:1150-1190`): sparse anchor + forward-replay log shrinks 32-layer compact FP32 GDP rollback from `120–168 MiB` (`W=4..6`) to **~54 MiB** without risking BF16 recurrent state drift (vLLM explicitly keeps FP32 state, `gdp.py:895-905`).
2. **`CHONK_PARTIAL_MTP_HOT`** (`llama-model.cpp:2245,2561-2620`, `nemochonk.cpp:203,432`): prunes the `1,008 MiB` 512-expert bank to top-N hot experts (e.g. 64 experts = **126 MiB**, saving **882 MiB**) and drops the MTP indexer.
3. **`LLAMA_DRAFT_HEAD_ROWS` / `chonk_proxy`** (`nemochonk.cpp:271-300`): slices the `330 MiB` `output.weight` to `16K` (`20.6 MiB`) or `32K` (`41.25 MiB`) frequent Tekken tokens.
4. **`chonk_tree`** 2-branch speculative tree verification (`nemochonk.cpp:546-554,619-637`, `speculative.cpp:2870-2876`).

**Two high-leverage wins to port from `mistral-vllm` for 12 GB MTP:**
1. **Share target `tok_embd` and `output` weights (`mtp.py:287-288,437`):** MegaChonk's `--mtp` currently loads `tok_embd` (432 MiB) and `output` (330 MiB) a second time inside the draft `llama_model` (`nemochonk.cpp:150-154`). Sharing the target's `tok_embd` buffer (and optionally slicing the target's `output` via `LLAMA_DRAFT_HEAD_ROWS`) eliminates **762 MiB** of duplicate memory — reducing a hot-64 MTP draft to **~175 MiB total VRAM** (`49.4 MiB` dense + `126 MiB` hot-64 MoE), or **~49.4 MiB VRAM** if routed MoE stays CPU-offloaded/streamed!
2. **Reuse step-0 MTP top-k indices across draft steps `1..K-1` (`mtp/speculator.py:34-63`):** If running full-context (`64K–128K`) MTP with indexer enabled (without `mtp_hot`), reusing step 0's `topk=2048` indices (plus appending the `1..K-1` newly drafted positions) avoids running the MTP lightning indexer `K-1` extra times per verify round.

---

## 5. Mistral Tokenizer, Reasoning (`[THINK]` / Effort), and Tool-Call Parsers

### 5.1 Architecture Comparison
- **`mistral-vllm`:**
  - `vllm/tokenizers/mistral.py:194-201,458-585`: wraps `mistral-common` (`Tekkenizer`, v13+), validates `reasoning_effort` against `ReasoningEffort`, preserves `[TOOL_CALLS]`, `[ARGS]`, `[THINK]`, `[/THINK]` even when `skip_special_tokens=True`, fixes partial UTF-8 Tekken byte pieces (`tokenizers/mistral.py:551-565`), and drives `GrammarFactory` (`llguidance` Lark grammars).
  - `vllm/parser/mistral.py:180-385,915-975` + `vllm/tool_parsers/mistral_tool_parser.py:15-49`: declarative `ParserEngine` state machine (`CONTENT <-> REASONING -> TOOL_NAME -> TOOL_ARGS`), enforces `tool_choice` (`auto`/`none`/`required`/`named`) and `response_format` (`text`/`json_object`/`json_schema`) jointly via `mistral-common`'s `GrammarFactory`, generates/truncates 9-char alphanumeric Mistral tool call IDs (`mistral.py:85-98`, `tokenizers/mistral.py:88-115`).
- **`vendor/llama.cpp-chonk`:**
  - `models/templates/mistralai-NemoChonk.jinja:1-102` is matched by `common/chat.cpp:1470-1474` (`[SYSTEM_PROMPT]` + `[TOOL_CALLS]` + `[ARGS]` without `[CALL_ID]`) and routed to **`common_chat_params_init_ministral_3`** (`common/parsers/ministral3.cpp:3-124`).

### 5.2 Concrete Bugs & Missing Features Found in `vendor/llama.cpp-chonk`

| # | Severity | Location in `vendor/llama.cpp-chonk` | Bug / Gap vs `mistral-vllm` | Fix |
|---|---|---|---|---|
| **1** | **CRITICAL** | `common/chat.cpp:1255-1293,1760-1762`; `common/parsers/ministral3.cpp:80-83`; `mistralai-NemoChonk.jinja:58-60` | **`json_schema` is never passed to Jinja AND `ministral3.cpp` forces ```` ```json ... ``` ```` code fences!** `mistralai-NemoChonk.jinja:58-60` checks `if json_schema is defined and json_schema is not none` to emit `[MODEL_SETTINGS]{"json_schema": ...}[/MODEL_SETTINGS]`, but `common_chat_template_direct_apply_impl` never injects `inputs.json_schema` into `inp`. Then `ministral3.cpp:82` forces Ministral-3's ```` ```json ```` markdown wrapper around `response_format`, breaking NemoChonk's native raw-JSON schema mode (`mistral.py:345-380`). | Add dedicated `common_chat_params_init_nemochonk` (detect `[MODEL_SETTINGS]` before `ministral_3` at `chat.cpp:1470`): inject `json_schema` into template `extra_context` and emit raw schema-constrained JSON (no ```` ```json ```` fences). |
| **2** | **HIGH** | `common/parsers/ministral3.cpp:80-86` | **`tools` + `response_format` (`json_schema`) breaks tool calling.** `if (has_response_format)` returns early before `if (has_tools)`, so requests carrying both `tools` and `response_format` cannot parse `[TOOL_CALLS]`. `mistral-vllm` (`mistral.py:368-378`) supports both simultaneously. | Allow `reasoning << (tool_calls | content_json_schema)` when both `has_tools` and `has_response_format` are set. |
| **3** | **HIGH** | `mistralai-NemoChonk.jinja:43-50`; `common/parsers/ministral3.cpp:86,105` | **`tool_choice="none"` still renders `[AVAILABLE_TOOLS]` and leaks raw `[TOOL_CALLS]`.** With `tool_choice="none"`, `ministral3.cpp:86` disables both tool parsing and grammar (`include_grammar = false`), while Jinja still prints `[AVAILABLE_TOOLS]`. If the model emits `[TOOL_CALLS]`, it leaks raw into `content`. `mistral-vllm` (`mistral_tool_parser.py:16-19`) actively constrains `tool_choice="none"` via grammar. | Omit `[AVAILABLE_TOOLS]` (or pass `tools_override = json::array()`) when `tool_choice == NONE`, or forbid `[TOOL_CALLS]` in grammar. |
| **4** | **MEDIUM** | `mistralai-NemoChonk.jinja:52-56` | **Rigid `reasoning_effort` list and ignored `enable_thinking=false`.** Template throws on `'none'`, `'minimal'`, `'medium'`, `'xhigh'` (only allows `['low', 'high', 'max']`) and ignores `enable_thinking=false` (OpenAI clients & `llama-server` routinely pass `medium`, `xhigh`, `none`, or `enable_thinking=false`). Compare `vendor/adastrata-nc/.../nc_tekken.hpp:533-548`, which maps `xhigh -> max` and handles `none` via `[THINK][/THINK]` prefill. | Map `xhigh -> max`, `medium -> high`, `minimal -> low`; support `reasoning_effort='none'` / `enable_thinking=false` by omitting/closing `[THINK][/THINK]` cleanly. |
| **5** | **MEDIUM** | `common/parsers/ministral3.cpp:63-76` | **Continuation injects empty `[THINK][/THINK]` + no duplicate `[THINK]` / stray `[/THINK]` absorption.** `ministral3.cpp:66-69` unconditionally prepends `"[THINK]" + msg.reasoning_content` on `has_continuation()`, emitting `[THINK][/THINK]` even when `reasoning_content` is empty. Also lacks `mistral.py:221-233`'s absorption of duplicate `[THINK]` inside reasoning, stray `[/THINK]` in content, and whitespace-only content trimming before `[TOOL_CALLS]` (`mistral.py:271-272`). | Guard `has_continuation()` on `!msg.reasoning_content.empty()`; add duplicate `[THINK]` / stray `[/THINK]` recovery to the PEG rule. |
| **6** | **MEDIUM** | `common/parsers/ministral3.cpp:94-95,114-116` | **No `{` fallback for `[ARGS]`, no trailing-text recovery after `}`, and `WORD` vs `TOKEN` grammar trigger.** `mistral.py:259-265,961-975` accepts `name{...}` fallback when `[ARGS]` is dropped (unconstrained decode) and uses `raw_decode` to strip trailing text after `}` (gh#48975). Also `ministral3.cpp:115` uses `COMMON_GRAMMAR_TRIGGER_TYPE_WORD` instead of `TOKEN` for Tekken special token `[TOOL_CALLS]`. | Support optional `[ARGS]` before `{` in non-grammar parse mode, tolerate trailing text after complete JSON args, and verify `TOKEN` trigger on `[TOOL_CALLS]` (`id=9`). |
| **7** | **LOW** | `mistralai-NemoChonk.jinja:16-24,41-61`; `common/parsers/ministral3.cpp:10-25` | **Edge-case template exceptions.** (a) `[MODEL_SETTINGS]` and `[AVAILABLE_TOOLS]` only emit before `ns.first_user` — system-only / assistant-prefill prompts never receive `[MODEL_SETTINGS]`. (b) `ministral3.cpp:10-25` rewrites `system` `reasoning_content` into a `thinking` block, which triggers `raise_exception('Unsupported content for system')` at `mistralai-NemoChonk.jinja:24`. | Only rewrite `reasoning_content` for `role == "assistant"` in the NemoChonk handler, and emit `[MODEL_SETTINGS]` fallback if no user turn precedes generation. |

---

## 6. Prioritized Port Recommendations (MegaChonk vs Strata, Ada 12 GB)

Ranked by **value on RTX 4070 12 GB (`sm_89`) / effort**, respecting the mandatory quality gate (teacher-forced top-1 + KLD vs reference) before any serving promotion.

| Priority | Recommendation | Target Engine | Ada 12 GB Value | Effort | Notes / Exact Anchor |
|---|---|---|---|---|---|
| **P0** | **Dedicated NemoChonk chat parser (`[MODEL_SETTINGS]` detection + 7 fixes from §5.2)** | **MegaChonk** (`vendor/llama.cpp-chonk`) | **High (Correctness)** — fixes broken `json_schema`, bogus ```` ```json ```` fences, `tools+json_schema`, `tool_choice="none"`, `reasoning_effort` aliases, continuation bug | **Small (0.5–1d)** | Add `common/parsers/nemochonk.cpp` matched before `ministral_3` (`chat.cpp:1470`) + patch `mistralai-NemoChonk.jinja`. CPU-testable immediately. |
| **P1** | **Direct `topk_indices` Sparse MQA (bypass `build_top_k_mask` + `flash_attn_mask_to_sparse_indices`)** | **MegaChonk** (`fattn.cu`, `nemochonk.cpp`) & **Strata** (`adastrata-nc`) | **Very High** — eliminates 128 MiB dense mask, full-128K mask compaction scan, and 8× prefill union bloat; unlocks true sparse prefill below 32K | **Medium (2–3d)** | Pass `indices` (`[topk, T]` `int32`) directly into FA `kv_rows` / sparse index arg (`sparse_mqa_triton.py:86-114` pattern). Requires KLD gate. |
| **P1** | **MTP target weight sharing (`tok_embd` + `output` / sliced `LLAMA_DRAFT_HEAD_ROWS`)** | **MegaChonk** (`llama-model.cpp`, `nemochonk.cpp`) & **Strata** | **Very High** — frees **762 MiB** VRAM/RAM (42% of MTP GGUF), making 12 GB hot-64 MTP (~175 MiB) or CPU-MoE MTP (~49 MiB) practical without starving trunk MoE cache | **Small–Medium (1–2d)** | Mirror `mtp.py:287-288,437` (`has_own_embed_tokens=False, has_own_lm_head=False`); share target `tok_embd`/`output` tensors when shapes & vocab match. |
| **P2** | **FP8 Indexer K cache (`132 B/tok`) + factored-scale FP8 MQA KV cache (`528 B/tok`)** | **MegaChonk** (or **Strata** `adastrata-nc`) | **High** — saves ~`666 MiB` VRAM vs F16 at 128K (more resident MoE experts!) and halves decode indexer bandwidth; native `sm_89` FP8 conversion | **Medium–Large (3–5d)** | Port `sparse_mqa_fp8_cache.py:1-113` + `sparse_mqa_triton.py:173-192` factored per-128 scale dot product + `indexer.py:242-358`. Must pass 128K KLD + NIAH gate. |
| **P2** | **Audit & unlock `wide_mxfp4` `mmq-few` on Ada `sm_89` + read `relu_clamp` from GGUF + fused `CLAMPED_RELU2`** | **MegaChonk** (`mmq-few.cu:2055`, `nemochonk.cpp:87`, `fusion.cu`) | **Medium** — unlocks `wide_mxfp4` non-verify path on Ada `sm_89`, removes 4 extra elementwise passes per FFN, fixes hardcoded `16.0f` | **Small (0.5–1d)** | Check `mmq-few.cu:2055` (`cc == GGML_CUDA_CC_AMPERE_GA10X` -> include `GGML_CUDA_CC_ADA_LOVELACE`), fuse `clamped_relu2` in `fusion.cu` (verify FP32 vs BF16 round via KLD). |
| **P3** | **Fused GDP decode prep (`conv1d + w_decay_beta`) & Wide-Step + `Q8_1` quant fusion** | **MegaChonk** (`ssm-conv.cu`, `chonk-wide-step.cu`) | **Low–Medium** — cuts ~32–64 tiny launches/token across 32 GDP layers; merges `w_decay`/`w_beta` and `wk`/`weights_proj` | **Medium (1–2d)** | Modeled on `gdp_decode_prep.py:1-678` and `wide_residual.py:78-112`. Benchmark decode latency delta under `CHONK_TURBO=1`. |
| **P3** | **LiteTopK sampled-threshold + exact-rescan indexer (or small-tile fused online top-k)** | **MegaChonk** (`lightning-indexer.cu`) & **Strata** (`nc_kernels.cu`) | **Medium (Long-context prefill)** — eliminates `[T, 128K]` FP32 score buffer (`256 MiB`) at 128K prefill | **Large (4–6d)** | Adapt algorithm from `csrc/attention/dsa/fused_mqa_topk/fused_mqa_topk.cu:1-250` without SM100 TMA (use standard Ada `cp.async` / `float4` loads). |
| **P4** | **Marlin bit-shift MXFP4 -> BF16 dequant for high-M prefill** | **Strata** (`adastrata-nc` `nc_kernels.cu`) | **Low–Medium** — only helps high-M prefill BF16 tensor-core path; MegaChonk INT8 `Q8_1` `prmt` path already beats W4A16 at decode | **Medium (2d)** | Port 4-instruction E2M1+UE8M0 bit-shift from `csrc/quantization/marlin/dequant.h:425-440,505-516`. |
| **SKIP** | **Blackwell CuTe-DSL W4A8 MoE, cuDNN Frost GDP, FlashInfer Cake GDP, CUTLASS MXFP4 W4A4, Hopper Humming** | Neither | **None on `sm_89`** — hardware-locked to SM90/SM100/SM103; zero-skipping absent | N/A | Do not attempt to backport SM100 TMA / WGMMA / block-scaled FP4 MMA kernels to Ada `sm_89`. |
