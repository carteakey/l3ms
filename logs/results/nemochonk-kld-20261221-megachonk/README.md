# NemoChonk 95B-A7B (`MegaChonk`, `carteakey/megachonk @ fc700c9`) Quality Gate & Speed Receipt (2026-12-21)

Promoted **`MegaChonk`** ([`carteakey/megachonk`](https://github.com/carteakey/megachonk), branch `megachonk-ada`, commit `fc700c9`) into `vendor/llama.cpp-chonk` for the served `nemochonk-95b-a7b` (aliases: `nemochonk`, `nemochonk-chonk`, `megachonk`) profile on RTX 4070 12 GB (`sm_89`) + i5-12600K + 64 GB DDR5.

## Stack Composition (`V3sr/chonk.cpp v1.2.2` + 9 commits)

1. `84fd4d9` — `ggml-org/llama.cpp#35314` (`mm-small-k` GEMM kernel)
2. `6f09473` — `ggml-org/llama.cpp#34768` (few-row MMQ for MXFP4)
3. `b12a551` — `ggml-org/llama.cpp#33995` (FA MMA indexed-bias Q-head grouping)
4. `3b1e97c` — `ggml-org/llama.cpp#34667` (`rms_norm_f32` `__launch_bounds__`)
5. `25866bb` — `ggml-org/llama.cpp#35206` (NemoChonk recurrent-state rollback)
6. `254eb27` — `ggml-org/llama.cpp#35356` (`mmproj` VRAM accounting in `--moe-cache-fit`)
7. `f9be6af` — RAM-safe partial `CUDA_Host` MoE layer pinning (`LLAMA_MOE_PIN_RESERVE_MIB`, `LLAMA_MOE_PIN_LAYERS`, `LLAMA_MOE_PIN_ORDER`) + split-group in-graph cache
8. `57b0f20` — `ggml-org/llama.cpp#35301` (startup MoE cache warmup)
9. `b6efdac` — `LLAMA_MOE_CACHE_BORROW=1` override on split `--cpu-moe` graphs (`need/4` borrow margin, `19+9` layer split = `2,075` slots) + skip spurious `sched_graph_realloc` wipes (relying on `borrow_prepare()`'s `(buffer, data, buf_size)` guard)

## 1. Mandatory Quality Gate (`4,088` Positions, 8 Chunks × `n_ctx=1024`)

Reference: `vendor/llama.cpp-master-next/build/bin/llama-perplexity` (`e5d71b589`), f16 KV on `/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf` (base `/mnt/dev/kld-tmp/nemochonk/ref-nemo-f16.kld`, corpus `logs/results/qwen4-kld-20261209/corpus.txt`, `Mean PPL(base) = 4.703012 ± 0.187959`, rerun floor `99.976 ± 0.024%` top-1 / `0.000000` KLD).

| Arm | Mode | Mean KLD (`< 0.013` pass) | Median KLD | Max KLD | Same Top-1 | Mean PPL(Q) | Cor |
|---|---|---|---|---|---|---|---|
| Reference rerun floor | `mmap` (f16 KV) | `0.000000 ± 0.000000` | `0.000000` | `0.000061` | `99.976 ± 0.024%` | `4.703160` | `100.00%` |
| Prior live (`chonk + #35314`) | `none` (`q8_0` KV) | `0.002763 ± 0.000109` | `0.000619` | `0.263418` | `98.043 ± 0.217%` | `4.714946` | `99.94%` |
| **MegaChonk full-pin (`kld-megachonk-full-pin.log`)** | `none` (`q8_0` KV, `BORROW=1`, `PREFILL_STREAM=1`, `WARMUP=1`) | **`0.002763 ± 0.000109`** | **`0.000619`** | **`0.263418`** | **`98.043 ± 0.217%`** | **`4.714946`** | **`99.94%`** |
| **MegaChonk partial-pin `16/28` (`kld-megachonk-partial-pin16.log`)** | `auto` (`16` CUDA_Host + `12` mmap, `RESERVE=6144`, `DIRECT_IO=0`) | **`0.002763 ± 0.000109`** | **`0.000619`** | **`0.263418`** | **`98.043 ± 0.217%`** | **`4.714946`** | **`99.94%`** |

- **Pass verdict:** Both full-pin and split-group partial-pin `16/28` match the prior live control to **6 decimal places** (`0.002763` KLD, `4.7×` below the `0.013` yardstick; `98.043%` top-1 agreement).

## 2. Clean-RAM Benchmark (`MemAvailable >= 54 GiB`, `ardia=0`, `MemorySwapMax=0`, `swap_peak=0`)

| Metric | Prior Live (`chonk + #35314`) | **MegaChonk Full-Pin (`m4608_19_9`)** | **MegaChonk Partial-Pin (`16/28` pinned)** |
|---|---|---|---|
| Startup time | `39.2 s` | **`27.8 s` (`-29%`)** | **`19.3 s`** |
| MoE cache slots (`ub<=8` hit %) | `2,076` (`1,445+631`, `78.42%`) | **`2,075` (`1,444+631`, `77.77%`, `15` fills)** | `2,035` (`813+610+612`, `75.87%`) |
| Short decode (`q0..q6`, `6/6` exact) | `48.9–54.0 t/s` | **`49.6–54.3 t/s`** | `15.8–36.2 t/s` (cold -> warm) |
| Steady decode (`4×384`) | `51.83 t/s` (peak `54.49`) | **`51.59 t/s`** (peak **`54.41`**) | **`39.28 t/s`** (peak **`43.03`**) |
| `pp512` median | `325.0 t/s` | **`328.3 t/s` (`+1.0%`)** | `278.6 t/s` |
| `pp2048` median | `826.1 t/s` | **`1,029.4 t/s` (`+24.6%`, peak `1,044`)** | `731.8 t/s` |
| `pp4096` median (`4,325` tok) | `918.2 t/s` | **`1,209.8 t/s` (`+31.8%`, peak `1,210`)** | `827.3 t/s` |
| Peak VRAM | `11,703 MiB` | `11,777 MiB` | `11,655 MiB` |
| Min free RAM | `7,914 MiB` | `5,594 MiB` | **`26,495 MiB`** |

## 3. Promoted Binary Provenance

- Repo: `https://github.com/carteakey/megachonk` @ `megachonk-ada` (`fc700c9`)
- `vendor/llama.cpp-chonk/build/bin/llama-server`: `sha256:6ebf9fa71ad0359eb3e4ea61edb7d982b22903ef37152152be7654f8b903803a`
- `vendor/llama.cpp-chonk/build/bin/libggml-cuda.so.1.3.0`: `sha256:d4e4628c4254b85522a851cb2c3bb6c57665c4e600e63324b86e40687b2f7894`
- `vendor/llama.cpp-chonk/build/bin/libllama.so.1.2.0`: `sha256:45ff717347d6c1e48c475d8e96253023ed44c671bf0d5132ce7077ea6b07efb9`
- `vendor/llama.cpp-chonk/build/bin/llama-perplexity`: `sha256:2e482baa2a36e5cf03463e65d38f4c4ace35de0b3afb1d389f2a8b572dfdb1d7`
- Pre-promotion backup: `.local/backups/llama.cpp-chonk-pre-megachonk-20261221-*/`
