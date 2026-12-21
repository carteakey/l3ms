> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/NEON-AND-TINY-K.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Follow-up to the December 21 NemoChonk research

RTX 4070 12 GB, native MXFP4_MOE, i5-12600K. Environment in pp4/env. Run paths below are relative to this directory. Harness scripts are under ../performance-20261219/takeover-20261220/upstream-wave. The two engines use different workloads. Compare only within one experiment.

## Longer Strata prefill

Ran replay4.py against the same split-src binary as the 420.63 pp2048 result. Five pp4096 requests per process, chunk 256, ctx 4224, graph off, independent calibrated profile copies. The last three medians were 244.50, 348.47 and 263.51 tok/s for CPU, 25% GPU and CPU. The split routed 88 of 353 cold experts over PCIe. H2D probes measured 24.7, 24.9 and 24.6 GB/s. The controls differed by 7.8% relative to the first, above 5%. See pp4/run.log and per-arm mem, err and out.

## Neon worker

The original Gemini Neon high review session produced neon/w2-blk8-sparse.patch for split-src. It found the AVX2 shuffle lookup already present. The new switch NC_CPU_W2_SPARSE=1 skips zero blocks in the second projection of single-token CPU expert groups. Default off. Built separately with cpu/test.sh. Unit suite passed with sparse enabled, including all 16 masks, the all-zero case and the 768 by 4096 case. The separate cpu/check.cpp raw kernel test compared 19,456 float outputs with identical bytes across synthetic inputs at 0%, 50%, 89% and 100% zeros. For K=4096 and 89% zeros the three-run medians were 185.22 and 150.53 microseconds per operation on core 2, including mask construction. Dense inputs slowed down. Synthetic sparsity is not a measurement of model activations.

## chonk.cpp small-K

Applied the CUDA files from ggml-org/llama.cpp PR 35314 (36f1f5f942ac9783894376c9396b6fae3818331c) to the earlier v1.2.2 pin replay. Upstream tests target the split test tree absent from this base. Added a process switch L3MS_DISABLE_TINY_K=1 and shape logging. Same executable and libraries for both states. Logged K/M pairs 3/1, 3/3 and 1/3 with the kernel enabled. Auto load, batch and microbatch 4096, 4608 MiB cache, CPU share zero, no selective streaming. All requests disabled prompt caching.

The first screen used vanilla/tiny.py with three probes per length after one pp2048 warmup. The first process needed manual termination after its final result due to a cleanup variable collision, corrected before the next run. tiny/report.py verifies zero prompt reuse. Token IDs matched and all measured text outputs agreed. The pp4096 medians were 853.79 on, 762.50 off and 979.65 on. Peak 1019.44. The TG128 medians were 31.86, 35.27 and 37.94. Disk traffic differed greatly. No sustained decode claim. These prompts differ from the historical 4325-token pinned workload.

## Longer checks and memory diagnosis

vanilla/tiny4096.py used the same 4096 input IDs and a single output token with six warmups and six measurements per process. tiny/stable.py verifies no prompt reuse and the expected dispatch markers. Outputs matched. The off/on/off medians were 798.86 / 1034.81 / 941.84 tok/s. Process reads over those measured windows totaled 688.60 / 61.24 / 1.05 MiB. Both enabled passes in the earlier screen also cleared 1000 once warm. Control drift of 17.9% prevents a reliable speedup estimate. See tiny/experiment.patch and followup-hashes for the instrumented port.

The model shards total 49.72 GiB. The historical recipe allocated about 44.6 GiB for host experts. In this session available memory before loading was typically 35 to 41 GiB. The harness explicitly chose -lm auto. The serving wrapper would also select auto below 50000 MiB. Auto does not guarantee any pinning. This driver's CUDA registration test rejected a read-only mapping. Directly allocated pinned buffers are a separate path.

ram.log captures the final chonk control during load and early inference. The same process showed 232644 KiB of swap while read_bytes rose from 45818458112 to 50534543360. Swap was zram only. During the same window the two GGUF shards had about 34 GiB resident at the last sample. At one snapshot 228 Ardia processes collectively had 8581 MiB of proportional anonymous memory and 26251 MiB of proportional swap. Compressed zram data consumes physical RAM, so those logical swap bytes cannot be added to physical RSS. No unrelated processes were stopped.

neon-dec.py ran the single binary in a temporary systemd user scope with MemorySwapMax=0. NC_CPU_W2_SPARSE off/on/off, 6 warmups and 6 probes per arm. All scopes reported peak swap zero. Mean decode and total timed reads were 38.04 / 4.508 GiB, 43.00 / 2.949 GiB and 42.78 / 2.308 GiB. No substantial gain against the second control. Both on and off changed long greedy outputs versus the first control. All short answers passed. No promotion. See cpu/dec.log and cpu/results.py.

The final chonk.cpp run used vanilla/noswap.py in its own MemorySwapMax=0 scope with small-K enabled. The 100 ms samples recorded zero VmSwap and zero scope swap throughout. No sampled GGUF descriptor had O_DIRECT set (fds.log). The last six pp4096 requests read 648.68 MiB total, median 977.22 tok/s. Request 8 read 624.07 MiB at 548.11 tok/s, request 11 read zero at 1063.19 tok/s. File-backed page eviction remains possible when swap is zero. Process I/O counters include all files. They cannot attribute each byte to an individual tensor.

Preserved the tested CUDA build in tiny/experiment/bin and restored the prior replay build from tiny/control. The benchmark scripts in tiny/experiment record the commands as run. To reproduce, apply tiny/experiment.patch to the pin replay and rebuild before using the original harness paths. A fresh rebuild after reversing the patch changed the CUDA library hash, so the exact saved control binaries were restored and verified against hashes. Neither engine was promoted. The router was restored. No permanent swap policy changed.

Next measure after reclaiming unrelated session memory with the owner's approval, then require near-zero process reads on sustained decode before ranking kernel changes. If memory remains constrained, test an allocated staging buffer separately. It can improve transfer speed but cannot make a larger working set resident. Keep the 12 GiB runtime floor and require teacher-forced reference, floor and candidate comparisons.
