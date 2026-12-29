# NemoChonk vision on the RTX 4070, December 26

## What changed upstream

- The deployed MXFP4 engine is MegaChonk v2.1.0 at `aab16ac`. [chonk.cpp v2.4.2](https://github.com/V3sr/chonk.cpp/releases/tag/v2.4.2) was the latest release checked. The local `ab5cbf0` trial read 116K at 1,030 tok/s on both versions and found all eight facts. No text upgrade is justified by those runs. The GPU image option already exists in v2.1.0.
- [Twelve subsequent commits](https://github.com/V3sr/chonk.cpp/compare/v2.4.2...1fba03fb4e30928959f890794f640cf8abe854c5) include a [new llama.cpp base](https://github.com/V3sr/chonk.cpp/pull/22) and [HostTier changes](https://github.com/V3sr/chonk.cpp/pull/25) for models spilling out of RAM. The latter do not target the fully pinned profile. Keep the local parser, streaming prefill and pinning changes. The [trimmed draft vocabulary](https://github.com/ggml-org/llama.cpp/pull/35744) requires a matching MTP draft. [Cache fitting retries](https://github.com/ggml-org/llama.cpp/pull/35961) address a different failure during startup.
- Daily IQ3_S vision uses [Strata 0.2.44](https://github.com/Niko1221/Strata/releases/tag/v0.2.44) plus local patches including [10758](https://github.com/Niko1221/Strata/pull/10758), [10932](https://github.com/Niko1221/Strata/pull/10932) and [11638](https://github.com/Niko1221/Strata/pull/11638). All three were open at review. [11742](https://github.com/Niko1221/Strata/pull/11742) targets concurrent text requests. This test used one slot.

## IQ3_S

Ported only the missing parts of [11861](https://github.com/Niko1221/Strata/pull/11861) onto `3f4f6c064`. The [patch](ncx-11861.patch) keeps the borrowed GPU encoder, existing cache and DMTP-5. It checks STOP between images, restores the borrowed arena, rolls back the image cursor on interruption and releases prefill buffers. Set `NCX_IMG_SUPER=1` to batch image prefill across chunks. Leaving it unset disables that part. The separate test build is `vendor/strata-ncx-11861`, local commit `5a3b8b8c8`.

| Prompt tokens | Live prefill in seconds | Patched, batching off | Patched, batching on | End-to-end seconds, live → on |
|---:|---:|---:|---:|---:|
| 10,343 | 5.80 / 5.79 | 5.76 | 5.20 / 5.23 | 13.86 → 13.44 |
| 19,298 | 10.60 / 10.60 | 10.60 | 9.58 / 9.59 | 17.45 → 16.46 |
| 53,087 | 29.26 / 29.22 | 29.28 | 26.77 / 26.80 | 34.94 → 32.60 |

Times in the last column are two-run means. Order was live, on, off, on, live. First image cold, then same image from the embedding cache with new prompts. Each arm passed four screenshot questions and five image, tool and text checks. Recorded answer prefixes and completion counts matched for the four questions. One short follow-up took 8.47 s versus 5.43 s on the other candidate and 5.53–5.54 s live. Both enabled runs improved long-prompt prefill with the same 128 MiB minimum free VRAM.

[Cancellation](stop.txt) stopped a three-image request after one encode and interrupted a 22,198-token batch. Both times the next eight greedy tokens matched the initial control. [Text quality](parity.txt) used 4,094 positions, with identical output file hashes on live, candidate and live rerun. The top-64 KLD of 0.042001 and top-token agreement of 92.97% are against a different quant (MXFP4 F16 KV). This verifies text parity with served IQ3_S. It does not measure image logits or establish a full-vocabulary gate.

## MXFP4

Only the vision profile was tested. Same live v2.1.0 binary, CPU expert split off, 128K context and 21 of 28 layers pinned for every test. The machine had about 54,000 MiB available with the shared router stopped, below the 55,640 MiB full vision start threshold. Production RAM checks were unchanged.

At the same 1,024 MiB fit target, the fixed screenshot probe took 49.5 s on CPU and 9.3 / 9.2 s on GPU. A tool-returned image took 47.0 s and 6.9 / 6.8 s respectively. These include answer generation. The CPU and GPU answers differed in length. Each arm passed three consecutive screenshot requests followed by five checks. GPU free memory bottomed at 452 MiB in both runs, then 202 MiB under the combined three-image test.

### Candidate for the original three-image failure

| v2.1.0, 21 pins | CPU, 512 MiB fit target | GPU on demand, 1,536 MiB fit target |
|---|---:|---:|
| 1288×728 screenshot, end to end | 48.6 s | 9.4 s |
| Screenshot returned by a tool | 46.6 s | 6.9 s |
| Three consecutive independent screenshots, median | 56.62 s | 18.12 s |
| Text after images, generation | 34.5 tok/s | 33.0 tok/s |
| Minimum free VRAM, short suite | 472 MiB | 966 MiB |

Both arms passed all eight checks. Use the [MXFP4 candidate patch](mx-vision.patch) for further testing. It keeps v2.1.0 and changes only the image profile. Increasing the reserve leaves fewer expert slots. The 4.3% text generation reduction in this pair exceeds the normal 3% regression threshold. Do not switch the default on this evidence.

The December 23 failure involved 72,628 tokens and three images in one request. The synthetic replacement used a CI dashboard and two larger screenshots in one 81,590-token prompt. It passed on both GPU fit targets and the Strata candidate. All three read the dashboard correctly, then answered a separate image request. This verifies that the three images were processed, not the accuracy of every image in that prompt. At 1,536 MiB the MXFP4 minimum free VRAM rose to 710 MiB from 202 MiB at 1,024. Strata reached 112 MiB. Only one stress request per candidate was tested. Full 28-layer pinning, the original private conversation and sustained 128K operation remain unverified.

### Reproduction and rollback

[Measurements](metrics.jsonl) include every arm. The JSONL files for each run contain answer excerpts and usage. The matching environment files capture hardware and power state. Keep outputs separate from the recorded files. From the serving checkout, use a new output directory and the private router in [run.py](run.py) under the GPU slot with the shared router down. The inputs include local screenshot fixtures, model packs and launcher paths on Yeti. Use a fresh copy of this evidence directory for the verification scripts.

- Build the separate Strata tree from 3f4f6c064 with the patch above, CMake source `engine/src/nemochonk`, Ninja Release, CUDA architecture 89, target `ncx`. Link `build-ada/strata-nemochonk` to `ncx`. The [candidate config](strata-nemochonk-iq3s-vision.json) is separate from the live engine.
- Run groups in order with `run.py GROUP ARM...`. The iq group used `live1 super1 patched super2 live2`. The mx group used `mxgpu1 mxcpu mxgpu2`. The stress group used `mxgpu-stress super-stress`. The wide group used `mxgpu-wide-stress mxgpu-wide mxstock`. Save stdout as GROUP.jsonl. [extract.py](extract.py) reads the per-arm logs and checks minima, pin counts, PCIe and pass counts. The raw logs remain local.
- [verify.sh](verify.sh) uses the engine protocol in [stop.py](stop.py) plus the existing ncx golden harness. Use the same GPU slot and the local reference files. The text quality test does not exercise the new image path.
- No production change. Rollback for a future trial is the original `strata-ncx-0244` config and MXFP4 `--no-mmproj-offload -fitt 512`. The test-only pin limit must stay out of serving.
