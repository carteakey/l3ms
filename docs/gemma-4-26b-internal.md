# Gemma 4 26B internal page

Living page for `gemma-4-26b-qat-mtp` and `gemma-4-26b-qat`: what is live, what was measured, what is open. Flags are in
`llama-swap.yaml`. Add a row to the version history at every engine or profile change.

## 1. What is live

Use: reading images and fast general chat, 128K context. Both profiles run `gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf` with
`mmproj-BF16.gguf` on `vendor/llama.cpp`, a symlink to `vendor/llama.cpp-master`. Refreshing that build moves Gemma too (issue #41).

| Profile | Drafter | K/V | VRAM left free (`--fit-target`) | `GGML_CUDA_GRAPH_OPT` |
|---|---|---|---:|---|
| `gemma-4-26b-qat-mtp` | `mtp-gemma-4-26B-A4B-it.gguf`, 2 tokens | `f16` | 1,536 MiB | `1` |
| `gemma-4-26b-qat` | none | `q8_0` | 512 MiB | unset |

## 2. Sampled chat and images (2026-12-26)

Keep MTP. The Q8 KV comparison profile was 12% faster on sampled text but failed the quality check.
With F16 KV held fixed, removing the drafter slowed both sampled text and image answers.
See the [paired runs and quality check](../logs/results/q4-switch-20261226/README.md).

### Earlier text measurements (2026-12-14, llama.cpp `b13300`)

| | Greedy t/s | Sampled t/s | Prefill 2K / 8K t/s | VRAM |
|---|---:|---:|---:|---:|
| `gemma-4-26b-qat-mtp` | 82.4 | 66.7 | 1,121 / 1,581 | 10,616 MiB |
| `gemma-4-26b-qat` | 73.7 | 73.7 | 1,404 / 1,879 | 11,440 MiB |

Evidence: [`gemma4-llama-ab-20261214.jsonl`](../logs/results/gemma4-llama-ab-20261214.jsonl), text prompts only. The 4K fact check passed in every arm.

**The drafter helped greedy output but not sampled output in this test.** Sampled chat was about 10% faster without it. The older
"101 t/s" and "69 t/s" figures come from earlier runs with different prompts and builds, so do not compare them with this table.

## 3. Version history

| Date | Change | Result |
|---|---|---|
| 2026-08 | QAT + MTP profiles replaced the non-QAT Gemma profiles | 69.1 t/s with the drafter, 45.0 without ([bench-results.md](bench-results.md)) |
| 2026-12-14 | llama.cpp `b13148` to `b13300` | No drafter: unchanged. Drafter: 76.5 and 81.3 before, 82.4 after (greedy) |
| 2026-12-14 | `GGML_CUDA_GRAPH_OPT` removed from `gemma-4-26b-qat` only | +1.2% greedy, +4.4% sampled there; mixed on the MTP profile, so kept |
| 2026-12-26 | MTP and KV checks on b13300 | Keep F16 MTP. Q8 KV mean KLD was 0.081196 against F16. |

## 4. Next steps

Check full-context retrieval and next-token accuracy before any profile change.
