# Basalt-Ada v0.12.0-ada.2 Evaluation on RTX 4070 12 GB (2026-12-30)

Hardware: RTX 4070 12 GB (`sm_89`), i5-12600K (`avx_vnni`, no AVX-512), 64 GB DDR5-5200, Linux.
Binary: `vendor/basalt-ada/basalt-v0.12.0-ada.2-linux-x64/bin/basalt` (prebuilt `v0.12.0-ada.2`, CUDA 13.5 driver / cuBLAS 13.11.0).
Pack: `/mnt/media/models/basalt-mistral5/Mistral-5-Nano-Preview-MXFP4.basalt` (`55.15 GiB`, native MXFP4 + vision).

## 1. Results (RTX 4070 12 GB, 128K `int8` KV, `--vision dynamic`)

| Config | Load | 18K Prefill | 4-Prompt Mean | Math (1st / med / max) | Code (1st / med / max) | Text (1st / med / max) | 20K Recall | Vision (`1288×728`) | SSD Misses |
|---|---:|---:|---:|---:|---:|---:|---|---|---|
| `int8_kv_vision` (default) | **`17.1 s`** | **`2,328 t/s`** | `49.24 t/s` | 51.5 / 74.2 / 77.3 | 51.1 / 51.3 / 58.7 | 49.1 / 62.9 / 67.0 | PASS (`Copperfin`) | PASS (`1,024 ms` enc / `8.19 s` TTFT) | `4,089` experts (`12.7 GiB`) on SSD (`1.1–4.7%`) |
| `int8_reserve2g` (`ram-reserve-mib=2048`) | **`17.0 s`** | **`2,340 t/s`** | `49.70 t/s` | 52.4 / 76.5 / 80.0 | 48.5 / 55.6 / 64.3 | 51.6 / 61.5 / 71.9 | PASS (`Copperfin`) | PASS (`1,046 ms` enc / `8.17 s` TTFT) | `4,002` experts (`12.5 GiB`) on SSD (`1.1–4.9%`) |
| `k8v4_kvhost_reserve2g` | — | — | — | — | — | — | — | — | Rejected: `mistral5` accepts `--kv fp8\|int8` only |
| **`int8_rb47_novis`** (`resident-budget-gib=47`, text) | `24.8 s` | **`2,647 t/s`** | **`104.34 t/s`** | 111.4 / **134.6** / 134.6 | 99.9 / **108.3** / 114.2 | 110.0 / **110.5** / 114.1 | PASS (`Copperfin`) | off | **0 experts on SSD** (`52.0 GiB` loaded, `5.3 GiB` floor) |
| **`int8_rb47_hostkv_novis`** (`resident-budget-gib=47`, `kv-resident=host`, text) | `24.6 s` | **`2,483 t/s`** | **`107.97 t/s`** | 114.7 / **131.6** / 133.1 | 107.9 / **114.3** / 120.4 | 106.5 / **113.2** / 113.4 | PASS (`Copperfin`) | off | **0 experts on SSD** (`52.0 GiB` loaded, `5.3 GiB` floor) |
| **`int8_rb46_vision`** (`resident-budget-gib=46`, `--vision dynamic`) | `21.0 s` | **`2,651 t/s`** | **`74.97 t/s`** | 78.8 / **98.6** / 98.8 | 77.7 / **85.7** / 86.2 | 82.7 / **91.5** / 92.3 | PASS (`Copperfin`) | PASS (`1,037 ms` enc / **`3.49 s` TTFT**) | `986` experts (`3.1 GiB`) on SSD (`48.9 GiB` loaded, `6.7 GiB` floor) |
| **`int8_rb47_vision`** (`resident-budget-gib=47`, `--vision dynamic`, 56.3 GiB free) | `20.6 s` | — | **`77.49 t/s`** *(4 prompts)* | — | — | — | — | PASS (`1,485 ms` enc / `4.17 s` TTFT) | **`1,131` experts (`3.5 GiB`) on SSD** (`48.5 GiB` loaded, `7.0 GiB` floor — confirms 0-SSD + vision does not fit on 64 GB RAM) |

## 1b. 120K Long-Context Recall & Agentic API Probes (2026-12-31 closeout)

Archived in [`closeout-120k-api-vision.json`](closeout-120k-api-vision.json). Same 8-city vault-code recall prompt (`120,206` tokens, `temperature=0.0`, `max_tokens=1024`, 0 SSD misses):

| Arm | Load | 120K Prefill (TTFT) | 120K Decode (client / engine) | Expert Hit Rate | 8-Code Recall | VRAM / Free RAM |
|---|---:|---:|---:|---:|---|---|
| **`int8_rb47_novis`** (GPU KV) | `24.4 s` | **`2,654 t/s`** (`45.3 s`) | **`104.5`** / `103.9 t/s` (`559` tok) | `46.3%` | **8/8 PASS** | `10,928 MiB` / `5.55 GiB` |
| **`int8_rb47_hostkv_novis`** (Host KV) | `24.5 s` | **`2,569 t/s`** (`46.8 s`) | **`107.6`** / **`109.6 t/s`** (`630` tok) | **`50.5%`** | **8/8 PASS** | `11,262 MiB` / `5.00 GiB` |

- **Why `kv-resident=host` still wins at 120K:** NemoChonk only has 8 sparse-attention layers (out of 40) with a top-k indexer, so keeping KV on host RAM frees VRAM for hot expert slots (`50.5%` vs `46.3%` hit rate at 120K) at a tiny prefill cost (`-3.2%`, `+1.5 s` over 120K).
- **API & idle-CPU probes (`rb47_novis`):**
  - Streaming underscored tool call (`ask_advisor`): **PASS** (`{"draft": "hello world"}`).
  - Pi compaction (consecutive `assistant` messages): **PASS** (`HTTP 200`, `0.44 s`).
  - `tool_choice: "none"`: **PASS** (0 tool calls emitted).
  - `response_format` `json_schema`: **PASS** (`HTTP 200`, exact `{"city":"Osaka","code":42}`).
  - Idle CPU: **`0.002` cores** (effectively zero).

## 2. Head-to-Head vs NimbleChonk `v1.2.5` & Strata `ncx`

| Metric | **Basalt-Ada `v0.12.0-ada.2`** (MXFP4, w/ SSD spill) | **NimbleChonk `v1.2.5`** (MXFP4, `gdp_nvfp4=false`) | **Strata `ncx` `90a1ee765`** (`IQ3_S`) |
|---|---:|---:|---:|
| Load time | **`17.0–24.8 s`** | `86–116 s` | `54.5–56.5 s` |
| 18K / 120K prefill | **`2,483–2,651` / `2,569–2,654 t/s`** | `1,722–1,886` / `2,109 t/s` | `~2,032 t/s` (`8.88 s` TTFT) |
| GPU-borrowed vision encode (`1288×728`) | **`1.04–1.49 s`** *(forces `3.1–3.5 GiB` SSD spill)* | `5.21 s` (`PR #13`, `0` SSD; `0 s` cached) | `2.17 s` |
| 4-prompt mean decode | **`104.3–108.0 t/s`** *(text-only)* / `75.0–77.5` *(w/ vision)* | **`91.84 t/s`** (`0` SSD, w/ vision) | `79.02 t/s` |
| 120K–122K decode (8/8 recall) | **`104.5–107.6 t/s`** *(text-only, 0 SSD)* | **`87.09 t/s`** (`0` SSD) | `70–73 t/s` (`116K`) |
| Warm Math / Code / Text median | **`131.6 / 114.3 / 113.2 t/s`** *(rb47 hostkv)* | **`114.6 / 108.2 / 111.2 t/s`** | `~79 t/s` |
| Full-vocab KLD vs MXFP4 (`4,088` pos) | **`0.0240` (`93.8%` top-1)** (`int8` & `fp8`) | **`0.007746` (`96.5%`)** | `0.0421` *(`IQ3_S`, top-64 on `4,094` pos)* |

## 3. Full-Vocabulary Teacher-Forced KLD Gate (4,088 positions × 262,144 vocab)

Reference: `/mnt/dev/kld-tmp/nemochonk/ref-nemo-f16.kld` (`llama.cpp` f16 KV on identical MXFP4 weights, 8 chunks × 511 eval positions, base PPL `4.7030`). Scored via Basalt-Ada's built-in `--serve --ppl-base` (`GEN 511 ppl=K ppl_t=3`, `rb=47`, 0 SSD misses).

| Arm | Mean KLD | Median KLD | P99 KLD | Max KLD | Top-1 | PPL (Base `4.7030`) |
|---|---:|---:|---:|---:|---:|---:|
| **`--kv int8`** (`rb=47`) | **`0.023955 ± 0.000868`** | `0.006000` | `0.223218` | `2.001171` | **`93.836%`** (`3,836/4,088`) | `4.7322` (`+0.62%`) |
| **`--kv fp8`** (`rb=47`, default) | **`0.023991 ± 0.000863`** | `0.006057` | `0.205640` | `2.089773` | **`93.787%`** | `4.7182` (`+0.32%`) |

Per-chunk (`--kv int8`): chunk 0 **`0.0033` / `98.83%`**, chunk 1 `0.0182` / `91.98%`, chunk 2 **`0.0338` / `89.43%`**, chunk 3 `0.0172` / `95.50%`, chunk 4 `0.0302` / `91.59%`, chunk 5 **`0.0476` / `91.39%`**, chunk 6 `0.0115` / `98.04%`, chunk 7 `0.0298` / `93.93%`.
- `fp8` vs `int8` KV are tied (`Δ = 0.000036`), proving the elevated tail KLD comes from Basalt-Ada's internal precision / `sm_89` compute path (MXFP8 dense/DeltaProduct/head + INT8/FP8 activations), not the KV cache format.
- Overall mean KLD (`0.0240`) is **7.3× higher than MegaChonk (`0.0033`)**, **3.1× higher than NimbleChonk `--gdp-nvfp4 off` (`0.0077`)**, **1.8× over the `0.013` `q8_0`-KV yardstick**, and **1.75× lower than Strata `IQ3_S` (`0.0420`)**.

## 4. Key Findings

- Basalt-Ada uses **lossless sparse column-major `W_down` ReLU²** (`29/29 layers × 512 experts permuted in 1.26–1.30 s`), **1,740 hot VRAM copy slots**, and **512/512 experts in RAM** at `--resident-budget-gib 47`.
- **Speed leader (text-only):** `107.97 t/s` 4-prompt mean (`131.6–134.6 t/s` warm math), **`107.6 t/s` client (`109.6 t/s` engine) at 120K with 8/8 vault recall**, `2,569–2,654 t/s` prefill, `17.0–24.8 s` load, 4/4 API probes PASS, and `0.002` idle cores.
- **Vision RAM wall on 64 GB:** Turning `--vision dynamic` on raises the RAM floor to `6.7–7.0 GiB` even at `56.3 GiB` free RAM and `--resident-budget-gib 47`, forcing `986–1,131` experts (`3.1–3.5 GiB`) onto SSD and dropping decode to `75.0–77.5 t/s` (while keeping `1.04–1.49 s` vision encode).
- **Quality trade-off:** `0.0240` mean KLD (`93.8%` top-1) on the 4,088-position Rust/docs oracle vs `0.0077` (`96.5%`) for NimbleChonk `--gdp-nvfp4 off` and `0.0033` (`98.1%`) for MegaChonk.
- Archived artifacts: [`kld.jsonl`](kld.jsonl), [`closeout-120k-api-vision.json`](closeout-120k-api-vision.json). Ephemeral raw logs: `/tmp/basalt-ada-rb47-e3smsJ/`, `/tmp/basalt-ada-kld4088-gln4uT/`, `/tmp/basalt-ada-kld-fp8-hGmpin/`, `/tmp/basalt-ada-kld-abl-3POzGs/`, `/tmp/l3ms-run-shootout-wbqftu_t/`.
