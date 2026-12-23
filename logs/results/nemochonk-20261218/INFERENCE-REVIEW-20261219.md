I went through the NemoChonk experiment history, raw benchmark results, quality evaluations, recovered engine patches, upstream audits, and current serving configuration.

**My recommendation is to prioritize getting chonk.cpp's 49 tok/s performance without consuming nearly all of the machine's RAM, while continuing Strata as the higher-ceiling research path.**

There is still meaningful headroom on the 4070.

## 1. Where we stand

NemoChonk Nano 95B-A7B, AtomicChat MXFP4_MOE, RTX 4070 12 GB, 64 GB DDR5.

| Engine / configuration | Decode tok/s | ~4K prefill tok/s | Startup | Min available RAM |
|---|---:|---:|---:|---:|
| Original llama.cpp CPU | 9.91 | — | 55s | — |
| Original llama.cpp GPU cache | 19.36 | — | 26s | — |
| Strata OMNI-V4 | **50.17** | 222 | **7s** | 48,296 MiB |
| Strata OMNI-V4 MTP-2 | 49.75 | — | 8s | — |
| chonk.cpp auto | 29.50 | 659 | 19s | 47,880 MiB |
| chonk.cpp pinned, ub2048 | 49.50 | 662 | 59s | 1,403 MiB |
| **chonk.cpp pinned, ub4096** | **49.33** | **855** | 57s | 1,553 MiB |
| chonk.cpp pinned, MTP-2 | 47.90 | — | — | 1,008 MiB |

The original measurements were short-prompt medians. The later decode measurements are steady-state means. The prefill measurements also use different harnesses, so these are directional comparisons.

We've already achieved roughly 5× the original CPU decode throughput. The biggest remaining differences between engines are prefill, memory consumption, startup time and quality.

[Benchmark history](NEXT-PLAN.md) · [Strata sweep](sweep/champ-v4/README.md) · [chonk.cpp results](chonk-ab/run3/summary.json)

### Quality

| Engine | Top-1 agreement | Mean KLD |
|---|---:|---:|
| llama.cpp f16 reference rerun | 99.976% | ~0 |
| chonk.cpp auto | **97.994%** | **0.003345** |
| Strata OMNI-V4 | 91.610% | Unmeasured |
| chonk.cpp pinned | Unmeasured | Unmeasured |

Strata's 8.37 percentage-point gap from the reference floor deserves investigation. The pinned chonk.cpp configuration still needs its own quality evaluation.

### Live status

- The 6K-context chonk.cpp profile is deployed.
- Only auto mode has passed a live router smoke test.
- `llama-swap` is currently intentionally stopped.
- The GPU was idle when checked.
- Available RAM was approximately 46 GiB, below the launcher's 50,000 MiB pinning threshold.

Consequently, launching NemoChonk under the observed memory conditions would select the **29.5 tok/s configuration**.

## 2. An important finding from reading the engine source

I think we've overlooked something significant about the pinned-memory breakthrough.

The [launcher](../../../maintenance/nemochonk-chonk-serve.sh#L7) says auto mode pins approximately 61% of the experts. However, I checked the actual engine source and the deployed service's journal.

- CUDA host registration defaults to **disabled on Linux** in this build.
- The live auto-mode log reports all 44.62 GiB of experts as memory-mapped.
- The pinned benchmark explicitly reports all 28 MoE layers performing cache lookup and filling inside the CUDA graph.
- The equivalent in-graph initialization message is absent from the live auto-mode smoke.

The engine requires every relevant expert tensor in a cache group to be GPU-accessible before enabling that path.

[CUDA registration logic](../../../vendor/llama.cpp-chonk/ggml/src/ggml-cuda/ggml-cuda.cu#L189) · [Cache eligibility](../../../vendor/llama.cpp-chonk/src/llama-moe-cache.cpp#L2101) · [Prefetch eligibility](../../../vendor/llama.cpp-chonk/src/llama-moe-cache.cpp#L2944)

**The 67% decode improvement potentially combines three separate effects.**

1. Faster pinned-memory transfers.
2. GPU-side expert cache lookup and filling.
3. Shortcut-MoE prefetch overlapping transfer with computation.

We haven't independently measured their contributions. That is where I would start.

## 3. What I would pursue next

| Priority | Experiment | Potential | Effort |
|---|---|---|---|
| P0 | Isolate the pinned-memory speedup | Very high | Low |
| P0 | Complete pinned and Strata quality gates | Essential | Medium |
| P1 | Partial pinning with GPU cache lookup | Very high | Medium–high |
| P1 | New chonk.cpp v1.2 optimizations | High | Medium |
| P1 | Strata grouped tensor-core prefill | Very high | High |
| P2 | Strata zero-copy and asynchronous expert fetching | High | Medium |
| P2 | Extend usable context to 16K–64K | High practical value | Medium |
| P3 | Revisit speculative decoding | Uncertain | Medium |

### A. Isolate the pinned-memory breakthrough

We can do the first investigation with the existing binary.

| Arm | Load mode | In-graph cache | Prefetch |
|---|---|---|---|
| A | auto | Default | On |
| B | none | Off | Off |
| C | none | On | Off |
| D | none | On | On |

The relevant switches already exist.

```bash
LLAMA_MOE_CACHE_IN_GRAPH=0
LLAMA_NEMOCHONK_MOE_PREFETCH=0
```

This would tell us how much of the improvement comes from memory placement, GPU cache management and prefetch individually.

I would also test `--cache-ram 0` separately. The pinned benchmark accumulated 553 MiB of prompt-cache state despite requesting uncached prompts. Every few hundred MiB matters at this memory limit.

### B. Build a hybrid pinned-memory mode

**This is my highest-value engineering bet.**

Currently, the two practical choices are approximately 29.5 tok/s with memory-mapped weights or 49.3 tok/s with 44.6 GiB of pinned experts.

I'd prototype:

- A configurable 16–32 GiB pinned expert budget.
- Separate cache groups for pinned and pageable layers.
- GPU-side lookup and prefetch for eligible groups.
- A bounded asynchronous staging buffer for remaining experts.
- Placement based on measured transfer demand per layer.

The existing cache eligibility check makes grouping especially important. Simply increasing the pinning budget may leave the fast path disabled.

Our recovered [Strata decode-prefetch prototype](../../../.local/nemochonk-recovery/nemopin/strata-decode-prefetch.md) already contains useful ideas for this.

**Engineering target:** 45–50 tok/s decode, 750+ tok/s prefill and at least 8 GiB available host RAM. These are proposed targets, with no measured hybrid result yet.

### C. Selectively port newer chonk.cpp improvements

The December 19 upstream audit identified several promising changes.

| Change | Why pursue it |
|---|---|
| Prefill stream lookahead | Overlap upcoming expert transfers with current computation |
| Split-join synchronization | Reduce synchronization stalls |
| MXFP4 few-row MMQ (`fc811bad`) | Improve small-batch and speculative verification kernels |
| Cache-fill CTA tuning | Tune PCIe fetching for the 4070 |
| Recurrent rollback (`67c5ad3`) | Reopen efficient MTP verification |

I would test lookahead and split-join first.

The newer chonk.cpp patch stack conflicts with our existing llama.cpp base. Its published RTX 3090 improvements also have substantial control variance. We should isolate individual features on the known working build.

[Upstream chonk.cpp audit](chonk-upstream-update-20261219.md)

### D. Continue Strata as a serious challenger

Strata still has two compelling advantages. It reaches approximately 50 tok/s with a seven-second startup and substantially less host-memory pressure.

The newer upstream audit uncovered particularly relevant changes.

| Commit | Optimization |
|---|---|
| `f44ec65` | Tensor-core grouped GGUF MoE prefill |
| `655888e`, `c1a08e4`, `37cad7f` | Pinned arenas and direct expert DMA |
| `cc9a35f` | Zero-copy CPU expert output |
| `693deb0` | Mapped memory kernel copies |
| `89e6b4c` | Reduce unnecessary GPU scratch allocation |
| `29a070a` | Limited-VRAM chunk accounting |

**`f44ec65` is the most interesting prefill candidate.** The saved upstream audit reports 355–360 to 612–633 tok/s on an RTX 3070 using IQ3_XXS. Our MXFP4 implementation needs its own measurements.

Before pursuing these, I would resolve the Strata quality discrepancy and review the upstream correctness fixes, particularly the MXFP4 warp-divergence fix `1f3cedc`.

[Strata and PolyStrata upstream audit](../../../.local/nemochonk-recovery/upstream-pr-audit-20261219/README.md)

### E. Increase usable context

The current deployed configuration is only 6K.

The pinned engine log shows approximately 32 MiB of KV buffers at 6K, alongside approximately 30 MiB of recurrent state. That makes longer context worth exploring on this hybrid architecture.

I'd test:

- 8K
- 16K
- 32K
- 64K

Measure actual allocations, retrieval accuracy, prefill, decode degradation and expert-cache displacement at each step.

A reliable 32K model at 45 tok/s would be considerably more useful for coding and document work.

## 4. How much faster could we realistically go?

The existing [hardware analysis](THEORY.md) gives us a useful starting point.

| Component | Estimated cost per token |
|---|---:|
| Dense GPU weights | 10.1 ms |
| Active expert weights | 892.5 MiB |
| Pinned chonk.cpp small-batch cache hit rate | 79.62% |
| Estimated expert miss traffic | 182 MiB |
| Miss transfer at 25.15 GB/s | 7.6 ms |
| Current 49.33 tok/s | 20.3 ms/token |

A simplified serialized bandwidth model gives approximately **56.5 tok/s** before accounting for other operations. Overlapping transfers and computation can improve on that model.

Here's how I would set our next research targets.

| Metric | Current best | Next target | Stretch target |
|---|---:|---:|---:|
| Sustained decode | 50.17 | 55–60 | 65–75 |
| ~4K prefill | 855 | 1,000 | 1,200 |
| Available RAM with fast chonk.cpp | 1.5 GiB | 8 GiB | 12 GiB |
| Fast chonk.cpp startup | 57s | 30s | 20s |
| Qualified serving context | Pending | 16K | 64K |

These are research goals. Sustained 70+ tok/s would probably require substantially better overlap or effective speculation.

## 5. What I would deprioritize

We've already collected useful negative results.

- **Increasing the pinned GPU expert cache.** 5,888 MiB delivered 47.89 tok/s versus 49.33 at 4,608 MiB.
- **25% CPU share in chonk.cpp.** Slower across the tested configurations.
- **Existing MTP-2 implementation.** Strata averaged 49.75 tok/s and chonk.cpp averaged 47.90. The 67.25 tok/s Strata peak was an individual probe.
- **Widening Strata's AVX2 group to 32 tokens.** Regressed prefill by 22–25%.
- **The existing Strata GPU cold-prefill implementation.** Significant measured regression.
- **Wholesale upstream replacements.** Both the engine dependencies and numerical behavior need isolated evaluation.

## 6. The next benchmark campaign I'd run

**Phase 1 — Establish trustworthy controls**

Fix the benchmark harness to use exact token lengths, six or more valid steady probes, bracketed controls and frozen expert profiles. The current chonk.cpp `pp4096` prompt actually contains 4,325 tokens, and Strata measured decode at 2K context versus chonk.cpp's 6K.

**Phase 2 — Explain the 29 → 49 tok/s jump**

Run the four memory/cache experiments above and record GPU cache eligibility, PCIe traffic, actual pinned bytes, RAM pressure and end-to-end latency.

**Phase 3 — Recover RAM and improve speed**

Prototype the hybrid pinned-memory approach, then evaluate the isolated chonk.cpp lookahead and split-join changes.

**Phase 4 — Challenge with Strata**

Resolve the [KLD integration blockers](../../../.local/nemochonk-recovery/review/patch-review-2-kld.md), run the quality gate, then evaluate grouped prefill and zero-copy fetching. Leave the [scratch allocator patch](../../../.local/nemochonk-recovery/review/patch-review-2-scratch.md) on hold until its correctness issues are resolved.

Every promotion should retain the identical-token quality comparison, reference noise floor, next-token accuracy measurement, KLD threshold and full-context stability checks.

---

**My vote is to spend the next optimization window on understanding GPU-side expert caching and partial pinning.** We already have the throughput to make this 95B model practical. Recovering host RAM while preserving that throughput would make it a much better daily driver and give us a cleaner foundation for chasing 60+ tok/s.

I reviewed the existing evidence and live state only. No benchmarks, builds, file modifications, worker resumptions or service restarts were performed. The router remains paused.
