# NemoChonk vision 128K qualification — 2026-12-21

Status: **deployed PASS; main 128K text profile restored and healthy**.

## Candidate

- Profile: `nemochonk-95b-a7b-vision`.
- Engine: `carteakey/megachonk @ 76a83626ab2398bd6254b1deda8966ebfb08fe6c`; no engine, quant, or KV change from the qualified main 128K text profile.
- Shape: `-c 131072 -np 1 -b 4096 -ub 512 --cache-ram 0 -ctk q8_0 -ctv q8_0`.
- Memory policy: forced partial 24/28 CUDA_Host pinning, direct I/O off, 9,444 MiB reserve (6,144 MiB base + 3,300 MiB once for the CPU BF16 mmproj).
- Vision: AtomicChat BF16 mmproj with `--no-mmproj-offload`.
- Sampling: defaults, no greedy-argmax flags, 256-token output budget for final-content checks.

The server log confirms `n_ctx = 131072`, `n_ubatch = 512`, 24/24 requested layers pinned with 4 mmap layers, reserve 9,444 MiB, and the multimodal model loaded.

## Isolated results

| Run | Prompt tokens | Needle position | Image final content | Retrieval final content | Prefill | Decode | Peak VRAM | Min MemAvailable | Scoped swap |
| --- | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 22K | 21,999 | 50.34% | `TEXT: ZEBRA-7241` / `COLOR: red` | `ORBIT-5529` | 302.26 t/s | 36.99 t/s | 11,369 MiB | 10,508 MiB | 0 |
| Near 128K | 129,992 | 98.06% | `TEXT: ZEBRA-7241` / `COLOR: red` | `ORBIT-5529` | 314.26 t/s | 36.08 t/s | 11,357 MiB | 9,210 MiB | 0 |

Startup was 29.53 s for the 22K run and 27.78 s for the near-128K run. Both runs passed every gate: real context allocation, exact image text and color, exact long-context retrieval in final content, peak VRAM below 12,000 MiB, minimum MemAvailable at least 6,144 MiB, zero swap in the isolated systemd scope, and no watchdog kill.

## Live deployed verification

The edited repo YAML was copied to `/home/kchauhan/services/l3ms/llama-swap.yaml`; both SHA-256 hashes are `e85470bf124558dc9c615e4bceb9e128de09468dad667cd0fbf03c795dd66e50`. `llama-swap.service` was restarted and the real router endpoint passed:

| Check | Result |
| --- | --- |
| Deployed command | Journal confirms reserve 9,444 MiB, 24/24 pinned layers, 4 mmap layers, `n_ctx = 131072`, `n_ubatch = 512`, and the BF16 multimodal model loaded. |
| Router health | `<nemochonk-95b-a7b-vision> Health check passed`. |
| Image | Final content exactly `TEXT: ZEBRA-7241` / `COLOR: red`. The 108.65 s wall time includes the router transition and model load; generation itself measured 37.28 t/s. |
| Fresh long retrieval | 21,999 tokens, final content exactly `ORBIT-5529`, 310.69 t/s prefill and 43.74 t/s decode over 75.15 s. |
| Resources | 11,369 MiB peak VRAM and 10,205 MiB minimum MemAvailable across the live probe. |
| Final restore | `nemochonk-95b-a7b` wake returned HTTP 200 in 33.97 s, smoke returned `content: OK` with reasoning, router health is `OK`, and the unit is `active`. Journal confirms the main profile at 131,072 tokens with 24/24 pinned layers. |

Live response JSON, the probe runner, and filtered journal excerpts are saved beside this README. The live 22K decode rate is a separate sampled run, not a matched A/B against the isolated 36.99 t/s result.

## Quality scope

This promotion changes context, ubatch, cache RAM, and pin policy only. The shared MegaChonk text path retains the main 128K teacher-forced gate in `logs/results/nemochonk-kld-20261221-megachonk-128k/`: 4,094 positions, KLD 0.002889 ± 0.000155 and Same top p 98.290 ± 0.203%, identical to the control. Vision quality is gated separately by the known-answer red-image test above; this is not a claim of a full multimodal quality suite.

## Promotion state and limits

- Repo and deployed YAML snapshots: `.local/backups/llama-swap.yaml.bak-20261221-184421Z-vision128k-repo` and `.local/backups/llama-swap.yaml.bak-20261221-184421Z-vision128k-deployed` (both SHA-256 `cb53b92be14b187aeacc76ea6f2595d8343864a8fdd79eb072f8453c04e58390`).
- Live router image/retrieval verification passed; the deployed vision profile is qualified at 131,072 tokens. The main 128K text profile was restored afterward and is healthy.
- The previous 6K vision recipe was faster for short prompts; this profile trades that short-context speed for 128K reach.
- 256K and above are not qualified.

## Reproduce

```bash
python3 .local/nemochonk-recovery/vision-128k-20261221/run_vision_candidate.py \
  --name candidate-partial24-130k-end --target-tokens 130000 --needle-frac 0.98
```

The runner refuses to start while `llama-swap.service` is active or the GPU is occupied. Full outputs remain under `.local/nemochonk-recovery/vision-128k-20261221/runs/`; the result JSON and log evidence for both passing arms are copied beside this README.
