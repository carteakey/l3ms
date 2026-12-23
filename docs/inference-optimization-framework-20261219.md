# My assessment of L3MS as an inference optimization framework

I think you've built something considerably more interesting than a local model manager. **L3MS is evolving into a hardware-specific inference research and experimentation platform.**

The [NemoChonk investigation](../logs/results/nemochonk-20261218/INFERENCE-REVIEW-20261219.md) demonstrates its potential particularly well.

| Capability | My assessment |
|---|---|
| Hardware-aware optimization | 9/10 |
| Experimental methodology | 8/10 |
| Quality evaluation | 8/10 |
| Evidence preservation | 8/10 |
| Serving integration | 9/10 |
| Experiment reproducibility | 6/10 |
| Automated experimentation | 6/10 |
| Portability across machines | 4/10 |

These are qualitative assessments based on reviewing the repository.

## What's particularly good

### 1. You preserve negative results

This is arguably one of the repository's strongest properties.

We know that widening AVX2 groups failed, certain PCIe strategies regressed, MTP underperformed, and several optimizations behaved differently on Ada.

Future investigations can start from accumulated knowledge. That becomes increasingly valuable as you optimize more models.

### 2. Quality is a first-class concern

The teacher-forced comparisons, reference noise floors, KLD measurements, McNemar tests and ablation experiments make this substantially more rigorous than typical local inference benchmarking.

The [Strata tuning matrix](strata-tuning-matrix.md) is an excellent example of the methodology worth preserving.

### 3. You already have much of the necessary infrastructure

- [Hardware and environment capture](../bench-models/bench-env.sh)
- [Experiment fingerprinting](../maintenance/profile_resolver.py)
- [Quality evaluation](../bench-models/qwen4-strata-kld.py)
- [Benchmark result ingestion](../src/bench_results.rs)
- [Serving configuration validation](../maintenance/check-serving-configs.py)
- [Inference optimization skill](../.agents/skills/inference-optimisation/SKILL.md)
- GPU handoff, engine isolation, dashboards and a Rust workbench.

There is no compelling reason to introduce another experiment-management platform at this stage.

## Where repeatability breaks down

The NemoChonk investigation exposed several structural weaknesses.

| Problem | Example |
|---|---|
| Different measurement methodologies | Strata and chonk.cpp use different benchmark harnesses |
| Inconsistent workload definitions | `pp4096` actually contained 4,325 tokens |
| Mutable experimental inputs | Expert profiles silently recalibrate between runs |
| Incomplete runtime identity | The same serving profile selects either auto or pinned memory |
| Distributed evidence | Results, patches and reviews are scattered across Git, ignored directories and worker state |
| Manual conclusions | An agent must read multiple documents to establish the current champion |
| Incomplete promotion enforcement | A serving candidate exists while its exact quality configuration remains unverified |

I also checked the actual fingerprinting implementation. It already captures configuration, engine information and hardware, but the resolved NemoChonk arguments omit the launcher's runtime-selected load mode. That means two materially different experiments can share a profile signature.

**The methodology is more mature than the automation enforcing it.**

## What I would build next

I would make a **repeatable experiment** a first-class object in L3MS.

### One declarative experiment definition

For example, a proposed `experiments/nemochonk/pinning.yaml`:

```yaml
name: nemochonk-pinning
profile: nemochonk-95b-a7b

constraints:
  vram_mib: 12288
  min_available_ram_mib: 8192
  context: 6144

workload:
  prefill_tokens: [512, 2048, 4096]
  decode_tokens: 384
  warmups: 6
  probes: 6
  temperature: 0
  seed: 42

arms:
  - id: control
    load_mode: auto

  - id: pinned
    load_mode: none

  - id: pinned-no-prefetch
    load_mode: none
    env:
      LLAMA_NEMOCHONK_MOE_PREFETCH: "0"

quality:
  reference: llama-f16
  chunks: 8
  noise_floor: true
  require_kld: true
```

The proposed RAM constraint would deliberately disqualify today's fully pinned configuration for everyday serving.

### One execution interface

Eventually, something like:

```bash
l3ms experiment plan nemochonk/pinning
l3ms experiment run nemochonk/pinning
l3ms experiment compare nemochonk/pinning
l3ms experiment reproduce <run-id>
l3ms experiment report <run-id>
```

These are proposed commands, not existing functionality.

The framework would handle hardware checks, GPU isolation, randomized or bracketed execution, memory monitoring, quality evaluation and evidence collection.

### One immutable experiment directory

```text
experiments/results/<run-id>/
├── manifest.json
├── environment.json
├── workload.json
├── engine.json
├── arms/
│   ├── control/
│   ├── pinned/
│   └── pinned-no-prefetch/
├── metrics.jsonl
├── quality.jsonl
├── comparison.json
└── REPORT.md
```

Every run should preserve enough information to reconstruct the experiment, including engine commits, binary hashes, local patch hashes, model checksums, actual runtime flags and tokenized workload hashes.

### One consistent decision model

Each candidate should receive an explicit outcome.

- **Accepted** — reproducible improvement with quality and stability verified.
- **Rejected** — measured regression.
- **Inconclusive** — insufficient evidence or excessive variance.
- **Blocked** — correctness, memory or infrastructure problem.
- **Experimental** — promising result awaiting qualification.

This would allow an agent to determine the current state without reconstructing it from a long handoff document.

## How I would prioritize development

| Phase | Deliverable | Value |
|---|---|---|
| 1 | Unified benchmark workload and result schema | Comparable measurements |
| 2 | Immutable experiment manifests and runtime fingerprints | Reproducibility |
| 3 | Declarative A/B experiment runner | Repeatable optimization |
| 4 | Automated quality and promotion gates | Trustworthy serving |
| 5 | Experiment history and comparison in the Rust TUI | Discoverability |
| 6 | Automated optimization campaigns | Autonomous research |

Existing GitHub issues [#43](https://github.com/carteakey/l3ms/issues/43) and [#45](https://github.com/carteakey/l3ms/issues/45) already cover parts of this direction.

## The bigger opportunity

I would use NemoChonk as the first complete implementation of this workflow, followed by Qwen4 and Inkling to validate generality across architectures.

The long-term workflow could look like this:

```text
New model or engine revision
            ↓
Hardware and architecture analysis
            ↓
Theoretical performance ceiling
            ↓
Baseline measurement
            ↓
Identify bottlenecks
            ↓
Generate candidate experiments
            ↓
Controlled A/B execution
            ↓
Quality and stability evaluation
            ↓
Accept, reject or investigate
            ↓
Update serving recipe and evidence
```

An agent could then spend an overnight session systematically exploring optimizations while the framework enforces experimental integrity.

**My strongest recommendation is to invest in the experimentation framework alongside the next round of NemoChonk optimization.** Use the actual investigation to drive its design. Keep the existing Rust, Python, shell, Git and Markdown foundations, and extract shared functionality as repeated needs emerge.

That would turn every model optimization campaign into an investment in making the next one faster, cheaper and more reliable.
