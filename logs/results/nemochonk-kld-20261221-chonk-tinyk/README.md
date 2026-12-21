# NemoChonk 95B-A7B (`chonk.cpp` + PR #35314 `mm-small-k`) Quality Gate & Speed Receipt (2026-12-21)

Promoted `ggml-org/llama.cpp` PR #35314 (`36f1f5f94`, `ggml/src/ggml-cuda/mm-small-k.cu`, `mm-small-k.cuh`, `mm.cu`, `tests/test-backend-ops/gemm.cpp`) into `vendor/llama.cpp-chonk` for the served `nemochonk-95b-a7b` profile on RTX 4070 12 GB (`sm_89`) + i5-12600K + 64 GB DDR5.

## 1. Mandatory Quality Gate (`4,088` Positions, 8 Chunks × `n_ctx=1024`)

Reference: `vendor/llama.cpp-master-next/build/bin/llama-perplexity` (`e5d71b589`), f16 KV on the same GGUF (`/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf`, base `/mnt/dev/kld-tmp/nemochonk/ref-nemo-f16.kld`, corpus `logs/results/qwen4-kld-20261209/corpus.txt`, `Mean PPL(base) = 4.703012 ± 0.187959`).

| Arm | Load Mode | Mean KLD (`< 0.013` pass) | Median KLD | Max KLD | Same Top-1 | Mean PPL(Q) | Cor |
|---|---|---|---|---|---|---|---|
| Reference rerun floor (`ref-rerun-floor.log`) | `mmap` (f16 KV) | `0.000000 ± 0.000000` | `0.000000` | `0.000061` | `99.976 ± 0.024%` | `4.703160` | `100.00%` |
| Pinned control (`chonk` `tiny-K OFF`, `kld-off.log`) | `none` (`q8_0` KV) | `0.002740 ± 0.000114` | `0.000675` | `0.303796` | `97.750 ± 0.232%` | `4.707038` | `99.94%` |
| Pinned candidate (`chonk-tinyk`, `kld-on.log`) | `none` (`q8_0` KV) | **`0.002763 ± 0.000109`** | **`0.000619`** | **`0.263418`** | **`98.043 ± 0.217%`** | `4.714946` | `99.94%` |
| Live promoted `vendor/llama.cpp-chonk` (`live-chonk-tinyk-auto.log`) | `auto` (`q8_0` KV) | **`0.002763 ± 0.000109`** | **`0.000619`** | **`0.263418`** | **`98.043 ± 0.217%`** | `4.714946` | `99.94%` |

- **Pass verdict:** KLD delta vs pinned control is `+0.000023` (`0.15σ`), `4.7×` below the `0.013` yardstick; median and max KLD both decreased; top-1 agreement is `98.043%` (`+0.29 pp` vs control, within noise). Pinned (`--load-mode none`) and auto (`--load-mode auto`) outputs are identical to 6 decimal places.

## 2. Controlled Same-Binary A/B/A Speed Benchmark (Live Pinned Recipe)

Binary: `.local/nemochonk-recovery/replay-20261221/chonk-tinyk/build/bin/llama-server` (toggled via `L3MS_DISABLE_TINY_K=1`), live serving flags (`--load-mode none -c 6144 -b 4096 -ub 4096 -fa on -ctk q8_0 -ctv q8_0 --moe-cache-mib 4608 --moe-cache-cpu-share 0.00`, `LLAMA_NEMOCHONK_GDP3=compact`, `LLAMA_NEMOCHONK_MOE_PREFETCH=1`), `MemorySwapMax=0` scope (`swap_peak=0`, `MemAvailable ~ 56.1 GiB`), control drift `< 0.18%`:

| Metric | `off_a` | `on_tinyk` | `off_b` | Control Mean | Delta |
|---|---|---|---|---|---|
| **Steady Decode (`4×384`)** | `49.55 t/s` | **`51.78 t/s`** | `49.46 t/s` | `49.50 t/s` | **`+4.60%`** |
| **Peak Steady Probe** | `51.53 t/s` | **`54.40 t/s`** | `51.61 t/s` | `51.57 t/s` | **`+5.49%`** |
| **Short Decode (`q0..q6`, `6/6` exact)** | `46.8–50.3 t/s` | **`49.9–54.1 t/s`** | `47.0–51.0 t/s` | — | **`+6–8%`** |
| **`pp512` median** | `315.35 t/s` | **`324.61 t/s`** | `315.16 t/s` | `315.26 t/s` | **`+2.97%`** |
| **`pp2048` median** | `769.90 t/s` | **`825.53 t/s`** | `769.87 t/s` | `769.88 t/s` | **`+7.23%`** |
| **`pp4096` median (`4,325` tok)** | `850.76 t/s` | **`919.55 t/s`** | `850.90 t/s` | `850.83 t/s` | **`+8.08%`** |
| **Peak VRAM** | `11,455 MiB` | **`11,441 MiB`** | `11,455 MiB` | `11,455 MiB` | `-14 MiB` |

## 3. Promoted Binary Provenance

- `vendor/llama.cpp-chonk/build/bin/llama-server`: `sha256:6ebf9fa71ad0359eb3e4ea61edb7d982b22903ef37152152be7654f8b903803a`
- `vendor/llama.cpp-chonk/build/bin/libggml-cuda.so.1.3.0`: `sha256:37e29c1b57c2e2b2419aa8b0d7cfd02f240752c6a5976abc7ad910936739ee4a`
- `vendor/llama.cpp-chonk/build/bin/llama-perplexity`: `sha256:2e482baa2a36e5cf03463e65d38f4c4ace35de0b3afb1d389f2a8b572dfdb1d7`
- Pre-promotion backup: `.local/backups/chonk-pre-tinyk-20261221-095618/`
