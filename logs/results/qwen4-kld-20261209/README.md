# Does Strata preserve Qwen4-35B-A3B? (2026-12-09)

Same weights (`UD-Q4_K_XL`), same token ids, teacher-forced. Reference: llama.cpp b13148 (`3a4d30417`) with
f16 K/V, `llama-perplexity --kl-divergence-base`, 8 chunks of 1,024 tokens from `corpus.txt` (Rust source
and technical prose from this repo, 41.6k characters), positions 512..1022 of each chunk scored (4,088).

Strata 0.1.74 (`vendor/strata-q4`, served `strata-qwen4-35b-a3b.json`) reads the first 513 tokens through
its served prefill, then is forced along the remaining 511 with `--spec-follow` (MTP drafting and verifying
as in serving). `--window-hashes` gives its top-1 at every position; only rows before the next window's start
are teacher-forced (rows after a rejected draft saw the draft). Its native pack has no logits dump and the
Qwen4 engine refuses `logprobs=`, so Strata is scored on top-1, not KLD.

| Arm | Top-1 agree | Strata pick outside ref top 5 | Mean KLD |
|---|---|---|---|
| llama.cpp f16, rerun (noise floor) | 99.7% | - | 0.00018 |
| llama.cpp q8_0 K/V (the served fallback's) | 95.3% | - | 0.0132 |
| **Strata, served** | **94.3%** | 0.15% | n/a |
| Strata `--deterministic` | 94.5% | 0.07% | n/a |
| Strata `--kv fp16` | 94.4% | 0.07% | n/a |
| Strata without `STRATA_GR_NORM_FAST` | 94.4% | 0.17% | n/a |
| Strata `STRATA_PREFILL_CPU_SHARE=0` | 94.4% | 0.17% | n/a |
| Strata, Q4_K_XL PLE (llama.cpp's) instead of Q8_0 | 94.0% | 0.17% | n/a |
| Strata `STRATA_SM89_PERF=0` (17 Ada switches off) | 93.8% | 0.20% | n/a |
| Strata `STRATA_ADAPT_FETCH=0` | 93.6% | 0.20% | n/a |
| Strata, all of the above exact at once | 94.3% | 0.12% | n/a |

Standard error at 4,088 positions is about 0.37 points, so every Strata arm is the same within noise: none of
the served speed switches costs agreement. The ~5.5-point gap to the noise floor is structural (Strata's own
packed format and kernels; its log says K-quant experts read their prompt with a Q5_1 or Q8_0 down projection).

**Does the gap cost accuracy?** On the same positions:

| | Strata (served) | Reference |
|---|---|---|
| top-1 equals the actual next token | 67.8% | 68.0% |
| where they disagree: who is right | Strata 17% | reference 20% (neither 63%) |
| reference top-2 probability margin at a disagreement (median) | | 0.029 |

The disagreements are near-ties with no measurable next-token accuracy loss. Under the served temperature 1.0
sampling they sit below the sampler's own noise; greedy text diverges from llama.cpp's at the first one.

**Against the quant's own loss** (Unsloth, unsloth.ai/docs/models/qwen4, 2026-12-08, vs BF16, their eval sets):
UD-Q4_K_XL top-1 93.20%, mean KLD 0.0375, task accuracy 95.0% vs 95.3%; UD-Q6_K_XL 94.52%, UD-Q8_K_XL 95.49%.
A Q8_0 PLE ("engram") lowers UD-Q4_K_XL's KLD to 0.0352, which is why Strata serves the Q8_0 PLE. Strata's
disagreement with the Q4 is about the size of Q6/Q8's with BF16, and costs no next-token accuracy here.

Reproduce (router stopped, `free -m` available above 12 GB):

```bash
D=logs/results/qwen4-kld-20261209 W=/mnt/dev/kld-tmp
vendor/llama.cpp-master-next/build/bin/llama-perplexity -m <UD-Q4_K_XL shard 1> -f $D/corpus.txt -c 1024 -b 1024 \
  --chunks 8 -ngl 99 --cpu-moe -ot 'per_layer_token_embd\.weight=CPU' -fa on --threads 10 --kl-divergence-base $W/ref-llama-f16.kld
.venv-comfy/bin/python bench-models/qwen4-strata-kld.py tokens $W/ref-llama-f16.kld $W
bash bench-models/qwen4-strata-kld.sh served 8        # one arm; see the script for the others
```

`window-hashes/` holds every arm's raw per-window argmaxes (the `.hashes` files the scorer reads).
