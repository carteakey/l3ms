# When two Qwen4 predictions disagree, who got the token right?

December 19, 2026. Offline recount of existing Qwen4-35B-A3B predictions. No new inference.

A prediction counts as correct if its highest-ranked token matches the next token in the saved input. Both engines always receive the same text up to the prediction. This measures reproduction of a particular file, which can have many valid continuations.

| Pair | Same pick | Different picks | Only first correct | Only second correct | Different picks, both wrong |
|---|---:|---:|---:|---:|---:|
| llama.cpp IQ3 vs llama.cpp Q4 | 3,662 | 426 | 98 | 94 | 234 |
| llama.cpp IQ3 vs Strata IQ3 | 3,897 | 191 | 42 | 30 | 119 |
| llama.cpp Q4 vs Strata IQ3 | 3,640 | 448 | 100 | 92 | 256 |

- **llama.cpp IQ3** got 2,782 / 4,088 right (68.05%). **llama.cpp Q4** got 2,778 (67.96%). In the first comparison, they agreed on the right answer 2,684 times. The net difference was four tokens. Both used FP16 KV, with different weight recipes including the per-layer embedding table. The mean KL divergence from Q4 to IQ3 was [0.074651](../qwen4-iq3xxs-kld-20261211/llama-iq3xxs-vs-q4.log). Neither is the original unquantized model.
- **Strata IQ3** got 2,770 right (67.76%). In the second comparison, both picked the correct token 2,740 times. The net difference was 12 tokens. This comparison keeps the IQ3 GGUF and changes the runtime, including KV precision. Only top-1 predictions are available from Strata. The third pair changes both the weight recipe and the runtime.

The first two differences change direction across chunks. Give each chunk's difference as the first score minus the second score, measured in correct tokens. For the two llama.cpp references the differences are +7, +3, −1, −3, +1, +1, −7, +1. For the two IQ3 runs they are −1, −3, +7, −3, −1, +5, +4, +4. Eight chunks from a single [corpus](../qwen4-kld-20261209/corpus.txt) leave considerable uncertainty about other tasks. These counts establish neither a ranking of general capabilities nor equivalence.

## Recount method

1. Open the [December 9 Q4](../qwen4-kld-20261209/README.md) and [December 11 IQ3](../qwen4-iq3xxs-kld-20261211/README.md) llama.cpp log-probability files. The [calibrated test](../qwen4-strp-20261216/run-kld-gate.sh) names both host-local inputs. Read them with [the repository reader](../../../bench-models/qwen4-strata-kld.py). Both have 248,320 vocabulary entries and identical 8 × 1,024 token IDs with SHA-256 prefix `b2af2a053662a6fd`.
2. For each chunk use the argmax for input positions 512 through 1,022 against tokens 513 through 1,023. Resolve ties with the same descending sort as the repository comparator. One IQ3 row had tied maxima in the stored scores.
3. Read the [calibrated Strata 0.1.81 window hashes](../qwen4-strp-20261216/window-hashes/) in chunk order. Discard draft positions at or beyond the next window's start. Require one prediction for each of the 511 positions per chunk.
4. For each pair A and B and recorded next token T, tally A = B, A ≠ B with A = T, A ≠ B with B = T, and A ≠ B with neither correct. The four disjoint counts must sum to 4,088. Check against the original [agreement rows](../qwen4-strp-20261216/kld.jsonl) and [accuracy log](../qwen4-strp-20261216/kld-run.log).

## Timing example in the companion draft

From the [NemoChonk auto](../nemochonk-20261218/chonk-ab/run2/summary.json) and [pinned](../nemochonk-20261218/chonk-ab/run3/summary.json) chonk.cpp runs, use a 4,096 microbatch and 4,608 MiB expert cache. Estimate a request as 4,325 divided by warm prefill throughput plus 384 divided by decode throughput. Auto gives 19.606 s and pinned 12.847 s. The startup difference is 57.41 − 18.54 = 38.87 s. The crossover is 38.87 / 6.759 ≈ 5.75 requests. This illustration combines separate means, assumes fresh prompts and excludes queueing, tool time and any system memory contention. There was no six-request end-to-end timing test.
