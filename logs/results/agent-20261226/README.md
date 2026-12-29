# Agent workloads on the RTX 4070, 2026-12-26

Keep one slot on the daily IQ3_S profile for multi-turn agents. The two-slot build helps a short request arriving during a long read but costs long-task throughput and can lose the previous client's state. The MXFP4 split is a separate vision experiment. No live settings changed.

## One long read, then a short client

A 34,836-token prompt asked for a ticket at the beginning. A second HTTP client submitted a 20-token arithmetic question one second later. Times are median seconds from each client's own submission to first streamed token. All tickets and arithmetic answers were correct.

| Build | Trials | Short client | Long client |
|---|---:|---:|---:|
| Daily Strata 0.2.44, DMTP-5, conversation parking | 3 | 17.428 | 17.997 |
| PR 11742, one slot | 6 | 20.738 | 21.483 |
| PR 11742, two slots | 6 | 0.869 | 55.718 |

The controlled comparison used [Strata PR 11742](https://github.com/Niko1221/Strata/pull/11742) at 33ccd82b2 plus the local PCIe retry f8c7d5c8a, commit 3632e8432 in vendor/strata-ncx-11742. Both slot counts had speculation and parking off, the same GSQ-RCO IQ3_S GGUF and q8_0 KV. Two loads per count, three pairs each, in one/two/two/one order. Host link 24.9 GB/s in all four runs. The first unmodified PR trials in the ncx group saw 6.7–6.8 GB/s and are excluded. The daily profile is an operational comparator with different optimisations, not a controlled slot-count experiment.

## Returning to an agent conversation

The first prompt contained two named facts, followed by a question about one fact. A different conversation then asked a short question. The original client resumed with a question about the other fact. One sequence per length per configuration. All facts matched. The last prompt in the largest daily sequence had 125,307 tokens within a 131,072-token context.

| Approximate context | Daily cold | Daily immediate | Daily resumed | Daily cached on resume | Two slots immediate | Two slots resumed |
|---|---:|---:|---:|---:|---:|---:|
| 35K | 18.004 s | 0.176 s | 0.169 s | 34,861 | 0.156 s | 55.555 s |
| 64K | 33.123 s | 0.173 s | 0.190 s | 63,936 | 0.159 s | 100.954 s |
| 125K | 67.662 s | 0.246 s | 0.265 s | 125,293 | 0.221 s | 208.924 s |

Two slots reused 125,277 tokens immediately at the longest length and reported zero cached tokens on every interleaved resume. These were ordinary chat requests with no explicit slot affinity. This tests prefix reuse within one loaded model. It does not demonstrate KV sharing between different models.

## MXFP4 on MegaChonk v2.1.0

Both arms used on-demand GPU image encoding, a 1,536 MiB fit target, 128K context, and 20 of 28 layers pinned to keep the same memory budget. The only change was the CPU share of expert cache misses, from zero to 50% on four threads. This compares two experimental settings. The live vision profile still encodes on CPU. Results at full pinning may differ.

| Measure | GPU vision | GPU vision plus CPU split |
|---|---:|---:|
| Median screenshot decode, 12 requests per arm | 30.49 tok/s | 42.72 tok/s |
| Median time to first token | 4.214 s | 3.700 s |
| Median complete request | 5.391 s | 4.530 s |
| Text generation after images, two requests per arm | 30.57 tok/s | 38.21 tok/s |
| Single 81,544-token three-image request | 120.733 s | 117.497 s |
| Minimum free VRAM in three-image run | 714 MiB | 716 MiB |

The 24 short questions used the same screen with different run labels, six per load in control/split/control/split order. Each returned the job, duration and both error numbers. The long test asked about the first of three pictures and both arms answered the next arithmetic question correctly. Output lengths differed (77 vs 47 tokens), so the long run is a stability check. The two split runs after images varied from 34.15 to 42.27 tok/s. No claim of a uniform gain.

### Teacher-forced comparison

[Quality data](kld.jsonl) from [quality.py](quality.py), using the existing llama.cpp F16 reference, the same MXFP4 weights, eight 1,024-token chunks, one token per ubatch and 4,088 identical scored positions. The F16 rerun used the test engine. The two Q8 controls agreed. The split arm handled 640,831 CPU misses, the controls zero.

| Arm | Next-token accuracy | Agreement with F16 | Approximate KLD |
|---|---:|---:|---:|
| Reference | 67.857% | 100% | 0 |
| F16 rerun | 67.637% | 97.994% | 0.002756 |
| Q8, split off, both controls | 67.882% | 97.529% | 0.003020 |
| Q8, split on | 67.833% | 97.823% | 0.002901 |

The split's accuracy difference is within the reference's 0.73 percentage point binomial standard error. Approximate divergence uses the saved 16-bit log-probability rows. It excludes zero bins in the reference and clips candidate tails at the file format's lower bound. It is not an exact full-vocabulary KLD. The gate uses text only. Full-pin testing and image-specific validation are still needed before rollout.

## Qwen4, issue 74

Six greedy prompts per load, three prose and three code, up to 512 tokens each after a 64-token load probe. Engine 0.1.89, current vision config, identical seed profile copied for each arm and 6,161 expert slots. A fresh load here starts a new model process, with no OS page cache flush.

| Order or treatment | PCIe GB/s | Load to first token, seconds | Per-load median tok/s |
|---|---|---|---|
| Fresh, interleaved with switches | 3.3 / 3.4 / 3.4 | 14.37 / 24.36 / 30.36 | 222.9 / 227.3 / 228.8 |
| Switch from Gemma QAT | 25.0 / 24.9 / 25.0 | 24.06 / 17.98 / 17.96 | 210.7 / 207.0 / 229.5 |
| Separate fresh runs with PCIe wake-up | 25.0 / 25.0 / 25.0 | 32.43 / 37.36 / 16.35 | 152.5 / 237.3 / 225.1 |

The wake-up added 0.908 / 0.921 / 0.929 seconds before the measured load. It raised the probe reading but did not stabilise generation. The unprimed starts fail the 20 GB/s comparison threshold and remain diagnostic only. These runs do not resolve the original retired Q4 profile case. Keep the current launcher.

## Evidence

[Per-request measurements](measurements.jsonl) omit answer text and omit decode rates on short or single-chunk replies. First token includes reasoning if emitted. Only named checks validate content. The six Qwen4 decode probes check for nonempty replies. All tests used the private router and the GPU slot with the shared router down. Local raw logs, configs and temporary KLD tensors are excluded from Git.

Run [run.py](run.py) from the serving checkout with a fresh output directory followed by the arm names below. Save stdout as GROUP.jsonl, next to the GROUP directory. [summarize.py](summarize.py) checks the logs and creates the compact measurements. The original checkout provides the dashboard fixture and vendor trees. The first ncx group used unmodified PR 11742 and the repeat group used the rebuilt version with the PCIe retry. Each arm starts a separate private router.

- ncx: one1 two1 daily two2 one2
- q4: qcold1 qswap1 qcold2 qswap2 qcold3 qswap3
- hybrid: mxbase1 mxsplit1 mxbase2 mxsplit2
- repeat: qprime1 qprime2 qprime3 one1 two1 two2 one2
- stress: mxsplit-stress mxbase-stress
