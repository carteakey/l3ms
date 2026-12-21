# 24 → 26 → 24 A/B/A analysis

Verdict: **NO_PROMOTION**

## Checks

- PASS: all_smoke_exact
- PASS: token_parity
- PASS: steady_control_drift_under_5pct
- PASS: pp_control_drift_under_5pct
- PASS: candidate_beats_both_steady_controls
- PASS: candidate_steady_gain_over_3pct
- FAIL: warm_probes_near_zero_reads
- PASS: warm_control_drift_under_5pct
- PASS: candidate_beats_both_warm_controls
- PASS: candidate_warm_gain_over_3pct
- PASS: no_pp_regression_over_3pct
- PASS: candidate_ram_floor_6144
- PASS: all_swap_zero
- FAIL: control_read_drift_under_20pct

## Steady decode

- Control A / candidate / control B: 43.31 / 45.32 / 43.17 t/s
- Control mean: 43.24 t/s; drift: 0.32%
- Candidate delta: +4.81%
- Warm last-two control mean: 44.49 t/s; drift: 0.57%; candidate delta: +4.25%
- Warm read bytes: {'control24-a': [5263360, 1966080], 'candidate26': [43589632, 5181440], 'control24-b': [90861568, 10510336]}

## Prefill

| Metric | Control A | Candidate | Control B | Drift | Candidate delta |
|---|---:|---:|---:|---:|---:|
| pp512_med | 306.12 | 315.46 | 307.56 | 0.47% | +2.81% |
| pp2048_med | 298.98 | 293.68 | 297.41 | 0.53% | -1.51% |
| pp4096_med | 312.49 | 314.43 | 307.28 | 1.68% | +1.47% |

## Resources

| Arm | Min RAM MiB | Peak VRAM MiB | Post-load read bytes | Swap peak |
|---|---:|---:|---:|---:|
| control24-a | 12880 | 11445 | 3773849600 | 0 |
| candidate26 | 9359 | 11439 | 4786368512 | 0 |
| control24-b | 13368 | 11433 | 7528521728 | 0 |
