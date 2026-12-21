> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/gpu-quick/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# RTX 4070 NemoChonk prefill screen, Dec 20

Native MXFP4 GGUF, candidate hash in hashes, exact pp2048, tg1, one process per setting. Governor performance, min_perf_pct 17. Each plan records argv, isolated environment and initial profile hash. Later mean uses passes two and three. Single-token decode is unsuitable for ranking. Different disk reads and sequential order limit attribution.

| Setting | First | Second | Third | Later mean (tok/s) | Read GB | Min available MiB |
|---|---:|---:|---:|---:|---:|---:|
| matched2 | 40.48 | 84.44 | 79.58 | 82.01 | 24.10 | 40562 |
| direct2 | 92.77 | 96.72 | 97.02 | 96.87 | 10.68 | 43692 |
| nopin | 86.44 | 87.52 | 92.07 | 89.79 | 11.41 | 49446 |
| standard | 207.73 | 219.23 | 218.35 | 218.79 | 5.87 | 51472 |
| chunk512 | 78.21 | 80.4 | 80.27 | 80.34 | 5.69 | 51397 |
| chunk256 | 248.27 | 276.22 | 277.71 | 276.97 | 5.60 | 49936 |

matched2 and direct2 use pinned 8 GiB with cold PCIe conversion. nopin removes pinning. standard removes cold PCIe conversion too. All use chunk 128 except the two chunk probes. Exclude the original off, matched and direct single-pass smoke runs because the matched run inherited disabled counters. Rechecks used independent environments. Native suite passed. No teacher-forced or KLD result, no promotion. No change to historical records.


## Sustained decode, separate Strata reference

Six warm-ups and six measured 384-token requests with no MTP, chunk 128. Mean 49.527, median 48.476, range 40.8581 to 57.0587 tok/s. See decode/ref_champ_a/steady.jsonl. Only the reference ran. Ignore the harness generic multi-arm status for teacher-forced parity.

The prefill screen favors chunk 256 (+26.6% over 128). Repeat 128/256/128 and check sustained decode and quality before adopting. Direct staging loses to standard Strata so defer full qualification.
