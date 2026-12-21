> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/runs/20261219-185349/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Alloc-mode decode miss-fetch bracket — exploratory result

Run: `20261219-185349` · Candidate binary SHA-256 `84981ec6d7e9d0820290a62941bd3a422b5cd87dfaac71b890ee3263ec4d1fb9` · Governor `performance` · Router inactive · Frozen profile SHA-256 `514a096453add71954620346cc6b0ef647eca40a1dd8994727fa8baa4397b580`.

All arms used `--cuda-graph 0`, `NC_DEVICE_ROUTE=0`, 10 CPU threads, six warmups and six measured probes. Every measured probe had exactly 384 completion tokens, 383 rated decode tokens, and `finish=length`. C/B used `NC_PIN_MODE=alloc`, `NC_PIN_EXPERTS_GB=2`, and `NC_PIN_RAM_FLOOR_GB=8`; B added `NC_DECODE_GPU_MISS_OVERLAP=1` and `NC_DECODE_GPU_MISS_MAX=1`. Every C/B arm receipt showed 2.00 GiB pinned and 1/28 eligible layers; B showed a 3.2 MiB transient pool. Correctness was 7/7 exact on every arm.

## Measured decode

| Arm | Change | Mean t/s | Median t/s | Spread % | Startup s | Min MemAvailable MiB | Hit % |
|---|---|---:|---:|---:|---:|---:|---:|
| mech_a1 | no pin, no overlap | 50.774 | 50.925 | 29.10 | 8.01 | 46,484 | 76.82 |
| mech_c1 | 2 GiB alloc pin only | 53.725 | 53.827 | 12.19 | 10.51 | 46,301 | 76.88 |
| mech_b1 | pin + one-claim overlap | 49.004 | 49.042 | 25.07 | 10.51 | 45,318 | 75.77 |
| mech_c2 | 2 GiB alloc pin only, repeat | 52.607 | 52.075 | 15.43 | 6.51 | 45,765 | 76.58 |
| mech_a2 | no pin, no overlap, end control | 53.216 | 53.592 | 12.00 | 8.01 | 49,425 | 75.25 |

Raw rates, exact outputs, engine logs, IO, VRAM, and RAM receipts are in each arm directory and `summary.json`.

## Paired per-probe deltas

Each row compares the same six prompt indices, not independent prompt sets.

| Comparison | Mean delta t/s | Median paired delta t/s | Median paired % | Direction on six pairs |
|---|---:|---:|---:|---|
| C1 − A1 (pin effect) | +2.952 | +1.060 | +1.95% | 4 up, 2 down |
| C2 − A2 (pin effect repeat) | −0.609 | −0.607 | −1.22% | 2 up, 4 down |
| B1 − C1 (overlap effect) | −4.722 | −3.403 | −6.57% | 6 down |
| B1 − C2 (overlap effect vs repeat) | −3.603 | −2.325 | −4.57% | 6 down |
| A2 − A1 (control drift) | +2.442 | +0.686 | +1.35% | 4 up, 2 down |
| C2 − C1 (pin repeat drift) | −1.119 | −1.209 | −2.28% | 1 up, 5 down |

## Verdict and blockers

- **Pin-only is neutral within measured control drift.** The two C−A brackets disagree in sign; do not claim a pinning win.
- **One-claim overlap is a regression at this minimal setting.** B1 is slower on all six paired probes against both C1 and C2. Do not report B−A as the mechanism effect.
- **Do not sweep larger pin budgets or MISS_MAX=2/3 yet.** First establish whether claims/fetches actually occur and why the claim/readback path costs time.
- `gpu_miss_fetches` and `cpu_expert_misses` are not exposed by the current HTTP log (`counter_receipt_present=false`). Mechanism counter evidence is missing.
- Greedy text hashes drift across reference boots and are diagnostic only. Final-answer correctness passed; teacher-forced mechanism parity is a separate gate.
- Map mode failed on this driver and exposed fail-open error handling. Alloc mode succeeded in this run, but its failure paths share that defect. The follow-up review is `../../review/pin-failure-followup.md`. Fail-closed fixes, error-string receipts, fetch-byte parity, counter instrumentation, independent review, and the mandatory quality gate block any promotion.

This is an exploratory mechanism result, not a serving candidate or a quality-gate pass.
