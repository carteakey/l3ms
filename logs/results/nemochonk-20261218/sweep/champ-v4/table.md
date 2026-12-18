| Run | Arm | tg_steady t/s | vs flanking base | spread % | steady hit % | Short-prompt t/s | Promos | Start s | PCIe GB/s | Read GiB | Peak MiB | Exact | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nemo-sweep.pFhyxssf/0 | base | 47.35 | - | 24.1 | 74.1 | 18.93 | - | 10.0 | 24.8 | 10.65 | 11178 | 6/6 | ok [spread 24.1% > 3%: not comparable; probe(s) [2, 3, 4, 5] ended before 384 tokens] |
| nemo-sweep.pFhyxssf/1 | v4_10c | 42.35 | -10.6% (1 base) | 54.1 | 75.8 | 25.20 | - | 11.0 | 24.7 | 8.61 | 11794 | 6/6 | ok [spread 54.1% > 3%: not comparable; probe(s) [2, 3, 4, 5] ended before 384 tokens] |
| nemo-sweep.pFhyxssf/2 | v4_10c_cg | 50.17 | +8.0% (mean base) | 17.7 | 76.7 | 42.43 | - | 7.0 | 24.7 | 0.68 | 11798 | 6/6 | ok [spread 17.7% > 3%: not comparable; probe(s) [2, 3, 4, 5] ended before 384 tokens] |
| nemo-sweep.pFhyxssf/3 | v4_12c | 46.05 | -0.9% (mean base) | 38.7 | 76.5 | 23.94 | - | 11.0 | 24.9 | 9.17 | 11794 | 6/6 | ok [spread 38.7% > 3%: not comparable; probe(s) [2, 3, 4, 5] ended before 384 tokens] |
| nemo-sweep.pFhyxssf/4 | v4_mtp2 | 49.75 | +7.1% (mean base) | 71.3 | 71.7 | 39.09 | - | 8.0 | 25.0 | 1.43 | 11726 | 6/6 | ok [spread 71.3% > 3%: not comparable; probe(s) [2, 3, 4, 5] ended before 384 tokens] |
| nemo-sweep.pFhyxssf/5 | v4_mtp3 | 42.74 | -8.0% (mean base) | 55.3 | 69.7 | 47.00 | - | 9.5 | 25.0 | 0.83 | 11734 | 6/6 | ok [spread 55.3% > 3%: not comparable; probe(s) [2, 3, 4, 5] ended before 384 tokens] |
| nemo-sweep.pFhyxssf/6 | v4_mtp5_lk | 48.70 | +6.8% (1 base) | 42.2 | 70.8 | 23.57 | - | 10.0 | 25.1 | 8.96 | 11734 | 6/6 | ok [spread 42.2% > 3%: not comparable; probe(s) [2, 3, 4, 5] ended before 384 tokens] |
| nemo-sweep.pFhyxssf/7 | base | 45.58 | - | 22.1 | 75.9 | 35.98 | - | 7.5 | 24.7 | 1.60 | 11178 | 6/6 | ok [spread 22.1% > 3%: not comparable; probe(s) [2, 3, 4, 5] ended before 384 tokens] |

tg_steady = mean of the last 4 greedy probes of >= 384 tokens (after 2 discarded warm-ups).
Short-prompt t/s is the median of the six scored prompts: the gate, not the metric.
A paired delta uses both flanking base arms; with one bracket it falls back to the mean base. Rows above 3% spread are marked not comparable.
