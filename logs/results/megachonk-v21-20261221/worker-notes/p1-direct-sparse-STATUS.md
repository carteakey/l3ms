# P1b status (2026-12-21)

## Verdict
The direct `topk_indices` path was **not implemented**. It does not survive the design check.
What landed (commit db85131, `0001-cuda-opt-in-knobs-to-A-B-per-query-sparse-attention-.patch`) is two
opt-in A/B knobs plus test cases. `LLAMA_CHONK_DIRECT_SPARSE_IDX` does not exist.

- `LLAMA_CHONK_SPARSE_NCOLS1=1`: large batches use the 1x8 sparse kernel instead of 8x8.
- `LLAMA_CHONK_SPARSE_MIN_KV=N`: replaces the `max(4096, 2*n_gather)` K/V floor. It affects every model
  in the process that takes the MMA sparse path, not only NemoChonk.
- Both unset: dispatch is unchanged.

## Design check

**1. NemoChonk on CUDA does not use the dense `set_rows` mask.** It uses fused `GGML_OP_TOP_K_MASK`
(`logs/results/megachonk-v20-20261221/`: "fused top-k mask enabled").

**2. Mask cost (byte counts and an estimate, not measured).** At 128K x ubatch 2048, per sparse layer:
`top_k_mask_kernel` writes 512 MiB and `flash_attn_mask_to_sparse_indices` reads 512 MiB (mask is F16, untiled).
Over 8 layers that is 8 GiB per ubatch, about 20 ms at an assumed 400 GB/s, against about 2.6 s per ubatch at
791.5 t/s: under 1%. Decode writes 256 KiB of mask per layer, but the compaction is a single 256-thread block
scanning 128K entries. Its latency is unknown and is the one place a direct path could show up.

**3. No VRAM saving.** `peak-plan.cpp` plans the indexer -> top_k -> mask -> flash-attn subgraph with
`ggml_gallocr_reserve_n_size` (no tensor memory allocated). At n_kv=131072, with and without the per-layer mask:

| layers | T=512 | T=2048 | T=4096 |
|---|---|---|---|
| 1, 2, 8 (mask = direct) | 402-458 MiB | 1608-1832 MiB | 3216-3664 MiB |

**Corrected by the follow-up below:** the full graph's peak is set in the MoE phase, not the indexer phase. The
no-gain conclusion for direct indices still holds. The rest of this item describes the subgraph only.

The difference is 0.0 MiB in every row. The peak is set in the indexer phase: base `kq_mask` (T*n_kv*2, stays
allocated anyway) plus the F32 score matrix (T*n_kv*4, 1 GiB at T=2048). The per-layer mask (T*n_kv*2) is
allocated after the scores are freed. Freed MoE slots: **0**. This models the subgraph only, not the full model graph.
If the scores were tiled, the per-layer mask would start to set the peak and this conclusion should be revisited.

**4. ncols1=1 vs 8 (ncols2=8, so two head tiles; K=2048; U = union of 8 queries' sets = u*K, 1 <= u <= 8).**
Per 8 queries, per layer:

| | KV rows streamed | query-head x key products |
|---|---|---|
| 8x8 | 2*u*K | 8*16*u*K |
| 1x8 | 16*K | 8*16*K |
| 1x8 / 8x8 | 8/u (never below 1) | 1/u |

So per-query gather **never reads less KV**. It reads up to 8x more and does up to 8x less compute. u=1 (identical
sets) is 8x reads for the same compute; u=8 (disjoint) is equal reads for 1/8 of the compute. Adjacent prefill
queries probably have low u, which favours 8x8, but u has not been measured. A q8_0 row is converted to 1 KiB of
F16 K+V. Results are per-query exact in both variants: the union only costs work, each query is masked to its own set.

**5. Sparse floor is separate.** 1x8 with T >= 8 has n_gather = 8*2048 = 16384, the same as 8x8, so it also
needs n_kv >= 32768. Decode (T=1) needs n_kv >= 4096. Below the floor the path is dense with the mask
(2*n_kv rows and 128*n_kv products per 8 queries).

**6. Why no direct path.**
- The served prefill kernel (8x8) needs a union list plus per-query membership. Separate per-query index lists
  do not give either, so the mask or a new merge kernel would still be needed.
- For 1x8 it would be simple (top_k output as the index list, base `kq_mask` already gathered per element for
  causal and -inf validity), but it only helps decode and the forced 1x8 arm, with no VRAM gain.
- It needs a new flash-attn source (src[5] is `kv_rows`), rejection in every other backend's `supports_op`
  (no CPU fallback), and a CPU reference implementation to test against.
- top_k order is unspecified, so it would not be bit-exact against the ascending compacted list.

Revisit if a GPU trace shows `top_k_mask_kernel` + `flash_attn_mask_to_sparse_indices` above about 3% of decode
or prefill time, or if the indexer score matrix gets tiled.

## Verification run
Build dir `build-cpu` (`-DGGML_CUDA=OFF -DCMAKE_BUILD_TYPE=Release`), compiles through `../heavy.sh`.

- `cmake --build build-cpu --target test-backend-ops llama -j 2`: ok.
- `../heavy.sh ./nvcc-fattn.sh` (`nvcc -c` of `fattn.cu`, flags from the chonk `compile_commands.json`, sm_89): exit 0.
- `test-backend-ops -b CPU -o FLASH_ATTN_EXT`: 6406/6406, from a binary built **without** the new cases
  (stale object). Ran outside `heavy.sh`.
- After forcing a recompile, `-p 'hsk=256,hsv=256,nh=1,nr23=\[16,'`: 9/9 new cases.
- `git apply --check` on a clean b6a31fc index: ok.

## Not run
- Anything on GPU. The CPU runs compare CPU with CPU: they show the cases build and execute, nothing about
  the CUDA kernels or the two knobs.
- Full CUDA build and link. Performance, KLD, serving.

## Risks
- Upstream dispatch never sends more than 4 queries to the DKQ=256 1x8 sparse kernel. `NCOLS1=1` runs it with
  thousands, so it needs the GPU tests below first.
- `MIN_KV` below 32K enables 8x8 sparse where the union (up to 16384) may be most of the context; it can be slower.
- The test masks are random per row, which is the high-u case. They check correctness, not representative speed.

## GPU recipe (coordinator)
Arms: A = unset; B = `LLAMA_CHONK_SPARSE_NCOLS1=1`; C = `LLAMA_CHONK_SPARSE_MIN_KV=4096`; D = B + C.

1. Correctness, for each arm: `test-backend-ops -b CUDA0 -o FLASH_ATTN_EXT` (CUDA build of this branch).
2. Speed, same binary and serving flags, `-ub 2048`, at least 2 repeats: pp4k, pp8k, pp16k, pp32k, pp64k, pp128k.
   B differs from A only at n_kv >= 32768; C and D differ from A at 4096 to 32768. Decode should not move.
3. Trace one 64K prefill and a short decode (e.g. `nsys`) and record time in `top_k_mask_kernel`,
   `flash_attn_mask_to_sparse_indices` and the flash-attn kernels.
4. KLD, only for an arm that wins: teacher-forced top-1/KLD on identical ids against llama.cpp f16, with an
   A rerun as noise floor (`bench-models/nemochonk-kld.sh`, existing gate 0.002763 / 98.043%). Check that the
   positions reach the arm's floor (32768 for B), otherwise the new path is not exercised.

## Follow-up: indexer score tiling (2026-12-21): stopped, no patch

**Verdict:** tiling does not lower the served compute buffer. No `0002` patch and no commit. Branch
`v21/p1-indexer-tiling` is at b6a31fc. The knob used for measuring is saved in `indexer-tiling-experiment.diff`
(`LLAMA_CHONK_INDEXER_TILE`, not for applying).

### Method
`plan-graph.cpp` builds the real NemoChonk graph from the GGUF header (`no_alloc`) with a stand-in "CUDA0" device
on the CPU build, so the real scheduler places nodes, copies host inputs and weights, and builds the MoE cache
graph. The stand-in adds CUDA's flash-attn F16 K/V padding. It does not reproduce CUDA `graph_optimize`
dependencies. Run: `./build-plan.sh && ./plan-run.sh <ubatch>` (the knob needs the experiment diff applied).

Check against the logged CUDA0 buffers: ub 512 1268.0 vs 1250.03; 2048 2240.0 vs 2168.06; 4096 3552.1 vs 3408.09
(1.4%, 3.3%, 4.2% high). Host at 2048: 608.1 vs 632.06.

### Planned CUDA0 buffer, MiB (128K, q8_0)
| ubatch | off | TILE=1024 | TILE=512 | TILE=256 |
|---|---|---|---|---|
| 2048 | 2240.0 | 2448.0 | 2448.0 | 2444.0 |
| 4096 | 3552.1 | 4208.1 | 4072.1 | not run |

Tiling makes it **worse**: +208 MiB (about 60 slots) at 2048. The estimate of ~500 MiB freed is wrong.

### What sets the peak at ub 2048 (live tensors, MiB)
MoE phase, 1820.9 live: host `ffn_down_exps.weight` copied to the device 816, base `kq_mask` 512,
`ffn_moe_relu_sqr` 320, other ~173. The indexer phase is about 1656 (score 1024 + base mask 512 + other), already
below it. So the score matrix is the largest single tensor but not the peak, and shrinking it cannot lower the
live peak. The planned size rises with tiling; allocator layout is the likely reason (not examined further).

### Other findings
- As served, `-b 4096 -ub 2048`; the wide superbatch path needs `CHONK_PP_LAYER_MAJOR=1`, which is not set, so
  graphs stay at 2048 tokens or fewer.
- A tiled path would still build one `TOP_K_MASK` from the concatenated indices, not one per tile. By reading
  `fusion.cu`, no CUDA fusion involves the indexer, top-k or top-k-mask ops.
- **Likely next lever (not investigated at runtime):** the 816 MiB expert-bank copy. The MoE cache is not used in
  graphs this wide, so the scheduler reserves a whole bank for offload. The served env enables streaming prefill,
  which may never use that space at run time. Needs a GPU check before anyone removes the reservation.

### Not run
No tiling CPU tests (no patch to test), nothing on GPU, no apply check.
