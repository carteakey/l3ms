# NemoChonk: more VRAM for experts (scratch copy, borrow, 256 MiB margin, drafter), 2026-12-23

**Result: cache borrow with a 256 MiB margin writes about 3% faster. The drafter is about 5% slower. Neither is worth turning on now.**

## Speed

v2.1.0 build (`3a611eb`), 128K, `-ub 2048`, 24 pinned layers, CPU/PCIe split with 4 threads. Four prompts, 320 tokens each. Runs `s2` and `s3`,
order: live, b256, b, live, b256, b, d. The render watcher saw nothing; load average 2 to 6.

| Setup | Write t/s, each run | Against live | Read 9.5K | Expert slots | Hit rate | Peak VRAM, MiB |
|---|---:|---:|---:|---:|---:|---:|
| Live settings, 512 MiB margin | 48.2, 48.7 | - | 899, 856 | 1,159 | 59.2% | 11,584 |
| **Borrow, 256 margin** | **50.1, 50.1** | **+3%** | 907, 884 | 1,856 | 67.6% | 11,848 |
| Borrow, 512 margin | 46.6, 49.6 | -4%, +2% | 788, 863 | 1,775 | 66.7% | 11,590 |
| Drafter, 512 margin, 3,287 MiB cache | 45.9 (one run) | -5% | 898 | 1,008 | 50.8% | 11,878 |

- The 46.6 comes from one slow JSON answer (38.9 t/s) in that run; the cause is unknown.
- Borrow at 256 was faster than live in all 8 prompt pairs. The gain by text is 2 to 6%.
- 60% more slots gave only 3% more speed. The hit rate rose by 8 points. In the last b256 run the largest group and the borrowed
  group looked experts up on the GPU, while a third group of 4 unpinned layers never does.
- Drafter by text, against the mean of the two live runs: chat 41.9 / 47.4, code 44.6 / 49.2, edits 50.6 / 50.1, JSON 46.6 / 47.1.

## What did not fit at a 256 MiB margin (runs `fit`, 03:15 to 03:20)

- Drafter: out of CUDA memory while writing, with a 3,543 MiB cache.
- Borrow and drafter: out of memory at startup. With borrow on, the drafter cannot share the main scratch and asks for its own 2,184 MiB.
  The 190 MiB in `combo.py` (`OWN`) was a wrong estimate. No command-line switch to shrink it was found.

## The 816 MiB copy (`probe.server.log`)

Scratch size with and without the copy of one expert block, in MiB:

| `-ub` | With | Without | Saved |
|---:|---:|---:|---:|
| 2048 (live) | 2,240 | 1,776 | 464 |
| 1024 | 1,592 | 888 | 704 |
| 512 | 1,268 | 452 | 816 |
| 32 | 964 | 149 | 815 |
| 8 | 133 | 133 | 0 |

The copy is in use, so removing it needs new engine code. That work was stopped.

## Recommendation

Keep borrow, the 256 MiB margin and the drafter off. Borrow would still need recall at 122K, the quality gate and a long-session
crash test (upstream issue V3sr/chonk.cpp #9 is open, and its reporter had borrow on), which is a lot of risk for 3%.

## Ignore

Run `s1`: another job started llama-swap during it, and the run stopped. The `fit` speeds were not taken on a machine known to be quiet.

Files: `combo.py` and `combo.sh` (comparison), `measure.py` (probe), `runs.jsonl`, `*.server.log`.
