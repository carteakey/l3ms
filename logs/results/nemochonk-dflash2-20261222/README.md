# NemoChonk: DFlash 2 drafter and CPU/PCIe miss split (2026-12-22)

Native MXFP4, new build `vendor/llama.cpp-chonk-dflash2` (uncommitted), 21 pinned layers, greedy, 4 prompts x 320 tokens.
Raw rows: `runs.jsonl`. Harness: `harness/dflash_bench.py`. Mean t/s per server start:

| Arm | Runs | Mean |
|---|---|---:|
| `new` (no drafter, no split) | 34.45, 34.07, 34.23 | 34.3 |
| `cd50` (CPU takes 50% of misses) | 40.48, 37.11, 37.74 | 38.4 |
| `cd35` / `cd68` | 35.32 / 36.43 | one run each |
| `c4` / `c10` (no CPU/PCIe split) | 29.96 / 35.91 | one run each |
| `d1` / `d2` / `d3` (tlwu Q4_0) | 29.66 / 28.74 / 25.22 | one run each |
| `d1+cd50` / `d2+cd50` / `d3p60+cd50` | 38.36 / 37.53 / 38.47 | one run each |

- Tag `r1` draft rows are invalid: `--moe-cache-fit` cannot measure a DFlash draft and left the expert cache off.
- The split uses approximate CPU activations (`LLAMA_CHONK_CPU_COLD_ALLOW_APPROX=1`) and changes greedy text. Not for serving before the KLD gate.
- Queued at the time of writing: `kld new cd50` (one token per ubatch, rows in `kld` records of `runs.jsonl`), then
  `steady p26 new cd50 cd50 new` at 26 pins (rows in `steady/runs.jsonl`).
- Left: judge both, add the results to `docs/nemochonk-95b-a7b-internal.md`, then long-context retrieval before any promotion.

## Quality check at 21 pins (one token per ubatch, 8 chunks of 1,024, llama.cpp f16 reference)

| Arm | Mean KLD | Median | Max | Same top-1 |
|---|---:|---:|---:|---:|
| `new` | 0.003019 +/- 0.000293 | 0.000610 | 1.128 | 97.529 +/- 0.243% |
| `cd50` | 0.003257 +/- 0.000379 | 0.000657 | 1.496 | 98.068 +/- 0.215% |

Both are well under the 0.013 yardstick. A rerun of both arms gave the same figures to every printed digit, so the
noise floor is zero: the small KLD difference is a real effect of the approximate CPU math, within the sampling error of the text.

## Earlier prompts at 25 pins (`steady/runs.jsonl`, 384 tokens, greedy)

| Run | Arm | Code | Steady t/s | Steady mean | Read 4k / 16k / 48k | Pinned | Hit % | Min RAM MiB |
|---|---|---:|---|---:|---|---|---:|---:|
| p25.1 | new | 35.19 | [41.88, 39.52, 36.73] | 39.38 | 891.8 / 1247.5 / 1255.2 | 25/25 | 61.9155790300755 | 6519 |
| p25.2 | cd50 | 39.21 | [46.29, 45.58, 43.92] | 45.26 | 923.1 / 1182.5 / 1239.2 | 25/25 | 59.3281510272071 | 6391 |
| p25.3 | cd50 | 43.23 | [49.05, 46.09, 46.48] | 47.21 | 969.5 / 1186.1 / 1210.9 | 25/25 | 59.327801815204 | 6873 |
| p25.4 | new | 35.23 | [42.08, 39.67, 35.02] | 38.92 | 786.7 / 1137.5 / 1269.2 | 25/25 | 61.9136583875333 | 7057 |

The first try at 26 pins stopped at the RAM check (49,063 MiB available, 50,076 needed).

## Long-context recall at 24 pins (`recall/runs.jsonl`, eight codes, one run each)

| Arm | Prompt tokens | Codes in answer | Read t/s | Write t/s | Written |
|---|---:|---:|---:|---:|---:|
| new | 20322 | 8/8 | 563.9 | 34.62 | 700 |
| new | 122110 | 8/8 | 784.9 | 33.75 | 700 |
| cd50 | 20322 | 8/8 | 598.0 | 37.05 | 700 |
| cd50 | 122110 | 0/8 | 684.0 | 33.77 | 700 |
| cd50-long | 122110 | 8/8 | 714.6 | 35.49 | 894 |
| new-long | 122110 | 8/8 | 696.8 | 30.3 | 839 |

`cd50` at 122K listed all eight codes in its reasoning, then hit the 700-token limit; the `-long` runs allow 2,000.

## CPU threads for the split, 24 pins, 4 short prompts (tag `thr`)

| Arm | Mean t/s | Cores used writing | Cores used idle |
|---|---:|---:|---:|
| `cd50`, default 10 threads | 40.07 | 10.8 | 9.8 |
| `cd50t6` | 44.18, 44.69 | 7.1 | 5.9 |
| `cd50t4` | 43.82 | 5.2 | 4.0 |
| `new`, no split | 35.30 | 0.9 | 0.0 |

The workers never slept: they spun at 100% for as long as the model stayed loaded. Launcher set to 4 threads. The v2.1 candidate lets
idle workers sleep.

## Live check through the router (`live-check.json`)

Chat, tool call and image profile pass; the split is off for images. 42.4 t/s with 10 threads, while other work ran on the machine.

## chonk.cpp v2.1.0 against the live build, split with 4 threads, 24 pins (`steady/`, tag `v21`)

| Run | Build | Steady t/s | Mean | Code | Read 4k / 14k / 41k |
|---|---|---|---:|---:|---|
| 1 | live `e9ecaac` | 51.2, 50.0, 46.8 | 49.3 | 45.1 | 695 / 1,038 / 1,117 |
| 2 | v2.1.0 + our patches | 50.4, 46.9, 42.8 | 46.7 | 45.8 | 776 / 1,100 / 1,167 |
| 3 | same + single-sweep reading | 49.3, 49.0, 46.0 | 48.1 | 44.4 | 678 / 1,075 / 1,114 |
| 4 | live | 50.8, 49.2, 46.9 | 49.0 | 38.0 | 757 / 1,022 / 1,028 |
| 5 | v2.1.0 + our patches | 48.1, 48.4, 49.0 | 48.5 | 45.2 | 808 / 1,115 / 1,001 |

v2.1.0 writes the same text as live and is not faster. Single sweep declines every time (`single_sweep declined, using legacy decode`).
Not adopted. Its quality run did not happen: the log file name was too long. Branch `megachonk-v21-upstream` in `vendor/llama.cpp-chonk-v21`.

## Idle CPU fix against live, 4 threads, 24 pins (tags `fix`, `fix2`)

Branch `megachonk-v21-dflash2` in `vendor/llama.cpp-chonk-dflash2`, commits `d4f8359` (DFlash 2 port) and `5355c51` (idle workers sleep), local only.

| Round | Build | Chat / code / edit / JSON t/s | Mean | Cores idle |
|---|---|---|---:|---:|
| 1 | live | 48.0 / 48.2 / 48.0 / 43.5 | 46.9 | 3.98 |
| 1 | fix | 47.5 / 44.8 / 36.5 / 37.0 | 41.5 | 0.01 |
| 2 | live | 35.3 / 30.4 / 34.2 / 33.8 | 33.4 | 3.84 |
| 2 | fix | 47.5 / 47.8 / 48.5 / 44.0 | 46.9 | 0.01 |

Both builds had one slow round, so this does not decide speed. Cause unknown; other load on the machine is likely.
Quality of the fixed build with 4 threads: KLD 0.003257, median 0.000657, max 1.496, same top word 98.068%, identical to the 10-thread split.

Next: `harness/pause.sh` (tags `pause`, `pause2`), 4 s of silence before each prompt, live against the fix with pinned and unpinned workers.

### Pause test result

| Build | Mean t/s, two rounds | Cores writing | Cores idle |
|---|---|---:|---:|
| live | 45.62, 45.02 | 4.8 | 3.97 |
| fix, workers tied to fixed cores | 42.26, 43.35 | 3.0 | 0.01 |
| **fix, workers free (`LLAMA_CHONK_CPU_COLD_PIN=0`)** | 45.95, 44.42 | 3.0 | 0.01 |

Adopted: the fix with free workers. Live tree fast-forwarded to `5355c51`; previous build kept in `build-v21-p0-pre-idle`.
"Cores writing" includes the 4 s pauses in this test.

## Final live check through the router (`live-check-2.json`)

Engine `5355c51`, 4 free CPU threads, 25 of 28 layers pinned automatically: 51.3 / 47.8 / 46.6, mean **48.6 t/s**; reading 14K at 1,037 t/s; 0.01 cores
idle. Chat, tool call and the image profile (text prompt only, split off, 23 pinned) pass.
