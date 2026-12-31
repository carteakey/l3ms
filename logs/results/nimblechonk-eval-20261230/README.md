# NimbleChonk v1.2.5 Evaluation & MegaChonk v2.6.0 Refresh (2026-12-30)

Hardware: RTX 4070 12 GB (`sm_89`), i5-12600K (`avx_vnni`, no AVX-512), 64 GB DDR5-5200, Arch/CachyOS Linux.
Model weights: `Hamb1y/NemoChonk-Nano-95B-A7B-Base-NCX` (53.01 GiB, native MXFP4) in `/mnt/media/models/nemochonk-nano-base-mxfp4.ncxmodel` for NimbleChonk; AtomicChat `MXFP4_MOE` GGUF (49.72 GiB) for MegaChonk.
Engine checkouts: `vendor/nimblechonk` (`v1.2.5`, `1bcd162`), `vendor/nimblechonk-prs` (3 local PR branches + `pr-all` `0abacb9`), `vendor/llama.cpp-chonk-v26` (`megachonk-v2.6.0-ada`, `b970b89`).

All NimbleChonk runs used `--offline --no-auto-update --no-disk-spillover` (zero NVMe writes, zero telemetry).

## 1. NimbleChonk v1.2.5 Speed & Recall (RTX 4070 12 GB, native MXFP4)

| Config | VRAM | MegaChonk 4-prompt mean | Math (1st / med / max) | Code (1st / med / max) | Text (1st / med / max) | 20K pp / tg (recall) | 122K pp / tg (recall) | Idle cores |
|---|---|---:|---:|---:|---:|---|---|---:|
| `default_nvfp4_head2` (`gdp_nvfp4=true`, `head2=true`) | 11,516–11,536 MiB | **83.27 t/s** | 96.0 / 113.9 / 122.0 | 91.2 / 72.2 / 97.1 | 35.5 / 72.9 / 81.4 | 1,722 / 69.9 (8/8) | 1,995 / 75.2 (8/8 in `<think>`, hit 900-tok cap) | 0.00 |
| `12gb_nvfp4_headq6` (`gdp_nvfp4=true`, `head_q6=true`) | 11,514–11,578 MiB | **81.08 t/s** | 82.7 / 98.8 / 103.6 | 83.0 / 97.5 / 98.7 | 78.4 / 92.1 / 96.7 | 1,886 / 57.5 (8/8) | **2,004 / 67.4 (8/8)** | 0.00 |
| `ablation_dense_fp8` (`gdp_nvfp4=false`, `head2=true`, 222 SSD) | 11,522–11,542 MiB | **78.91 t/s** | 85.7 / **115.4** / 117.5 | 81.6 / **90.6** / 100.7 | 81.6 / **100.5** / 110.9 | not run | not run | 0.00 |
| **`prall_dense_fp8_100ram`** (`pr-all`, `gdp_nvfp4=false`, **0 SSD**, 1,758 VRAM + 12,578 RAM) | 11,518 MiB | **91.84 t/s** (`chat` 91.3, `code` 86.6, `edit` 102.3, `json` 87.1) | 86.0 / **114.6** / 114.9 | 85.0 / **108.2** / 108.2 | 85.3 / **111.2** / 113.4 | 1,735 / **87.86** (8/8) | **2,109 / 87.09 (8/8)** | 0.00 |

- Startup time: `108.1–115.6 s` with partial SSD; **`86.1 s`** in 100% RAM mode (`41.79 GB` read at `606 MB/s`, `11.9 GiB` RAM still free while loaded).
- Compatibility probes (identical across `default_nvfp4_head2` and `12gb_nvfp4_headq6`):
  - **Issue #3 (streaming underscored tool call `ask_advisor`):** PASS (`["ask_advisor"]`, `{"draft": "hello world"}`).
  - **Issue #4 (Pi compaction consecutive assistant messages):** REPRODUCED (`HTTP 400`: roles must alternate user and assistant).
  - **Issue #6 (in-process greedy determinism after `/api/cache/clear`):** REPRODUCED (diverged at char 127 on `default`, char 239 on `head_q6`).

## 2. Full-Vocabulary Teacher-Forced KLD Gate (4,088 positions × 262,144 vocab)

Reference: `/mnt/dev/kld-tmp/nemochonk/ref-nemo-f16.kld` (`llama.cpp` f16 KV on identical MXFP4 weights, 8 chunks × 511 eval positions). Scored via standalone `nc_kld` linking `libnc_handling.a` / `libnc_core.a` (no speculation, exact logits from `Engine::step`).

| Engine / Arm | Mean KLD | Median KLD | P99 KLD | Max KLD | Same Top-1 | PPL (Base 4.7030) | Delta |
|---|---:|---:|---:|---:|---:|---:|---:|
| MegaChonk `v2.1.0` (MXFP4, `q8_0` KV, CPU split) | `0.003257` | — | — | — | `98.1%` | — | — |
| NimbleChonk `ablation_bf16_dense` (`dense_fp8=false`, `gdp_nvfp4=false`) | **`0.006383 ± 0.000508`** | `0.001582` | `0.049462` | `1.924160` | **`96.698%`** (3,953/4,088) | `4.7103` | `+0.154%` |
| NimbleChonk `ablation_dense_fp8` (`gdp_nvfp4=false`, `head2=true`) | **`0.007746 ± 0.000362`** | `0.002075` | `0.062054` | `1.137747` | **`96.526%`** (3,946/4,088) | `4.6929` | `-0.214%` |
| NimbleChonk `default_nvfp4_head2` (`--ingest-prefix` BF16 TC) | `0.012143 ± 0.000558` | `0.003075` | `0.098656` | `1.727377` | `95.401%` (3,900/4,088) | `4.7040` | `+0.022%` |
| NimbleChonk `default_nvfp4_head2` (`step` only) | `0.012339 ± 0.000573` | `0.003228` | `0.105297` | `1.826185` | `95.377%` (3,899/4,088) | `4.7087` | `+0.121%` |
| NimbleChonk `12gb_nvfp4_headq6` (`head_q6=true`) | `0.012818 ± 0.000465` | `0.003451` | `0.104100` | `1.228652` | `95.181%` (3,891/4,088) | `4.6976` | `-0.115%` |
| `strata-nemochonk` (`IQ3_S` daily) | `0.042` | — | — | — | `92.8%` | — | `~+3.0%` |

Key findings:
1. **`gdp_nvfp4` accounts for ~0.0046 of mean KLD** (`0.007746` → `0.012339`, +59%). The README's "100% Top-1 / 0.0027 mean KLD" was measured over 256 tokens; chunk 1 alone in our run was `0.004192` / `98.43%` top-1.
2. **Recommended sweet spot on 12 GB:** `gdp_nvfp4: false, dense_fp8: true, head2: true` — **cuts KLD 37% (`0.0123` → `0.0077`), lifts Top-1 +1.15 pts (`95.4%` → `96.5%`), and stays at 78.9–115.4 tok/s** (higher warm medians on math, code, and text than `default`).
3. **BF16 Tensor Core prefill (`--ingest-prefix`) adds zero KLD** (`0.012143` vs `0.012339`, within 1 SE).
4. **`head_q6` costs only `+0.00048` KLD over `head2`** for +720 MiB VRAM headroom.
5. **All NimbleChonk configs are 3.3×–6.6× lower KLD than `IQ3_S` (`0.042`)**, and stay under the repo's `0.013` q8_0-KV yardstick.

## 3. Upstream PR Branches (`vendor/nimblechonk-prs`, not pushed)

Integrated branch `pr-all` (`0abacb9`) built cleanly and passed **`t_compact` + `t_radix_kv` (78 passed, 0 failed)** including GPU-borrowed vision NVRTC math-parity selftest:
- `pr/pi-compat-and-tool-images` (`20ea690`): Issue #4 Pi compaction & mid-chat system normalization, `role: "tool"` `[IMG]` rendering fix, `xhigh`/`off`/`none` + `enable_thinking: false` + `reasoning_budget_tokens`.
- `pr/tool-choice-and-cli-flags` (`5ff9c83`): `tool_choice` (`none`/`required`), `response_format.json_schema` in `[MODEL_SETTINGS]`, CLI overrides (`--gdp-nvfp4`, `--head-q6`, `--head-fp8`, `--kv-host-kv`, `--mtp-experts`, `--mtp-bits`), `--help` exit `0`, and `mix0_cache` under `gdp_nvfp4`.
- `pr/gpu-borrowed-vision` (`6ca04fd`): GPU-borrowed Pixtral ViT encoder (`core/vision/vision_gpu.{h,cpp}`) reusing `Engine::borrow_vram_begin`/`end` with RAII cancel safety and CPU fallback.

### Live `1288×728` GPU-Borrowed Vision Timing (`pr-all`, 2026-12-31 closeout)

Archived in [`vision-1288x728.json`](vision-1288x728.json) (exact live `llama-swap.yaml` flags: `--gdp-nvfp4 off --head-q6 off --head-fp8 off --kv-host-kv off --vision-mode auto`, `0` SSD experts, `15.1 GiB` RAM free while loaded, `0.00` idle cores):

| Image | Dimensions -> Tokens | GPU-Borrowed ViT | Client TTFT | Server Decode | Accuracy |
|---|---|---:|---:|---:|---|
| `dashboard.png` (pass 1, uncached) | `1288×728` -> `1,196` | **`5.21 s`** (`5,202 ms`) | `10.31 s` *(incl. `4.74 s` ingest)* | `91.8 t/s` | PASS (`unit-tests`, `94 s`, `418` vs `503` in `test_teapot_status`) |
| `dashboard.png` (pass 2, same image) | `1288×728` -> `1,196` | **`0.00 s`** *(cached)* | `4.41 s` *(incl. `4.07 s` ingest)* | `92.3 t/s` | PASS |
| `zebra-red.png` | `532×280` -> `190` | **`1.49 s`** (`1,490 ms`) | `3.91 s` | `114.1 t/s` | PASS (`ZEBRA-7241` / `red`) |

Quality gate JSONL: [`kld.jsonl`](kld.jsonl).

## 4. MegaChonk v2.6.0 Refresh (`vendor/llama.cpp-chonk-v26`, not promoted)

- Built `megachonk-v2.6.0-ada` (`b970b89`) over `llama.cpp` `5090ef28` + `patches/chonk-v2.4.patch` + 6 remaining local patches (NemoChonk chat parser adapted to `common_chat_dialect`).
- Incomplete A/B/A/B (host RAM pressure dropped across rounds): `live.r1` 45.55 / `read 574.7` (`23/23` pin), `v26.r2` 34.09 / `read 466.1` (`16/28` pin), `live.r3` 29.93 / `read 295.7` (`23/23` pin), `v26.r4` 23.22 / `read 194.0` (`16/28` pin). KLD and recall did not run before the server restart.
- Verdict: keep `vendor/llama.cpp-chonk-v21` live; `v2.6.0` stays parked as a build beside live (note: check why `v2.6.0` capped partial pin at `16/28` when `PIN=23` was requested).
