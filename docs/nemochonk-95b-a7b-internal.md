# NemoChonk 95B-A7B Internal Guide: MegaChonk Serving, Every Result & the Drafter Plan

Canonical internal reference for serving **Mistral NemoChonk Nano 95B-A7B Preview** on KPC (`RTX 4070 12 GB sm_89`,
`i5-12600K`, `64 GB DDR5-5200`, PCIe about 25 GB/s). It combines the work of 2026-12-18 to 2026-12-29 on both engine lines
(`chonk.cpp` / MegaChonk and Strata), what was kept, what failed, and what is left. Dated pages stay as evidence.

**Qualification correction, 2026-12-29.** The dated run passed `--kv fp16`, which this ncx version silently ignored. Its 0.002378 result compares the candidate to its own automatic KV mode. The old binary comparison covered only top-64 log probabilities. Use the [independent q8_0 full-vocabulary comparison](../logs/results/nemo-independent-20261229/README.md) for engine parity.

[2026-12-29 adastrata qualification & promotion](../logs/results/nemo-adastrata-qualify-20261229/README.md) (building on [integration](../logs/results/adastrata-integration-20261229/README.md), [GPU-vision STOP](../logs/results/nemo-stop-gpu-20261229/README.md), and [`--conversation-cache-ckpts 3`](../logs/results/ncx-conv-ckpts-20261229/README.md)): `nemochonk-95b-a7b-iq3s-vision` now serves `vendor/adastrata-releases/<sha256>/strata-nemochonk` (`e48a72cf4`) with `--conversation-cache-ckpts 3` and the paired `vendor/strata-ncx-0244` Python control (`dc2dbe2d1` `[IMG]` fix). Passed full-vocabulary (262,144-token) KLD (`0.002378` vs automatic KV, `5.5×` below the `0.013` yardstick), ablations, `4,094/4,094` exact live-binary parity (`0.000000` KLD), `GPU-borrowed` image `STOP` cancellation, and `-244.2 MiB/chat` (`-61.4%`) parked RAM savings. Rollback: restore `"exe"` to `vendor/strata-ncx-0244/build-ada/strata-nemochonk` (kept untouched on disk), drop `--conversation-cache-ckpts 3`, and restart `llama-swap.service`.

## Version History (add a row at every update)

| Date | Engine | Setup | Write t/s | Read t/s | Verdict | Evidence |
|---|---|---|---:|---:|---|---|
| 12-18 | `llama.cpp`, experts on CPU | 2K | 5.9 to 9.9 | - | Baseline | [E1] |
| 12-18 | Strata OMNI-V4 (`nc_*`) | 2K | **50.2** | 247 (pp2k) | Fast writing, failed the quality check | [E1], §4.3 |
| 12-18 | `chonk.cpp` `e5d71b5` + 6 patches | 6K, all experts pinned | 49.3 | 855 (pp4k) | Only 1.5 GiB RAM left | [E1] |
| 12-21 | + PR `#35314` small-matrix kernel | 6K, pinned | 51.8 | 920 (pp4k) | Promoted | [E2] |
| 12-21 | MegaChonk on v1.2.2 | 6K, pinned | 51.6 | 1,210 (pp4k) | Promoted | [E3] |
| 12-21 | MegaChonk `76a8362` | **128K**, `-ub 512`, 24 pinned | 39.5 at 130K | 324 at 130K | Promoted: first 128K | [E4] |
| 12-21 | MegaChonk v2.0 `b6a31fc` | 128K, `-ub 2048` | 42.3 | 792 (pp16k) | Promoted | [E5] |
| 12-22 | + single-bank streaming prefill | 128K | 42.6 | 1,401 (pp14k) | Promoted | [E6] |
| 12-22 | + chat parser `e9ecaac` | 128K | 41.4 | 1,095 (pp14k) | Promoted | [E6] |
| 12-22 | + CPU/PCIe miss split, 4 threads, idle CPU fix `5355c51` | 128K, 25 pinned | **48.6** | 1,037 (pp14k) | Promoted; fallback now (split for text only) | [E11], §5.6 |
| 12-23 | v2.1.0 port + checkpoint before user messages, `faf0e49` | 128K, 24 pinned | 52.3, 52.2 (live beside it: 51.3, 51.1) | 1,125 to 1,174 (pp14k) | **Live** since 2026-12-23 as `c9fca8d` (one more server fix) | [E13] |
| 12-23 | same engine, graph cache off, all 28 layers in RAM or no start | 128K, now 28 pinned (27 in the speed test) | 41.5 over 9,000 tokens | - | **Live**: fixes the abort near 5,000 tokens. Quality gate not rerun | [E15] |
| 12-24 | **Strata v0.2.42 `ncx`**, `GSQ-RCO-IQ3_S`, DMTP-5 | 128K | 76.5 (code, temperature 1.0), 72.2 at 116K | 1,580 (18K), 1,521 (116K) | **Live** as `nemochonk-95b-a7b-iq3s`, the daily. Slightly lower quality than MXFP4 | [E16] |
| 12-24 | Same engine + PRs 10758, 10932, same weights + vision encoder | 128K | 70 to 82 on picture prompts | about 1,565 (53K) | **Live** as `nemochonk-95b-a7b-iq3s-vision`. A 1288x728 screenshot takes 2.0 s, 58.6 s on the CPU | [E17] |
| 12-25 | **Strata v0.2.44 `ncx`** (engine 0.1.96) + PRs 11638, 10932, 10758 | 128K | 78 (temperature 1.0), 70 to 73 at 116K | 2,000 (16K to 18K), 1,880 (116K) | **Live** as `nemochonk-95b-a7b-iq3s-vision`. Reads 24 to 27% faster, same quality. The text-only fallback stays on v0.2.42 | [E18] |
| 12-29 | Strata 0.2.44 IQ3_S, 4070 memory settings (`NCX_TMAX=512`, `NCX_SCRATCH_MAX=64`) | 128K configured | 81.43 vs 78.24 greedy (74.56 vs 72.60 sampled) | See report | **Experiment only (not deployed).** Freed 153 expert slots (+2.7% sampled decode), +0.45 s at 116K. Stock settings stay live. | [E19] |
| 12-29 | [Resident vision retries](../logs/results/ncx-vision-retry-20261229/README.md) from Strata `431060661` | 128K `q8_0` | Fit check only | Even one BF16 head needed 415.7 MiB with 279.4 MiB free | **Rejected.** Keep borrowed GPU vision. Revisit if resident headroom improves. |
| 12-29 | `adastrata` `cand/2026-12-29/ncx-kv-stream` (`48e66ea35`, `NCX_KV_RESIDENT=8192`) | 128K `q8_0` | 78.28 vs 78.89 / 78.17 | 18K TTFT 12.27 s vs 9.27 / 9.44 s (+31%) | **Not carried (128K `q8_0`).** Disabled stock elastic KV (-35 hot slots: 2,815 vs 2,850) and added PCIe contention past 8K (+146–162 MiB free VRAM, 14/14 hashes exact). Revisit only for >128K or BF16 KV. | [E20] |
| 12-29 | `strata-ncx-0244` + `NCX_SPEC_MTPGATE=0` (zero-compile sampled DMTP-5 gate override) | 128K `q8_0` | Daily `T=1.0, min_p=0.005`: 72.60 vs 71.97 / 71.58 (+1.1%); Tight `top_p=0.95, top_k=20`: 77.36 vs 72.97 / 74.37 (+5.0%) | 18K TTFT 9.38 s vs 9.44 / 9.47 s | **Not promoted as default.** Lifted sampled DMTP-5 usage 4.9× (8–13% -> 52.1%) with 15/15 exact SHA-256 hashes (lossless), but extra 12 GB PCIe expert misses nearly offset gains at `top_p=1.0`; optional opt-in for tighter `top_k=20` code sampling. | [E21] |
| 12-29 | `adastrata` `develop` (`d65c59f33`) GPU-vision `STOP` cancellation | 128K `q8_0` | N/A (protocol & recovery gate) | `GPU-borrowed` encode `2.05–2.19 s` (0 CPU fallbacks); 3-img STOP `2.15 s`, prefill STOP `2.77 s` | **PASS (`GPU-borrowed`).** Both mid-multi-image and mid-prefill `STOP` calls restored borrowed VRAM/pool cleanly and reproduced 8/8 exact text AND 8/8 exact image tokens. Permanent `--vision-mode gpu` OOMs on 12 GB (`cudaMalloc(&act, off)`), confirming `GPU-borrowed` is required. | [E22] |
| 12-29 | `adastrata` `develop` (`7bde81d64`) `--conversation-cache-ckpts 3` vs `0` | 128K `q8_0` | Multi-chat park/restore (`2 × 11.1K` chats, 14/14 bit-exact turns) | Park `58 vs 184 ms` (3.2× faster), restore `17 vs 34 ms` (2.0× faster), end-to-end restore `pp_ms` `-34–39%` | **Verified opt-in win on `develop`.** Cut parked RAM `-244.2 MiB/chat` (`397.4 -> 153.2 MiB`, `-61.4%`; `-444.2 MiB` live RSS delta across 2 chats, `~1.91 GiB` at 8 slots) with 14/14 identical prefix reuse including `[THINK]`-stripped prompt boundary (`11,081` tokens). | [E23] |
| 12-29 | **`adastrata` `develop` (`e48a72cf4`)** `strata-nemochonk` + `--conversation-cache-ckpts 3` | 128K `q8_0` | 78.66 vs 78.81 / 78.58 (14/14 hashes exact) | 18K TTFT 9.47 s; full-vocab KLD `0.002378` vs automatic KV (`4,094/4,094` `0.000000` live parity) | **Superseded 12-30** by `90a1ee765` (rollback binary kept on disk). | [E24] |
| 12-30 | **`adastrata` `develop` (`90a1ee765`)** + Strata `v0.2.47` cherry-picks (`#12228` prefetch + P18/P19/P16 `NCX_IQ_PP_INT8`) | 128K `q8_0` | **79.02** vs 78.83 / 78.87 (13/14 text hashes exact) | 18K TTFT **8.88 s** vs 9.55 / 9.54 s (`-6.9%`, `~2,032 t/s`), seeding `-2.0 s`; full-vocab KLD `0.003373` (`0.000000` w/ `NCX_IQ_PP_INT8=0`), `next_acc` `64.26%` vs `64.06%` | **Live** since 2026-12-30 as `nemochonk-95b-a7b-iq3s-vision` (`vendor/adastrata-releases/61b8529a.../strata-nemochonk`). Rollback: `9bc0f091...` or `vendor/strata-ncx-0244/build-ada/`. | [E25] |
| 12-30 | **NimbleChonk `v1.2.5`** (`Base-NCX`, native MXFP4) | 128K, `pr-all`, offline, `--no-disk-spillover`, `--gdp-nvfp4 off` | **100% RAM (0 SSD):** **91.84 mean** (114.6 math, 108.2 code, 111.2 text warm med; **87.09 @ 122K**); partial-RAM `default` 83.27 / `head_q6` 81.08 | **`2,109`** (122K, 8/8 recall); `1288×728` GPU-borrowed vision **`5.21 s`** (`0 s` cached); 4,088-pos KLD **`0.0077`** (`gdp_nvfp4=false`), `0.0123` (`default`), **`0.0064`** (`bf16`) vs `0.0421` IQ3_S | **Live** as `nemochonk-95b-a7b-nimble` (`vendor/nimblechonk-prs` `pr-all` `0abacb9`, live smoke PASS: chat, `ask_advisor`, Pi compaction 200, vision). 3 PRs opened (#11–#13) + Issue #10. MegaChonk `v2.6.0` built (`b970b89`) but parked; MegaChonk profiles retired 2026-12-30. | [E26] |
| 12-30 | **Basalt-Ada `v0.12.0-ada.2`** (`.basalt`, native MXFP4 + sparse `W_down`) | 128K `int8`/`fp8`, `rb=47` (text) vs `rb=46/47` (vision) | **Text 0-SSD (`rb47`):** **`104.3` / `108.0`** (`int8`), **`110.7` / `108.8`** (`fp8` matched); **`96.8–107.6`** @ 120K; **Vision (`rb46/47`):** `75.0–77.5` (`3.1–3.5 GiB` SSD spill) | **`2,569–2,654`** (18K–120K, 8/8 recall); load `17.0–24.8 s`; `1288×728` vision **`1.04–1.49 s`**; 4/4 API probes PASS; 4,088-pos KLD **`0.0240`** (`93.8%` top-1, `int8` & `fp8` tied) | **Evaluated (not served).** Fastest raw decode/prefill/load/chat-switch (`0.23 s`), but KLD (`0.0240`) exceeds `0.013` gate (3.1× NimbleChonk) and even `0.9 GiB` SSD spill drops decode `-21%` (`110.7 -> 87.7 t/s`). | [E27], [E28] |
| 12-31 | **Matched parity shootout** (`Basalt-Ada` vs `NimbleChonk` vs `Strata ncx`) | Identical 4 prompts (`max_tokens=512`), `T=0` & `T=1.0`, + 16K chat switch | **Matched `T=0` / `T=1.0`:** Basalt `fp8` **`110.7 / 108.8`**, Nimble **`101.6 / 104.2`**, Basalt `int8` (0.9 GiB SSD) `87.7 / 86.0`, Strata `79.4 / 74.3` | **16K switchback TTFT:** Basalt **`0.226 s`** (28.5×), Strata **`0.285 s`** (26.4×), Nimble **`0.425 s`** (22.0× via `/dev/shm` tmpfs, 110 MiB/chat, 0 SSD wear; `8.51 s` w/ `--no-disk-spillover`) | **Controlled comparison.** Confirms NimbleChonk sits within 4.3% of Basalt on matched daily sampling with 17 GiB RAM free, and `/dev/shm` spillover closes its 16K chat-switch gap with zero SSD wear. | [E28] |

Rows differ in context, prompt and pinned layers, so they show history, not a controlled comparison. §3 has the controlled ones.

Update recipe: build beside the live tree, run current / candidate / current with the **same number of pinned layers** and
nothing else on the machine, then the quality gate at matching `-ub`, then test text, tools and an image through the router.

Evidence:
- **[E1]** [`logs/results/nemochonk-20261218/`](../logs/results/nemochonk-20261218/) (first bring-up, engine shootout, inference review)
- **[E2]** [`logs/results/nemochonk-kld-20261221-chonk-tinyk/`](../logs/results/nemochonk-kld-20261221-chonk-tinyk/README.md)
- **[E3]** [`logs/results/nemochonk-kld-20261221-megachonk/`](../logs/results/nemochonk-kld-20261221-megachonk/README.md)
- **[E4]** [`logs/results/nemochonk-kld-20261221-megachonk-128k/`](../logs/results/nemochonk-kld-20261221-megachonk-128k/)
- **[E5]** [`logs/results/megachonk-v20-20261221/`](../logs/results/megachonk-v20-20261221/)
- **[E6]** [`logs/results/megachonk-v21-20261221/`](../logs/results/megachonk-v21-20261221/), written up in [V21-20261221.md](nemochonk/V21-20261221.md)
- **[E7]** [`logs/results/megachonk-v20-mtp-20261221/`](../logs/results/megachonk-v20-mtp-20261221/README.md) (MTP sweep)
- **[E8]** [`logs/results/nemochonk-128k-prefill-v20-20261221/`](../logs/results/nemochonk-128k-prefill-v20-20261221/) (`-ub` sweep, turbo)
- **[E9]** [`logs/results/nemochonk-borrow-div-20261221/`](../logs/results/nemochonk-borrow-div-20261221/README.md) (cache borrow, 24 vs 26 pins)
- **[E10]** [`logs/results/nemochonk-recovery-20261221/`](../logs/results/nemochonk-recovery-20261221/README.md) (Strata experiments)
- **[E11]** [`logs/results/nemochonk-dflash2-20261222/`](../logs/results/nemochonk-dflash2-20261222/README.md) (DFlash 2 port, CPU/PCIe miss split)
- **[E12]** [`logs/results/nemochonk-user-marker-20261223/`](../logs/results/nemochonk-user-marker-20261223/README.md) (checkpoint before a user message)
- **[E13]** [`logs/results/megachonk-v2.1.0-20261223/`](../logs/results/megachonk-v2.1.0-20261223/README.md) (v2.1.0 port: quality, recall, speed)
- **[E14]** [`logs/results/nemochonk-less-copy-20261223/`](../logs/results/nemochonk-less-copy-20261223/README.md) (scratch size, cache borrow, drafter at 256 MiB)
- **[E15]** [`logs/results/nemochonk-graph-cache-20261223/`](../logs/results/nemochonk-graph-cache-20261223/README.md) (out of GPU memory in long replies, RAM check at start)
- **[E16]** [`logs/results/nemochonk-iq3s-strata-20261224/`](../logs/results/nemochonk-iq3s-strata-20261224/README.md) (IQ3_S on Strata `ncx`: speed, drafting, quality, go-live checks)
- **[E17]** [`logs/results/nemochonk-iq3s-vision-20261224/`](../logs/results/nemochonk-iq3s-vision-20261224/README.md) (IQ3_S with images: speed, tool pictures, quality)
- **[E18]** [`logs/results/nemochonk-iq3s-strata-0244-20261225/`](../logs/results/nemochonk-iq3s-strata-0244-20261225/README.md) (Strata 0.2.44 against 0.2.42: speed, pictures, quality)
- **[E19]** [`logs/results/nemo-4070-20261229/`](../logs/results/nemo-4070-20261229/README.md) (RTX 4070 opt-in memory experiment: `NCX_TMAX=512`, `NCX_SCRATCH_MAX=64`) and [`logs/results/adastrata-integration-20261229/`](../logs/results/adastrata-integration-20261229/README.md) (three-engine `adastrata` `develop` integration)
- **[E20]** [`logs/results/ncx-kv-stream-20261229/`](../logs/results/ncx-kv-stream-20261229/README.md) (`--kv-resident 8192` / `48e66ea35` vs stock elastic KV at 128K `q8_0`: not carried, preserved on tag `cand/2026-12-29/ncx-kv-stream`)
- **[E21]** [`logs/results/ncx-mtpgate0-20261229/`](../logs/results/ncx-mtpgate0-20261229/README.md) (`NCX_SPEC_MTPGATE=0` sampled DMTP-5 A/B on `strata-ncx-0244`: 15/15 exact hashes, +1.1% on daily `top_p=1.0, min_p=0.005`, +5.0% on `top_p=0.95, top_k=20`; not promoted as default)
- **[E22]** [`logs/results/nemo-stop-gpu-20261229/`](../logs/results/nemo-stop-gpu-20261229/README.md) (`adastrata` `develop` `d65c59f33` GPU-vision `STOP` cancellation: PASS on 12 GB `GPU-borrowed` with 0 CPU fallbacks and 8/8 exact text + image recovery; `--vision-mode gpu` OOMs on 12 GB)
- **[E23]** [`logs/results/ncx-conv-ckpts-20261229/`](../logs/results/ncx-conv-ckpts-20261229/README.md) (`adastrata` `develop` `7bde81d64` `--conversation-cache-ckpts 3` vs `0` GPU multi-chat A/B: `-244.2 MiB`/chat `-61.4%` parked RAM, `2.0–3.8×` faster park/restore, 14/14 bit-exact tokens & `[THINK]`-stripped reuse)
- **[E24]** [`logs/results/nemo-adastrata-qualify-20261229/`](../logs/results/nemo-adastrata-qualify-20261229/README.md) (`adastrata` `develop` `e48a72cf4` full-vocabulary 262,144-token KLD `0.002378` vs automatic KV + ablations + `4,094/4,094` exact live-binary parity -> promoted `nemochonk-95b-a7b-iq3s-vision` with `--conversation-cache-ckpts 3`)
- **[E25]** [`logs/results/ncx-0247-ports-20261230/`](../logs/results/ncx-0247-ports-20261230/README.md) (`adastrata` `develop` `90a1ee765` cherry-picking Strata `cace6579e` `#12228` + `523a4f2ae` P18/P19/P16: 18K TTFT `8.88 s` vs `9.55/9.54 s` `-6.9%`, `79.02` vs `78.83/78.87 t/s`, full-vocab KLD `0.003373` / `0.000000` w/ `NCX_IQ_PP_INT8=0` -> promoted `nemochonk-95b-a7b-iq3s-vision`)
- **[E26]** [`logs/results/nimblechonk-eval-20261230/`](../logs/results/nimblechonk-eval-20261230/README.md) (NimbleChonk `v1.2.5` + `pr-all` RTX 4070 12 GB evaluation: speed, 20K/122K recall, 4-arm 4,088-pos full-vocab KLD ablation + `kld.jsonl`, `1288×728` GPU-borrowed vision timing `5.21 s`, Issues #3/#4/#6 probes, 3 local PR branches passing 78/78 tests, and MegaChonk `v2.6.0` build/notes)
- **[E27]** [`logs/results/basalt-ada-eval-20261230/`](../logs/results/basalt-ada-eval-20261230/README.md) (Basalt-Ada `v0.12.0-ada.2` RTX 4070 12 GB evaluation: `rb47` GPU KV vs `hostkv` short & 120K 8/8 recall, `rb46/47` vision RAM-wall test, 4/4 API probes, 4,088-pos full-vocab KLD `0.0240` + `int8`/`fp8`/`t1_spec0` ablations + `kld.jsonl`)
- **[E28]** [`logs/results/nemochonk-matched-parity-20261231/`](../logs/results/nemochonk-matched-parity-20261231/README.md) (Controlled matched-client shootout across Basalt-Ada `fp8`/`int8`, NimbleChonk `pr-all`, and Strata `ncx` `90a1ee765`: identical 4 prompts at `T=0` and `T=1.0`, 16K alternating chat-switch TTFT, 0.9 GiB SSD-spill cliff, and Basalt `fp8` 120K 8/8 recall)

---

## 1. Live Serving Matrix

### Fast-swap 3-bit fallback: `nemochonk-95b-a7b-iq3s-vision`; text-only fallback: `nemochonk-95b-a7b-iq3s`

From 2026-12-24 through 2026-12-30 the vision IQ3_S profile answered to `nemochonk`; on 2026-12-31 the default `nemochonk` and `local/mistral-5-0-nano` aliases moved to `nemochonk-95b-a7b-nimble` (native MXFP4, below), keeping `nemochonk-95b-a7b-iq3s-vision` as the fast-swap 3-bit fallback [E17], [E28].
This table is the shared setup, written for the text-only profile. The differences are under "Images on the 3-bit build".

| | |
|---|---|
| Aliases | `nemochonk-iq3s`, `local-text/mistral-5-0-nano` (for Vibe) |
| Weights | ISTA-DASLab `GSQ-RCO-IQ3_S`, 37.2 GiB, on `/mnt/dev`; drafter `DMTP5.strata`, 1.0 GiB |
| Engine | `vendor/strata-ncx-topk`, branch `ncx-0242-topk`: Strata v0.2.42 + PRs 11440, 11442, 11446, 11136 + PCIe wake-up fix. Server files: `vendor/strata-ncx-patched` |
| Config | `vendor/strata-ncx-patched/strata-nemochonk-iq3s.json`, mirror in `maintenance/configs/strata/` |
| Context, K/V | 128K, `q8_0` |
| Conversations | One request at a time; up to 8 parked in 6 GiB of RAM (bumped from 4 / 3 GiB on 2026-12-25 after hitting 6 evictions with 4 concurrent agents), so agents taking turns do not reread their prompts |
| Images | Only in the vision profile (below) |

- **Against MXFP4:** about 1.5 times the writing speed; same top token 92.8%, KLD 0.042, perplexity about 3% higher. The loss is the
  quant, not the engine: llama.cpp scores the same file the same.
- **Keep `NCX_SPEC_CPU=0`:** it stops a slow PCIe reading from moving experts to the CPU while drafting, which made greedy text vary.
- **Mistral Vibe (3.2.9 or later):** model name `local/mistral-5-0-nano`, thinking `max`, `max_context_length = 131072`, `auto_compact_threshold = 96000`. The
  name matters: Vibe matches the part after the slash and then uses its Mistral 5 summary instructions. Its main system prompt comes from Mistral's server
  when signed in with telemetry on; otherwise it uses a built-in prompt. To use a saved copy, pass `--system-prompt-file FILE`: 3.2.9 ignores a
  custom file named in `system_prompt_id`.
- **Vibe says the sign-in expired:** on KPC it switched between the KDE keyring and `~/.vibe/oidc_tokens.json`, depending on how it was started.
  `VIBE_TOKEN_STORE=file` in `~/.zshenv` and `~/.config/environment.d/vibe.conf` fixes the location. Set 2026-12-24.
- **Vibe subagents on local models (2026-12-25):** Vibe 3.2.9 enables `tools.subagent` in `run_typescript` by default (up to 32 concurrent), and `enable_subagents` / `max_concurrent_subagents` are global settings only (no per-model override). On a single-slot engine, a single Vibe session spawned 6 child subagents and piled up 2–4 queued requests (waits up to 519 s) while thrashing the conv-cache. Use `vibe --agent local` (`~/.vibe/agents/local.toml` sets `active_model = "nemochonk-local"` and `enable_subagents = false`) so local sessions work solo while plain `vibe` keeps subagents enabled for cloud models.
- **Transcription unloads it:** each `cohere-transcribe-2.0` request evicts NemoChonk, and the next chat waits 50 to 80 s for a reload.
- **Do not raise the expert slots further:** 3,122 slots left 69 MiB of VRAM free, for about 2% more speed [E16].
- **Rollback of PR 11136:** set `exe` and `cwd` in the JSON back to `vendor/strata-ncx-patched/build-ada`.
- **Decision (2026-12-24):** keep both. MXFP4 stays installed and keeps being optimized; lower quants are the option when speed matters more.
- **Conv-cache bump (2026-12-25):** live logs on `nemochonk-95b-a7b-iq3s-vision` showed `slots=4/4` with 6 evictions (parking 20K–86K chats) while 4 agents took turns (`3 still waiting`), with ~11 GiB host RAM still available (`free -m`). Both IQ3_S JSON configs and their `maintenance/configs/strata/` mirrors were bumped from `--conversation-cache-mib 3072 --conversation-cache-slots 4` to `6144` / `8`. Also confirmed the tokenizer `chat_template.jinja` unconditionally emits `[THINK]...[/THINK]` whenever a client sends `reasoning_content` / `thinking` (no strip flag), and live DMTP-5 acceptance was 63.3% (13,940/22,021) with lookup 69.0% (3,089/4,475) across 64 requests. Takes effect on the next model reload or `llama-swap` restart.
- **Rollback:** move the `nemochonk` alias back to `nemochonk-95b-a7b` in `llama-swap.yaml`.

### Images on the 3-bit build: `nemochonk-95b-a7b-iq3s-vision` (since 2026-12-24)

Everything as in the daily, with these differences [E17]:

| | |
|---|---|
| Aliases | `nemochonk-iq3s-vision` (`nemochonk` and `local/mistral-5-0-nano` moved to `nemochonk-95b-a7b-nimble` on 2026-12-31) |
| Engine and server | `vendor/strata-ncx-0244`, branch `ncx-0244` (only on this PC so far): Strata v0.2.44 + AVX-VNNI, zero-lane skip, PCIe wake-up fix + PRs 10932, 11638, 10758. Before 2026-12-25: `vendor/strata-ncx-vision` (v0.2.42) |
| Config | `vendor/strata-ncx-0244/strata-nemochonk-iq3s-vision.json`, mirror in `maintenance/configs/strata/` |
| Rollback | Point `strata_ncx_vision_server` and `strata_ncx_vision_config` in `llama-swap.yaml` back to `vendor/strata-ncx-vision/` |
| Vision encoder | `NemoChonk-Nano-95B-A7B-Vision.strata`, 1.62 GiB, kept in RAM |
| Tokenizer | Its own folder, `...-Strata-vision/tokenizer`: the server reads the chat template there, and PR 10932 needs the new one |

- **Speed:** 2.0 s for a 1288x728 screenshot, 0 s when the same picture comes again. `NCX_VISION_BORROW=0` goes back to the CPU encoder (58.6 s).
- **Text quality is identical to the daily.** Text speed too: 76.5 against 75.6 t/s over 900 tokens. If it misbehaves, move the `nemochonk` and `local/mistral-5-0-nano` aliases back to the text-only profile.
- **Neither PR is merged upstream.** Check them again at the next Strata release.

### Daily default (native MXFP4, since 2026-12-31): `nemochonk-95b-a7b-nimble`

Promoted as the default `nemochonk` and `local/mistral-5-0-nano` tier on 2026-12-31, replacing the retired MegaChonk profiles and overtaking `nemochonk-95b-a7b-iq3s-vision` on both speed and quality [E26], [E28]:

| | |
|---|---|
| Aliases | `nemochonk`, `nemochonk-nimble`, `nimblechonk`, `local/mistral-5-0-nano` (for Vibe) |
| Weights | `Hamb1y/NemoChonk-Nano-95B-A7B-Base-NCX` (53.01 GiB, native MXFP4 `.ncxmodel` + `vision.safetensors` 3.31 GB) in `/mnt/media/models/nemochonk-nano-base-mxfp4.ncxmodel` |
| Engine | `vendor/nimblechonk-prs/build/nimblechonk` (`pr-all` `0abacb9`: `v1.2.5` + PRs #11, #12, #13) |
| Key flags | `--offline --no-auto-update --disk-spillover on --disk-cache-dir /dev/shm/nimble-kv --disk-cache-max-gb 4.0 --gdp-nvfp4 off --head-q6 off --head-fp8 off --kv-host-kv off --vision-mode auto --effort high --ctx 131072` |
| Placement | `1,758` VRAM slots + `12,578` RAM slots (`0` SSD, `~16.9 GiB` host RAM free while loaded) |
| Speed & quality | `104.2 t/s` matched daily-sampled (`101.6 t/s` greedy, `87.1 t/s` & `2,109 t/s` prefill @ 122K, 8/8 recall), `0.43 s` 16K chat switchback via `/dev/shm` (`110 MiB`/chat, 0 SSD wear), `5.21 s` `1288×728` GPU-borrowed vision (`0 s` cached), 4,088-pos KLD `0.0077` (`96.5%` top-1, `-0.21%` PPL), `0.00` idle cores |
| Rollback | Move `nemochonk` and `local/mistral-5-0-nano` aliases back to `nemochonk-95b-a7b-iq3s-vision` in `llama-swap.yaml` and run `~/services/l3ms/deploy-from-repo.sh` |

### Comparison and vision: MXFP4 on MegaChonk *(retired 2026-12-30; kept for historical reference)*

| | `nemochonk-95b-a7b` (text) | `nemochonk-95b-a7b-vision` |
|---|---|---|
| Weights | AtomicChat `MXFP4_MOE` GGUF, 49.72 GiB | same + BF16 vision encoder, 3.14 GiB |
| Context, K/V | 128K, `q8_0` | same |
| Batch | `-b 4096 -ub 2048` | same |
| Expert cache | about 1,181 slots (`-fitt 512`) | about 1,181 slots (`-fitt 512`, 3,815 MiB), encoder on host (`--no-mmproj-offload`) |
| Free-RAM reserve | 6,144 MiB | 9,444 MiB |
| CPU/PCIe miss split (§5.6) | 50%, 4 threads | off, untested with images |
| Token guessing | off | off |
| Aliases | `nemochonk-mxfp4`, `megachonk` | `nemochonk-vision`, `megachonk-vision` |

- **Vision switched to host-RAM encoder (2026-12-23):** `nemochonk-95b-a7b-vision` moved from `--mmproj-on-demand`
  to `--no-mmproj-offload`, and `-fitt 768` to `-fitt 512` (matching the text profile), after a live CUDA OOM: a
  72,628-token pi request with three images failed on the third encode when the GPU compute graph requested
  647 MiB against ~594 MiB free VRAM (surfaced as `failed to process mtmd chunk`, task 3147, 18:23; first
  occurrence since Dec 1). In host-RAM mode the encode runs on the CPU and holds no GPU VRAM, so that failure
  class cannot recur. Router smoke after the switch: known-answer image returned exactly `TEXT: ZEBRA-7241` /
  `COLOR: red` in 10.7 s with VRAM flat (+48 MiB across the whole request), decode 42.2 t/s. Evidence:
  `logs/results/nemochonk-vision-ram-20261223/`. Both follow-ups closed the same evening: the resumed pi chat
  re-encoded the three original chunks plus a fourth and completed (HTTP 200 in 5m17s, VRAM flat), and a live
  router speed row measured pp4096 985.3 t/s, pp16k 1,016.09 t/s, decode 44.64 t/s, ~5 s CPU encode per 512px
  image idle (32-66 s under load). Dashboard tps/pp updated to 44.6 / 985.3.
- **Engine (since 2026-12-23):** `vendor/llama.cpp-chonk-v21`, branch `megachonk-v2.1.0-ada`, local `aab16ac`: chonk.cpp v2.1.0 + our patches + checkpoint before
  the last user message. On `carteakey/megachonk` as `c9fca8d` (same files, base commit without parents; local branch `megachonk-v2.1.0-ada-public`) [E13].
- **Rollback to the v2.0.0 build:** set `ENGINE` in the launcher to `vendor/llama.cpp-chonk` (`5355c51`) and reload the model.
- **Launcher:** `maintenance/nemochonk-chonk-serve.sh`. On: single-bank streaming prefill, NemoChonk parser,
  `--no-chat-input-special`, automatic pinning. Off: cache borrow, direct I/O.
- **CPU/PCIe split only:** `NEMOCHONK_CPU_SPLIT=0` turns it off.
- **Rollback to v2.0:** `git -C vendor/llama.cpp-chonk switch megachonk-v20-ada`, move `build-v20-pre-p0` back to `build`, restore the
  launcher from `.local/backups/`.
- **Pi effort mapping, output ceiling, and preserved thinking (2026-12-23):** both `nemochonk` entries in
  `~/.pi/agent/models.json` are `reasoning: true` with `thinkingLevelMap` (off→none, minimal/low→low,
  medium/high→high, xhigh/max→max), per-model `compat.thinkingFormat: "openai"`, `maxTokens: 32768`, and
  `samplingParamsByThinkingLevel` setting `reasoning_budget_tokens: 24576` on `medium`/`high`/`xhigh`/`max`.
  - Pi sends top-level `reasoning_effort`, which `llama-server` overrides over its CLI default (`--reasoning-effort high`
    in `llama-swap.yaml`, used by non-Pi callers that omit `reasoning_effort`).
  - Leaving 8,192 tokens of answer room (`24,576` thinking cap out of `32,768`) prevents `max`-effort turns from hitting
    `stopReason: "length"` mid-`[THINK]` (previously `maxTokens: 16384` with no thinking cap truncated mid-thought).
    Capping thinking also avoids a Pi `openai-completions` edge case where thinking-only assistant turns (`content: null`,
    no `tool_calls`) are dropped from subsequent prompts; normal turns with text or tool calls preserve `[THINK]...[/THINK]`
    end-to-end (`preserve_reasoning=true` by default on `llama-server`).
  - `sendLoadingState: false` in `llama-swap.yaml` stops llama-swap from streaming its loading banner into
    `delta.reasoning_content`, which Pi otherwise saves into turn 1's `[THINK]` block and replays on every turn.
- **Chat template (live):** the GGUF embeds the strict v1 chat template (787 chars, no tools). Both profiles in
  `llama-swap.yaml` override it with `--chat-template-file vendor/llama.cpp-chonk-v21/models/templates/mistralai-NemoChonk.jinja`,
  which renders tools, preserves `reasoning_content`, and maps effort aliases (`minimal→low`, `medium→high`, `xhigh→max`,
  `none`/`off` → empty `[THINK][/THINK]`).

### Freeing RAM for the full 28-layer load (runbook, verified 2026-12-23)

The launcher refuses to start unless MemAvailable is at least 52,340 MiB (28 x 1,632 + 6,144 reserve + 500).
With images it needs 55,640 MiB. A refusal reaches the client as one HTTP 400 with the numbers and the biggest RAM users
(`maintenance/refuse-start-server.py`), and the next request checks RAM again. The model that was running is already unloaded by then.
The squeeze on 2026-12-23, with the desktop already stopped: idle agents, the claude daemon, and stale /tmp
folders. Ledger before it (61.6 GiB total): qwen4 anon 14.8 GiB (returns on unload), /tmp 5.3 GiB (mostly
claude session data, part of it compressed inside zram), zram store 5.6 GiB of real RAM holding 9.2 GiB of
data, agents/daemons ~2 GiB, slab+kernel ~2.5 GiB. Page cache (9.9 GiB) is reclaimable and already counts as
available. `inference-mode.py status` then said 51,442 MiB with the model stopped: 902 MiB short.

Runbook (everything through `maintenance/inference-mode.py`; nothing changes without `--yes`):

1. `status` — read the ledger and the "with the model stopped" shortfall.
2. `clean-tmp`, read the list, then `clean-tmp --yes`. Auto-clean only deletes what can be made again
   (Python environments, marked caches, CUDA compiler leftovers, clean git clones); anything in use or
   changed in the last 12 h stays. Unrecognised stale folders need look-then-ask: 2026-12-23 removed
   `/tmp/18d-shot` (0.5 GiB, Dec 22 asset shots/logs) and `/tmp/courtyard-qa` (0.2 GiB, Dec 21 QA scripts/logs).
   Claude session dirs (`/tmp/claude-1000/s/*`) belong to live agents; one was being served by
   `python3 -m http.server 8192`. Delete only after confirming the owner agent is gone.
3. Close named idle agents (`close NAME --yes`, record session IDs first so they stay resumable).
   The claude daemon (`claude daemon run --origin transient`) plus its `bg-pty-host` spares can be
   SIGTERMed; a spare may need SIGKILL. Working agents stay open.
4. Unload the resident model by waking NemoChonk through the router (llama-swap evicts qwen4; the launcher
   waits up to 10 s for the RAM to come back). Pi sessions riding qwen4 pay a reload afterwards unless
   switched to another tier first.
5. `status` again: need at least 52,340 MiB with the model stopped.
6. Load through the GPU slot per repo rule:
   `maintenance/gpu-slot.sh run --who NAME --why "REASON" -- maintenance/l3ms-ctl.sh wake nemochonk-95b-a7b`,
   then confirm the launcher pinned 28/28 layers.

Result 2026-12-23: after killing two claude agents, the daemon and two spares, the two stale /tmp
folders, two orphaned claude session dirs, 33 stale zsh orphans (parent=systemd, CWD=/), and the leftover
brew `herdr` tree still running on tty2 (a `brew uninstall` does not kill running processes), `status`
said **enough (53,159 MiB)** with the model stopped — 819 MiB of margin. Still reclaimable on request:
3 remaining claude agents (~0.6 GiB), expressvpn-daem (~0.3 GiB), tokemon (~0.2 GiB). The full source
list with sizes and commands lives in the `inference-mode` skill.

Do NOT: `swapoff` to gain RAM (it unpacks everything into RAM; the skill warns it can freeze the PC),
drop the page cache (already counts as available), delete /tmp wholesale (open agent sessions use it),
or turn on `CHONK_TURBO`.

### Speed today depends on free RAM

| Run | Pinned layers | Read 14K | Read 41K | Write |
|---|---:|---:|---:|---:|
| Text, 12-21 night | 28 | 1,401 | 1,464 | 42.6 |
| Text, 12-22 | 27 | 1,095 | 1,380 | 41.4 |
| **Text, 12-22 night, CPU/PCIe split, `5355c51`** | 25 | 1,037 | - | **48.6** |
| Vision, 12-21 night | 27 | 1,210 | 1,381 | 40.6 |
| Vision, 12-22 | 24 | 634 | 1,087 | 38.2 |
| Text, video render running, little free RAM | 18 | 504 to 566 | 807 to 809 | 28.8 to 30.7 |

A pinned layer needs 1,632 MiB. The launcher pins as many of the 28 as fit when the model loads, so close heavy apps first.

---

## 2. Why This Model Is Hard on 12 GB

### 2.1 Shape

| Part | Value |
|---|---|
| Blocks | 40: 32 recurrent (GDP) mixers, 8 sparse-attention mixers (blocks 3, 7, 12, 17, 22, 27, 32, 36) |
| Experts | 28 MoE layers x 512 experts, 10 used per layer; 44.6 GiB in MXFP4 |
| One expert | about 3.19 MiB |
| Experts read per token | 280, or **892.5 MiB** |
| Residual | 3 parallel streams (hyper-connections); a mixer reads a weighted, normalized sum of them |
| Embedding, output head | `Q8_0`, 816 MiB each; embedding on CPU, head on GPU |

### 2.2 Where the VRAM goes (128K, `-ub 2048`, no drafter)

| Item | MiB |
|---|---:|
| Free at start | 11,690 |
| Dense weights and output head | 4,379 |
| Context: K/V 544, indexer 136, recurrent state 30 | 712 |
| Compute buffer, including an 816 MiB copy of one expert bank (in use, see below) | 2,240 |
| Safety margin (`-fitt`) and rounding | 584 |
| **Left for experts** | **3,774 = 1,181 slots, 8% of all experts** |

**The 816 MiB copy is not a leftover.** It holds one expert block while batches of about 32 to 127 tokens are read, and it is the
fallback when streaming cannot run. Measured on 2026-12-23 [E14], removing it saves less than its size, because other scratch
data then sets the peak:

| Batch width (`-ub`) | With the copy, MiB | Without, MiB | Saved |
|---:|---:|---:|---:|
| 2048 (live) | 2,240 | 1,776 | **464** |
| 1024 | 1,592 | 888 | 704 |
| 512 | 1,268 | 452 | 816 |

464 MiB is about 145 slots, or about +1.4 t/s by §2.3, so the engine work was stopped.

### 2.3 What limits writing speed

The `-ub` sweep [E8] changed only the slot count, so it shows the cost of a missing expert:

| `-ub` | Slots | Hit rate | Write t/s | ms per token |
|---:|---:|---:|---:|---:|
| 512 | 1,444 | 68.5% | 44.7 | 22.4 |
| 2048 | 1,183 | 64.4% | 42.3 | 23.7 |
| 4096 | 771 | 54.7% | 37.1 | 27.0 |

These fit **ms per token = 11.8 + 0.0374 x MiB missed**. The slope is about 28 GB/s, close to the PCIe link.

- **Half of every token is spent moving missing experts.** With no misses at all, the ceiling would be about 85 t/s.
- 256 more slots are worth only about 2.5 t/s.
- The fit comes from three points. It predicts the later no-draft runs within 4% (23.9 against 24.6 to 24.8 ms).

---

## 3. What Worked: Before vs After

| Change | Before | After | Notes |
|---|---|---|---|
| Pin experts in RAM (6K) | 29.5 write, 659 read | 49.3 write, 855 read | Also turns on in-graph lookup and prefetch; the three effects were never separated |
| PR `#35314` small-matrix kernel (6K) | 49.5 write, 851 read | 51.8 write, 920 read | Clean A/B/A |
| Partial pinning with a RAM budget | 8.3 write when RAM ran out | 39.3 write with 16 of 28 pinned (6K) | Made 128K possible in 64 GB. Upstream PR #15 |
| `-ub 512` to `2048` (128K) | 324 read | 672 to 792 read | Costs about 2.4 t/s of writing |
| Vision encoder on demand | about 50 s per image | about 2.2 s | Slots 171 to 1,101 after the `#35356` fix; writing 24.3 to 39.6 |
| Single-bank streaming prefill | 925 / 1,058 / 1,037 read (4K / 14K / 41K) | 1,134 / 1,333 / 1,334 | Default mode needs about 1,350 slots and always fell back here |
| Chat parser | 16/18 HTTP cases | 18/18 | Fixes `tool_choice: none`, and tools with a JSON schema |

128K was also checked with a hidden code: exact answer at about 130,000 tokens for text and vision [E4].

### Quality gate

Against `llama.cpp` with f16 K/V on the same GGUF, 4,088 positions. Limit: KLD 0.013.

| Shape | Mean KLD | Same top word |
|---|---:|---:|
| 1K, `-ub 1024` | 0.002763 | 98.043% |
| 1K, `-ub 512` | 0.002795 | 97.627% |
| 4K, `-ub 2048` (closest to serving) | 0.002890 | 98.241% |
| Reference repeated (noise floor) | 0.000000 | 99.976% |

Limits of this gate:
- Compare only at the same `-ub`. 1K runs never use streaming prefill, and scored batches never stream.
- The v2.1 gate runs set cache borrow **on**; serving has it **off**. Rerun one 4K arm with it off (§6, item 5).
- Images, the chat parser and token guessing are not covered.

---

## 4. What Failed (Do NOT Re-Enable Without a New Reason)

### 4.1 Token guessing so far

> MXFP4 and the older Strata engine only. On the daily, DMTP-5 drafting is on and about 16% faster (69 to 70 without, 79 to 80 with) [E16].

| Attempt | Write t/s | Without it | Why |
|---|---:|---:|---|
| MTP, 2 tokens, 128K | 35.8 | 40.5 | 958 slots instead of about 1,181 |
| MTP, 4 tokens | 27.2 to 29.2 | 40.5 | More experts to load per round |
| MTP, all on CPU | 25.6 | 40.5 | Drafting too slow |
| MTP + shared embedding and head | 33.9 to 34.1 | 40.5 | Saves about 330 MiB, not 762; no speed gain |
| MTP + ngram | crashed | - | Out of VRAM |
| ngram only | 35.6 (**55.3 on repeated text**) | 42.3 | Its rollback buffer takes 937 MiB |
| MTP-2 on Strata, 2K | 49.8 (peak 67.3) | 50.2 | No average gain |

MTP text also differed from normal text on 4 of 4 greedy prompts, and nobody has explained it. Near-ties are one possible
cause: 24 and 26 pinned layers split at token 100 over a 0.163 against 0.160 choice [E9].

### 4.2 MegaChonk switches and ideas

| Idea | Result |
|---|---|
| `-ub 4096` at 128K | Reads faster, writes 37.1; exposes only 771 slots |
| `CHONK_TURBO=1` | Writing 34.8, and it missed the hidden code at 125K |
| Cache borrow | +1.7% at 128K, `-ub 512`. Retested 2026-12-23 at `-ub 2048`: **+3%** with a 256 MiB VRAM margin, -4% and +2% with 512 [E14]. Open upstream crash report (Issue #9) |
| Drafter on v2.1.0, 24 pins, 4 threads (2026-12-23) | 45.9 against 48.2 and 48.7 t/s; level only on edits and JSON. Out of memory with a 256 MiB margin, or together with borrow [E14] |
| Sparse attention switches | `MIN_KV=4096` no gain; `NCOLS1` writes 5 to 7% slower |
| `wide_mxfp4`, fused `CLAMPED_RELU2` | No clear gain |
| Indexer tiling | Buffer grows from 2,240 to 2,448 MiB |
| Factored FP8 K/V | Saves about 40 MiB, not 666 |
| Pin all 28 layers at 130K | Works, but only 3.2 GB RAM left |
| CPU share of misses, 0.25 | Slower |
| Registering the mapped file with CUDA | The installed driver rejects it, so pinning needs a real copy |
| Preloading the whole file into page cache | Only 30% stayed resident |
| Upstream v2.0.2 | No clear gain, same quality, no chat parser |
| Upstream v2.1.0 (2026-12-22) | Same text, 46.7 and 48.5 t/s against 49.3 and 49.0 live. Its single-sweep reading declines on every prompt here [E11]. **Retested 2026-12-23: level or about 2% faster, passes quality and recall [E13]** |
| Mistral vLLM kernels for Hopper and Blackwell | Cannot run on Ada |

### 4.3 The Strata line (closed 2026-12-22)

> This is the old `nc` engine. Upstream's newer `ncx` engine is live since 2026-12-24 (§1, [E16]).

It writes at about 50 t/s, but only at 2K context, and matches the reference top word **91.6%** of the time against 98.0% for
`chonk.cpp`. The likely cause is the scorer (an extra start token and the prefill path), but the fix was never built.

| Experiment | Result |
|---|---|
| 25% GPU share in prefill | 421 against 288 t/s at pp2k (+46%); full KLD never run |
| Prefill chunk 256 instead of 128 | 298 against 236 t/s |
| GPU fetch of missed experts | Rejected: slower in 10 of 12 pairs |
| Direct prefill from pinned memory | Rejected: 2 GiB covers only 1 of 28 layers |
| Protected cache segment (SLRU) | 38% fewer misses in simulation, 1.3% slower in use |
| Sparse CPU kernel, routing copy | Exact, but no proven speed gain |
| Strata v0.2.36 port | 40.1 against 41.4 t/s; long greedy text differs |

**Decision (2026-12-22): closed.** All NemoChonk work continues on MegaChonk (`chonk.cpp`), which is close in speed at 64 times the
context and passes the gate. If the line is ever reopened, first apply the `d_slot` eviction fix, which was tested but is missing
from `src-pre` and `src-v3`.

---

## 5. The Drafter Plan (closed; kept as evidence)

**Update (2026-12-24):** the daily now drafts with DMTP-5 on Strata `ncx` (§1). The rest of this section is about MXFP4.

**Outcome (2026-12-22): tlwu's drafter is ported and works, but does not make writing faster. Splitting cache misses between
the CPU and PCIe does (§5.6).** §5.1 to §5.5 are the plan as written before the test.

### 5.1 Verdict

**A drafter can fit, but on today's weights it will not speed up normal text. It can help code, edits and tool calls.**
Every guessed token must still be checked by the big model, and each check loads its own missing experts:

| Cost at about 1,000 slots | ms |
|---|---:|
| Fixed cost of a round | 11.8 |
| Each token checked | 13.3 |
| Drafting (assumed 4; MTP measured about 7 to 8) | 4 to 7 |

Normal writing costs 24.7 ms per token, so a guess pays only when it is **more than about 54% likely to be right**, before the
drafter's own cost. Expected speed, by how often each guess is right:

| Text | Right per guess | Today's weights | Weights 25% smaller (§5.4) |
|---|---:|---:|---:|
| No drafter | - | **42** | **52** |
| Chat (MT-Bench) | 65% | 36 to 39 | 47 to 51 |
| Average of 6 tests | 71% | 38 to 40 | 51 to 55 |
| Math (GSM8K) | 78% | 41 to 43 | 55 to 59 |
| Very predictable text | 90% | 48 to 50 | 68 to 71 |

**This table is a model, not a measurement.** It uses the §2.3 fit, the best draft length from 1 to 7, and published greedy
acceptance turned into a constant rate per guess. Sampled text is accepted less often (3.09 against 3.48 tokens per round). It ignores experts shared between checked tokens, which would help. On the
MTP runs it explains the slowdown and leaves 7 to 8 ms per round for drafting.

### 5.2 Which drafter

| | **tlwu DFlash 2** (first choice) | TensorFold DFlash 2 | MTP (tested) |
|---|---|---|---|
| Size at `Q4_0` | about 300 MiB | about 494 MiB | 1.8 GB file, partly on GPU |
| Draft K/V at 128K | about 11 MiB (2K window) | about 270 to 510 MiB (one full-attention layer) | 128 MiB |
| Uses experts | no | no | **yes** |
| Published tokens per round | 3.48 greedy (up to 15 guesses) | 2.57 greedy | 2.59 greedy (3 guesses) |
| Taps | inputs of mixers 3, 12, 22, 32 + final readout | `block_readout` at 0, 10, 19, 29, 39 | last hidden state |

- tlwu's 3.48 and MTP-3's 2.59 both work out to about **71% per guess**. For short drafts DFlash 2 does not guess better; its
  advantage is a cheaper draft with no experts to load.
- `sh0wie/...-DFlash2-Code` is TensorFold tuned for code (2.95 against 2.76 tokens per round). Try it only if tlwu works.
- tlwu needs about 0.5 to 0.65 GiB in total (weights, 120 MiB of taps at `-b 2048`, about 84 MiB more rollback state), or
  160 to 200 slots. Draft compute buffers come on top.

### 5.3 What the engine lacks

DFlash 2 itself is already in `common/speculative.cpp` and `src/models/dflash.cpp`, including sharing the target's embedding and
head. Missing for NemoChonk:

1. **Taps.** `src/models/nemochonk.cpp` never sets `t_layer_inp`, so drafting would hit an assert. tlwu needs the normalized
   mixer input (`cur` from `hc_attn_read`) at blocks 3, 12, 22, 32, plus the final `hc_head_read`. The raw 3-stream tensor is wrong.
2. **Converter.** `conversion/qwen.py` must accept `tap_mode: readout`, and map tlwu's ids 5, 21, 39, 57, 72 to 3, 12, 22, 32, 40.
   Those ids count mixers and feed-forward parts separately (72 in total); the GGUF tensor names confirm the mapping.
3. **Lookup limit.** The cache looks up at most 8 tokens inside the graph, so draft at most 7. The model-wide limit is also 0
   when one layer group is unpinned; use per-group limits.
4. **Draft length.** Use short drafts with a confidence cutoff near 0.55 to 0.6. The built-in length chooser
   (`CHONK_DFLASH2_HYBRID`) assumes 0.45 ms per extra token; here it is about 13, so set its two cost values or it drafts too long.

Useful upstream: `#35373` (half-size taps), `#33068` (shared compute buffers, about 190 MiB for DFlash 2), `#35503` (full trained
block, for TensorFold). No NemoChonk DFlash 2 PR was found on 2026-12-22.

### 5.4 The bigger lever: smaller experts

> Done 2026-12-24 with ISTA-DASLab's `IQ3_S`: it is now the daily, MXFP4 is kept for comparison (§1, [E16]).

Smaller experts cut the bytes per miss **and** fit more slots, which also makes every guess cheaper to check.
`Xylolabs/...-GSQ-RCO-GGUF` has an `IQ3_XXS` at 38.5 GiB (about 25% less expert data) and an `IQ3_S` at 41.2 GiB.

- Estimate for `IQ3_XXS`: about 1,580 slots, 70% hits, **52 t/s with no drafter**. This assumes IQ3 kernels are as fast as MXFP4.
- All 28 layers would need about 33 GiB pinned instead of 44.6, which removes most of the free-RAM problem in §1.
- **Decision (2026-12-22, replaced 2026-12-24 by `IQ3_S`): stay on native MXFP4.** Running the model in its original format is the main reason to use it here.
  Smaller quants may be explored on the side, not as the main path.
- **Risks:** quality is unknown here. The gate must compare it with the current
  MXFP4 file, not only with itself. `/mnt/media` has 27 GiB free, so it does not fit without cleanup.

### 5.5 Order of work, with stop points

| Step | Do | Stop if |
|---|---|---|
| 1 | **Replay test, before any port:** feed the known greedy answer back as the draft at lengths 1 to 7, with `-fitt` raised to leave about 1,000 slots | Perfect guesses do not clearly beat 42 t/s |
| 2 | Explain the MTP text difference: find the first differing token and its probability gap | It is not a near-tie; fix that bug first |
| 3 | Port the tap and converter for tlwu; check taps against its reference code | Tokens per round are far below the published figure |
| 4 | Compare with no drafter, same pins, split by chat, code, edits and tools | Code and tools gain less than 10%, or chat loses speed even with the cutoff |
| 5 | Quality gate, greedy text check, 130K retrieval, then promote | Any fails |

The `IQ3_XXS` test (§5.4) is optional side work.

### 5.6 Measured: the drafter and the CPU/PCIe split

Test build `vendor/llama.cpp-chonk-dflash2` (branch `megachonk-v21-dflash2`, uncommitted), native MXFP4, 128K, greedy. [E11]

**Four short prompts, 21 pinned layers.** One value per server start:

| Setup | Write t/s |
|---|---|
| No drafter, no split | 34.5, 34.1, 34.2 |
| **50/50 split** | **40.5, 37.1, 37.7** |
| 35% / 68% on the CPU | 35.3 / 36.4 |
| Drafter, 1 / 2 / 3 guesses | 29.7 / 28.7 / 25.2 |
| 50/50 split + drafter, 1 / 2 / up to 3 with a 0.6 cutoff | 38.4 / 37.5 / 38.5 |

**The earlier 384-token prompts, 25 pinned layers**, run in this order: 39.4 (off), 45.3 (split), 47.2 (split), 38.9 (off).
That is **39.2 to 46.2 t/s, +18%**. Reading speed did not change clearly.

- **What the split does:** half of the missing experts are computed on the CPU straight from RAM while PCIe copies the rest. The
  copied half keeps the GPU cache fresh: 59% hits, against 62% without the split and 29% when the CPU takes every miss.
- **Settings:** `LLAMA_CHONK_CPU_COLD_MISS=1`, `LLAMA_CHONK_CPU_COLD_ALLOW_APPROX=1`, `LLAMA_CHONK_CPU_COLD_MAX_PER_LAYER=10`,
  `LLAMA_CHONK_CPU_COLD_MAX_ROWS=1`, `LLAMA_CHONK_CPU_COLD_MAX_CRF=1000`, `CHONK_DUAL_PIPE_CPU_FRAC=0.5`, cache borrow off.
- **Use 4 threads** (`LLAMA_CHONK_CPU_COLD_THREADS=4`). Same run, 24 pins, short prompts: 35.3 t/s without the split, 40.1 with the
  default 10 threads, 44.2 and 44.7 with 6, 43.8 with 4. On the 384-token prompts, 4 threads gave 49.3 and 49.0.
- **Idle CPU, fixed in `5355c51`:** the CPU threads used to spin at 100% while the model was loaded but idle (9.8 cores with 10
  threads, 4.0 with 4). They now sleep (0.01 cores). Use `LLAMA_CHONK_CPU_COLD_PIN=0` with it: 45.2 t/s, level with the old build's
  45.3; tied to fixed cores it wrote 42.8.
- **Without `CHONK_DUAL_PIPE_CPU_FRAC` it is a loss.** The default of 4 rare experts per layer gave the CPU 7% of the misses and
  cost 13% speed.
- **It is approximate on this CPU** (no AVX-512), and greedy text changes. The quality gate must score one token per batch
  (`-ub 1`), because large batches never take this path.
- **Why the drafter does not pay:** the first guess is right 66% of the time, as predicted, but 254 cache slots go to the drafter
  and every guess loads more experts. The split makes guesses cheaper, which only brings the drafter back to a tie.
- **Trap:** `--moe-cache-fit` cannot measure a DFlash draft and silently leaves the expert cache off (20.7 t/s). Set
  `--moe-cache-mib` by hand, about 2,700 to 3,100 here.
- **Quality gate:** KLD 0.003257 with the split, 0.003019 without (limit 0.013); same top word 98.1% and 97.5%. A rerun of both
  gave identical figures, so the small KLD difference is a real effect of the approximation. 8 chunks of 1,024, `-ub 1`, 21 pins.
- **Recall:** 8 of 8 codes in the answer at 20K and at 122K, same as without the split (24 pins). The first 122K run ran out of
  its 700-token budget after listing all eight in its reasoning; the rerun with 2,000 finished.
- **Long text gains less:** at 20K, 34.6 to 37.1 t/s; at 122K, 33.8 and 30.3 without against 33.8 and 35.5 with.
- **Open:** drafts were tested at 21 pins only, one run each. The split is untested with images.

### December 29 RTX 4070 opt-in memory candidate (not deployed)

On [adastrata `ncx-0244`](https://github.com/carteakey/adastrata/tree/3f4f6c0646f56ebc2471355a9664f97252bed416), combining `NCX_TMAX=512` and `NCX_SCRATCH_MAX=64` freed 153 expert slots and raised sampled decode from 72.60 to 74.56 tok/s, while the 116K label prompt started 0.45 s later. Stock settings stay live; keep this as an opt-in experiment (`tools/ada_profile.py nemochonk ... --experiment memory`). [Profile fragment, controls, quality and limitations](../logs/results/nemo-4070-20261229/README.md).

---

## 6. Everything Else That Is Left

| # | Item | Why | Needs |
|---|---|---|---|
| 1 | ~~Back up `5355c51` to `carteakey/megachonk`~~ | Done 2026-12-23, branch `megachonk-v21-p0` | - |
| 2 | ~~Remove the 816 MiB expert-bank copy~~ | Stopped 2026-12-23: still used, and only 464 MiB would be freed (§2.2) | - |
| 2b | ~~Serve the user-message checkpoint~~ Done 2026-12-23 with v2.1.0 | A new question after the same long system prompt starts in 0.24 s instead of 2.1 s [E12]. `megachonk-v2.1.0-ada` includes it | Image, tool and long-chat tests passed. A full 40K re-read was 17% slower because of extra splits; fixed locally by splitting only at the latest user message, now level [E13] |
| 3 | Long chats with tools on the live build | Normal use, never tested; Issue #9 is a long-session crash | GPU |
| 4 | ~~Test Basalt-Ada~~ | **DONE 2026-12-30/31 [E27]:** `104.3–108.0 t/s` short & `104.5–107.6 t/s` @ 120K (8/8 recall, 0 SSD, text-only), 4/4 API probes PASS, `1.04–1.49 s` vision (forces `3.1–3.5 GiB` SSD spill -> `75–78 t/s`), KLD `0.0240` (`93.8%` top-1). Not served due to KLD > `0.013` and vision RAM wall. | - |
| 5 | Rerun one 4K gate with cache borrow off | Matches serving | GPU |
| 6 | Repeat the forged-instruction check with an image | The one run ended without an answer | GPU |
| 7 | Report the 12 GB streaming fallback upstream | Others with 12 GB cards never stream and get no warning | Approval to post |
| 8 | ~~Update names and speeds in `llama-swap.yaml`~~ | Done 2026-12-22; speeds removed | - |
| 9 | Open GitHub issues for the items kept | None exist for NemoChonk | Approval |
| 10 | ~~Serve the full NemoChonk template (`--chat-template-file vendor/llama.cpp-chonk-v21/models/templates/mistralai-NemoChonk.jinja`)~~ | Done 2026-12-23; live on both NemoChonk profiles in `llama-swap.yaml` | - |
| 11 | ~~Live screenshot test on NimbleChonk PR #13 (`nemochonk-95b-a7b-nimble`)~~ | **PASS 2026-12-30:** fetched `vision.safetensors` (`3.31 GB`, 74.8 s), encoded `644x336 -> 276` tokens via `GPU borrowed` in **`2.36 s`** (`0` SSD, `1,758` VRAM slots restored, exact `ZEBRA-7241` / `red`, post-vision text `SLAB_OK` in `0.69 s` at `88.6 t/s`). Added `"image"` to `~/.pi/agent/models.json`. | - |
| 12 | ~~Reclaim 50 GiB MegaChonk MXFP4 GGUF + parked `vendor/llama.cpp-chonk-v26`~~ | **DONE 2026-12-30:** deleted both `NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-*.gguf` shards (~51 GiB on `/mnt/media`) and `vendor/llama.cpp-chonk-v26`, retired `nemochonk-95b-a7b` / `nemochonk-95b-a7b-vision` from `llama-swap.yaml`, `docs/dashboard-meta.json`, and `~/.pi/agent/models.json`. `ref-nemo-f16.kld` stays on disk. | - |

**Waiting:** the next chonk.cpp release. v2.1.0 is live since 2026-12-23 [E13]. PR #15 (partial pinning) is
still open, and v2.1 only pins every layer. Use the `chonk-refresh` skill for the next one.

**Reopen only if:** short chats leave VRAM unused (expert bank that resizes with context); profiling shows the recurrent step
matters (fused GDP decode); reading at 128K becomes the main complaint (sampled top-k indexer, 4 to 6 days); or something needs
more than 128K.

---

## 7. Rules Learned

- **Equal pins in every arm**, or the test measures free RAM.
- **Enough RAM first:** the start script refuses to load below 52,340 MiB available (55,640 with images), so all 28 layers are in RAM [E15].
  `NEMOCHONK_FORCE_PIN_LAYERS` skips the check for tests. Below that the unpinned layers come from disk
  on every pass, and reading falls to 200 to 310 t/s on any build [E13]. The test harness refuses to start; `maintenance/inference-mode.py` helps free RAM.
- **Record page-cache reads.** Several early "wins" had controls that drifted 8 to 18%.
- Benchmark with nothing else running. Do not clear zram swap: it cost about 12 GB of free RAM before a load.
- Older 45 to 54 t/s figures come from 2K or 6K setups. Never compare them with 128K.
- The chat template is read from `vendor/`, so editing it there changes serving at the next load.
- `--no-chat-input-special` reduces forged instructions; the server does not call it a security feature.
- Count acceptance **and** cost per checked token. High acceptance alone did not make MTP faster on MXFP4.

### Post / Reddit note: "caveman" internal thinking (2026-12-23)

- **Observation (for the NemoChonk blog post `carteakey.dev/src/posts/local-inference/2026-12-18-nemochonk-95b-on-an-rtx-4070.md` and a possible Reddit post):** NemoChonk's `[THINK]` trace reads like telegraphic "caveman" English — systematically dropping articles and prepositions while writing normal, polished English outside `[THINK]`. Almost certainly intentional CoT token-compression training, and genuinely funny/interesting to read in a live coding session.
- **Verbatim examples from the 2026-12-23 Pi session (`2026-12-23T20-05-31-287Z_01a2a482-4817-751c-913c-ab866644bc8f.jsonl`):**
  - `"I need respond to user request. Should consider context..."`
  - `"I have dirty repo unrelated. Should not touch."`
  - `"Should avoid bugs in collision and game loop."`
  - `"I need respond to user asking can you see previous internal chain of thought yes/no. Should not provide internal chain."`

## 8. Source Pages

Trust order: this page, [V21](nemochonk/V21-20261221.md), [STATE](nemochonk/STATE-20261221.md),
[gap audit](nemochonk/IMPLEMENTATION-GAPS-20261221.md), then older pages. Also:
[patch catalog](nemochonk-patch-catalog-20261221.md), [upstream research (12-21)](nemochonk-upstream-research-20261221.md), [engine research (12-30)](nemochonk-engine-research-20261230.md),
[vLLM fork audit](nemochonk/mistral-vllm-fork-audit-20261221.md), [archive index](nemochonk/README.md).

Stale claims in older pages: MTP sharing frees 762 MiB; FP8 K/V frees 666 MiB; `ncols2=16` is possible; pinning is fixed at 24;
the router serves 6K; PRs #13, #14 and #16 are open (they are in v2.0.2).

The archive's long design reviews and worker hand-offs were searched for verdicts, not read line by line.
