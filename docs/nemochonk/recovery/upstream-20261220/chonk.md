> Sanitized archive of `.local/nemochonk-recovery/upstream-20261220/chonk.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk upstream delta — chonk.cpp + llama.cpp

Checked: 2026-12-20 19:13 UTC, read-only via `gh api`. No builds, GPU, router, git, or external writes.
Baselines (Dec 19 audits): chonk.cpp `main` `d6880da1361c20d867adf6bd500a3d260f30b189` (2026-12-19 20:26:26Z), tag `v1.2.0` `f9a7420f132d60898240eb4c72d39b1c8c3da371`; llama.cpp `master` `a5377922fc65d365f423e58a6999dbbfddbda2bd` (2026-12-19 20:04:58Z).

## Verified heads now

| Repo | Baseline | Head now | Delta |
|---|---|---|---|
| V3sr/chonk.cpp `main` | `d6880da1361c` | `18c72893f4c44b520a93840b260b1ea29c7e1ce7` (2026-12-20 09:31:24Z) | 2 ahead, 0 behind |
| V3sr/chonk.cpp tags | `v1.2.0` `f9a7420f132d` | new `v1.2.1` = `d6880da1361c` (published 2026-12-19 23:20:04Z) | tag = old baseline head |
| ggml-org/llama.cpp `master` | `a5377922fc65` | `9431a395517ec5973d4147ee50769282e9e560b2` (2026-12-20 19:01:48Z) | 21 ahead, 0 behind |

## chonk.cpp delta: no engine change

- The 2 new `main` commits are release/docs only: `9166d3c887513` (README + release workflow) and `18c72893f4c4` (release workflow, `scripts/build_linux_cuda.sh`, new `scripts/verify_linux_bundle_isa.py` + tests). **No changes to `patches/*.patch`** — the core engine stack (v1.1 core, v2-broadening, v2-sniper-strikes) is byte-identical to the Dec 19 audit.
- `v1.2.0...v1.2.1` = 2 commits: `5459f38dbd51` (docs/trace replay/RTX 3090 chart) and `d6880da1361c` (Windows OpenSSL off, PE DLL gate, Linux CI dedup). Release packaging only.
- No new PRs (PRs #1–#4 all closed 2026-12-19, launcher/build hardening).

**Actionable — prebuilt SIGILL risk on KPC:** issue #6 + v1.2.1 release notes confirm `v1.2.0`/`v1.2.1` linux-x64-cuda prebuilt tarballs were built with `GGML_NATIVE=ON` and can emit GFNI/AVX-512 instructions (SIGILL on CPUs lacking them); fixed on `main` @ `18c7289` (`--portable` AVX2/FMA baseline + CI ELF ISA gate), not yet in any prebuilt. This box (i5-12600K) has `gfni`/`avx_vnni` but **no AVX-512** (verified `/proc/cpuinfo`), so a prebuilt compiled on an AVX-512 host can still SIGILL here. We build from source, so no action unless someone runs the prebuilt tarballs — avoid them until a post-`18c7289` prebuilt ships.

**New user issues (watch list, all Windows/CUDA reports):**
- #7 "Low decode speed" (open): RTX 3090, UD-Q8_K_XL + MTP draft, 131k ctx, 41 t/s vs advertised 108 t/s on v1.2.1. Not our config (we are MXFP4, no-MTP, Linux); upstream marketing number unreliable.
- #8 JSON schema conversion problem on v1.2.1 (open): Windows; report sets many toggles (`LLAMA_CHONK_MOE_PREFETCH`, `LLAMA_MMVQ_MXFP4_REUSE=0`, `LLAMA_CHONK_GRAPH_CACHE=1`, etc.). Windows-specific, low relevance.
- #9 CUDA illegal memory access on v1.2.1 (open): crash after extended/agentic use, `ggml-cuda.cu:115`; reporter says plain llama.cpp b13511 does not crash. **Correctness watch item**: unknown whether Linux/CUDA is affected; our gates are short teacher-forced runs and would not catch a slow-leak/long-session bug. Check for Linux replicas before long pinned serving sessions.

## llama.cpp delta: 21 commits, thin for us

Mostly OpenCL/Metal/SYCL/Hexagon (irrelevant to sm_89 CUDA). Relevant subset:

| Commit | PR | Scope (files) | Relevance |
|---|---|---|---|
| `60623daf329e` | #35142 (merged today 17:56Z) | MMVQ kernel-launch simplification; only `ggml/src/ggml-cuda/mmvq.cu` | Decode GEMV path refactor. Rebase-overlap caution; A/B before adopting; no claimed behavior change |
| `f8de65784b4b` | #34667 | `__launch_bounds__` on rms_norm_f32; only `norm.cu` | Isolated; possible occupancy/perf delta on sm_89; candidate for one-switch A/B, not a correctness fix |
| `18e1bd7e5139`, `9a618ae3ffc1` | #35243, #35307 | MMQ re-quant IQ2_XS/IQ2_S → Q8_0 on load; touch shared `mmq.cu`, `mmq-load-tiles.cuh`, ampere/rdna/cdna configs | Not MXFP4 — pure-MXFP4 NemoChonk unaffected functionally, but shared-file churn raises rebase-conflict risk with `fc811bad` (MXFP4 few-row MMQ, already on our evaluate list) |
| `eb5ae105050a` | #35226 | DFlash draft-device buffer check; only `src/llama-context.cpp` | Correctness fix in draft path; NemoChonk bench is spec-off (low immediate relevance); matters for DFlash tiers (qwen4 primary) |

**Nothing new** for MXFP4 kernels, pinned host memory, prefill streaming, or the NemoChonk recurrent path. The Dec 19 candidates `fc811bad2d1c` (MXFP4 few-row MMQ, #34768) and `67c5ad3dd50d` (NemoChonk recurrent rollback, #35206) remain the newest such items; both are already inside the `a5377922fc65` baseline.

## Highest-value new item: PR #35306 (open, created today)

`ggml-org/llama.cpp` PR **#35306**, head `790e6b5fb9d2118be564f976a7c5de7ae6b7380a`, created 2026-12-20 13:42:25Z:
"llama-moe-cache: add opt-in zero-copy Tier-2 host-RAM block cache with O(1) 8-class Decayed-CRF (`LLAMA_MOE_RAM_CACHE_MIB`)".
- Touches **`src/llama-moe-cache.cpp` only** (+542/−8); opt-in via `LLAMA_MOE_RAM_CACHE_MIB`, zero behavior change when unset.
- Attempts discrete-GPU **pinned host memory** (`CUDA_Host`, toggle `LLAMA_MOE_RAM_CACHE_PINNED=1|0`) so Tier-2 hits issue **zero-memcpy direct async GPU DMA** (`ggml_backend_tensor_set_async`); falls back to 2 MiB-aligned `MADV_HUGEPAGE` + 8-thread startup pre-fault, coalescing into existing pinned 2 MiB DMA slots.
- Adaptive blocks: **256 KiB for <16 GiB caches** (our `NC_PIN_EXPERTS_GB=8` case) / 2 MiB for ≥16 GiB; O(1) 8-class Decayed-CRF admission filter.
- Claims 100% bit-exact parity on CUDA (RTX 5090 / RTX PRO 6000 Blackwell) and Metal; also references existing `LLAMA_MOE_CACHE_DIRECT_IO=1` (O_DIRECT). Bench numbers are 2.8T-model Blackwell + NVMe scenarios, **not** our 95B / 4070 12 GB / 64 GB DDR5 case.
- Links: https://github.com/ggml-org/llama.cpp/pull/35306 ; companion repo https://github.com/Luminary-Analytics/GeoTier-E8G2

**Action:** semantic overlap review vs our `NC_PIN_EXPERTS_GB=8` / `NC_PREFILL_DIRECT_PIN=1` direct pinned-arena reads (24.2 GB/s reproduced probe) and the `nemopin`/`nemoport2` patches before considering any port. Mine ideas only (pinned zero-copy DMA slot reuse, hugepage pre-fault, CRF admission), default-off and RAM-gated, per the quality-gate rules. Do not port wholesale.

Other open PRs updated today, lower value: #32992 (release page-cache copy after buffered read; affects `--load-mode none`/non-mmap loads — lower relevance since we run `NC_RAW_MMAP_EXPERTS=1`), #35314 (CUDA mul_mat path for very small K; scope unchecked), #34982 (small_k MMVQ batch-1 — Hopper-only, not sm_89), #34991 (nvcc build fix for GCC AMX hosts; i5-12600K has no AMX).

## Correctness caveat — unfixed upstream, affects our config

Issue **#35042** (OPEN as of today): `--moe-cache-fit` keeps all experts on GPU when an unrelated `-ot` override is given, then load fails with OOM. Root cause: any tensor buffer override is treated as explicit expert placement even when it matches no expert tensor. Fix PR #35090 (head `70aeb294021e`) was **closed unmerged** 2026-12-18; no fix in master.
We use `-ot "per_layer_token_embd\.weight=CPU"` (PLE SSD rule) together with chonk's `common_moe_cache_fit`. **Action:** verify our fit logs do not silently disable expert offload with the PLE override present; consider a local guard. Links: https://github.com/ggml-org/llama.cpp/issues/35042 , https://github.com/ggml-org/llama.cpp/pull/35090

## Recommended order (static only; no build authorized)

1. Overlap-review PR #35306 against `NC_PREFILL_DIRECT_PIN`/`nemopin` before any port decision.
2. Verify our `common_moe_cache_fit` behavior with the PLE `-ot` override against open issue #35042.
3. Keep source builds; avoid v1.2.0/v1.2.1 linux prebuilt tarballs on KPC (AVX-512 SIGILL risk) until a post-`18c7289` prebuilt exists.
4. Watch chonk.cpp #9 for a Linux/CUDA replica before long pinned sessions.
5. On any llama.cpp rebase: expect conflicts in `mmq.cu`/`mmq-load-tiles.cuh` (IQ re-quant PRs) and `mmvq.cu` (launch refactor); re-verify `fc811bad` and `67c5ad3` still apply cleanly; A/B the `norm.cu` launch-bounds change in isolation.

## Unknowns

- Whether chonk.cpp #9 (illegal memory access, Windows) reproduces on Linux/CUDA; no Linux report found.
- Whether #35306's pinned `CUDA_Host` zero-copy path works on sm_89/Ada with our MXFP4 GGUF layout; upstream tested Blackwell + Metal only.
- #35314 ("mul_mat path for very small K") scope and sm_89 relevance unchecked.
- Whether any other in-flight PR fixes the #35042 moe-cache-fit override bug besides closed-unmerged #35090.
- chonk.cpp #7's 41 t/s vs advertised 108 t/s gap on RTX 3090 is unexplained upstream; no root cause stated.
