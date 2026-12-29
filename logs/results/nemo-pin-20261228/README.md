# MXFP4 at 28 pinned layers and Pixtral encoder tests, December 28

## Text quality

The split passes the text gate. The [paired screenshot test](../nemo-tools-20261228/README.md) recorded 36.65 to 53.91 tok/s with half the expert misses assigned to the CPU. The [cache counters](cache.jsonl) from teacher forcing show why the smaller GPU cache still works well. Transferring fewer experts more than offsets the lower cache hit rate in that workload. The CPU processed 637,492 misses. The configured share is a scheduling target.

| Arm | Cache MiB | Hit rate | Host to GPU MiB/token | Top-1 agreement | Accuracy | Clipped KLD |
|---|---:|---:|---:|---:|---:|---:|
| F16 KV rerun | 2,719 | 53.67% | 413.49 | 97.99% | 67.64% | 0.002756 |
| Stock Q8 KV | 3,743 | 60.22% | 355.05 | 97.53% | 67.88% | 0.003020 |
| Smaller cache, Q8 KV | 2,719 | 53.67% | 413.52 | 97.53% | 67.88% | 0.003020 |
| Smaller cache and 50% split | 2,719 | 51.60% | 183.97 | 97.90% | 67.71% | 0.003264 |

[Raw quality results](kld.jsonl) use the frozen MXFP4 llama.cpp F16 reference and 4,088 matching positions from eight chunks, with a one-token microbatch. All four processes had 28 mappings of 1,632 MiB. Cache sizes match the deployed and staged vision launch logs. This isolates text inference without loading a projector. The baseline accuracy was 67.86% with a binomial standard error of 0.73 percentage points. Divergence is below the 0.013 yardstick. It is approximate because saved log probabilities use 16-bit bins and the comparison excludes zero reference bins. Only the stock row identifies a served profile in the TUI.

## Pixtral patch merger

[build.py](build.py) gives the dummy kernel view in Pixtral's patch merger contiguous strides, as the DeepSeek4V encoder does in the same source tree. This removes the CUDA IM2COL fallback. The replacement library was loaded only by the isolated encoder test. Both on-demand GPU builds and the resident GPU control returned identical SHA-256 hashes on all three fixtures. The speedup is small enough to carry at the next engine refresh instead of rebuilding production just for this.

| Image | Tokens | GPU on demand | Patched | Resident GPU | GPU without flash attention | CPU |
|---|---:|---:|---:|---:|---:|---:|
| Dashboard | 1,221 | 749 ms | 738 ms | 588 ms | 1,060 ms | 39.74 s |
| Chat | 1,735 | 1,128 ms | 1,113 ms | 959 ms | 1,847 ms | 66.07 s |
| Neon | 434 | 301 ms | 297 ms | 155 ms | 359 ms | 11.06 s |

[Embedding metrics](embeddings.jsonl) use an isolated BF16 projector and vocabulary-only text model. Timings exclude image preprocessing and language generation. GPU medians exclude the first call per image. The original and patch each have two starts in A/B/B/A order with four warm calls per image per start. Other GPU controls have one start. CPU has one call per image. Resident weights alone take about 3,219 MiB. These isolated numbers cannot demonstrate that a resident projector fits alongside the production model.

CPU and on-demand GPU embeddings differ. Flattened cosine similarities in table order were 0.949, 0.961 and 0.983. Turning flash attention off moved those to 0.979, 0.986 and 0.990 but slowed all three images. This partially explains the differences. Cosine similarity alone cannot establish which outputs are more accurate. Keep serving unchanged pending a matched CPU/GPU task comparison across small text, numbers and varied images. Rollback for the test library is simply omitting its directory from the loader path.

## Repeat locally

Use the serving checkout with MegaChonk `aab16ac`, its existing Ninja build and local fixtures. The isolated library build writes into a new directory. Each GPU command requires a free slot and the performance governor. The quality harness needs at least 55,640 MiB available before each model start and about 8 GiB of disk for logits. It prints the scratch path for resuming complete arms.

```bash
D=logs/results/nemo-pin-20261228
python3 "$D/build.py" "$D/lib"
maintenance/gpu-slot.sh status
maintenance/cpu-power-state.sh check
maintenance/gpu-slot.sh run --router-down --who pin28 --why 'Text quality' -- \
  env OPENBLAS_NUM_THREADS=1 python3 "$D/quality.py" .local/pin28-repeat > .local/pin28-repeat.jsonl
maintenance/gpu-slot.sh status
maintenance/cpu-power-state.sh check
maintenance/gpu-slot.sh run --router-down --who pin28 --why 'Compare image encoders' -- \
  bash "$D/encode.sh" .local/embed-repeat
OPENBLAS_NUM_THREADS=1 python3 "$D/compare.py" .local/embed-repeat
```
