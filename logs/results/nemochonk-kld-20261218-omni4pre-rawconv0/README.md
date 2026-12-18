# Does Strata native preserve NemoChonk Nano? (2026-12-18)

Same weights (`NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE`), same token ids, teacher-forced.
Reference: llama.cpp (vendor/llama.cpp-master-next, e5d71b589) f16 K/V, `--cpu-moe`,
`llama-perplexity --kl-divergence-base`, 2 chunks of 1024 tokens from
`logs/results/qwen4-kld-20261209/corpus.txt`, positions n_ctx/2..n_ctx-2 scored.

| Arm | Top-1 agree | Positions | Mean KLD |
|---|---|---|---|
| llama.cpp f16, rerun (noise floor) | 100.0% | 1022 | -0.0000 |
| **omni4pre-rawconv0** | **93.3%** | 1022 | n/a (top-1 only) |

The candidate is scored on top-1, not KLD: the native engine has no path that dumps full-vocab
logits for a batched teacher-forced pass, so `metric` in `kld.jsonl` is
`top1-only (window hashes)` (same shape as the Qwen4 gate).
**Unpaired band.** This row carries no `discordant_b`/`discordant_c`, so the interval above is a
one-sample binomial on this arm alone. Revision 2 wants a paired McNemar comparison against the
floor over the same token ids; that needs those two counts from `qwen4-strata-kld.py compare`.
Do not use this row for a promotion verdict until it does.
The one-sample binomial standard error at 1022 positions is 0.78 points,
so on this row alone a gap smaller than about twice that is noise. That is the weakest
statement available and it is not a paired comparison.

Reproduce:

```bash
bash bench-models/nemochonk-kld.sh 2
```
