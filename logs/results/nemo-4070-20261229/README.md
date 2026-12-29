# RTX 4070 tuning for NemoChonk IQ3_S, December 29

## One change per start

The RTX 4070 has 46 SMs, 36 MiB L2 and 12 GB VRAM. This test uses Strata ncx 0.2.44 (`3f4f6c064`), the daily IQ3_S vision config, and the existing fast-link policy with CPU speculation off. The first and last starts are stock controls. No switch reduced the 0.375 GiB reserve.

| Change from stock | Expert slots | Mean hit rate | Mean tok/s | 18K first token |
|---|---:|---:|---:|---:|
| Stock, first | 2,851 | 73.15% | 79.33 | 9.505 s |
| `NCX_SCRATCH_MAX=64` | 2,922 | 73.40% | 79.49 | 9.567 s |
| `NCX_TMAX=512` | 2,933 | 73.50% | 79.99 | 9.290 s |
| `NCX_DCUT=0.35` | 2,851 | 73.00% | 78.78 | 9.293 s |
| `NCX_ADMIT_MARGIN=1.25` | 2,851 | 73.03% | 78.15 | 9.420 s |
| Stock, repeat | 2,851 | 72.93% | 78.66 | 9.293 s |

The stricter admission threshold makes an expert compete against a higher score before replacing a cached expert. It did not raise the cache hit rate. The higher draft confidence threshold yielded 538 accepted tokens from 809 proposals, within the spread of the two controls (535/790 and 548/840). Neither setting warrants a default change.

Each fresh start used six warmups followed by four 384-token greedy generations covering Python, prose, JSON and Rust. Rates are arithmetic means over these four prompts. The time to first token includes request overhead. [Per-request data](results.jsonl) records output hashes. [Counters](single.jsonl) show all 24 measured replies matched the first run on their respective prompts. Each start recalled Copperfin from 18,054 tokens and retained at least 167 MiB free VRAM sampled every 250 ms. Hash agreement on this sample does not establish general model equivalence.

## Combined candidate

The only overrides are `NCX_TMAX=512` and `NCX_SCRATCH_MAX=64`. [Per-request results](pair.jsonl) and [all nine starts](summary.jsonl) show these effects.

| Start | Slots | Mean hit rate | Mean tok/s | 18K first token | Min free VRAM |
|---|---:|---:|---:|---:|---:|
| Combined | 3,004 | 74.17% | 81.08 | 9.408 s | 167 MiB |
| Stock | 2,851 | 73.10% | 78.24 | 9.290 s | 167 MiB |
| Combined repeat | 3,004 | 74.40% | 81.77 | 9.376 s | 167 MiB |

The combined runs averaged 81.43 tok/s, 4.1% faster than the intervening control and 3.4% faster than the mean of all three stock starts. They took about 0.10 s longer to start the 18K answer than the intervening control. All 36 short output hashes across the two series matched the corresponding first control. The measured host link ranged from 24.6 to 25.1 GB/s.

[Teacher-forced comparison](kld.jsonl) against the current IQ3_S engine, using [golden.py](golden.py), scored the second half of two 4,096-token sequences (4,094 predictions). The repeated reference, each individual memory change and both together agreed on every top token and had identical log probabilities for the stock top 64. Next-token accuracy was 68.51% throughout. This measures top-64 divergence at 8K configured context. It does not measure full-vocabulary KLD or speculative sampling.

## Sampled generation and long-context checks

**Keep this as an opt-in experiment.** On this card, reducing the two buffers helped short generation most. It did not improve long-prompt latency. No serving file changed. The [profile fragment](candidate.json) contains only the two environment overrides to merge into a private copy of the vision config. Keep all existing environment entries.

| Measurement | Stock | Combined |
|---|---:|---:|
| Temperature 1, four 384-token probes, round 1 | 71.90 tok/s | 74.53 tok/s |
| Same prompts, reverse order of builds, round 2 | 73.30 tok/s | 74.59 tok/s |
| Both rounds, mean | 72.60 tok/s | 74.56 tok/s |
| First token at 116,096 tokens | 62.183 s | 62.630 s |
| Panel labels in order | 8/8 | 8/8 |
| Cached 384-token follow-up | 74.62 tok/s | 75.57 tok/s |
| Minimum free VRAM in both long runs | 117 MiB | 121 MiB |

[First round](first-check.jsonl) used the earlier synthetic vault fixture. Both builds generated all eight strings but reached the 512-token limit without a finished answer, then refused an unrelated code request. We marked both checks failed and omitted the unfinished answer excerpts. The revised checker requires a normal stop and an exact sequence of labels.

[Second round](labels.jsonl) used paint labels and a 1,024-token budget. Both stopped after 47 tokens with the correct ordered list. Changing both wording and budget limits causal interpretation. The following code request reached its 384-token speed-test limit on both builds. Its check only confirms that code generation resumed. Both builds read the dashboard job, duration and HTTP errors and returned 391 for the recovery question on both rounds.

A 12 MiB desktop renderer stayed open for both long comparisons. The 2.7% sampled gain is a local observation across eight prompts per setting. A larger soak with 128K inputs, repeated vision turns and client switching is needed before changing the default.

## What is saved

| Change | Source and evidence | Status |
|---|---|---|
| Strata image batching and cancellation | [Selective PR 11861 patch](../nemo-vision-20261226/ncx-11861.patch) and [tests](../nemo-vision-20261226/README.md), L3MS commit `e98b787` | [Candidate](https://github.com/carteakey/adastrata/tree/ncx-0244-11861) at `5a3b8b8c8` based on [daily](https://github.com/carteakey/adastrata/tree/ncx-0244) at `3f4f6c064` |
| MXFP4 on-demand GPU projector | [Launcher patch](../nemo-vision-20261226/mx-vision.patch), [50% split harness](../agent-20261226/run.py), [full-pin comparison](../nemo-tools-20261228/README.md), `7aa32eb` | Experimental. The split is applied separately by the harness |
| Pixtral CUDA fallback | [Standalone diff](pixtral.patch) against MegaChonk `aab16ac`, [isolated builder](../nemo-pin-20261228/build.py) and [quality measurements](../nemo-pin-20261228/README.md), `43b90c5` | Use the builder on unmodified source or apply the diff in a separate checkout. Both make the same change |
| IQ3_S screenshot size and prefill | [Harness and results](../nemo-images-20261228/README.md), `ea53a85` | Optional client resize. Larger prefill chunks rejected |

## Source and rollback

Use [adastrata ncx-0244](https://github.com/carteakey/adastrata/tree/ncx-0244), commit `3f4f6c064`. The trial modifies two environment variables in a private copy of the installed config. It needs no engine source changes. Exiting the private router ends the trial. To repeat a stock arm, leave both variables unset.

## Reproduction

The [sweep](sweep.py) derives private profiles from the installed vision config. It preserves the 128K context, Q8 KV, DMTP-5 and the stock VRAM reserve. From the serving checkout with the local engine and models, use a fresh output directory.

```bash
D=logs/results/nemo-4070-20261229
maintenance/gpu-slot.sh status
maintenance/cpu-power-state.sh check
maintenance/gpu-slot.sh run --router-down --who ada29 --why 'IQ3_S tuning' -- \
  python3 "$D/sweep.py" .local/ada29 control cache buffer draft admit repeat > .local/ada29.jsonl
maintenance/gpu-slot.sh status
maintenance/cpu-power-state.sh check
maintenance/gpu-slot.sh run --router-down --who ada29 --why 'Combined settings' -- \
  python3 "$D/sweep.py" .local/ada29-pair paired control paired2 > .local/ada29-pair.jsonl
maintenance/gpu-slot.sh status
maintenance/cpu-power-state.sh check
maintenance/gpu-slot.sh run --router-down --who ada29 --why 'Token comparison' -- \
  python3 "$D/golden.py" .local/ada29-golden > .local/ada29-golden.jsonl
maintenance/gpu-slot.sh status
maintenance/cpu-power-state.sh check
maintenance/gpu-slot.sh run --router-down --who ada29 --why 'Long context and vision' -- \
  env LONG_CHECK=1 python3 "$D/sweep.py" .local/ada29-long control paired > .local/ada29-long.jsonl
maintenance/gpu-slot.sh status
maintenance/cpu-power-state.sh check
maintenance/gpu-slot.sh run --router-down --who ada29 --why 'Panel labels in reverse arm order' -- \
  env LONG_CHECK=labels python3 "$D/sweep.py" .local/ada29-labels paired control > .local/ada29-labels.jsonl
```
