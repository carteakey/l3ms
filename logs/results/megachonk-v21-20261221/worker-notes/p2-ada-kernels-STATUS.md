# P2 Ada kernels: status (2026-12-21)

Branch `v21/p2-ada-kernels` on `b6a31fc`. Each patch applies alone and both together (`git apply --check` / `git apply`).

| Patch | Commit | Switch | Expected value for served no-draft decode |
|---|---|---|---|
| 0001 wide MXFP4 on Ada | `cc4ec7e` | existing `LLAMA_CHONK_WIDE_MXFP4=1` | none at width 1; only batches of 8..24 tokens |
| 0002 fused clamped_relu2 | `3ed1bf6` | `LLAMA_CHONK_FUSED_CLAMPED_RELU2=1` | very small (one kernel launch and one pass fewer per FFN) |
| relu_clamp from GGUF | skipped | n/a | none |

No speed or quality number has been measured.

## 1. wide_mxfp4 (source reading)

Gates for a routed-expert MUL_MAT_ID to reach few-row MMQ through this path:
1. `LLAMA_CHONK_WIDE_MXFP4=1` (`common-context.cuh`).
2. `mmq-few.cu` min_ncols: `cc == GA10X` (patch adds `ADA_LOVELACE`); min width `LLAMA_CHONK_WIDE_MXFP4_MIN_W`, default 8, clamped 2..24; max 24.
3. Without `CHONK_ZERO_I2F_MXFP4`, `src0->ne[0] % 512 == 0`. Down experts (4096) pass; up experts (768) never do.
4. prec_src1 default or Q8, alignment of src0/src1, smpb/hash-kernel limit.
5. ID reuse/recording: stream 0, no concurrent events, `n_tokens*10 <= 1024`.
`chonk_sm120a_mxfp4_moe.cuh` has its own `eligible()` (`cc == 1200`, `CHONK_SM120A_MXFP4_TC`, built OFF). Irrelevant on Ada.

What runs on Ada today in the served config (no `CHONK_TURBO` / `LLAMA_CHONK_MEGAFUSE`): MMVQ for widths <= 8, MMQ above. Few-row MMQ is never used for MXFP4.

Corrections to the audit ("completely skipping Ada"):
- With `CHONK_MMQ_FEW_AUTO=1` (implied by TURBO/MEGAFUSE) Ada already uses few-row MMQ for MXFP4 at widths 1..24.
- `CHONK_MMQ_FEW_MMID_MIN=2..8` also opens it on Ada for widths up to 8, without a patch.
- `LLAMA_CHONK_WIDE_MXFP4=1` is NOT a no-op on unpatched Ada: MMQ ID reuse (`mmq.cu`) and fused activation quantization (`fusion.cu`, MMVQ at widths <= 8, including 1) have no `cc` check.

Width 1: patch 0001 cannot help (MIN_W >= 2). The only width-1 effect of the env var is the fused activation quantization, which needs no patch and is worth its own A/B.

Why GA10X only: the line arrives in the squashed import `419956a` ("apply V3sr/chonk.cpp v2.0.0"), and comments call it the "SM 86 wide-verification suite (Track 6)". No further history or rationale in this clone. My inference: it was only validated on a 3090.

Kernel on sm_89 (ptxas -v): `mul_mat_q_few<MXFP4,1,1,true,false,false,false>` 133 registers, 0 spill stores. It is compiled for Ada already.

VRAM: fixed scratch = pairs 40,960 + entry_map 4,096 + ids_dst 4,608 + tile_spec 16,384 + act_q8_1 9,437,184 = 9,503,232 B (9.06 MiB, about 2.6 MoE slots). Allocated lazily per CUDA backend whenever the env var is 1, so it comes out of the `-fitt` margin, not the fitted slot count.

## 2. relu_clamp: skipped

The GGUF has no such key (`nemochonk.*` KVs checked), `conversion/nemochonk.py:24` rejects any value but 16, and `gguf-py` has no constant for it. A loader-only change would be dead code; a full one touches converter, writer, constants, arch table and loader to carry a constant.

## 3. Fused CLAMPED_RELU2

Before: the chain SCALE, TANH, SCALE, RELU, SQR already ran as **two** kernels (`softcap` fuses 3 ops, `relu_sqr` 2), not five. So the audit's "4 extra passes" is wrong: the saving is one launch and one read+write pass.
Applies to all 60 chains per ubatch: 4 dense FFN, 28 shared, 28 routed (none fused further in the served config). With WIDE_MXFP4=1, act-quant fusion takes the routed chain first.
Arithmetic (not measured): about 10 MiB less tensor traffic per token (routed 28 x 320 KiB, shared 28 x 32 KiB, dense 4 x 96 KiB); less if it stayed in L2.

Bit identity: with `-use_fast_math`, sm_89 PTX of the new kernel is `mul.ftz, tanh.approx, mul.ftz, max.ftz, mul.ftz`, matching `softcap_f32` (first three) and `relu_sqr` (last two; checked on its F16 instantiation). Not verified by running.

Safety: fuses only if the five nodes are consecutive, intermediates have no other consumer, F32, contiguous, zero bias, and dst is exactly in place or disjoint from the input; otherwise the old path runs silently.

## Commands run

- CPU: `cmake -S src -B build-cpu -DGGML_CUDA=OFF -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF`, then `../heavy.sh cmake --build build-cpu --target test-backend-ops -j 2`: rc 0, built.
- CUDA single TUs: `python3 -I cuobj/gen.py && ../heavy.sh bash cuobj/build.sh` (flags from the vendor `compile_commands.json`): `softcap.cu`, `fusion.cu`, `mmq-few.cu` all OK. One `-Wsign-compare` warning at `fusion.cu:2792`, not in my code.

NOT run: full CUDA build or link, any GPU test, `test-backend-ops` itself (3 new CLAMPED_RELU2 cases; a CPU-only build has nothing to compare), KLD, benchmarks.

## Risks

- 0001: newly reachable kernel/path combination on Ada, never run. The wide suite has `GGML_ASSERT`s that abort on a fused-activation mispredict.
- 0002: low. Silent non-firing if graph order or allocation differs from expectation.

## GPU A/B + KLD recipe

Build: `git apply` both patches on a copy of the b6a31fc tree, CUDA build as usual, stop llama-swap.

    BIN=<build>/bin
    $BIN/test-backend-ops test -b CUDA0 -o CLAMPED_RELU2
    LLAMA_CHONK_FUSED_CLAMPED_RELU2=1 $BIN/test-backend-ops test -b CUDA0 -o CLAMPED_RELU2

KLD: `run-kld-4096.py` strips every `LLAMA_*` variable, so call `llama-perplexity` directly (or edit its env dict). Use its candidate env block, and `MemorySwapMax=0`:

    $BIN/llama-perplexity -m /mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf \
      -ngl 99 --fit off -fa on -ctk q8_0 -ctv q8_0 --cpu-moe -ot 'token_embd\.weight=CPU' \
      --moe-cache-mib 4608 --moe-cache-cpu-share 0.00 -c 4096 -b 4096 -ub 512 -t 10 -tb 16 --load-mode auto \
      --kl-divergence --kl-divergence-base /mnt/dev/kld-tmp/nemochonk/ref-nemo-f16.kld --chunks 8

- 0002: arms `LLAMA_CHONK_FUSED_CLAMPED_RELU2` unset / 1. Expect identical KLD numbers to all printed digits.
- 0001: at `-ub 512` the few-row path is never taken, so that run does not gate it. Add `-ub 16` arms: env 0, env 1 unpatched, env 1 patched (unpatched vs patched isolates the patch from reuse/act fusion). Gate against the env 0 arm at the same `-ub`, plus a floor rerun.
- Proof the path ran: llama-server with `LLAMA_CHONK_PROFILE=1 LLAMA_CHONK_PROFILE_PATH=<file>`, check `mmid_mxfp4_mmq_few` width counts are non-zero for 8..24.
- Speed: paired llama-server runs, cold and warm, same prompts. For 0001 include MTP or prompts with 8..24-token tails, else expect no change.

## P2b blueprint: FP8 indexer K + MQA KV (design only)

The audit's ~666 MiB is against F16 KV. Served is q8_0: MQA 544 MiB + indexer K (also q8_0, 136 B/token/layer) 136 MiB at 128K (from the 2026-12-21 server logs).
1. Much of it already exists: `-ctk f8_e4m3 -ctv f8_e4m3`; the indexer inherits type_k; `lightning-indexer.cu` has F8 cases; FA_QUANTS includes f8_e4m3-f8_e4m3.
2. `nemochonk` is not in the FP8 reject list (`llama-context.cpp:5171`). Scales are optional per-layer `k_cache_s`/`v_cache_s` tensors, not loaded from this GGUF.
3. Plain FP8 saves 40 MiB (MQA 32, indexer 8), about 12 MoE slots. Per-128 factored scales (528 / 132 B) would save only 20 MiB.
4. So: no port. If wanted, run the flags through KLD plus a long-context retrieval check (3-bit mantissa, unit scale, likely worse than q8_0).
5. Do not write new kernels for this.
