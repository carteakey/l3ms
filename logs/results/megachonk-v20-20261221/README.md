# MegaChonk v2.0 Quality & 128K Shootout Receipt (2026-12-21)

- **Engine:** `carteakey/megachonk` @ `megachonk-v20-ada` (`b6a31fc`, tag `v2.0.0-ada`)
- **Base:** `V3sr/chonk.cpp v2.0.0` (`2f2ac13` on `ggml-org/llama.cpp 80ca635e`) + `ggml-org/llama.cpp#35176` (`V3sr/chonk.cpp#14`) + B1-fixed RAM-safe partial `CUDA_Host` MoE pinning (`V3sr/chonk.cpp#15`) + mixed-group `PREFILL_STREAM=1` + `V3sr/chonk.cpp#13` `--mmproj-on-demand` (with `#35356` fit fix `18bb55f`) + CUDA cherry-picks `#35314/#33995/#34667/#35356/#35301`.
- **Model:** `/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf`
- **Vision projector:** `/home/kchauhan/models/AtomicChat/mmproj-NemoChonk-Nano-95B-A7B-Preview-BF16.gguf` (`3.14 GiB`)
- **Hardware / Hygiene:** RTX 4070 12 GB (`sm_89`), i5-12600K (`performance` governor), 64 GB DDR5 (`MemAvailable >= 50 GiB`, `ardia == 0`, `systemd-run --user --scope -p MemorySwapMax=0`, `swap_peak=0`).

## 1. Mandatory 4,088-Position KLD Gate (vs `llama.cpp` f16 KV reference `/mnt/dev/kld-tmp/nemochonk/ref-nemo-f16.kld`)

| Arm | Load mode / pinning | Mean PPL(Q) | Mean KLD | Max KLD | Median KLD | Same top-1 | Pass (`< 0.013`) |
|---|---|---:|---:|---:|---:|---:|---|
| `stock-v20-sparse` (`V3sr/chonk.cpp#14`) | `--load-mode none` | `4.715800` | `0.002872 ± 0.000112` | `0.264102` | `0.000637` | `97.896 ± 0.224%` | PASS |
| **`kld-mcv2-full`** | `--load-mode none` (`28/28`) | **`4.714946`** | **`0.002763 ± 0.000109`** | **`0.263418`** | **`0.000619`** | **`98.043 ± 0.217%`** | **PASS** |
| **`kld-mcv2-partial24`** | `--load-mode auto` (`24/28`, B1-fixed) | **`4.714946`** | **`0.002763 ± 0.000109`** | **`0.263418`** | **`0.000619`** | **`98.043 ± 0.217%`** | **PASS** |

MegaChonk v2.0 matches `0.002763` / `98.043%` identically across full-pin and B1-fixed partial-pin to 6 decimal places, beating stock `v2.0.0` (`0.002872` / `97.896%`) thanks to `#35314` (`mm-small-k`).

## 2. 128K Shootout & Vision On-Demand Verification (`shootout.log`, `vision-ondemand-fixed.log`)

| Arm | Context / `-ub` | Startup | `pp4096` | `pp16k` | Steady decode | Peak VRAM | Min free RAM | Swap | Notes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **`mcv2_128k_ub2048_nodraft`** (`BORROW=0`, `-fitt 512`) | `131,072` / `2048` | `29.33 s` | **`671.8 t/s`** | **`791.5 t/s`** | **`42.33 t/s`** (`44.25` peak) | `11,605 MiB` | `5,534 MiB` | `0` | **Promoted** (with `MIN_MIB=55000` auto-pin for `>= 6 GiB` free RAM) |
| `mcv2_128k_ub2048_ngram` (`--spec-type ngram-mod --spec-rs-seq-max 31`) | `131,072` / `2048` | `28.84 s` | `661.1 t/s` | `778.6 t/s` | `35.55 t/s` (`code_warm=55.34`) | `11,651 MiB` | `6,724 MiB` | `0` | Not promoted (`937 MiB` RS-seq table hurts fresh decode) |
| `mcv2_128k_ub2048_mtp_ngram` (`mtp-Q3Kout-Q2Kexp.gguf`) | `131,072` / `2048` | `30.97 s` | OOM | — | OOM | `11,897 MiB` | `3,270 MiB` | `0` | Rejected on 12 GB (`1.80 GiB` MTP + RS table starves MoE cache) |
| `mcv2_16k_ub2048_mtp_ngram` | `16,384` / `2048` | `33.52 s` | OOM | — | OOM | `11,897 MiB` | `4,906 MiB` | `0` | Rejected on 12 GB |
| `mcv2_128k_vision_ondemand` (pre-fit-fix, `171` slots) | `131,072` / `2048` | `31.42 s` | `1.56 s` / 512px PNG | — | `24.33 t/s` | `8,421 MiB` | `7,349 MiB` | `0` | Exposed `#35356` reserving `3,219 MiB` unnecessarily |
| **`mcv2_128k_vision_ondemand` (post-fix `18bb55f`, `-fitt 768`, `1,101` slots)** | `131,072` / `2048` | `36.67 s` | **`2.18 s`** / 512px PNG | — | **`39.55 t/s`** | `11,383 MiB` | `7,522 MiB` | `0` | **Promoted** (`24/28` pinned, `1,101` MoE slots, `700 MiB` free VRAM) |
