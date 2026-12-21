# KLD diagnostic

Verdict: **KLD_DIAGNOSTIC_PASS**

| Arm | Mean KLD | Max KLD | Median KLD | Same top p | Return code | Swap |
|---|---:|---:|---:|---:|---:|---:|
| floor-rerun | -0.000000 ± 0.000000 | 0.000070 | 0.000000 | 100.000 ± 0.000% | 0 | 0 |
| control24 | 0.002889 ± 0.000155 | 0.361044 | 0.000555 | 98.290 ± 0.203% | 0 | 0 |
| candidate26 | 0.002889 ± 0.000155 | 0.361044 | 0.000555 | 98.290 ± 0.203% | 0 | 0 |

Candidate minus control: KLD +0.000000 (+0.00σ), Same top p +0.000 pp (+0.00σ).

Diagnostic only. A pass does not promote 26 layers; the warm speed bracket was residency-confounded and the greedy essay hash mismatch still requires explanation.
