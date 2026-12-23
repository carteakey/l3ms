# Muse Glimmer 1.5 30B on Strata: quality gate and long context (2026-12-22)

`strata-glimmer` 0.1.90 (Strata v0.2.38), GSQ-RCO IQ3_XXS, 887 MiB DFlash 2 draft (Q2_K_S mix), 64k context.
Live flags: `--draft-k 4 --kv q4_1 --prefill-chunk 1024`. Rows marked "shipped" below are the first version, with chunk 512;
see "Community settings" for the change.

## Quality gate

Reference: `llama-perplexity` b13148 with f16 KV on the same GGUF (the served fallback is b13300). Teacher-forced on identical
ids. "short" is 8 chunks of 1,024 tokens (4,088 positions). "long" is one 6,144-token chunk (3,071 positions), which goes past
the 2,048-token sliding window. The GGUF sets `add_bos_token`, so every chunk starts with BOS on both sides.

| Arm | KLD short / long | Top-1 short / long | Next-token short / long |
|---|---:|---:|---:|
| llama.cpp f16, rerun (floor) | 0 / 0 | 100% / 100% | 66.76% / 65.45% |
| llama.cpp q8_0 KV | 0.0009 / 0.0012 | 99.0% / 98.6% | not computed |
| Strata fp16 KV, no draft | 0.0020 / 0.0025 | 98.1% / 97.9% | 66.78% / 65.42% |
| Strata q8_0 KV + draft | 0.0020 / 0.0025 | 98.3% / 97.9% | 66.71% / 65.39% |
| Strata q4_1 KV + draft, chunk 256 | 0.0067 / 0.0072 | 96.3% / 96.4% | 66.81% / 65.52% |
| **Strata q4_1 KV + draft, chunk 512 (shipped)** | **0.0066 / 0.0079** | **96.7% / 95.7%** | **66.73% / 65.22%** |

Binomial standard error: 0.74 points (short), 0.86 (long). **Pass:** next-token accuracy is within one SE and KLD is under the 0.013
limit. q4_1 costs about 3x the KLD of q8_0 here.

- Strata only dumps the top 64 logits plus the log-sum, so its KLD is a lower bound (64 ids plus one tail bucket). llama.cpp's is exact.
- The dump scores one-token decode steps after a prefill. It does not go through the multi-token draft verify path.

**Draft verify path** (greedy, 4 prompts x 256 tokens, drafted text replayed through one-token decode with the same KV):
q8_0 1,020 of 1,024 tokens are the plain argmax (largest gap 0.17 logits). Shipped q4_1 1,007 of 1,024 (98.3%, largest gap 0.86).
Greedy output with drafting is therefore not guaranteed to equal output without it.

## Long context, through each engine's own HTTP server

Same conversation, greedy, one run per arm. "Read" is time to first token on the cold prompt. Decode is the short needle answer / the 700-token summary.

| Arm | read 53k | decode 53k | read 22k | decode 22k | short code prompt |
|---|---:|---:|---:|---:|---:|
| llama.cpp f16 (previous profile) | 47.9 s | 35.1 / 33.9 | 18.5 s | 37.0 / 35.0 | 36.1 |
| Strata q8_0, chunk 256 | 98.4 s | 31.2 / 28.1 | 27.9 s | 67.0 / 37.3 | 84.6 |
| Strata q8_0, chunk 512 | 78.6 s | 27.8 / 26.2 | - | - | 84.6 |
| Strata q4_1, chunk 256 | 65.0 s | 37.6 / 32.8 | - | - | 72.3 |
| **Strata q4_1, chunk 512 (shipped)** | **53.7 s** | **42.5 / 34.9** | - | - | **72.3** |

- q8_0 keeps only 5 of 13 global KV layers in VRAM and loses to llama.cpp at 53k. q4_1 keeps 9.
- Shipped arm: all three needles (8%, 50%, 90% depth), arithmetic and a tool call were correct. Peak 11,647 MiB.
- Shipped arm, short prompts from `ab.py` (prose / code / edit / 7.6k): 50.9 / 77.8 / 83.7 / 53.2 t/s, prefill 1,284 t/s at 7.6k.
- Live through llama-swap at the default sampling (temperature 1.0, low effort): 48.9 t/s on a story prompt, 68.2 on code. One run each.
- Not tested: images.

## 128k window (tested, not adopted)

Same shipped flags with `--ctx 131072`. The window leaves 4 of 13 global KV layers in VRAM (9 at 64k). One run per arm.

| Arm | read 122k | decode 122k | read 53k | decode 53k | short code prompt |
|---|---:|---:|---:|---:|---:|
| Strata q4_1, 64k window (served) | - | - | 53.7 s | 42.5 / 34.9 | 72.3 |
| Strata q4_1, 128k window | 231.3 s | 21.7 / 19.5 | 66.9 s | 36.1 / 30.0 | 72.5 |
| llama.cpp q8_0, 128k window | 125.2 s | 22.7 / 22.2 | - | - | 36.3 |

- All three needles were found at 122k on both engines. Peak VRAM 11,629 MiB (Strata), 11,301 MiB (llama.cpp).
- At 122k llama.cpp reads the prompt 1.8x faster and decodes slightly faster. The 128k window also slows Strata at 53k.
- The quality gate was not repeated for either 128k arm.

## Community settings (chunk 1024 adopted)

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

## Elastic context memory at 128k (not adopted)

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

Harness: `gate.py`, `longctx.py`. Text and logs: `raw/`. Rows: `kld.jsonl`.
