# Testing the three adastrata targets on the RTX 4070

This is an integration test of [develop at 1333c7de6](https://github.com/carteakey/adastrata/tree/1333c7de6), with the existing Python control for each engine. [Plan and release gates](../../../docs/adastrata-consolidation.md). No serving config or model defaults changed.

## Build and compatibility

- A clean Git export of `bd6a31c8d` built all three targets and both ncx tests with CUDA 13.5.79, GCC 16.2.1, CMake 4.5.2 and Ninja 1.13.2. No engine or build-script changes followed in `1333c7de6`. Neither Ninja file referenced the existing vendor trees. All three help outputs matched the worktree builds.
- Built Strata, PolyStrata and ncx with the fork's [build script](https://github.com/carteakey/adastrata/blob/1333c7de6/tools/build-ada.sh). [Interface results](interfaces.jsonl) include candidate SHA-256 hashes and CUDA architectures from cuobjdump. All three contain only sm_89 device code.
- The [interface check](interfaces.py) found matching help schemas for 148 Strata and 79 PolyStrata options. The standalone option names in the read-only data section also match, including all 43 for ncx. Strata reports 0.1.66, ncx reports 0.1.96 and neither PolyStrata build accepts --version.
- The general serve schema check fails on the existing Glimmer and both existing ncx entries. Their help yields no parseable flags. Scanning entire CUDA executables also picks up short strings such as `--m2` outside the read-only data section. Treat this narrower comparison as a compatibility check only.
- The five profile unit tests and five installed control JSON checks passed. Qwen4 0.1.97 and Glimmer 0.1.90 remain external. The [memory experiment](../nemo-4070-20261229/README.md) and optional image batching stayed off.

## NemoChonk components

[CPU IQ tests](iq.txt) passed with one and eight threads. The [GPU encoder](vision.log) produced 1,196 tokens with no nonfinite values for the [dashboard fixture](dashboard.png). To repeat the [cancellation test](../nemo-vision-20261226/stop.py), provide the fixture at its original path `logs/results/nemochonk-iq3s-vision-20261224/dashboard.png`. It uses CPU vision and disables image caching. STOP at 0.35 s in a three-image request completed at 2.219 s. STOP at 4 s in the single-image request completed at 4.287 s. Both returned zero generated tokens. Each subsequent text request reproduced all eight reference tokens. See [protocol output](stop.txt) and [environment](components.env).

## Fixed-token comparison

[Results](quality.jsonl) and [harness](golden.py) compare the served IQ3_S Q8 KV engine, its repeat and the integrated binary. The candidate start was interrupted once. The retry reused the two completed control outputs and identical teacher IDs, verified with cmp. See the [retry environment](quality.env).

All 4,094 scored positions matched the reference top token in both runs. Next-token accuracy was 68.515% for all three. The largest absolute log-probability difference and top-64 divergence were both zero on the selected IDs. These checks cover the second halves of two 4,096-token sequences. They leave the full-vocabulary KLD gate open.

## Private router results

The [per-start summary](summary.jsonl) reports six warmups and four measured prompts per arm. Each candidate ran between two fresh starts of the serving executable. Treat small differences as run variation. The independent clean build used efficiency cores during the NemoChonk comparisons and ended before the final control completed.

| Model | Live before (tok/s) | Integrated (tok/s) | Live after (tok/s) | Candidate free VRAM at minimum |
|---|---:|---:|---:|---:|
| NemoChonk IQ3_S vision | 78.81 | 78.66 | 78.58 | 167 MiB |
| Qwen3.8 | 73.14 | 71.96 | 57.65 | 105 MiB |
| Inkling before retry patch | excluded | 118.72 | 125.66 | 283 MiB |
| Inkling with retry patch | excluded | 124.15 | 124.52 | 281 MiB |

[NemoChonk requests](nemo.jsonl) and [environment](nemo.env). All 14 response hashes matched across the three starts, including long recall, screenshot, arithmetic recovery and image history. First token for 18,054 input tokens took 9.329, 9.466 and 9.539 seconds. The lowest sampled free VRAM across starts was 101 MiB. The integrated build ran inside the control range.

[Qwen3.8 and Inkling requests](lean.jsonl) and [environment](lean.env). All six starts recalled the key at 19,803 and 20,697 tokens respectively. Qwen3.8 uses an explicit PCIe fraction and did not log an engine probe. Its second live run slowed across the last three prompts despite a 24.88 GB/s preflight. The measurements do not isolate the cause. A further [control](confirm.jsonl) averaged 68.01 tok/s with successful recall. Its [environment](confirm.env) and [half-second samples](confirm.csv) record PCIe generation, width, SM and memory MHz, temperature in Celsius, watts and GPU utilization percent, in that order. Treat the Qwen3.8 speed comparison as inconclusive. The first Inkling control failed the engine link gate and is retained for diagnosis.

## Inkling PCIe retry

The first Inkling control measured 24.94 GB/s before launch and 3.4 GB/s in the engine. This reduced the swap limit from 64 to 9. [Patch bff707d4d](https://github.com/carteakey/adastrata/commit/bff707d4d) extends the original four-copy probe only below 20 GB/s, for up to 1.5 seconds. It uses the actual measured peak. [Interface comparison](retry-interface.jsonl) found no flag changes.

The [CPU-only timing simulation](probe-test.sh) compiles the actual probe with a fake clock and CUDA calls. The [results](probe-simulation.txt) cover warm, waking, persistently slow and failed transfers. The last case returned zero and released both buffers.

[Patched comparison](poly.jsonl) and [environment](poly.env). The first live start again read 3.4 GB/s. Both series exited with a failed link check for that control alone. The patched warm start reached 24.9 GB/s and 64 swaps. The final live start reached 24.5 GB/s and 63 swaps. No speedup is established.

The [first-start check](cold.jsonl) after 12 idle seconds reached 24.9 GB/s without retrying. See the [environment](cold.env) and [engine readings](links.txt). To reproduce it, set `COLD_LINK=1` on a standalone `inkling-candidate` run.

The [isolated GPU test](probe-gpu.sh) compiled the original and patched probe functions and alternated them after six seconds of idle time on the RTX 4070. The original measured 3.34 and 3.35 GB/s. The patch initially measured 3.3 both times, then reached 24.80 and 24.36 GB/s in 274 and 170 ms total. [Raw output](gpu.txt) and [environment](probe.env) verify the cold-link fix independently of generation speed.

## Release decision

Keep all three targets on develop. Production requires the full quality gate in the plan, including ablations where applicable. Repeat the variable Qwen3.8 timings and qualify tool use, cache reuse and longer sessions separately. Keep the original controls and binaries until each model qualifies.

## Reproduction

Use the original revision for the first three models and the retry commit for the final Inkling series. Run from the serving checkout, with the fork built in `vendor/adastrata-integration`. Keep the existing local controls and teacher IDs. Use fresh output directories. Run the governor and GPU availability checks before each GPU job. The GPU slot stops the shared router and restores it on exit.

```bash
D=logs/results/adastrata-integration-20261229
A=vendor/adastrata-integration
out=$(mktemp -d)
python3 "$D/interfaces.py"
maintenance/gpu-slot.sh status
maintenance/cpu-power-state.sh check &&
  maintenance/gpu-slot.sh run --router-down --who ada-int --why "NCX fixed IDs" -- \
    python3 "$D/golden.py" "$out/teacher" "$A/build-ncx/ncx" > "$out/quality.jsonl"
maintenance/gpu-slot.sh status
maintenance/cpu-power-state.sh check &&
  maintenance/gpu-slot.sh run --router-down --who ada-int --why "Private router comparison" -- \
    python3 "$D/compare.py" "$out/arms" {nemochonk,qwen38,inkling}-{before,candidate,after} > "$out/arms.jsonl"
python3 "$D/summarize.py" "$out/arms.jsonl"
```

The [comparison](compare.py) builds one private router per start, preserves fit and sampling options, isolates writable expert profiles, and collects six warmups plus four 384-token probes. The first response time includes loading. Decode rates use completion tokens after the first token divided by elapsed streaming time. Report the arithmetic mean of the four probes. The [PCIe check](link.py) keeps the link busy for 1.5 seconds before taking the median of five pinned transfers. Shorter cold checks returned 3.35 to 6.73 GB/s and were rejected before loading weights. An Ardia desktop renderer using 12 MiB was explicitly allowed in the slot.
