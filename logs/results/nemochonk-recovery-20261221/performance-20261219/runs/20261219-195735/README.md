> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/runs/20261219-195735/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Fix2 12-probe repeat — overlap regression reproduced; stop this mechanism line

Run `20261219-195735` · Engine SHA-256 `8f045fbe933cfe4659f6d90cfaf7d3b8154777573563af1056e47406d4c34c94` · Governor `performance` · Router inactive · `TG_WARMUP=6`, `TG_PROBES=12`.

All five arms completed with 12 exact measured probes (384 completion / 383 rated tokens, `finish=length`), 7/7 final-answer correctness, clean alloc-pin receipts, RAM above 44 GiB, and zero counter-invariant violations. C/B pinned 2 GiB with an 8 GiB RAM floor and had 1/28 eligible layers. B used one-claim overlap and recorded real GPU fetches.

## Decode and normalized counters

| Arm | Mean t/s | Median t/s | Min / max t/s | Lookups | CPU misses | GPU fetches | CPU / lookup | GPU / lookup | VRAM / lookup |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mech_a1 | 52.689 | 53.206 | 42.290 / 58.083 | 1,975,120 | 466,822 | 0 | 23.6351% | 0% | 76.3649% |
| mech_c1 | 51.032 | 51.038 | 43.135 / 56.388 | 1,974,840 | 477,685 | 0 | 24.1885% | 0% | 75.8115% |
| mech_b1 | 49.407 | 49.595 | 42.995 / 53.819 | 1,975,960 | 475,262 | 1,822 | 24.0522% | 0.0922% | 75.8556% |
| mech_c2 | 51.134 | 51.253 | 38.007 / 57.007 | 1,974,840 | 477,758 | 0 | 24.1922% | 0% | 75.8078% |
| mech_a2 | 52.964 | 53.637 | 46.986 / 56.950 | 1,976,800 | 462,866 | 0 | 23.4149% | 0% | 76.5851% |

Each arm has 25 nonzero chat-counter lines and one zero-lookup startup health line. Rates are normalized because generated trajectories and lookup totals differ.

## Paired per-probe deltas

| Comparison | Mean delta t/s | Median paired delta t/s | Median paired % | Direction on 12 pairs | SD t/s |
|---|---:|---:|---:|---:|---:|
| C1 − A1 | −1.656 | −1.142 | −2.11% | 4 up / 8 down | 5.287 |
| C2 − A2 | −1.830 | −0.126 | −0.21% | 6 up / 6 down | 5.350 |
| B1 − C1 | −1.625 | −2.914 | −5.22% | 2 up / 10 down | 4.642 |
| B1 − C2 | −1.727 | −3.718 | −7.28% | 2 up / 10 down | 4.908 |
| A2 − A1 | +0.276 | −0.022 | −0.06% | 6 up / 6 down | 2.053 |
| C2 − C1 | +0.102 | +0.078 | +0.15% | 7 up / 5 down | 5.091 |

## Cross-run verdict

- Pre-fix six-probe bracket (`20261219-185349`): B−C mean −4.722 / −3.603 t/s, all six pairs slower against both C controls.
- First fix2 six-probe bracket (`20261219-193932`): B−C mean +0.568 / +2.249 t/s, but medians only +0.547 / +0.936 and large control outliers. This was not a stable win.
- **This 12-probe repeat:** B−C mean −1.625 / −1.727 t/s, medians −2.914 / −3.718, with 10 of 12 pairs slower against both C controls. A/A and C/C mean drift is only +0.276 / +0.102 t/s.
- The mechanism works mechanically: B recorded 1,822 fetches, CPU-miss rate is about 0.14 percentage points below C, and VRAM-hit rate is slightly higher. But GPU fetches cover only 0.0922% of lookups; claim/readback/fetch overhead costs more than the tiny miss coverage saves.
- Pin-only shows no win either: C−A mean is negative in both brackets, with mixed medians and large spread.

## Decision

**Stop the decode miss-fetch line at 2 GiB / one eligible layer / MISS_MAX=1. Do not scale MISS_MAX or pin budgets.** Two of three brackets show a regression, and the only positive bracket is within drift and not reproduced by the larger repeat. There is no decode promotion candidate.

Fix2's fail-closed error handling, exact fetch-byte test, failure receipts, and counter instrumentation remain useful engineering evidence. R1/R2 and the mandatory quality gate still block any future promotion, but no promotion is proposed here. The next performance target is the separate chonk.cpp zero-copy PCIe prefill port, which has a much larger measured upside.
