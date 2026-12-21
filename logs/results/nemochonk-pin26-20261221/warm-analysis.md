# Warm 24 → 26 → 24 analysis

Verdict: **HOLD_FOR_KLD_DIAGNOSTIC**

## Checks

- PASS: six_measured_probes_per_arm
- PASS: all_measured_384_tokens
- PASS: token_parity
- FAIL: greedy_output_hash_parity
- PASS: steady_control_drift_under_5pct
- PASS: candidate_beats_both_controls
- PASS: candidate_gain_over_3pct
- FAIL: candidate_gain_over_3pct_vs_each_control
- FAIL: measured_reads_near_zero_max_8mib
- FAIL: control_measured_read_drift_under_20pct
- PASS: candidate_ram_floor_6144
- PASS: all_swap_zero

## Six-probe measured decode

- Control A / candidate / control B: 43.31 / 46.48 / 45.44 t/s
- Control mean: 44.38 t/s; drift: 4.80%
- Candidate delta: +4.73%
- Candidate delta vs A / B: +7.30% / +2.28%
- Control measured-read drift: 200.00%

| Arm | Mean t/s | Median t/s | Measured read bytes | Max probe read bytes | Min RAM MiB |
|---|---:|---:|---:|---:|---:|
| warm24-a | 43.31 | 44.60 | 3347402752 | 2008395776 | 12342 |
| warm26 | 46.48 | 47.21 | 79826944 | 51224576 | 10137 |
| warm24-b | 45.44 | 45.60 | 0 | 0 | 11384 |
