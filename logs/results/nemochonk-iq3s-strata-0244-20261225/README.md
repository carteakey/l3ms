# NemoChonk IQ3_S: Strata 0.2.44 against 0.2.42 (2026-12-25)

Order old, new, old, new through `run.sh`. A CPU render ran beside it on the slow cores; runs of one version agree within about 1%.

| t/s | 0.2.42 (`strata-ncx-vision`) | 0.2.44 (`strata-ncx-0244`) |
|---|---:|---:|
| Read 16K to 18K | 1,568 to 1,576 | 1,992 to 2,001 |
| Read 116K | 1,511, 1,518 | 1,884, 1,876 |
| Write 900 tokens, temperature 1 | 74.2, 73.7 | 78.1, 77.8 |
| KLD against MXFP4 (4,094 positions) | 0.0421 | 0.0420 |
| Same top token | 92.79% | 92.97% |

- The new tree also carries PR 11638 (reading), tested together with the release, so the gain is not split between them.
- Pictures 9 of 9, tool calls pass. Recall 8/8 twice on the new build. The old one had 8/8 and one 0/8, a refusal to list "vault access codes".
- Lowest free VRAM 112 MiB with pictures, 128 MiB without.
