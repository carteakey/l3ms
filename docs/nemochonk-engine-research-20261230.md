# NemoChonk (Mistral 5 Nano 95B-A7B) Engine Research (2026-12-30)

Durable snapshot of the **Mistral 5 Nano (`NemoChonk-Nano-95B-A7B-Preview`)** local inference engine landscape as of **2026-12-30**, produced with the [`model-engine-research`](../.agents/skills/model-engine-research/SKILL.md) skill and filtered against KPC's hardware and live baselines.

Supersedes the engine-scouting sections of [nemochonk-upstream-research-20261221.md](nemochonk-upstream-research-20261221.md). Living serving state stays on [nemochonk-95b-a7b-internal.md](nemochonk-95b-a7b-internal.md).

## Host Constraints & Live Bar to Beat

- **Hardware (KPC):** RTX 4070 **12 GB (`sm_89` Ada)**, PCIe 4.0 x16 (~25 GB/s H2D), Intel **i5-12600K** (**AVX2 + AVX-VNNI, no AVX-512**), 64 GB DDR5-5200, Linux.
- **Disk at research time:** `/` 71 GiB free, `/mnt/dev` 13 GiB free, `/mnt/media` 34 GiB free.
- **Current KPC baselines:**
  - **Daily (`IQ3_S` + vision):** `adastrata` (`Strata v0.2.44 ncx` + DMTP-5 + GPU-borrowed vision, 37.2 GiB) -> **~78 tok/s** decode (70–73 at 116K), **~2,000 tok/s** prefill (1,880 at 116K), 2.0 s/img vision, KLD `0.042` vs MXFP4.
  - **Native MXFP4 (`MegaChonk`):** `chonk.cpp v2.1.0` + partial pin + CPU/PCIe split (49.7 GiB) -> **48–52 tok/s** decode (41–43 at 122K), **~1,150 tok/s** prefill, KLD `0.0029–0.0033`.

---

## Tier 1: Most Worth Testing on KPC (Ranked by Upside)

| Rank | Engine | Latest / Stars | Weight Format | Claimed Speed (Nearest HW) | Why It Matters for KPC (`sm_89`, 12 GB, AVX-VNNI) | Main Caveat / Cost |
|---:|---|---|---|---|---|---|
| **1** | **[hamb1y/nimblechonk](https://github.com/hamb1y/nimblechonk)** | `v1.2.5` · 53★ | Native MXFP4 `.ncxmodel` (~54 GiB) | **142.5 tok/s** (12 GB preset, 5070 Ti); **183 tok/s** warm / **3,183–3,406** pp on Core i7-14700 (no AVX-512) + 5070 Ti 16 GB | Linux-native C++20/CUDA/`io_uring` successor to ChonkStream. Ships **`core/kernels/gpu/ada/ada_kernels.h` (`sm_89`)** + **AVX-VNNI/AVX2** kernels (AVX2 within 2% of AVX-VNNI), a **12 GB preset** (`head_q6`, 99.61% Top-1, +505 VRAM expert slots), optional **0-MiB host-mapped FP8 KV** (`kv_host_kv`, 0.000000 extra KLD), 0-VRAM CPU Pixtral vision, and Radix+NVMe prefix cache. | Blackwell `gdp_nvfp4` falls back to MXFP8 on Ada (`kHasNvfp4=false`); Ada `sm_89` speeds are unpublished and will trail 5070 Ti's GDDR7/PCIe5. Needs ~54 GiB disk for `.ncxmodel` bundle. *(Already being tested separately on KPC.)* |
| **2** | **[KurrynDev13/Basalt-Ada](https://github.com/KurrynDev13/Basalt-Ada)** | `v0.12.0-ada.2` · 967★ | Native MXFP4 `.basalt` (55.15 GiB w/ vision) | **155.4 tok/s** decode / **3,477** pp16k on RTX 4080 16 GB (PCIe 4.0 x8, 13.4 GB/s); **68.3 tok/s** on 5060 Ti **8 GB** (PCIe 4.0 x4, 6.8 GB/s) | Purpose-built `sm_89` Ada fork of Basalt with Linux AVX2 support, **MTP expert VRAM LRU cache** for `<=16 GiB` cards, `--kv k8v4 --kv-resident` paged KV, dynamic GPU-borrowed Pixtral vision, and a 240 MiB 2-bit head pre-filter. KPC has ~1.9×–3.7× the PCIe bandwidth of those reference runs. | Needs ~55 GiB disk for `.basalt` pack (or convert from Mistral safetensors with `--no-vision`) + CUDA 13 cuBLAS. |
| **3** | **[Niko1221/Strata](https://github.com/Niko1221/Strata)** (`v0.2.47`) | `v0.2.47` (`0.1.99`) · 72k★ | Existing `IQ3_S` / `.strata` (0 GB new) | Up to **+13.4%** plain / **+10.5%** spec; AVX-VNNI CPU speedups; **30×–32×** fewer cold-KV SSD reads | Live is `v0.2.44` (`0.1.96`). `v0.2.47` adds **Universal ALL-GPU Dynamic Vision** (8–20 GB borrowed-GPU vision), **AVX-VNNI CPU expert speedups** (`#10604`, `#11446`, `#12249`), `NCX_IQ_PP_INT8` direct INT8 prompt GEMM (default ON for `sm >= 80`), `NCX_PP_UNPACK_R4` super-batch prefill, and fixes for `tool_choice: "none"`, resident-KV drafting accuracy, and streamed tool-arg braces. | Zero new weights. Note `NCX_W2_COLSKIP` in `v0.2.47` is wired only for Blackwell `sm_120a` and AMD HIP, not `sm_89` yet. *(Isolated `sm_89` benchmark queued/running.)* |
| **4** | **[sfumato-ai/seppia](https://github.com/sfumato-ai/seppia)** | `v0.8.7` · 1,328★ | **Existing GGUF** (`MXFP4` / `UD-Q4_K_XL`), safetensors (0 GB new) | **96.0 tok/s** solo / **1,360** pp on RTX 3090 (`UD-Q4_K_XL`); **169.1** / **7,578** on 5090 | Zero-Python bare-metal C++20/CUDA with first-class **`cmake --preset sm89`**, direct GGUF loading (zero repacking), native MTP, vision, and explicit `--vram-budget 12gb --spill-mode hybrid --quant kv=seal4` support. | **No published 12 GB NemoChonk benchmarks yet**, explicitly beta (`<v1.0.0`), and **BUSL-1.1** license (free for personal / `<$1M`). Trivial to test because it reads the existing GGUF directly. |
| **5** | **[iamwavecut/ninfer-all](https://github.com/iamwavecut/ninfer-all)** | `2026-12-30.7` · 748★ | Native MXFP4 `.ninfer` v4 (~52–58 GiB) | **135–140 tok/s** on RTX 4090 24 GB (experts in RAM); **76.9 tok/s** on RTX 3090 24 GB + 32 GB RAM (`schlambos` fork) | Unified Blackwell/Ada/Ampere/Turing/Volta/Pascal NInfer line. Supports partial pinning (`--expert-host-mib`), **bit-exact CPU+DMA miss split** (`--expert-dma-share auto`), elastic 2 MiB paged KV sharing VRAM with the expert cache, CUDA-graphed MTP verify, and 65K layer-major prefill. | Fixed weights + banks + graphs take ~5.9 GiB, leaving ~5.5 GiB for experts + KV on 12 GB (fits, tight). Needs ~55 GiB `.ninfer` artifact. |
| **6** | **[Indras-Mirror/Xolotl](https://github.com/Indras-Mirror/Xolotl)** (`Xolotl-Ada`) | Live `main` · 647★ | `XQ-EXL3 3.0 bpw` `.xolotl` (44.6 GiB) or MXFP4 | **130–152 tok/s** decode / **4,437–6,165** pp at 512K ctx on 4090 + 3060 | Built on Basalt-Ada, adding **mixed-bitrate EXL3 3.0 bpw** packs claiming **KL `0.018` / Top-1 `98.0%`** vs MXFP4 — **less than half the KL of live `IQ3_S` (`0.042`)** at a similar footprint, with MTP + vision. | Single-12GB numbers are unmeasured (4090-tuned), and the prebuilt HF pack (`IndrasMirror/NemoChonk-Nano-95B-A7B-XQ-EXL3-Uncensored`) is abliterated/uncensored. |

---

## Tier 2: Conditional / Special-Case Worth Watching

- **[dseif0x/nemochonk-engine](https://github.com/dseif0x/nemochonk-engine)** *(C++20/CUDA, built for RTX 4070 SUPER 12 GB + 64 GB RAM + existing `MXFP4_MOE` GGUF)*
  - **Claims:** **67–86 tok/s (avg 77 tok/s)** on 12-turn chat at **262K ctx** on **native MXFP4**, **1,500–2,100 tok/s** prefill, **0.9–2.3 s** GPU-borrowed vision, `--parallel 4` (96–108 tok/s agg), KL `0.0005–0.001` vs `llama.cpp`.
  - **Blocker on KPC:** `src/cpu_expert.cpp` hardcodes **AVX-512 (`_mm512_*`)**, which the i5-12600K lacks.
  - **Why keep it on radar:** Tiny single-file engine (`cpu_expert.cpp` + `engine.cu`). Either porting `cpu_expert.cpp` + sampler to AVX2/AVX-VNNI, or lifting its **lossless `--down-file` column-sparse ReLU²** optimization (NemoChonk's capped `ReLU²` produces **86% exact zeros**, cutting expert reads from `3.3 MB` -> `2.0 MB` and lifting chat decode `63 -> 71 tok/s` bit-identically).
- **[mw00/project-maya](https://github.com/mw00/project-maya)** (`v1.2.48` · 4,603★ · `maya-nemochonk`)
  - Explicit Ada `sm_89` CUDA support (tested on NVIDIA L4 `sm_89` and 8–12 GB GPUs), parallel CPU+GPU offload, adaptive MTP + suffix lookup, 0-persistent-VRAM vision.
  - Notable for its **Maya-M (`IQ3_S`, 45.9 GiB)** quant claiming **KL `0.0197` / 95.0% Top-1** vs native MXFP4 (less than half `GSQ-RCO-IQ3_S`'s `0.042` KL). Single-card 12 GB Ada speed is unmeasured (`Maya-S IQ2_M` hit 88–93 tok/s on 2× 3060 12 GB).
- **[V3sr/chonk.cpp](https://github.com/V3sr/chonk.cpp)** (`v2.6.0` · 392★)
  - MegaChonk is on `v2.1.0`. Later versions added `v2.3` BF16-GDP prefill sweeps (4,332 tok/s PP32K on 3090), `CHONK_TIER_ENGINE` NVMe/RAM tiering, and opt-in lossy `--chonk-fast` (PSR/CoPrune; PSR alone KLD `0.0120`).
  - `v2.4–v2.6` mostly targeted 220B–754B models (`Hy4.1`, `Ling-3.3`, `DeepSeek-V4.1`), still lacks partial-layer pinning for 64 GB RAM (PR #15), and `v2.5` regressed NemoChonk startup (fixed in `v2.6.0`). Useful upstream `llama.cpp` PRs to check: `#36282` (early MoE routing), `#36172` (aligned 32-bit MXFP4 MMVQ/MMQ), `#35176` (`indexer_top_k`).
- **[grigoriitropin/Strata-nemochonk-6gb](https://github.com/grigoriitropin/Strata-nemochonk-6gb)** (`sm_89` RTX 4050 Laptop 6 GB + i5-12450H): 26–29 tok/s up to **512K–1M context** via host-offloaded BF16 indexer + VRAM ring. Useful reference only if 512K–1M context is needed on 12 GB.
- **[R4ZZ3/Augur](https://github.com/R4ZZ3/Augur)** (Linux+Windows CUDA 13): predictive MoE eviction (`+22.9%` vs LRU), but **28.6 tok/s** on RTX 4080 16 GB MXFP4 — below MegaChonk.
- **[RustingStudio/RustingStrata](https://github.com/RustingStudio/RustingStrata)** (`v1.9.1` · 1,361★): pure-Rust GGUF engine lists CUDA tested for NemoChonk (`IQ2_M`/`Q4_K_M`/`MXFP4`), text-only, no vision, no competitive 12 GB NemoChonk numbers yet.
- **[ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp)** (`v1.2.0`): stock reference (~10–20 tok/s on 12 GB without expert caching). Keep as quality oracle only.

---

## Tier 3: Skip for KPC (Hard Blockers or Wrong Hardware)

### OS Blockers (Windows-only)
- **[Straull/ChonkStream](https://github.com/Straull/ChonkStream):** **120 tok/s** native MXFP4 (no MTP) on 5070 Ti 16 GB + 32 GB RAM, **Windows 11 only**, 16 GB VRAM min. *(Use `hamb1y/nimblechonk` instead.)*
- **[oscarsantanaarias/Sneo](https://github.com/oscarsantanaarias/Sneo)** (`v0.5.2` · 98★): 95–110 tok/s (`UD-IQ3_XXS`) on RTX 3090, **Windows-only**.

### VRAM / Multi-GPU Blockers
- **[bpx03/QEngine](https://github.com/bpx03/QEngine)** (`v2.7.3` · 517★): **151 tok/s** (1× 3090) / **535–671 tok/s** (3× 3090), supports RTX 4000, **requires >= 24 GB VRAM** for single-card Mistral 5 Nano.
- **[halt95/merlin-engine](https://github.com/halt95/merlin-engine)** (`v3.0.3.3` · 86★): Ampere/Ada vLLM fork, **requires 4× 24 GB GPUs** for NemoChonk.

### GPU Architecture Blockers
- **Blackwell (`sm_120`/`sm_121`) / Hopper (`sm_90`) only:** `jesdga95/basalt` (use `Basalt-Ada`), `ValerioDolci/capy-flash` (RTX 50 16 GB+), `IlyaasK/nemochonk-5070` (76–96 tok/s on 12 GB RTX 5070 via hardcoded `sm_120a` cubins), `joybnuuy/nemochonk_sweetspot` (`sm_120` + Windows), `saddestmartian/phylotic` (`sm_120a`, 32 GB), `kacper-daftcode/vLLM-Moet`, `MiaAI-Lab/NemoChonk-Engine`, `andginja/spark.cu`, `dilolabs/nosia-nano`, `jpezzulli/pennyroyal`, `Enntity/sparkchonk`, `prestonlogan/Mistral5-NemoChonk-Nano-Single-DGX-Spark` (Hibana), `mistral/Mistral5-NemoChonk-Preview`.
- **Ampere (`sm_86`) only:** **[JakeATX/llamAmpere](https://github.com/JakeATX/llamAmpere)** (`v0.9.6.3` · 717★) — claims **108 tok/s @ 96K** on 1× RTX 3090 with lossless ReLU² activation-sparse MoE (`2.8×–4.1×`) and 4-bit `SJ-KVaRN` KV, but explicitly targets `sm_86` only.
- **Pascal / Volta / Turing:** `Megla123/Scream-P100`, `apple-t3a/strata-nano-p100`, `blackttc55/scream-nc`, `theMadCatter/NemoChonk-Volta`, `yd19911106/nemochonk-sm75-opt`.

### No NemoChonk Support / Early / Other Vendors
- **No native NemoChonk support yet:** `turboderp-org/exllamav3` (`v1.7.6`), `ikawrakow/ik_llama.cpp` (EXL3 NemoChonk packs run through `Xolotl-Ada` / Strata EXL3 forks).
- **Too early / Vulkan-only:** `BareNative/LocalMind` (`v0.5`, 5★, Vulkan), `KarpelesLab/oxinfer` (`v0.0.x`, early Rust).
- **Non-NVIDIA ecosystems:** AMD ROCm/Strix Halo (`jaedync/crucible-strix-halo`, `AlienTekOrigin/Pyroclast`, `fgroo/NoTensorStrata`, `CrCalin/tephra`, `strigid-ai/strigid`, `boomskats/gufochonk`, `constantix/radiance-nemochonk`, `dai8647/RedStrata`), Apple Silicon (`youssofal/MTPLX`, `eyaltoledano/chonkmetal`, `Dankpaws/DankAttn`, `oMLX`, `RiccardoTOTI/strata-metal`), Intel Arc (`nxtlvlyt/b-line`, `wiesion/NemoChonkXe2`), Tenstorrent (`LottoLottoLotto/qb2-baremetal`), Huawei Ascend (`akibaso/nemochonk-ascend`).

---

## Practical Testing Order & Portable Ideas

1. **Zero new disk space first:**
   - **Strata `v0.2.47` (`0.1.99`)** vs live `adastrata develop` (`e48a72cf4`) on existing `IQ3_S`.
   - **`sfumato-ai/seppia`** (`cmake --preset sm89`) directly against existing `MXFP4_MOE` GGUF (`--vram-budget 12gb --spill-mode hybrid --quant kv=seal4`) vs MegaChonk's 48–52 tok/s.
2. **Highest native-MXFP4 upside (~55 GiB disk each):**
   - **`hamb1y/nimblechonk` (`v1.2.5`)**: `sm_89` Ada dispatch + AVX-VNNI + 12 GB `head_q6` / `kv_host_kv` preset.
   - **`KurrynDev13/Basalt-Ada` (`v0.12.0-ada.2`)**: proven on `sm_89` (4080 16 GB) and 8 GB VRAM with working MTP LRU cache.
3. **Sharper 3-bit daily (~45 GiB disk):**
   - Compare **`Xolotl-Ada`** (`XQ-EXL3 3.0 bpw`, claimed KL `0.018`) or **`Project Maya`** (`Maya-M IQ3_S`, claimed KL `0.0197`) vs live `GSQ-RCO-IQ3_S` (`0.042`).
4. **Best portable algorithmic idea for `adastrata`:**
   - **Lossless ReLU² column-sparse `down_proj`** (from `dseif0x/nemochonk-engine` and `apple-t3a/strata-nano-p100`) — skips the 86–89% exact zeros in NemoChonk's `ReLU²` FFN intermediates (~39% less expert bandwidth, bit-identical).
   - Or port `dseif0x`'s single-file `cpu_expert.cpp` from AVX-512 to AVX2/AVX-VNNI directly on the existing `MXFP4_MOE` GGUF.
