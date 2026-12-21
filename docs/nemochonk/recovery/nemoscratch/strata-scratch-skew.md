> Sanitized archive of `.local/nemochonk-recovery/nemoscratch/strata-scratch-skew.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 9: strata-nemochonk chunk-4096 scratch bloat + skew-aware slot allocator

**Seat:** nemoscratch
**Base tree:** `<L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre` (READ-ONLY, untouched)
**Scratch worktree:** `/tmp/<WORK_DIR>/wave9/scratch/src-work`
**Patch:** `/tmp/<WORK_DIR>/wave9/strata-scratch-skew.patch` (172 lines, `git apply --check` clean against `src-pre`)
**Model config:** Qwen4-35B-A3B (H=3072, R=3, L=768, I=4096, K=10, E=512, 28 MoE layers)

---

## 1. VRAM scratch audit: every buffer scaling with `max_chunk` / `Tmax`

All allocations below are in `NcEngine::load()` (`nc_engine.cu`), sized from `Tmax = opts.max_chunk`
(line ~4163). Per-GPU device buffers scale linearly with Tmax unless noted.

### Model dimensions used for byte math

| Symbol | Value | Source |
|---|---|---|
| H (`dim`) | 3072 | `nc_config.hpp` |
| R (`num_residuals`) | 3 | `nc_config.hpp` |
| L (`expert_latent_dim`) | 768 | `nc_config.hpp` |
| I (`expert_hidden_dim`) | 4096 | `nc_config.hpp` |
| K (`num_experts_per_tok`) | 10 | `nc_config.hpp` |
| hidden_dim | 12288 | `nc_config.hpp` |
| n_heads / head_dim | 16 / 256 | `nc_config.hpp` |
| dsa_topk / dsa_n_heads / dsa_head_dim | 2048 / 4 / 128 | `nc_config.hpp` |
| gdp_q/k/v/o_dim | 3072 / 9216 / 4608 / 1536 | derived |
| gdp_fused_dim | 18528 | derived |
| dsa_fused_dim | 4740 | derived |
| `nc_act_img_col_bytes(L)` | 960 | `nc_kernels.cuh:33` |
| `nc_act_img_col_bytes(I)` | 5120 | `nc_kernels.cuh:33` |
| `sizeof(GpuExpertGroup)` | 40 | `nc_kernels.cuh:280` (4 ptr + 2 i32) |
| num_experts / num_moe_layers | 512 / 28 | `nc_config.hpp` |

### 1a. Device (VRAM) buffers scaling linearly with Tmax -- 55 buffers, 440.4 KiB/token

| # | Buffer | Bytes/token | KiB/token | Description |
|---|---|---|---|---|
| 1 | `d_moe_inter` | 81,920 | 80.0 | bf16 [T,K,I] MoE routed intermediate -- **biggest** |
| 2 | `d_moe_inter_q8` | 51,200 | 50.0 | u8 [T,K,5120] MoE intermediate Q8 image (GGUF) |
| 3 | `d_gdp_fused` | 37,056 | 36.2 | bf16 [T,18528] fused GDP q+k+v+gate+decay+beta proj |
| 4 | `d_streams` | 36,864 | 36.0 | float [T,R,H] wide residual streams |
| 5 | `d_dense_inter` | 24,576 | 24.0 | bf16 [T,12288] dense FFN intermediate |
| 6 | `d_gdp_k` | 18,432 | 18.0 | bf16 [T,9216] GDP key (3 householder) |
| 7 | `d_gdp_k_c` | 18,432 | 18.0 | bf16 [T,9216] GDP k conv state |
| 8 | `d_attn_split_o` | 16,384 | 16.0 | float [max(T,64),4096] flash-attn split output |
| 9 | `d_moe_glat_q8` | 9,600 | 9.4 | u8 [T,K,960] MoE grouped latent Q8 (GGUF) |
| 10 | `d_dsa_fused` | 9,480 | 9.3 | bf16 [T,4740] fused DSA q+k+v+idx proj |
| 11 | `d_gdp_v` | 9,216 | 9.0 | bf16 [T,4608] GDP value |
| 12 | `d_gdp_v_c` | 9,216 | 9.0 | bf16 [T,4608] GDP v conv state |
| 13 | `d_dsa_q` | 8,192 | 8.0 | bf16 [T,4096] DSA query |
| 14 | `d_dsa_o` | 8,192 | 8.0 | bf16 [T,4096] DSA output |
| 15 | `d_idx_topk` | 8,192 | 8.0 | int32 [T,2048] indexer topk ids |
| 16 | `d_shared_inter` | 8,192 | 8.0 | bf16 [T,4096] shared expert intermediate |
| 17-24 | `d_emb_in`, `d_normed`, `d_shortcut`, `d_mixer_out`, `d_ffn_in`, `d_ffn_out`, `d_shared_out`, `d_routed_out` | 6,144 each | 6.0 each | bf16 [T,H] activation buffers (8x) |
| 25 | `d_gdp_q` | 6,144 | 6.0 | bf16 [T,3072] GDP query |
| 26 | `d_gdp_q_c` | 6,144 | 6.0 | bf16 [T,3072] GDP q conv state |
| 27 | `d_idx_qin` | 6,144 | 6.0 | bf16 [T,H] indexer query input |
| 28 | `d_gdp_gate` | 3,072 | 3.0 | bf16 [T,1536] GDP output gate |
| 29 | `d_gdp_o` | 3,072 | 3.0 | bf16 [T,1536] GDP output |
| 30 | `d_gdp_onorm` | 3,072 | 3.0 | bf16 [T,1536] GDP output normed |
| 31 | `d_latent_in_f32` | 3,072 | 3.0 | float [T,768] latent f32 copy |
| 32 | `d_latent_accum` | 3,072 | 3.0 | float [T,768] latent accumulator |
| 33 | `d_latent_cpu_in` | 3,072 | 3.0 | float [T,768] CPU-offload latent |
| 34 | `d_router_logits` | 2,048 | 2.0 | float [T,512] MoE router logits |
| 35 | `d_latent_in` | 1,536 | 1.5 | bf16 [T,768] MoE latent input |
| 36 | `d_latent_normed` | 1,536 | 1.5 | bf16 [T,768] latent normed |
| 37 | `d_idx_q` | 1,024 | 1.0 | bf16 [T,512] indexer query |
| 38 | `d_moe_lat_q8` | 960 | 0.9 | u8 [T,960] MoE latent Q8 image (GGUF) |
| 39 | `d_groups` | 400 | 0.4 | GpuExpertGroup [T,K] grouped dispatch |
| 40 | `d_dsa_k` | 512 | 0.5 | bf16 [T,256] DSA key |
| 41 | `d_dsa_v` | 512 | 0.5 | bf16 [T,256] DSA value |
| 42 | `d_idx_k` | 256 | 0.25 | bf16 [T,128] indexer key |
| 43 | `d_idx_kn` | 256 | 0.25 | bf16 [T,128] indexer key normed |
| 44-47 | `d_w1_ptrs`, `d_s1_ptrs`, `d_w2_ptrs`, `d_s2_ptrs` | 80 each | 0.08 each | ptr [T,K] expert weight pointers |
| 48 | `d_attn_split_ml` | 128 | 0.13 | float [max(T,64),32] flash-attn split m/l |
| 49-50 | `d_topk_ids`, `d_topk_wts` | 40 each | 0.04 each | int32/float [T,K] |
| 51-52 | `d_task_tok`, `d_task_wt` | 40 each | 0.04 each | int32/float [T,K] |
| 53 | `d_gdp_decay` | 48 | 0.05 | bf16 [T,24] |
| 54 | `d_gdp_beta` | 144 | 0.14 | bf16 [T,72] |
| 55 | `d_idx_w` | 8 | 0.01 | bf16 [T,4] |
| | **TOTAL** | **451,008** | **440.4** | |

GGUF-only Q8 buffers (rows 2, 9, 38) add 60.3 KiB/token; non-GGUF (safetensors) total is 380.1 KiB/token.

### 1b. Additional Tmax-scaling buffers (not in the per-token total above)

| Buffer | Scaling | chunk=512 | chunk=2048 | chunk=4096 |
|---|---|---|---|---|
| `d_fp8_deq` | `max(max_q, 2*Tmax*max_linear_io)` bf16 elems; `max_linear_io`=21600 (gdp_fused+H), `max_q`=56.9M (gdp_fused*H) | 108.6 MiB | 168.8 MiB | 337.5 MiB |
| `d_cold_stage[2]` groups/toks/wts | `2 * Tmax*K * (40+4+4)` bytes | 0.5 MiB | 1.9 MiB | 3.8 MiB |
| `d_cold_stage[2]` data | `cslots * max_eb_total` (cslots 4..32, independent of Tmax) | ~16-32 MiB | ~16-32 MiB | ~16-32 MiB |

`d_fp8_deq` crosses over from weight-dominated (`max_q`) to Tmax-dominated (`f32_io_need`) between
chunk=512 and chunk=2048, adding a second Tmax-scaling term on top of the 440 KiB/token above.

### 1c. Host-pinned buffers scaling with Tmax (host RAM, not VRAM): 60.9 KiB/token

`h_emb_stage` (6.0 KiB/tok), `h_streams_bridge` (36.0 KiB/tok), `h_topk_ids/wts`, `h_latent_in/cpu`,
`h_w1/s1/w2/s2_ptrs`, `h_task_tok/wt`, `h_groups`, `h_latent_cpu_ring[4]` (12.0 KiB/tok).
At chunk=4096: ~243 MiB host-pinned.

### 1d. Buffers that do NOT scale with Tmax (constant or max_ctx-scaling)

- `d_idx_scores`: `min(Tmax, IDX_TILE=32) * max_ctx * 4` -- capped at 32 rows
- `d_idx_topk_scratch`: `(2052 + max_ctx) * 4` -- max_ctx-scaling only
- DSA KV caches (`k_cache`, `v_cache`, `idx_k_cache`): scale with `max_ctx`, not Tmax
- `d_gdp_wy`: aliased to `d_fp8_deq` or `d_idx_scores`, or compact ~30 MiB workspace
- `d_act_q8`: `6 * nc_act_img_col_bytes(max_act_k)` -- weight-dim-scaling, not Tmax
- Expert pools (`d_expert_pool`): sized by slot count, not Tmax
- GDP conv/SSM states, MTP buffers: weight-dim-scaling

### 1e. Summary table: device scratch VRAM at chunk 512 / 2048 / 4096

| Chunk | Linear buffers (440.4 KiB/tok) | `d_fp8_deq` | Cold stage | **Total device scratch** |
|---|---|---|---|---|
| 512 | 0.215 GiB | 0.106 GiB | 0.001 GiB | **~0.32 GiB** |
| 2048 | 0.860 GiB | 0.165 GiB | 0.002 GiB | **~1.03 GiB** |
| 4096 | 1.721 GiB | 0.330 GiB | 0.004 GiB | **~2.05 GiB** |

The dispatch reports `kv+scratch = 0.24 GiB` at chunk=512 and `1.72 GiB` at chunk=4096. Our
linear-buffer subtotal (0.215 / 1.721 GiB) matches the dispatch's scratch figures closely; the
dispatch's "kv+scratch" label likely folds the small constant buffers and KV into the same number.
The `d_fp8_deq` Tmax-scaling term (~0.33 GiB at chunk=4096) is an additional finding not called
out in the dispatch.

---

## 2. Patch: `NC_COMPACT_PREFILL_SCRATCH=1` (default off)

### Mechanism

After the `Tmax` auto-detection block in `NcEngine::load()` (~line 4243), when
`NC_COMPACT_PREFILL_SCRATCH=1` is set, `Tmax` is capped at `NC_COMPACT_CHUNK` (default 512):

```cpp
if (nc_compact_prefill_scratch_on()) {
    const int cap = nc_compact_chunk_cap();
    if (cap > 0 && Tmax > cap) {
        std::fprintf(stderr, "[nc] NC_COMPACT_PREFILL_SCRATCH=1: scratch chunk capped %d -> %d tokens ...\n", Tmax, cap);
        Tmax = cap;
    }
}
opts_.max_chunk = Tmax;
```

Because every scratch buffer above is allocated from `Tmax`, and the prefill loop reads
`opts_.max_chunk` (`chunk = std::min(T - done, opts_.max_chunk)` at line ~5346), capping `Tmax`
sub-chunks both the allocation and the compute. A `--chunk 4096` run allocates scratch for 512
tokens and walks the prompt in 512-token micro-batches (8 iterations per 4096-token window).

### Effect at chunk=4096 (cap=512)

| Metric | Before | After | Delta |
|---|---|---|---|
| Linear scratch buffers | 1.721 GiB | 0.215 GiB | -87.5% |
| `d_fp8_deq` | 0.330 GiB | 0.106 GiB | -67.9% |
| **Total device scratch** | **~2.05 GiB** | **~0.32 GiB** | **-84%** |
| Expert slots/layer (28 layers, ~3.19 MiB/slot) | 49/512 | ~73/512 | +24 |

Exceeds the >=60% reduction target. Freed VRAM flows to the expert slot pool because the pool is
sized from `cudaMemGetInfo` free space after scratch allocation.

### Trade-off

Prefill matmuls run at the capped chunk size (512) instead of the full `--chunk` (4096). Large-chunk
prefill throughput (cuBLAS efficiency at T=4096) is given up in exchange for ~24 more expert
slots/layer, which raises the decode hit rate. This is an opt-in swap: enable it when decode hit
rate matters more than prefill speed.

### Sub-chunking candidates identified (for a future finer-grained patch)

If full-chunk matmul efficiency must be preserved, the following buffers can be sub-chunked
independently because their consumers are separable within the block forward pass:

- **MoE buffers** (`d_moe_inter`, `d_moe_inter_q8`, `d_moe_glat_q8`, `d_moe_lat_q8` = 140.3 KiB/tok):
  consumed only inside `sync_and_dispatch_moe` / `finish_moe_routed`. Could stay at full Tmax
  (MoE expert matmuls benefit from large T) while everything else sub-chunks.
- **GDP buffers** (`d_gdp_fused`, `d_gdp_q/k/v`, `d_gdp_q/k/v_c`, `d_gdp_gate/decay/beta/o/onorm`
  = ~127 KiB/tok): consumed only inside `run_gdp_mixer` for GDP layers.
- **DSA buffers** (`d_dsa_fused`, `d_dsa_q/k/v/o`, `d_idx_*` = ~35 KiB/tok): consumed only inside
  `run_dsa_mixer` for DSA layers. GDP and DSA layers are disjoint, so these two sets can alias.
- **`d_dense_inter`** (24 KiB/tok): consumed only inside the dense FFN branch.
- **`d_streams`** (36 KiB/tok): live across the entire block loop -- cannot be sub-chunked without
  restructuring the wide-residual data flow.

A finer-grained patch would cap non-MoE buffers at 512 and keep MoE buffers at full Tmax,
preserving large-expert-matmul efficiency while still recovering ~60% of the scratch VRAM.

---

## 3. Patch: `NC_SKEW_SLOTS=1` (default off)

### Mechanism

In `NcEngine::load()`, after the uniform `moe_slots` initialization and before the
`NC_MTP_VRAM_SLOTS` cap block (~line 4866), when `NC_SKEW_SLOTS=1` and a valid `.eprof` is loaded:

1. **Read** `impl_->eprof_counts[num_moe_layers * num_experts]` (loaded at line ~4812 via
   `Impl::read_eprof_file`).
2. **Per layer**: sort the 512 expert hit counts descending, build prefix sums
   `prefix[s] = sum of top-s expert hits`.
3. **Budget**: total bytes = what the uniform split would consume
   (`sum(uniform_slots * eb.total())` over the GPU's MoE layers).
4. **Initialize**: every skewable layer starts at `NC_SKEW_MIN_SLOTS` (default 16); the MTP draft
   head (eprof index -1) keeps its uniform share.
5. **Greedy marginal-gain loop**: repeatedly assign the next slot to the layer maximizing
   `marginal_hits / bytes_per_slot`, until the byte budget is exhausted or all layers reach
   `num_experts`. (When `eb.total()` is uniform across layers -- the common case -- this reduces
   to "assign to the layer whose next expert has the most hits".)
6. **Receipt**: prints `[nc] NC_SKEW_SLOTS=1: slots/layer min=X mean=Y max=Z (uniform W); covered
   hits A% -> B% of C.M lookups`.

### Skew allocator math (dispatch data)

Dispatch data: 3.86M lookups across 28 MoE layers, busiest layer 185k hits, quietest 90k hits.
Uniform allocation at 73 slots/layer covers 81.41% of lookups; skew-aware covers 82.36% (+0.95 pp).

The greedy works because hit distributions are skewed both **across layers** (2x spread: 90k-185k)
and **within layers** (a small set of hot experts takes most hits). Uniform allocation wastes slots
on cold experts in quiet layers; skew moves those slots to hot experts in busy layers.

Example with simplified numbers (28 layers, 73 uniform slots each, 2044 total slots):
- Quiet layer (90k hits, flat distribution): top-73 experts cover ~73/512 * 90k = 12.8k hits.
  Marginal hit for slot #74: ~176 hits.
- Busy layer (185k hits, skewed distribution): top-73 experts cover ~60% * 185k = 111k hits.
  Marginal hit for slot #74 (hot tail): ~2,000+ hits.
- Greedy moves slots from quiet layers (marginal ~176) to busy layers (marginal ~2,000) until
  marginal gains equalize -- exactly the +0.95 pp the dispatch predicts.

### Interaction with `NC_MTP_VRAM_SLOTS`

Both switches redistribute the same slot budget. They are made mutually exclusive: when both are
set, skew wins and the MTP cap is skipped with a warning. This avoids the MTP cap's
`freed_b = (slots_per_layer - capped) * eb.total()` math producing wrong results against a
non-uniform baseline.

### Fallback

When no `.eprof` is loaded or the profile dimensions don't match
(`eprof_counts.size() != num_moe_layers * num_experts`), the uniform split is kept and a warning
is printed.

---

## 4. Files changed

Only `engine/src/nemochonk/nc_engine.cu` (172-line diff):

1. **~line 3892**: `nc_compact_prefill_scratch_on()` + `nc_compact_chunk_cap()` helpers
2. **~line 3913**: `nc_skew_slots_on()` + `nc_skew_min_slots()` helpers
3. **~line 4243**: Tmax cap in `NcEngine::load()` after auto-detection
4. **~line 4866**: Skew-aware slot allocator between uniform init and MTP cap block

## 5. Compile check -- PASS

Build directory: `/tmp/<WORK_DIR>/wave9/scratch/build` (sm_89, Release, Ninja, CUDA 13.5.79).

**Step 1 -- standalone nvcc host+device compile** (while GPU was still busy; nvcc compilation is
CPU-only, no GPU context created):

```
nvcc -std=c++17 -DNC_HAVE_AVX2_TU=1 -DSTRATA_SK_X86_TIERS=1 \
  -I. -I../../include -I../../.. -I../../../include -I../../../engine -I../../../engine/src/quant \
  -isystem /opt/cuda/targets/x86_64-linux/include \
  --expt-relaxed-constexpr -c nc_engine.cu -o /tmp/nc_engine_syntax_check.o
```
Exit 0. Object file 3,899,256 bytes. Zero errors; zero warnings attributable to `nc_engine.cu`
(only pre-existing third-party `stb_image.h` unused-variable warnings).

**Step 2 -- full cmake/ninja sm_89 build** (after GPU freed):

```
ninja -C /tmp/<WORK_DIR>/wave9/scratch/build
```
Exit 0. All 13 targets built: `nc_engine.cu.o` (sm_89 SASS via
`--generate-code=arch=compute_89,code=[compute_89,sm_89]`), `libnemochonk_core.a` (8,396,318 B),
`strata-nemochonk` (7,525,304 B), `nc_unit_test`. Zero errors.

**Patch application check:**

```
cd <L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre
git apply --check /tmp/<WORK_DIR>/wave9/strata-scratch-skew.patch
```
Clean (no output, exit 0). `src-pre` working tree verified untouched after patch generation
(md5 `4de3b91227ab9dcb0c6dc715ccc67f51`, 322,305 bytes -- identical to pre-session state).

## 6. Test commands (once compiled and GPU is available)

```bash
# Baseline: chunk=4096, no flags -- expect ~49 slots/layer, ~1.72 GiB scratch
./strata-nemochonk --model <gguf> --chunk 4096 --ctx 32768

# Compact scratch: chunk=4096 with cap -- expect ~73 slots/layer, ~0.22 GiB scratch
NC_COMPACT_PREFILL_SCRATCH=1 ./strata-nemochonk --model <gguf> --chunk 4096 --ctx 32768

# Compact scratch with custom cap
NC_COMPACT_PREFILL_SCRATCH=1 NC_COMPACT_CHUNK=1024 ./strata-nemochonk --model <gguf> --chunk 4096

# Skew slots (requires .eprof next to the model)
NC_SKEW_SLOTS=1 ./strata-nemochonk --model <gguf> --chunk 512 --ctx 32768

# Skew with custom min slots
NC_SKEW_SLOTS=1 NC_SKEW_MIN_SLOTS=32 ./strata-nemochonk --model <gguf> --chunk 512

# Both flags together
NC_COMPACT_PREFILL_SCRATCH=1 NC_SKEW_SLOTS=1 ./strata-nemochonk --model <gguf> --chunk 4096
```

Expected `[nc]` load receipt lines:
- `NC_COMPACT_PREFILL_SCRATCH=1: scratch chunk capped 4096 -> 512 tokens (NC_COMPACT_CHUNK); freed VRAM flows to expert slots`
- `NC_SKEW_SLOTS=1: slots/layer min=16 mean=73.0 max=108 (uniform 73); covered hits 81.41% -> 82.36% of 3.860M lookups`

## 7. What was NOT done

- **No GPU runtime test** -- the patch is compile-verified (host + sm_89 device code) but not
  run against a live model. Runtime validation of the slot-count and hit-rate receipts requires
  a GPU window.
- **No fine-grained sub-chunking** (MoE at full Tmax, rest capped) -- identified as future work in
  section 2. The implemented patch caps everything uniformly, which is simpler and safer.
- **No buffer aliasing** between GDP and DSA scratch sets -- identified but not implemented.
- **No runtime hit-rate measurement** of the skew allocator -- the +0.95 pp figure is from the
  dispatch's decoded `.eprof` analysis, not from a live run of this patch.

