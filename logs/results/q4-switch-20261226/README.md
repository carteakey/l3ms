# Qwen4 after a model switch and Gemma sampled chat, 2026-12-26

## Qwen4, issue #74

The retired Q4 profile was the previous source model. This test switched from Gemma 4 26B QAT instead.
With Strata 0.1.89 and the daily vision config, the extra warm-up lost to both neighbouring controls twice.
Keep the deployed command. The cause of the original Q4-to-IQ3 slowdown remains open.

| Order | PCIe GB/s | Median decode tok/s | Load to first token (s) | Seconds after load probe including extra warm-up |
|---|---:|---:|---:|---:|
| Cold start, excluded | 3.4 | 185.12 | 36.410 | 16.96 |
| Control 1 | 25.0 | 236.16 | 35.972 | 14.11 |
| Extra warm-up 1 | 25.0 | 228.84 | 18.063 | 17.68 |
| Control 2 | 25.0 | 233.81 | 17.849 | 14.31 |
| Extra warm-up 2 | 25.0 | 217.14 | 19.031 | 18.45 |
| Control 3 | 24.9 | 233.88 | 29.019 | 14.16 |

Each load used a fresh copy of the same expert profile and a 32-token probe.
The candidate added a request for up to 512 tokens before the measured prompts.
The last column sums TTFT and generation for all requests after the probe.
Startup varied substantially. The cold start fell below the 20 GB/s threshold and cannot establish causation.
The router log prints cumulative probe history after each load. Read the last probe of each group.

## Gemma 4 26B on llama.cpp b13300

The existing Q8_0 profile reached 74.53 tok/s between MTP controls at 66.39 and 66.66.
Both image checks passed in each arm. The profiles differ in drafting, KV precision, fit target and CUDA graph settings.
The KV-only test with a common fit target of 1536 MiB gave mean KLD 0.081196 and 89.139% top-token agreement
against F16 across 4088 positions. F16 repeated at 0.000000 and 100%. Do not promote Q8_0.
This measures teacher-forced agreement, not task accuracy. See [quality rows](kld.jsonl).

With the MTP profile's F16 KV, graph setting and fit target held fixed, removing the draft flags gave 62.70 tok/s between 66.57 and 65.40. The screenshot took 6.4 seconds between 5.3 and 5.2. Keep MTP. The F16 candidate uses the plain ID only in the private router. All twelve image checks across both comparisons passed.

## Method

Run from the serving checkout with the GPU slot and shared router down. Use a fresh copy of the scripts to preserve evidence.
Run switch.py for rows.jsonl, gate.sh NEW_OUTPUT_DIRECTORY for the quality logs and gemma.jsonl, and switch.py --f16 for f16.jsonl.
Redirect Python stdout to the corresponding JSONL file and stderr to a log. Run python3 summary.py FILE.jsonl here to reproduce medians.
Each arm used the first three prose and first three code prompts from qwen4-quick-suite.py with seed 42, top-p 0.95, top-k 20, thinking off.
Qwen used temperature 0 and a 512-token limit. Gemma used 0.6 and 384. Medians exclude load and warm-up prompts.
Image probes used greedy decoding on the local zebra and dashboard fixtures. The private router switched models before the image probe contacted the engine directly.
These short tests do not qualify long context or a new default. The first Gemma comparison in rows.jsonl was exploratory.
