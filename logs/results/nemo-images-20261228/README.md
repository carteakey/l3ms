# NemoChonk IQ3_S on the RTX 4070, December 28

## Screenshot size

For the two tested screenshots, limiting the longer side to 980 pixels preserved every requested field and saved 1.0 to 2.6 seconds. Keep the original for dense pages and small text until more varied images have been checked. This is a client input experiment. The serving profiles still use the default 1,540-pixel limit.

| Build and screenshot | Default prompt tokens | 980 px tokens | Default total | 980 px total |
|---|---:|---:|---:|---:|
| Daily, build dashboard | 1,268 | 766 | 4.812 s | 3.785 s |
| Daily, chat | 1,783 | 767 | 7.295 s | 4.894 s |
| PR 11861, build dashboard | 1,268 | 766 | 4.789 s | 3.780 s |
| PR 11861, chat | 1,783 | 767 | 7.377 s | 4.729 s |

[Answers](strata.jsonl) include one request per cell. Each build first saw a text-and-colour card and a neon scene. The daily build saw the default screenshot first and the [staged build](../nemo-vision-20261226/README.md) saw the smaller version first. Times include client preprocessing, request handling and generation. Output lengths vary. This sample does not establish a general latency guarantee.

Manual review confirmed the job number, failed job, duration, both HTTP codes and exact test name. Both builds also read the model ID, temperature, max tokens, generation rate, elapsed time and thought line count correctly. Both said “circular” where the literal checker looked for “circle”. This is a wording difference. Neither small control image was resized.

These are Strata IQ3_S measurements. The [MegaChonk MXFP4 CPU/GPU projector comparison](../nemo-pin-20261228/README.md) remains open because the MXFP4 weights were unavailable. No settings were promoted.

## RTX 4070 prefill tuning

Keep the 4,096-token default. Strata 0.2.44 selects a shared Ada table and a base size of 1,024 on this 12 GB card. Prompt processing temporarily borrows memory from the expert pool. We changed only `NCX_PP_CHUNK` to 6,144 on the middle start. [Engine logs](pool.txt) confirm the effective chunk sizes and 24.7 GB/s host link on each run.

| Chunk | 18,058 tokens, first token (s) | 43,763 tokens, first token (s) | Short decode (tok/s) | Lowest free VRAM (MiB) |
|---|---|---:|---:|---:|
| 4,096 | 9.430 / 9.407 | 22.454 | 88.23 | 125 |
| 6,144 | 9.357 / 9.393 | 22.453 | 87.41 | 123 |
| 4,096 | 9.269 / 9.384 | 22.388 | 88.08 | 125 |

The larger chunk borrowed 2.79 GiB instead of 2.32 GiB on the long request and evicted 1,304 experts instead of 1,093. Its time to first token fell inside the variation between the two controls. All nine requests recalled Copperfin. [Raw measurements](blocks.jsonl) include six warmups followed by four 128-token decode probes on each fresh start. The table reports mean decode over those four probes. Serving remains unchanged. The private override disappears when the test router exits.

## Reproduction

Run [strata.py](strata.py) in the serving checkout with both local engine builds and a fresh output directory per command. The local PNG fixtures are the [December 21 card](../nemochonk-vision-128k-20261221/README.md) and [December 24 dashboard](../nemochonk-iq3s-vision-20261224/README.md). Their SHA-256 values are `77ac2be06b1becba2959c8455539bbf742ba60fc789da1c7e34403ba6f0fab27` and `b0837411b47a677280fd6ea5cee354eddb9381d4b1d3b281dd9be10c20599fc3`. The chat and neon images are in the repo.

```bash
D=logs/results/nemo-images-20261228
maintenance/gpu-slot.sh status
maintenance/cpu-power-state.sh check
maintenance/gpu-slot.sh run --router-down --who iq3 --why 'Image detail' -- \
  python3 "$D/strata.py" .local/iq3-size daily super > .local/iq3-size.jsonl
maintenance/gpu-slot.sh status
maintenance/cpu-power-state.sh check
maintenance/gpu-slot.sh run --router-down --who iq3 --why 'Prefill comparison' -- \
  python3 "$D/strata.py" .local/iq3-chunk block1 block2 block3 > .local/iq3-chunk.jsonl
```
