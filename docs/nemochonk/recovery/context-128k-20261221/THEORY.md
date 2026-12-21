> Sanitized archive of `.local/nemochonk-recovery/context-128k-20261221/THEORY.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# 128K memory theory

Model metadata read from the served GGUF:

- 40 total layers, 8 attention layers (`n_head_kv = 1`).
- K width = V width = 256 per attention layer.
- Indexer K width = 128 per attention layer; top-k = 2048.
- Served K/V type: q8_0.

## Cache resident at 131,072 tokens

q8_0 uses 34 bytes per 32 values, so the scale overhead is 1.0625x.

- Main K/V: `131072 * 8 * 2 * 256 * 34/32 = 570,425,344 B = 544 MiB`.
- Indexer K: `131072 * 8 * 128 * 34/32 = 142,606,336 B = 136 MiB`.
- Total before recurrent state, alignment, and compute scratch: about **680 MiB**.

The live 6K server had only 491 MiB free, so raising `-c` without changing the recipe cannot work.

## Indexer score scratch

`ggml_lightning_indexer` returns F32 `[n_kv, n_tokens, 1, streams]`.

Per attention layer, before masks/top-k/other scratch:

| ubatch | F32 score bytes at 128K |
|---:|---:|
| 4096 | 2,048 MiB |
| 2048 | 1,024 MiB |
| 1024 | 512 MiB |
| 512 | 256 MiB |
| 256 | 128 MiB |
| 128 | 64 MiB |

The attention mask is F16 and adds half the score bytes. Graph allocation may reuse scratch between layers, but the worst-case reservation must be measured rather than assumed. Smaller ubatches also reduce the compute-buffer borrowing that helped the 6K decode recipe, so decode hit rate must be measured.

## Decision rule

Prefer the smallest engine change (PR #35176 only) and a GPU-resident K/V configuration that fits with stable output. If no reasonable ubatch/MoE-cache combination fits, evaluate the merged PR #34174 `--kv-offload-dir` port as a separate candidate. Do not trade away the current serving recipe without measured context, quality, and speed results.
