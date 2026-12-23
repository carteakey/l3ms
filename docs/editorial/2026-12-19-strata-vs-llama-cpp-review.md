> Sanitized preservation copy of a personal editorial working review. The original remains in private storage. This is review evidence, not a published blog post.

# Editorial review of Strata vs llama.cpp

Reviewed [the published article](https://carteakey.dev/blog/local-inference/strata-vs-llama-cpp/) and its Markdown source on December 19, 2026. No live edits.

## Keep the title. Lead with the answer.

The strongest passage is the one where the engines disagree over `pub` and `fn`. Move it, with the build it came from, above the release history. Readers can see why output agreement and accuracy differ before they encounter a single environment variable.

The calibrated Qwen4 test gives you an even stronger lead. On 4,088 positions the two engines disagreed 191 times. Of those, llama.cpp alone predicted the recorded token 42 times and Strata alone did so 30 times. **Neither got the other 119 right.** The net gap was 12 tokens, or 0.29 percentage points. [Paired recount](../../logs/results/qwen4-paired-20261219/README.md).

Give that result one sentence of scope. Both used the same IQ3_XXS GGUF. The engines, KV precision and execution paths differed. This small code and documentation sample can't establish equivalence for coding agents, long chats or reasoning.

## Fix these before sharing again

1. **Separate the speed comparisons.** The Q4 rows give 117.8 / 72.3 ≈ 1.63×. The 229.8 / 72.3 ≈ 3.18× comparison changes weights, drafter, KV and context settings. Even the Q4 results used different harnesses. The [Strata run](https://github.com/carteakey/l3ms/blob/main/logs/results/qwen4-iq3xxs-kld-20261211/README.md) used a 16-prompt suite. The [December 7 llama.cpp row at 11:24](https://github.com/carteakey/l3ms/blob/main/logs/results/qwen4-fallback-ab.jsonl) averaged three sampled probes. Label these as results from separate configurations. Retire “2 to 3x” from the opening, heading and conclusion. If you want a clean engine ratio, run the same prompts and sampler on both with the same weights, matching KV and speculative settings as closely as the engines allow.
2. **Fix the top chart row.** [December 15](https://github.com/carteakey/l3ms/blob/main/logs/results/qwen4-strata0181-20261215/README.md) recorded **229.8 tok/s with 6,776 slots**. [December 16](https://github.com/carteakey/l3ms/blob/main/logs/results/qwen4-strp-20261216/README.md) recorded **217.3 with 6,793**. Change the label to 6,776 if you keep 229.8. Don't infer a slowdown from those two days. The calibrated run beat its own 212.3 and 215.3 controls.
3. **Replace the five-bar disagreement chart with one controlled comparison.** The llama.cpp Q8_0 KV reference came from Qwen4 Q4. The matching rounded 4.7% Strata bar came from IQ3. Both differ from the Qwen3.8 experiment. Show [Qwen3.8 with tail skip off, at 6, and off again](https://github.com/carteakey/l3ms/blob/main/logs/results/qwen38-tailskip-20261216/README.md). Speed was 51.97 → 68.53 → 52.40 tok/s. The separate quality checks gave 93.57%, 91.59% and 93.74% agreement. Describe the middle setting as a deliberate routing change. The evidence shows reduced agreement, without establishing a drop in task accuracy.
4. **Correct the workbench description.** [The evaluator](https://github.com/carteakey/l3ms/blob/main/src/quality_results.rs) checks a profile signature and compares build labels when available. A missing signature reads as stale. Top-1 triggers regression below 85% or more than ten percentage points under the floor. A recorded mean KLD above 0.013 also triggers it. [The cited calibrated row](https://github.com/carteakey/l3ms/blob/main/logs/results/qwen4-strp-20261216/kld.jsonl) has no profile signature or candidate KLD. Describe the stricter review you do separately. Avoid promising universal binary hashing or automatic detection of every quality change.
5. **Keep the margin and uncertainty claims local.** The median probability margin of 0.029 belongs to [the December 9 Q4 comparison](https://github.com/carteakey/l3ms/blob/main/logs/results/qwen4-kld-20261209/README.md). It cannot establish that sampling erases a systematic shift. The 0.73-point standard error is for one accuracy estimate. These predictions are paired, and nearby tokens share context. Use the paired counts in the lead and drop the equivalence claim.

## Tighten the prose

- Cut “llama.cpp purists,” “faking the router” and the closing discussion of hostility. They ask the reader to take sides. The history of two defaults, both since reverted, already explains the skepticism.
- Lead the technical section with the distinction between caching the expert the model chose and changing which expert gets chosen. Then explain how prior, resident substitution and tail skip each change the result in different ways.
- Keep one short list of the settings you disable. Move the longer configuration block to the end or link the [tuning matrix](https://github.com/carteakey/l3ms/blob/main/docs/strata-tuning-matrix.md). Make “strict” mean the routing shortcuts are off. A quantized KV cache and different kernels can still change logits.
- Replace “today” with the date or drop the NemoChonk sentence. A top-1-only run is early evidence. The faster pinned chonk.cpp run still lacks a matching quality score.
- End on a practical check. Which weights did you load, which expert did the router request, and what happened when you repeated the same test with the shortcut off?

Keep the 426 cross-quant disagreements, the cost of another GPU and the proposed hidden regression tests in the new essay. This article can stand on the engineering question alone.
