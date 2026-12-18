# L3MS repository review | 2026-12-14

**Make every performance and quality claim traceable to the exact configuration that produced it.** L3MS already has strong hardware-specific benchmarks, quality gates, incident reports and regression tests. The biggest gap is that the router, benchmark scripts and dashboard can disagree about what a model ID represents.

This review covers the working tree at `b1a73f4`, including local edits. The priorities below are recommendations. [GitHub Issues](https://github.com/carteakey/l3ms/issues) tracks committed work.

## Suggested priorities

| Priority | Improvement | Estimated effort |
|---|---|---|
| P0 | Align serving, benchmark and dashboard configurations | Medium |
| P0 | Fix router reload and configuration recovery | Small |
| P1 | Make benchmark results reproducible and traceable | Medium |
| P1 | Consolidate GPU resource management | Medium |
| P1 | Give Rust modules ownership of their state | Large |
| P2 | Simplify documentation and onboarding | Small |
| P2 | Separate experimental tooling from supported workflows | Medium |

## 1. Resolve the served profile once

At review time, four sources described the primary model differently.

| Source | What it reported |
|---|---|
| [Router configuration](llama-swap.yaml#L144) | Qwen4 IQ3_XXS with DFlash 2, 218.2 tokens/s sampled |
| [README](README.md#L112) | Qwen3.8 Flash Next as the startup preload |
| [Dashboard metadata](docs/dashboard-meta.json#L11) | Qwen4 Q4_K_XL with MTP, 131.2 tokens/s |
| [Qwen4 quality harness](bench-models/qwen4-strata-kld.sh#L22) | The `served` arm uses the old Q4 configuration, now the fallback |

Regenerating the dashboard in memory paired the new DFlash 2 launch recipe with the old Q4 benchmark metadata. The [dashboard generator](docs/generate_dashboard_data.py#L647) checks profile IDs, but the primary ID survived the change of weights and drafter. The two throughput figures also come from different measurements. The [December 11 experiment](logs/results/qwen4-iq3xxs-kld-20261211/README.md) records the sampling settings and CPU governor caveat.

Keep [llama-swap.yaml](llama-swap.yaml) authoritative. Resolve each profile's engine, weights, flags and environment once for the TUI, benchmark harness and generated documentation. Preserve historical results under the configuration that produced them. Have CI catch mismatches even when the profile ID stays the same.

## 2. Make reload and recovery trustworthy

- [Router reload](src/swap_yaml.rs#L513) signals every matching process and counts a signal even when `kill` exits unsuccessfully. With a resident model on port 8089, the new preload can race the old server. Target the managed user service, prefer a restart in that case and verify the expected router state before reporting success.
- [Delete and undelete](src/app/serve_configs.rs#L73) discard rollback errors and can still report that the YAML was restored. Share backup, validation and rollback logic across edit, delete and restore. If recovery fails, report the failure and show the backup path.

Test failed signals, a resident preload returning on the same port, and a failed rollback after an invalid edit.

## 3. Preserve experiment identity

The [quality reader](src/quality_results.rs#L53) selects the newest result by profile ID and date. The [engine overview](src/app.rs#L4581) treats the presence of a row as evidence of a check. A new binary or quant can therefore inherit an older result.

Record a fingerprint of the engine revision and binary, weights and quant, effective flags and environment, KV settings and drafter. Store hardware, power state, evaluation dataset and methodology alongside it. Keep the reference, noise floor and ablations with the run.

The TUI could distinguish **verified**, **stale**, **unmeasured** and **regressed** results. A good regression test would change only the drafter under an existing profile ID and confirm that the previous result becomes stale.

Possible future CLI commands for this workflow include the following.

```bash
l3ms experiment run qwen4 --against current
l3ms experiment compare baseline candidate
l3ms experiment reproduce <run-id>
l3ms promote <run-id> --dry-run
```

## 4. Use one GPU resource policy

The [shared heavy-job slot](bench-models/bench-env.sh#L365) already checks lock contention, available RAM and GPU ownership. The [Qwen4 speed harness](bench-models/bench-qwen4-speed-ab.sh#L37) and [Inkling quality harness](bench-models/inkling-quality.sh#L36) still use independent memory checks.

Use the shared slot across heavy jobs, recheck RAM before each arm and restore the prior router state on exit. Add the [mocked heavy-slot tests](bench-models/test-heavy-slot.sh) to [CI](.github/workflows/rust.yml).

## 5. Split the workbench incrementally

The review counted roughly 71,000 Rust lines across the top two levels of `src/`. [app.rs](src/app.rs) held 13,817 lines, including about 5,460 lines of tests. The existing [chat](src/app/chat_ops.rs), [download](src/app/downloads.rs) and [serving](src/app/serve_configs.rs) extractions provide a starting point.

Start with chat. Move request state, streaming, cancellation and session persistence together, using the existing lifecycle tests to preserve behavior. Leave event dispatch and coordination in the app. Apply the same approach as other workflows change.

| Module | Responsibility |
|---|---|
| App | Event loop and coordination |
| Chat | Sessions, streaming and cancellation |
| Catalog | Model discovery and profile resolution |
| Serving | Router control and configuration transactions |
| Experiments | Benchmark runs and quality evidence |
| Resources | GPU, memory and process ownership |
| UI | Rendering and input |

## 6. Improve the first five minutes

Lead the README with a workbench screenshot, the three inference lanes, current performance and VRAM requirements linked to the measurement method. Give newcomers a short path to explore the stack without starting a model. Distinguish portable functionality from KPC-specific deployment steps. Link out to historical tuning notes and label experimental scripts separately from supported workflows.

## Feature ideas

| Idea | Operator benefit |
|---|---|
| `l3ms doctor` | Find missing weights, broken symlinks, invalid configs, build drift and unmet hardware requirements |
| VRAM planner | Estimate whether a model, context and KV combination will fit before launch |
| Experiment comparison | Compare throughput, time to first token, quality, RAM and VRAM together |
| Regression detection | Flag performance or quality losses after engine refreshes |
| Portable runtime manifests | Reconstruct a known installation on another machine |
| Workload-based model selection | Use measured results to recommend profiles for coding, reasoning, vision or long context |

## Verification at review time

| Check | Result |
|---|---|
| Rust tests, offline and locked | 712 passed, 4 ignored |
| Serving configuration with local path verification | Passed |
| Heavy-job resource guard | 12 passed |
| Dashboard Python tests | 15 passed |
| In-memory dashboard regeneration against the checked-in payload | Mismatch |

The review used existing benchmark records. It ran no GPU benchmarks and restarted no services.
