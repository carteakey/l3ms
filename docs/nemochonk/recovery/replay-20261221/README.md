> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Native MXFP4 upstream replay, 2026-12-21

The control remains OMNI-V4. Use AtomicChat MXFP4_MOE on sm_89. All changes are isolated from serving.

## Strata

Apply replay.patch from the directory containing engine/ on Niko1221/Strata v0.2.36 (498e83443241ed51e7054ce5c89dcd90406aa10f). This builds the GGUF engine from source. The packaged NCX engine requires a different model format. The two original inputs are omni.patch against 545158e5 and upstream-wave/split/nc-pcie-frac-split.patch.

Keep upstream graph exclusions, WY thresholds, tensor-core capability checks and MTP rollback. Merge device routing, raw mmap conversion and VRAM trim. Pass the GPU context to the promotion update. Initialize the prefill split next to the options copy so the graph exclusions remain intact. NC_REPORT_SPLIT=1 logs the first nontrivial routing decision.

Build with cmake -G Ninja -S engine/src/nemochonk -B build -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_BUILD_TYPE=Release then cmake --build build -j4 --target strata-nemochonk nc_unit_test. See build.log and unit.log. git apply --check passed on the clean tag tree.

## chonk.cpp

Reconstructed v1.2.2 from 80ca635e and all three release patches. The reverse check of champion.patch against the release passes for 21 files. The remaining three hunks in reverse/src/*.rej overlap newer logic. llama-graph.cpp:2628 keeps the original callback order for NemoChonk. llama-moe-cache.cpp:1128 accepts the legacy flag and prioritizes the generalized flag. Line 3819 keeps the in-graph check and adds selective staging. Retain release code in all three places. This does not transfer the later llama.cpp base e5d71b5 or reproduce pinned host memory.

The experiment uses the release binary. LLAMA_MOE_PREFILL_STREAM and LLAMA_MOE_PREFILL_STREAM_SELECTIVE must both be enabled to reach LOOKAHEAD (llama-moe-cache.cpp:1141). Check MOE_CACHE_STATS. SPLIT_JOIN runs in the same screening arm.

## Measurements

The isolated replay_bracket.py lowers only the initial MemAvailable requirement from 32 to 28 GiB. Use upstream-wave/replay-dec.py and replay-pp.py. Both decode runs stayed above 27 GiB. Six warmups then six probes with 384 requested tokens, independent copies of the same profile, no MTP, chunk 128, 10 CPU threads. Both got 7/7 short answers. Greedy text differed on the longer prompts. No teacher-forced quality claim.

| Build | Mean decode | Median | Disk reads during probes |
|---|---:|---:|---:|
| Replay | 40.12 | 39.79 | 4.96 GiB |
| OMNI-V4 control | 41.38 | 41.35 | 1.96 GiB |

A low-priority build on the efficiency cores overlapped the end of the control. Neither the disk conditions nor that overlap justify ranking small differences. The build was paused before measuring prefill.

pp2048, chunk 256, five requests per process. Medians of the last three were 262.64 CPU, 351.28 split and 231.64 CPU. The first split routed 88 of 353 misses to the GPU. The controls drifted 11.8%, above the 5% limit. Repeat under stable residency before drawing conclusions. Full-process reads were 32.64, 15.90 and 12.99 GiB respectively.

The Vibe notes are chonk-review.md and strata-review.md. Limit the Strata port to the tested one-GPU, one-load path. Before wider use check tensor bounds, unload/reload state, staging errors, slot lifetime and grouped raw parity. Test eviction of dense tensors alone because promoted experts can return to CPU service.

## Additional chonk port

The Vibe audit found two differences outside the rejected hunks, inherited from the newer llama.cpp base. chonk-pin.patch moves registration ahead of init_dev and permits registered mmap weights in supports_in_graph. A diagnostic reports registered tensors and the eligible token count. Keep v1.2.2 rollback on borrow failure. Borrow is disabled in this recipe.

The release streaming screen (stock.log) gave 88.95, 111.89 and 255.84 tok/s on 1776-token prompts. Counters show three selective batches, lookahead on, 8315 prestage hits and zero fallbacks. This short arm did not measure sustained decode.

The source build (chonk-build.log, hashes) used Release, GGML_CUDA=ON, architecture 89, LLAMA_BUILD_WEBUI=OFF, LLAMA_BUILD_TESTS=OFF. vanilla/replay.py chonk-auto-manual-ported uses -lm auto, 4096 batch and microbatch, 4608 MiB cache, CPU share zero, streaming off. Prompt rates 90.45, 252.50, 370.49. Six warmups then six 384-token probes averaged 23.65 tok/s with 4.34 GiB read versus the prior release 29.89 with 41.78 MiB. Both new chonk screens returned 42 with extra text despite the number-only instruction. No promotion.

The diagnostic in vanilla/chonk-auto-manual-ported/engine.log reported registered=0/56 max_in_graph=0. Linux defaults registration off in ggml-cuda.cu. With GGML_CUDA_REGISTER_HOST=1, test-register.py called the actual built CUDA backend on a private read-only mapping of the first MiB of the same GGUF. CUDA rejected registration as unsupported on NVIDIA open module 620.85.02 (register.log). Do not extrapolate to allocated pinned buffers. Next compare a bounded pinned staging buffer to the same mmap baseline with matched disk reads. Keep serving unchanged until replicated timings and teacher-forced top-1/KLD with a reference repeat pass.
