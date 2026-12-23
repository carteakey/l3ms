# Muse Glimmer 1.5 30B Internal Guide

Reference for running Muse Glimmer 1.5 30B on KPC (RTX 4070 12 GB, i5-12600K, 64 GB DDR5-5200). Last updated 2026-12-23.

**Status:** optional profile `muse-glimmer-1.5-30b`, text only, 64k context, not preloaded. Its answers haven't been compared with
our other models yet; that is the next real test.

| | |
|---|---|
| Model | `ISTA-DASLab/Muse-Glimmer-1.5-30B-GSQ-RCO-GGUF`, IQ3_XXS (12.63 GB file, 9.94 GB on the GPU) |
| Drafter | `prakharprasad/Muse-Glimmer-1.5-30B-DFlash2-Q2_K_S-MIX-GGUF` (0.93 GB, 887 MiB) |
| Engine | `strata-glimmer` 0.1.90 with Control 0.1.90 (Strata v0.2.38), in `vendor/strata-glimmer/` |
| Short prompts | 51 t/s prose, 78 code, 84 edits (greedy). 49 story, 68 code at normal sampling |
| 53k tokens loaded | 35 to 45 t/s, after a 48 s read |
| VRAM | peaks at 11,849 of 12,282 MiB |

## Version history (add a row at every update)

| Date | Engine | Verdict | Evidence |
|---|---|---|---|
| 2026-12-22 | llama.cpp b13300, f16 KV | First profile, 37 t/s. Replaced the same day | [speed runs](../logs/results/muse-glimmer-20261222/README.md) |
| 2026-12-22 | `strata-glimmer` 0.1.90, drafter, q4_1 KV | Passed the quality gate | [gate and long context](../logs/results/muse-glimmer-kld-20261222/README.md) |
| 2026-12-22 | same, `--prefill-chunk 1024` | **Live**, passed the quality gate | section 4 |

## 1. Why this model is different here

Glimmer is dense: 29.6B parameters, and every token reads all of them. Qwen4, Inkling and NemoChonk are mixtures of experts, so
their rarely used experts can wait in system RAM. Glimmer's weights have to sit in VRAM, and one feed-forward spill to the CPU drops
it from 50+ t/s to 5 to 8.

It has 52 layers: 39 with a 2,048-token sliding window and 13 global ones that keep the whole context. Only the 13 global layers grow
with context.

## 2. Where the 12 GB goes

| Part | Size | Note |
|---|---:|---|
| Model weights | 9.94 GB | The 2.69 GB token embedding is extra and stays in system RAM |
| Drafter | 0.93 GB file | ISTA's 1.65 GB copy does not fit beside IQ3_XXS |
| Global KV at 64k, q4_1 | 20 MiB a layer | 9 of 13 layers in VRAM, 4 (80 MiB) in system RAM |
| Sliding-window KV, fp16 | about 100 MiB in total | Does not grow with context |

The rest is engine buffers and the desktop. KV bytes per token per layer: fp16 1,024, q8_0 544, q4_1 320. The engine has no K8V4 mode.

The number of global layers that stay in VRAM decides long-context speed: q8_0 at 64k keeps 5, q4_1 at 64k keeps 9, q4_1 at 128k keeps 4.

## 3. Why these settings

| Choice | Why | What lost |
|---|---|---|
| IQ3_XXS | ISTA scores it at 99.7% of the original on its three-benchmark average | IQ2_S (98.1%) is smaller but no big speed win. IQ3_S is larger with no measurable gain |
| 0.93 GB drafter | The only one that fits | ISTA's 1.65 GB copy: 5 to 8 t/s from CPU spill, or out of memory |
| `--draft-k 4` | 51 t/s on prose against 42 at the default | Default k is about equal on code |
| `--kv q4_1` | Faster at 53k, and Meta's own INT4 recipe uses it | q8_0 is closer to the reference (KLD 0.0020 against 0.0062) but slower than llama.cpp at 53k |
| `--prefill-chunk 1024` | Reads 53k in 48 s | 512: 54 s. 256: 65 s |
| 64k context | Best balance | 128k: a 122k prompt takes 231 s to read and writes at about 20 t/s |
| Temperature 1.0, top-p 0.95, top-k 64 | Meta's recommended sampling | - |

**Quality:** next-token accuracy is 66.66% against 66.76% for llama.cpp with f16 KV on the same file, which is within noise. Greedy
output with the drafter can differ from plain decoding on close calls (17 of 1,024 tokens).

## 4. Community settings, tested 2026-12-22

| Arm (64k, q4_1, draft-k 4) | read 53k | decode 53k | short code prompt | peak VRAM |
|---|---:|---:|---:|---:|
| chunk 512 (live until this test) | 53.8 s | 42.1 / 37.0 | 72.1 | 11,647 MiB |
| chunk 512, `--kv-swa q8_0` | 53.9 s | 37.0 / 34.3 | 66.7 | 11,549 MiB |
| **chunk 1024 (live now)** | **48.2 s** | **44.9 / 34.5** | **71.8** | **11,849 MiB** |
| chunk 1024, `--kv-swa q8_0` | 48.3 s | 38.6 / 35.5 | 67.3 | 11,771 MiB |
| chunk 512, `--elastic 1` | 53.9 s | 35.7 / 35.0 | 72.3 | 11,647 MiB |

One run per arm, same conversation. Decode is the short needle answer / the 700-token summary. All arms kept 9 of 13 global layers in
VRAM, and all found the three needles.

- **Chunk 1024 adopted:** both arms that used it read about 10% faster. Decode is unchanged within noise. It costs about 200 MiB of VRAM.
- **`--kv-swa q8_0` rejected:** it frees about 100 MiB, too little to bring another global layer into VRAM, and decode was no faster.
- **`--elastic 1` rejected:** it starts about 140 MiB smaller but reaches the same peak, with no speed gain.
- **Gate for chunk 1024:** KLD 0.0062 short / 0.0072 long, top-1 96.6% / 96.0%, next-token 66.66% / 65.42% against 66.76% / 65.45%. Pass.
- System RAM: available memory fell by about 3.5 to 4.5 GB while a server and its test client ran, leaving over 43 GB with
  llama-swap stopped.

### Elastic context memory at 128k (tested 2026-12-22, not adopted)

| 128k window, q4_1, chunk 1024 | read 53k | decode 53k | read 122k | decode 122k | short code prompt |
|---|---:|---:|---:|---:|---:|
| fixed (auto: 4 of 13 global layers in VRAM) | 62.0 s | 59.3 / 29.1 | - | - | 72.2 |
| `--elastic 1` (auto: 4) | 61.9 s | 59.5 / 29.1 | 217.5 s | 27.7 / 16.9 | 72.2 |
| elastic, 9 layers forced (moved 2 FFN layers partly to CPU) | 106.1 s | 32.9 / 16.5 | 277.4 s | 17.3 / 13.1 | 32.6 |
| elastic, 9 layers, `--cpu-ffn 0` | 48.5 s | 67.1 / 34.0 | **out of VRAM** | - | 72.1 |
| elastic, 7 layers, `--cpu-ffn 0` | 53.9 s | 64.0 / 31.9 | **out of VRAM** | - | 72.4 |

One run per arm. The first decode figure is a 56 to 107 token answer and swings with drafting, so compare the second (700 tokens).
Forced layers use `GLIMMER_KV_RESIDENT=N` with `--elastic 1 --kv-init 16384`.

- `--elastic` delays the allocation, but the engine picks how many global layers live in VRAM at startup, from the full window. It never
  moves a layer to system RAM later. So elastic alone gives no speed, and forcing more layers fails once the chat outgrows the card.
- The failure is `CUDA VMM elastic KV grow failed`: that request returns nothing, and the server keeps answering short ones.
- By extrapolation from these runs, 9 layers run out near 72k tokens and 7 layers near 95k. Not measured.
- What is missing is an engine change: start with 9 or more layers in VRAM and move them to RAM one at a time as the chat grows.

## 5. Running it

- Start and check: `maintenance/l3ms-ctl.sh wake muse-glimmer-1.5-30b`, then `maintenance/l3ms-ctl.sh smoke muse-glimmer-1.5-30b`. This
  unloads whichever model is on the GPU.
- Live config: `vendor/strata-glimmer/strata-muse-glimmer-iq3xxs-df2.json` (gitignored). Its tracked copy,
  `maintenance/configs/strata/strata-muse-glimmer-iq3xxs-df2.json`, must stay identical.
- Profile: `llama-swap.yaml`, plus the deployed copy at `~/services/l3ms/llama-swap.yaml`.
- Engine log: `vendor/strata-glimmer/strata-muse-glimmer-iq3xxs-df2.log`. On the `[glimmer] ready:` line, `res=9/13` is the number of
  global layers in VRAM and `cpu_ffn=0/0` means nothing spilled.
- Glimmer reasons at length by default. At low effort a story prompt still spent all 600 tokens on reasoning, so give it a generous
  `max_tokens`.

**Changing anything:** test with llama-swap stopped, one arm at a time, using `longctx.py` and `gate.py` in
`logs/results/muse-glimmer-kld-20261222/`. Any change to KV, flags or engine has to pass the gate before it goes live. The reference
logits were deleted to save space; `gate.py ref` rebuilds them (2.9 GB).

## 6. Known gaps

- Images are untested. The vision file is 2.06 GB at Q8_0, which will not fit beside this setup.
- Only about 430 MiB of VRAM is left at the peak, so another GPU program running alongside could push it out of memory.
- At 122k Strata reads the prompt in about 218 s against 125 s for llama.cpp. At 53k they are level.
- `gen-serve-schema.py` reads no flags from `strata-glimmer --help`, so the config checker cannot catch a misspelt flag.
- Most speeds here are single runs. Treat gaps of a few percent as noise.

## 7. What to try next

1. Compare answers and time per finished task with Qwen4, NemoChonk and Inkling. Artificial Analysis v5.1 has the full-size model at
   31 points and 74.5k output tokens per task (Qwen4: 24 and 279k), read 2026-12-22.
2. Profile a drafting round, which takes about 45 ms against 27 ms for a plain token. That is where most of the short-prompt speed is.
3. Profile Strata at 122k. By our estimate the KV crossing PCIe explains only about 14 ms of the roughly 70 ms added to each round.
4. Add layer-by-layer spilling to the engine, so a 128k window runs at 64k speed until the chat needs the room (section 4).
5. Retest when `strata-glimmer` gets a new release.
6. Only if step 1 shows Glimmer earns its place: test KVQSA sparse attention (section 8) at 53k and 122k.

## 8. Parked: outside work read 2026-12-23, nothing run here

Speeds below are the authors' own, on an RTX 3090 (24 GB, about 1.9x our memory bandwidth).

**[YURI 1M v1.2.0](https://github.com/nexuslinkproductions/Muse-Glimmer-1.5-30B-YURI-1M): not adopted.** A Strata patch for `sm_86`.

- Does not fit 12 GB as published: IQ2_XS at 1M needs 14.34 GiB, IQ3_XXS at 1M 15.96 GiB, IQ3_XXS at 256k 13.08 GiB. Our rough estimate
  for IQ3_XXS at 64k with the 0.93 GB drafter is 11 to 11.5 GiB, about what we use now.
- The 420 to 441 t/s figures are code edits that mostly copy the prompt. At temperature 1.0 it gets about 113 t/s, roughly 60 on our
  card by bandwidth. We measure 49 story and 68 code.
- v1.2.0 recall was tested to 67k tokens. The 951k result is from v1.0, which uses about 20 GiB. IQ2_XS at 1M has no recall pass listed.
- The test machine uses a kernel module (`gpu-unlock`) that lifts GeForce tensor-core limits. Do not install it here.
- Its GGUFs are uncensored, so not the weights we gated. The Engram add-on changes output and its on/off comparison is unfinished.

**[KVQSA](https://github.com/kvmem/kvqsa): the part worth testing.** Small add-on heads (`kvmem/qsa-glimmer`, 106 MiB) let the 13 global
layers read only the relevant blocks of a long context.

- It targets our weak spot: decode falls from about 51 t/s to 35-45 at 53k and 17-28 at 122k. With KV in system RAM at 512k the authors
  report 18.09 t/s against 0.37.
- Quality risk: GPQA Diamond fell from 90.91% to 87.88%. Their long-context suite was level (72.7% to 72.3%).
- First test: its llama.cpp patch with our IQ3_XXS file, at 53k and 122k, then the quality gate. Check whether it works with the drafter.

**[glimmer-turbo](https://github.com/NevermindNilas/glimmer-turbo): idea only.** A llama.cpp patch with draft trees, about 4.3 tokens a step,
said to leave output unchanged. It needs over 17 GB as shipped.
