# NemoChonk Upstream Research & Current State Review (2026-12-21)

> **Historical snapshot:** the router, recipe, 6K-context, and pending-gate statements below predate the MegaChonk and 128K promotions. Use [the current implementation gap audit](nemochonk/IMPLEMENTATION-GAPS-20261221.md) for present status.

Here is a review of where NemoChonk stands locally on Yeti (RTX 4070 12 GB `sm_89` + i5-12600K + 64 GB DDR5) as of **Dec 21, 2026**, followed by the highest-leverage upstream/community findings from GitHub, Reddit (`r/LocalLLaMA`), and engine forks over the last 48 hours.

For the complete inventory of all local, staged, rejected, and queued patches (with SHA-256 hashes, flags, and exactness/test status), see [nemochonk-patch-catalog-20261221.md](nemochonk-patch-catalog-20261221.md).

---

## 1. Current Local State Review

### Subsequent local tests

[December 21 measurements](../logs/results/nemochonk-20261218/NEXT-PLAN.md#december-21-memory-and-kernel-follow-up) cover PR 35314, the 4096-token Strata split, Neon’s sparse CPU kernel and the no-swap experiment. Both engines still read from disk with swap disabled. The auto loader cannot guarantee resident expert weights. No serving change followed.

### Host snapshot at the time of the review
- **Router / GPU:** `llama-swap.service` is currently `inactive`; GPU is idle (`75 MiB / 11,850 MiB` free). Host RAM is `40.8 GiB` available (`45.7 GiB` swap in use) — below the `50,000 MiB` threshold in [maintenance/nemochonk-chonk-serve.sh](../maintenance/nemochonk-chonk-serve.sh), so starting the deployed `nemochonk-95b-a7b` profile right now would fall back to `--load-mode auto` (`~29.5 t/s`), not pinned (`49.3 t/s`).
- **Deployed recipe ([llama-swap.yaml](../llama-swap.yaml#L177-L195)):** `chonk.cpp` (local patches 01–06 on `e5d71b5`), `-c 6144 -b 4096 -ub 4096 --moe-cache-mib 4608 --moe-cache-cpu-share 0.00`, `LLAMA_NEMOCHONK_GDP3=compact`, `LLAMA_NEMOCHONK_MOE_PREFETCH=1`, native AtomicChat `MXFP4_MOE` (`49.72 GiB`).
- **In-flight Dec 21 work ([replay README](nemochonk/recovery/replay-20261221/README.md)):**
  - Replaying OMNI-V4 + hybrid split prefill onto Strata `v0.2.36` (`strata-nemochonk` source target, since the `0.1.88` `ncx` release binary rejects GGUF).
  - Reconstructing `chonk.cpp v1.2.2` + `chonk-pin.patch` (restoring `pins.has(w)` in `supports_in_graph` from our `e5d71b5` base, per [chonk review](nemochonk/recovery/replay-20261221/chonk-review.md)).

### Measured local champions & open gaps

| Engine / Config | Steady Decode | Prefill | Startup | Min Avail RAM | Quality Gate (vs `llama.cpp` f16) |
|---|---:|---:|---:|---:|---|
| **Strata OMNI-V4** (`v4_10c_cg`, 2K ctx) | **50.17 t/s** | 222–247 t/s (`pp2k/4k`) | **7.0 s** | ~48 GiB | **91.61% top-1** (no KLD path yet — **not a pass**) |
| **Strata OMNI-V4 + 25% GPU split** (Dec 20) | Pending | **420.63 t/s** (exact `pp2048`, +45.8% warm) | ~7 s | >12 GiB | Top-1 screen `631/1023` (no KLD yet; `pp4096` pending) |
| **`chonk.cpp` auto** (`ub4096`, 6K ctx) | 29.50 t/s | 659 t/s (`4,325` tok) | 18.5 s | 47.9 GiB | **PASS:** KLD `0.003345`, **97.99% top-1** |
| **`chonk.cpp` pinned** (`-lm none`, `ub4096`, 6K) | **49.33 t/s** | **854.8 t/s** (`4,325` tok) | 57.4 s | **1.55 GiB** | **Pending** (pinned KLD + noise floor not yet run) |

**Core bottlenecks we already diagnosed** ([INFERENCE-REVIEW-20261219.md](../logs/results/nemochonk-20261218/INFERENCE-REVIEW-20261219.md), [NEXT-SESSION.md](../logs/results/nemochonk-recovery-20261221/performance-20261219/takeover-20261220/NEXT-SESSION.md)):
1. **The RAM cliff:** `chonk.cpp`'s 29 → 49 t/s jump requires pinning all 44.6 GiB of routed experts (`1.55 GiB` RAM left), because `supports_in_graph` is all-or-nothing per cache group and Linux `cudaHostRegister` defaults off in auto mode.
2. **MTP has been flat on 12 GB** (`47.9 t/s` chonk, `49.75 t/s` Strata) because holding the MTP drafter steals VRAM from the expert cache and amplifies misses per step.
3. **Context is stuck at 6K** (`llama-swap.yaml`) and **Strata prefill (`~421 t/s`)** is still ~2× behind pinned `chonk.cpp` (`855 t/s`).

---

## 2. Upstream & Community Forum Research (What Can Push Us Much Further)

### A. Biggest Engine Discovery: `KurrynDev13/Basalt-Ada` (Native `sm_89` Ada Fork of Basalt v0.10.0)
While upstream `jesdga95/basalt` and `ValerioDolci/capy-flash` target Blackwell (`sm_120`), **`KurrynDev13/Basalt-Ada`** (622 stars, actively pushed today `349ca9f7`) is an **Ada Lovelace (`sm_89`) native port** that now supports **Mistral 5 Nano (NemoChonk)** with native MXFP4, MTP, and Pixtral vision (PR `#75`, `#100`, `docs/models/mistral5.md`).

Why it stands out for a **12 GB RTX 4070**:
- **Solves the exact 12 GB MTP problem we hit:** Basalt-Ada adds an **MTP expert LRU cache** (RAM-backed MTP experts with a hot VRAM LRU cache specifically for `<= 16 GiB` GPUs), plus native `sm_89` `hc_fused` `cp.async` kernels, MXFP8/MMQ prefill, and `--kv k8v4 --kv-resident` paged KV streaming.
- **Verified community numbers (`docs/community/runs/mistral-5-nano`, native MXFP4, `--max-context 59375 --kv int8`):**
  - **RTX 4080 16 GB (`sm_89`, PCIe 4.0 x8 @ only 13.4 GB/s H2D):** **`155.4 t/s` overall decode** (`97.1` conv / `107.7` prose / `186.2` struct) and **`3,476.7 t/s` pp16k** (`2,063 t/s` pp64k).
  - **RTX 5060 Ti 8 GB (PCIe 4.0 x4 @ only 6.8 GB/s H2D):** **`68.3 t/s` overall decode** (`51.1` conv / `53.8` prose / `75.6` struct) on an **8 GB card**!
  - Yeti's RTX 4070 12 GB sits *between* those in VRAM and has **25.15 GB/s PCIe 4.0 x16** (~1.9× the 4080's H2D and 3.7× the 5060 Ti's).
- **Important caveats:**
  - Uses `.basalt` packs (`jesdga/Mistral-5-Nano-Basalt`, `55.15 GiB` with vision, or convertible with `--no-vision`; also converts Unsloth GGUFs). `/mnt/media` and `/mnt/dev` are ~96–99% full, so disk space must be planned before downloading/converting.
  - Requires R580+ driver and CUDA 13 cuBLAS (`libcublas` runtime).
  - Also has an open opt-in lossy flag PR **`#81` (`--route-tail-skip [R]`)** that drops off-card routed experts ranked `R..10` during decode (untouched on prefill; would require our KLD/task gate).

---

### B. Biggest Algorithmic Discovery for Strata: `apple-t3a/strata-nano-p100` (2.4 → 72.7 t/s on 1× Tesla P100)
Published Dec 21, `apple-t3a/strata-nano-p100` (`P100-PLAYBOOK.md`, `RESULTS-phase15.md`) pushed a custom Strata fork on a **single 16 GB Pascal P100 (PCIe Gen3 x16, DDR4-2133!)** from `2.4` to **`70.7–72.7 t/s` warm decode (`62.3–65.6 t/s` at 256–512 gen)** on **native MXFP4**, passing llama.cpp verification (`32/32` top-1, `KL ≈ 1.33e-03`).

Three **bit-identical** techniques from that playbook transfer directly to our `strata-nemochonk` / `adastrata` codebase:
1. **Exploit NemoChonk's ~89% exact Squared-ReLU activation sparsity (bit-identical!):**
   - NemoChonk's MoE FFN uses capped squared-ReLU (`ReLU²`), producing **~89% exact zeros** in the intermediate activation vector.
   - Skipping all-zero blocks in the `down_proj` GEMV/GEMM is **bit-identical** (`0 × weight = 0`). Note their granularity warning: zeros are scattered (`45.6%` all-zero at `blk8`, only `9.9%` at `blk32`), so block size (`blk8` vs `blk16`) determines whether the skip pays off.
2. **Real-generation route-profile static pinning + SLRU eviction (replacing CLOCK):**
   - Replaced CLOCK with SLRU seeded from actual *generation* routing distributions (not calibration prompt distributions), cutting misses by **-15%**.
3. **Fiddler-style CPU execution of missed experts + AVX2 `PSHUFB` LUTs + removing hidden per-token syncs/launches:**
   - Executing cache-missed experts on CPU instead of transferring weights cut PCIe transfer volume by **89.5%** (+20% decode on P100). Using AVX2 `PSHUFB` register LUTs beat `VGATHERDPS`, and fusing/removing dead multi-GPU syncs & kernel launches (`-377 launches/token`) added another `+3.6 t/s` + shaved several ms/tok.

---

### C. High-Signal `ggml-org/llama.cpp` PRs (Directly Portable to `chonk.cpp`)
Four fresh upstream PRs (Dec 19–21) directly address major NemoChonk bottlenecks in `llama.cpp` / `chonk.cpp`:

1. **`llama.cpp#35314` (Open, Dec 21) — `CUDA: add a mul_mat path for very small K`:**
   - **What it fixes:** NemoChonk's 3 interleaved hyper-connection streams run tiny-K (`K <= 8`, `M <= 16`) matmuls for every read/mix/write, which currently fall through to cuBLAS/rocBLAS very poorly.
   - **Measured impact (gfx1151 ROCm, native MXFP4):** `pp512` **`298 → 771 t/s` (+2.58×)**, `pp2048` **`288 → 728 t/s` (+2.52×)**, `tg128` **`28.0 → 31.0 t/s` (+10.7%)**, KLD unchanged!
   - **Why test it immediately:** The author explicitly noted NVIDIA cuBLAS speedup is unmeasured yet — this is a tiny, self-contained kernel that could give a free prefill & decode bump on `chonk.cpp` with zero extra RAM.
2. **`llama.cpp#35176` (Open, Dec 19) — `model: pass indexer_top_k as n_kv_max for NemoChonk`:**
   - **What it fixes:** `build_attn` hardcoded `n_kv_max = 0`, silently disabling FlashAttention's sparse top-k (`2048`) path and forcing **dense `O(N²)` attention** past 2K context!
   - **Impact:** Mandatory before scaling `chonk.cpp` from 6K → 16K/32K/64K+ context (on 4× P40, 100K prefill jumped `226 → 404 t/s` and decode `16.5 → 27.7–33.9 t/s`).
3. **`llama.cpp#35025` & `#35206` (Merged Dec 19) — GDP recurrent replay & rollback:**
   - Fixes recurrent state rollback on NemoChonk GDP layers, which is required for correct/efficient MTP verification and prompt-prefix reuse.
4. **`llama.cpp#35301` (`moe-cache: Add MoE Cache Warmup`) & `#34174` (`--kv-offload-dir` for sparse attention KV):**
   - `#35301` pre-populates the MoE cache at load to eliminate cold-first-prompt TTFT cliffs; `#34174` maps sparse-attention K/V to an unlinked file so 64K–256K context doesn't steal VRAM from the MoE cache.

---

### D. `V3sr/chonk.cpp` Latest (`v1.2.2` + Open PR `#10` Low-RAM Mode)
- **`v1.2.2` (Dec 20):** Adds selective prefill streaming (`LLAMA_MOE_PREFILL_STREAM=1`, `LLAMA_MOE_PREFILL_STREAM_SELECTIVE=1`, `LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD`), `LLAMA_MOE_CACHE_SPLIT_JOIN`, and `--mmproj` vision support.
  - **Warning from Issue `#9` (updated Dec 21):** `LLAMA_MOE_CACHE_BORROW=1` + `LLAMA_CHONK_GRAPH_CACHE=1` still triggers `CUDA error: an illegal memory access` on long sessions on Windows; keep borrow disabled (`=0`) as in our current `replay-20261221` plan.
- **Open PR `#10` (`low-ram: --pin-experts, --disk-stream`, updated Dec 21 03:10Z):**
  - Directly relevant to our 64 GB RAM constraint: `--pin-experts` (`LLAMA_MOE_PIN_EXPERTS`) pins *only* routed expert tensors while leaving non-expert CPU weights mapped (preserving in-graph GPU lookup), and `--disk-stream` (`LLAMA_MOE_CACHE_WILLNEED`) issues batched `madvise(MADV_WILLNEED)` ahead of uploads and routes `>75%`-expert prefill batches through direct I/O so long prompts don't thrash decode experts out of the OS page cache.
  - Also confirms a key Linux driver fact: `cudaDevAttrHostRegisterReadOnlySupported == 0` on open kernel module `620.85`, explaining why zero-copy read-only `cudaHostRegister` on mmap fails and why partial per-layer group pinning (from our [INFERENCE-REVIEW-20261219.md](../logs/results/nemochonk-20261218/INFERENCE-REVIEW-20261219.md)) is the right design if we want to stay under 32 GiB pinned RAM.

---

### E. `Niko1221/Strata` Latest (`v0.2.36` / `0.1.88` & PR `#10548`)
- `v0.2.36` (`0.1.88`, `04fead52`) fixed `pp-pool` staging tracking in `fetch_prefill_readahead`. The packaged `ncx` binary still rejects community GGUFs (`.strata` packs only), confirming our `replay-20261221` approach of building `strata-nemochonk` from source.
- **PR `#10548` (Dec 21):** Layer-major prefill super-batching (`prefill_super()`) uploads off-card cold experts **once per 16K super-batch** instead of repeating per 1K chunk (`+6.8%` at 16K, `+7.9%` at 32K on dual TITAN Xp). Worth inspecting for single-GPU long-context prefill once we go past 6K.

---

### F. Other Community Engines & Quants Checked (Skip or Defer for Native MXFP4)
- **`ValerioDolci/capy-flash` (`v0.19.0`):** Blackwell `sm_120`, 16 GB VRAM minimum (`73.8 t/s` on 1× 16 GB RTX 50-series) — not runnable on our Ada 12 GB card.
- **`RustingStudio/RustingStrata`:** Pure Rust GGUF engine, supports NemoChonk on Vulkan/CPU for MXFP4, but **has no CUDA MXFP4 kernels yet** (CUDA only tested on `UD-IQ2_XXS`, no MTP, no vision) — skip for native MXFP4.
- **Compressed quants (`nivhypyr/Contour-C1` 37.5 GB incl. MTP, Unsloth `UD-IQ2_XXS` 29 GB / `UD-IQ3_XXS`, Strata Compact 35.5 GB):** Mentioned heavily on `r/LocalLLaMA` for fitting 100% into 48–64 GB RAM with headroom to spare. Defer while staying on native MXFP4, but keep `Contour-C1` (37.5 GB) in mind if we ever want full pinning + 20 GiB free RAM without partial-pinning engineering.

---

## 3. Recommended Priority Order Next

1. **Finish the active `replay-20261221` / `pp4096` checks & close the pinned `chonk.cpp` KLD gate** so our current baseline is completely solid and qualified before adding new variables.
2. **Test `KurrynDev13/Basalt-Ada` on RTX 4070 12 GB (highest upside — potentially 80–120+ t/s decode & 2,000+ t/s prefill with working MTP on 12 GB):**
   - Check CUDA 13 cuBLAS + disk space (`~50 GiB` needed for a `--no-vision` MXFP4 `.basalt` pack, or convert directly from Mistral safetensors / test against our KLD harness).
3. **Cherry-pick the three clean `llama.cpp` PRs onto our `chonk.cpp` tree:**
   - `#35314` (tiny-K hyper-connection CUDA kernel — benchmark `pp512`/`pp2048`/`tg` on `sm_89`),
   - `#35176` (`indexer_top_k` sparse attention fix — required to push context from 6K → 32K/64K),
   - `#10` (`chonk.cpp` `--disk-stream` / `--pin-experts` concepts) or partial-layer pinning to solve the 64 GB RAM cliff.
4. **If continuing custom Strata (`adastrata`) decode work:** Prototype **Squared-ReLU `blk8` zero-skipping** in `down_proj` (bit-identical, ~89% element sparsity) and **SLRU + generation-calibrated route profile** from the `strata-nano-p100` playbook, alongside fixing Strata's KLD/top-1 discrepancy (`91.61%` vs `97.99%`).
