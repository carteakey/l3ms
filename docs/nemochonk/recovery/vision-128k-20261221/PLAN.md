> Sanitized archive of `.local/nemochonk-recovery/vision-128k-20261221/PLAN.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk vision 128K qualification — 2026-12-21

Started: 2026-12-21T18:31:43Z (13:31:43 EST).

## Target and constraints

- Promote `nemochonk-95b-a7b-vision` from 6,144 to 131,072 tokens only after an isolated candidate passes.
- Real image understanding is mandatory, not only a text-context allocation. Test image: `zebra-red.png`, red background with exact text `ZEBRA-7241`.
- Long-context retrieval is mandatory above the old 21,112-token failure point; target a fresh 22K prompt first, then assess a near-128K run if RAM/VRAM remains safe.
- RTX 4070 12 GB (`sm_89`), 64 GB DDR5. Keep at least 6,144 MiB MemAvailable; the existing vision launcher adds 3,300 MiB to its reserve for the 3.14 GiB CPU mmproj.
- Preserve q8_0 KV and current quantization. No quality-loss trade is authorized. Do not set `LLAMA_TARGET_GREEDY_ARGMAX` or `LLAMA_DRAFT_GPU_ARGMAX`.
- No live YAML edit until the candidate passes. Restart and health-check `llama-swap.service` regardless of outcome.

## Baseline before handoff

- Router: active, health `OK`; main 128K text profile resident.
- GPU: 11,389 MiB used / 537 MiB free.
- MemAvailable: 12,982 MiB.
- CPU gate: governor `performance`, EPP `performance`, `min_perf_pct=17`; compare only with rows in the same state.
- Current vision profile: 6K, batch 4096, ubatch 4096, CPU BF16 mmproj with `--no-mmproj-offload`, automatic full/partial pin policy and +3,300 MiB reserve.
- Main text 128K reference: forced partial 24/28, batch 4096, ubatch 512, `--cache-ram 0`; fresh 22K measured 306.33 t/s prefill and 39.69 t/s decode. Isolated fresh 129,999-token retrieval measured 323.71 t/s and 39.50 t/s with 10,266 MiB minimum RAM.

## Plan

1. Stop router with user approval and verify no orphan holds the GPU.
2. Start with the main text 128K shape plus CPU mmproj: `-c 131072 -b 4096 -ub 512 --cache-ram 0`, forced partial 24/28 and vision reserve 9,444 MiB. Record actual pin count, VRAM, RAM, startup, image result, and fresh 22K retrieval.
3. Reject immediately on context allocation failure, image failure, wrong image text, wrong needle, min RAM below 6,144 MiB, or swap in the isolated scope. If 24 layers is unsafe, test a lower explicit cap rather than silently falling back to full pin.
4. Only after a passing isolated candidate, snapshot and edit the vision YAML, deploy to the effective service root, run config/schema/dashboard checks, restart, and repeat a live image smoke plus long-context request.
5. Preserve the working main text profile and all unrelated dirty work.

## Log

- 18:31:43Z: workspace and known-answer image created. GPU handoff approved by user. No candidate result yet.
- 18:34:27Z: router stopped cleanly; no orphan, GPU 75 MiB, MemAvailable 53,439 MiB. Repo/deployed launcher, binary, template, and YAML hashes matched.
- 18:36:25Z: isolated 22K candidate PASS. Actual reserve 9,444 MiB and 24/24 pinned layers; exact image and `ORBIT-5529`; 21,999 tokens; peak VRAM 11,369 MiB; min RAM 10,508 MiB; scope swap zero.
- 18:44:13Z: isolated near-128K candidate PASS. Exact image and `ORBIT-5529`; 129,992 tokens with needle at 98.06%; 314.26 t/s prefill / 36.08 t/s decode; peak VRAM 11,357 MiB; min RAM 9,210 MiB; scope swap zero.
- 18:44:21Z: repo and deployed YAML snapshots saved as `.local/backups/llama-swap.yaml.bak-20261221-184421Z-vision128k-{repo,deployed}`.
- 18:45:42Z: vision-only YAML deployed; repo/deployed SHA-256 `e85470bf124558dc9c615e4bceb9e128de09468dad667cd0fbf03c795dd66e50`. Router restarted, active and health `OK`.
- 18:49:50Z: live vision probe PASS. Journal confirms 131,072 context, ubatch 512, reserve 9,444 MiB, 24/24 pinned layers, and CPU mmproj. Exact image and live 21,999-token `ORBIT-5529`; 310.69 t/s prefill / 43.74 t/s decode; peak VRAM 11,369 MiB; min RAM 10,205 MiB.
- 18:50:30Z: main `nemochonk-95b-a7b` restored; wake HTTP 200, smoke `content: OK`, router health `OK`, unit `active`, journal confirms 131,072 context and 24/24 pinned layers. Public receipt: `logs/results/nemochonk-vision-128k-20261221/README.md`.
