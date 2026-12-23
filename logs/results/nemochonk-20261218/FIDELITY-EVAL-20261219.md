# How much intelligence can we preserve per gigabyte of VRAM, per dollar of hardware, and per second of inference?

NemoChonk Nano 95B-A7B Preview · RTX 4070 12 GB · 2026-12-19

**Keep the AtomicChat MXFP4_MOE shards.** The [ggml-org MXFP4 file](https://huggingface.co/ggml-org/NemoChonk-Nano-95B-A7B-Preview-GGUF/tree/f3fb9c7ea5b4f026692ac12c81666e7692a6ed2b) would take another 49.72 GiB. We already use its chat template, and we have no measured speed or quality advantage for its weights. Revisit it for a single-file loader requirement or a controlled conversion comparison.

The header comparison below is complete. The speed and quality numbers come from existing runs. **We have yet to measure conversion loss against Mistral or solve the same tasks across quants.** The [worker plan](WORKER-PLAN-20261219.md) still governs experiment order and RAM limits.

## What the files contain

[Mistral](https://huggingface.co/mistralai/NemoChonk-Nano-95B-A7B-Preview) ships the routed experts in MXFP4. [AtomicChat](https://huggingface.co/AtomicChat/NemoChonk-Nano-95B-A7B-GGUF) says it preserves those packed weights in MXFP4_MOE. The 56 expert tensors account for 90,194,313,216 of 95,192,439,439 parameters, **94.75%**. This describes storage. It says nothing about native FP4 arithmetic on Ada or the fraction of model quality retained. A token selects 10 of 512 experts per routed layer while shared weights see repeated use.

| Tensor group | Count | AtomicChat | ggml-org | Parameters |
|---|---:|---|---|---:|
| Routed up and down projections | 56 | MXFP4 | MXFP4 | 90,194,313,216 |
| Other matching Q8_0 matrices | 394 | Q8_0 | Q8_0 | 4,951,375,872 |
| Matching F32 tensors | 518 | F32 | F32 | 46,651,399 |
| Indexer projections | 8 | Q8_0 | BF16 | 98,304 |
| Attention and FFN mixing matrices | 72 | F16 | BF16 | 648 |

All 1,048 names and shapes match. The 80 type changes cover 98,952 weights. The indexer layers are 3, 7, 12, 17, 22, 27, 32 and 36. The mixing tensors split into 40 `hc_attn_mix` and 32 `hc_ffn_mix`. Metadata differs in name, tags, chat template and shard fields. A template change alone can change the input IDs.

The [launcher profile](../../../llama-swap.yaml) and both [auto](chonk-ab/run2/driver.log) and [pinned](chonk-ab/run3/driver.log) benchmarks override the embedded template with `--chat-template-file` pointing at `vendor/llama.cpp-chonk/models/templates/mistralai-NemoChonk.jinja`. The SHA-256 prefix of that file and ggml-org's decoded template is `4cd6d842cba2a13e`. AtomicChat embeds a simpler text template, `cc1ede0b07bfb931`. Keep the override fixed for a weight comparison. Test embedded defaults separately if evaluating an out-of-the-box client.

The [two local shards and checksums](THEORY.md) total 53,382,543,904 bytes. The single ggml-org base is 53,382,640,032 bytes, **96,128 bytes larger**. Its 3.53 GB MTP head and 1.83 GB vision projector are separate downloads. The earlier draft's 59.90 GB figure and bundled MTP claim do not describe this revision.

### How to reproduce the comparison

Read the first 24 MiB of each local shard and request bytes `0-25165823` of [the pinned ggml-org file](https://huggingface.co/ggml-org/NemoChonk-Nano-95B-A7B-Preview-GGUF/resolve/f3fb9c7ea5b4f026692ac12c81666e7692a6ed2b/NemoChonk-Nano-95B-A7B-Preview-MXFP4.gguf). Check HTTP 206 and Content-Range before reading. Parse the GGUF v3 directories, merge local entries by name, compare dimensions and types, then add each tensor offset to its file's 32-byte-aligned data start. The first 4,096 bytes matched at each of these offsets.

| Tensor | Local shard / byte offset | Remote byte offset | SHA-256 prefix of sample |
|---|---:|---:|---|
| `blk.3.ffn_up_exps.weight` | 1 / 2997070144 | 2997109568 | `5f992e9159027dec` |
| `blk.37.ffn_down_exps.weight` | 2 / 20058087040 | 51340689664 | `cea7bb3c2beac652` |
| `output.weight` | 1 / 19226912 | 19266336 | `a19186e05a184072` |
| `token_embd.weight` | 1 / 874877216 | 874916640 | `d2eee498692ef540` |

Only these four slices were compared byte for byte. The [ggml-org source record](https://huggingface.co/ggml-org/NemoChonk-Nano-95B-A7B-Preview-GGUF/blob/f3fb9c7ea5b4f026692ac12c81666e7692a6ed2b/.src_sha) names `8b1fcd46eae2d962c3ccdab0d1dc929990ac2a07`. Confirm AtomicChat's source revision before attributing any difference to conversion alone.

## What we measured on AtomicChat

| Run | Decode, four-prompt mean | Warm prefill, passes 2 and 3 | Minimum available RAM |
|---|---:|---:|---:|
| [chonk.cpp auto](chonk-ab/run2/summary.json) | 29.50 tok/s | 656.43 tok/s | 47,880 MiB |
| [chonk.cpp pinned, 2,048 microbatch](chonk-ab/run4/summary.json) | 49.50 tok/s | 660.56 tok/s | 1,403 MiB |
| [chonk.cpp pinned](chonk-ab/run3/summary.json) | 49.33 tok/s | 854.37 tok/s | 1,553 MiB |

All three used 6,144 context and no MTP. The auto and final pinned rows used a 4,096 microbatch and 4,608 MiB expert cache. The 2,048 run had 5,376 MiB of cache. The prompt labelled `pp4096` contained **4,325 tokens**. The fastest pass was 854.77 tok/s. GPU graph cache lookup and fill also changed, so this comparison cannot isolate pinning. The router smoke test exercised auto only. These rows predate chonk.cpp v1.2.0.

On the same six short prompts, the Strata median rose from [19.05](second/0/ledger.jsonl) to [42.43 tok/s](sweep/champ-v4/2/ledger.jsonl) after excluding the warmup. [OMNI-V4](sweep/champ-v4/README.md) averaged 50.17 tok/s on longer replies without MTP at 2,048 context. MTP-2 peaked at 67.25 on counting and averaged 49.75. The [Strata prompts](sweep/steady.py) include cartography, scientific discoveries and squares. The [chonk.cpp prompts](chonk-ab/run_chonk_lib.py) include clocks, cities and a repeated sentence. Rerun on identical inputs before ranking engines by small differences in decode.

| Teacher-forced comparison against llama.cpp FP16 KV | Top-1 agreement | Mean KLD |
|---|---:|---:|
| [Reference rerun](../nemochonk-kld-20261218-omni4pre8/README.md) | 99.976% | ≈0 |
| [chonk.cpp auto, Q8_0 KV](chonk-ab/run4/chonk-kld-8chunk.log) | 97.994% | 0.003345 |
| [Strata OMNI-V4, no MTP](../nemochonk-kld-20261218-omni4pre8/README.md) | 91.610% | Unmeasured |

Eight chunks of 1,024 tokens supplied 4,088 scored positions. Strata disagreed 343 times, including 24 picks outside the reference top five. The auto run's median KLD was 0.000615, p99 was 0.028662 and the maximum was 1.898550. Inspect outliers on the same prefixes. A near tie can flip the winner with little change in probability, while a change further down the distribution can leave the winner untouched.

The [auto quality run](chonk-ab/run4/task-output.txt) used 5,632 MiB of expert cache. **The pinned speed configuration has no matching KLD result.** Agreement measures how often the engines pick the same next token. Accuracy measures how often they pick the actual next token. Both engines can agree on a mistake introduced by conversion.

## Three questions for the next evaluation

1. **Does the engine change the answer?** Start here with the existing shards. Match the candidate's effective load mode, expert cache, KV type and binary. Freeze one expert profile and clone it per run. Replay identical token IDs with a fresh same-GGUF llama.cpp FP16 KV reference and reference rerun. Save full-vocabulary logits or mark KLD unavailable. Record top-1, next-token accuracy, mean and tail KL(reference ‖ candidate), and one-switch-off comparisons. Apply the repository's serving criteria, including accuracy within one binomial standard error and KLD well below 0.013. Exercise real decode separately because batching can bypass the graph path. Skip pinned runs that fail memory admission.
2. **What did conversion cost?** Get reference logits from the exact [released checkpoint](https://github.com/mistral/Mistral5-NemoChonk-Preview) on a capable host. Freeze the tokenizer, rendered prompts, token IDs, vocabulary order, positions, evaluation corpus and sampling settings. Compare GGUFs in one engine with FP16 KV and no speculation. Report cross-runtime drift separately where measurable. Without a matched checkpoint and runtime, label the observed gap as combined or relative to MXFP4_MOE. The same-GGUF serving threshold cannot establish conversion fidelity.
3. **Does the difference cost working fixes?** [Frotag's Q4 debugging report](https://news.ycombinator.com/item?id=50945755) describes special-casing visible tests. Give every arm the same held-out bugs, clean revisions, tools, paired seeds and time and token limits. Keep regression tests hidden. Score first attempts on both suites, count visible-only passes, log timeouts and have reviewers blind to the arm inspect suspicious fixes. Include a case where the obvious patch breaks an adjacent path. Compare paired outcomes and uncertainty across tasks. Trace disagreements on a common prefix before the outputs diverge.

| Candidate from [AtomicChat](https://huggingface.co/AtomicChat/NemoChonk-Nano-95B-A7B-GGUF) | Decimal GB | Purpose |
|---|---:|---|
| MXFP4_MOE | 53.38 | Existing local baseline with native expert format |
| IQ2_XXS | 28.95 | First smaller comparison, saves 24.43 GB |
| Q4_K_M | 59.05 | Requantizes experts to Q4_K and Q6_K despite being larger |
| Q3_K_M | 47.57 | Intermediate size |
| IQ2_M | 34.71 | Second low-memory option |

Start with the original, MXFP4_MOE and IQ2_XXS. Check actual tensor types for each build. Several matrices can change together. A difference between recipes alone cannot identify the responsible tensor group.

Report **working fixes per hour** as successes divided by total wall time including failures and retries. Show first-attempt pass rate, time to first correct patch, cold and warm timings, peak VRAM, minimum available RAM and hardware cost alongside it. Use a consistent whole-system price and date before reporting fixes/hour per dollar or per GiB of peak VRAM. Mark off-host reference runs separately. One desktop cannot establish a hardware price curve.

### Further reading from the draft

[Plotly's analytics evaluation](https://plotly.com/blog/mistral-5-nano-plotly-data-analytics-bench/) and [\_\_mharrison\_\_'s tabular comparison](https://news.ycombinator.com/item?id=50945511) suggest other tasks to test. Neither measures this local conversion. For engine provenance see [llama.cpp Nano support](https://github.com/ggml-org/llama.cpp/pull/35028), [MTP support](https://github.com/ggml-org/llama.cpp/pull/35052), [Strata PR 10138](https://github.com/Niko1221/Strata/pull/10138), [adastrata](https://github.com/carteakey/adastrata) and the [chonk.cpp v1.2.0 audit](chonk-upstream-update-20261219.md).
