# NemoChonk IQ3_S: engine choice, drafting and the checks before going live (2026-12-24)

**Result:** ISTA-DASLab `GSQ-RCO-IQ3_S` on Strata v0.2.42 `ncx` with DMTP-5 is the daily NemoChonk (`nemochonk-95b-a7b-iq3s`).
It is about 1.5 times as fast as MXFP4 on MegaChonk on the same 4K text, not the 2x aimed for, and slightly worse in quality.
All rows: RTX 4070 12 GB, i5-12600K, 128K context, `q8_0` KV, `performance` governor.

## Speed

| Setup | Read t/s | Write t/s | Log |
|---|---:|---:|---|
| MXFP4, MegaChonk (live build) | 944 to 1,000 (4K), 1,034 to 1,038 (15K) | 52.3 to 53.8 | `r2-mega-mxfp4.txt` |
| IQ3_S, MegaChonk (live build) | 932 to 974 (4K), 988 to 991 (15K) | 46.8 to 48.4 | `r2-mega-iq3s.txt` |
| IQ3_S, old Strata `nc` + `iq3s-iq2s-fast-paths.patch` | 285 (chunk 512) to 440 (chunk 4096) | 32 to 34 | `2-fast.log`, `3-fast.log`, `r2-strata-c4096.log` |
| IQ3_S, `ncx` stock | 1,449 (4K), 1,650 (14K) | 63.1 | `r4-bench-stock.log` |
| IQ3_S, `ncx` + 3 PRs | 1,469 (4K), 1,652 (14K), 1,627 (49K) | 67.8, 61.6 at 49K | `r4-bench-patched.log`, `r4-deep-patched.log` |
| IQ3_S, `ncx` server, temperature 1.0, drafting on | 1,580 (18K), 1,521 (116K) | 76.5 (code), 72.2 at 116K | `run6.sh` |

- The `ncx` write rows in `bench` start about 64K tokens in; the MegaChonk rows start after the 4K or 15K prompt.
- `r4-bench-patched` measured the PCIe link at 6.7 GB/s, so its gain over stock is not proof that the PRs help.
- On MegaChonk the smaller file fits 2,256 experts instead of 1,173 and copies less than half as much, but writes slower. Its fast CPU
  split takes one expert type only, and this file has seven type pairs. A fix is built but untested: `vendor/llama.cpp-chonk-iq`.

## Drafting (DMTP-5), greedy, four prompts

| Mode | Guesses accepted | Plain t/s | Drafting t/s |
|---|---:|---:|---:|
| `spec`, up to 5 guesses at nearly every step, 64 draft experts | 25% | 55.1 | 43.3 |
| `spec`, same, 512 draft experts | 32% | 60.3 | 55.7 |
| **`spec2` (server policy), 64 draft experts, the default** | 62% | 70.0 | **81.1** |
| `spec2`, 512 draft experts, depth 2 | 70% | 67.4 | 79.8 |
| `spec2`, 512 draft experts, `NCX_SPEC_CPU=0` | 70% | 67.5 | 80.0 |

- Use `spec2` to judge drafting, never `spec`. The `spec` times also include reading the prompt.
- Below 22 GiB of VRAM the engine loads 64 of the 512 draft experts. All 512 guess better but cost about 310 expert slots: a tie.
- The 4K prompt gains mostly from copying repeated text, not from the drafter.
- `ncx` has no DFlash support. Upstream PR 10662 was closed unmerged.

## PCIe reading

The idle card drops to PCIe Gen1. The engine measured the link once at start, with at most four short tries, and got 6.7 GB/s instead
of 25 in 4 of 10 runs. Below 18 GB/s it computes missing experts on the CPU, which rounds differently, so greedy text changed from run to run.
Fixed twice: the probe keeps the link busy until it reads 18 GB/s (at most 1.5 s), and the profile sets `NCX_SPEC_CPU=0`.
After the fix: 24.8 to 25.2 GB/s on 8 of 8 starts from Gen1.

## Tuning rounds (`run7.sh`, `run8.sh`)

Same four prompts, greedy, 384 tokens each; the total over all four.

| Setting | Plain t/s | Drafting t/s | Decision |
|---|---:|---:|---|
| Live settings, first and last run | 69.1, 70.1 | 79.0, 80.0 | Baseline |
| `NCX_CPU_MAX_PINNED=4` / `=2` | 69.9 / 70.1 | 80.7 / 80.0 | No gain: the start-up CPU timing flips between 0 and 4, but it does not matter |
| `--tmax 512`, `NCX_SCRATCH_MAX=64`, `NCX_RESERVE_GIB=0.25` (3,122 slots, was 2,909) | 71.0 | 83.5 | **Not used:** passed every check, but only 69 MiB VRAM stayed free at the lowest point |
| `NCX_MTP_DEPTH=3` | 69.5 | 79.7 | No gain |
| `NCX_DCUT=0.35` | 69.5 | 81.0 | No clear gain |

| 122,880-token prompt, one run each | Read t/s | Write t/s |
|---|---:|---:|
| Before | 1,560 | 58.3 |
| **+ upstream PR 11136 (faster long-context search)** | 1,563 | **61.4** |

PR 11136 is live since 2026-12-24 (`vendor/strata-ncx-topk`, branch `ncx-0242-topk`). Same hit rate and bytes fetched; its own test passed 206 of 206 cases.
With both changes: tools 3 of 3, recall 8 of 8 at 116K, KLD 0.0421 and top token 92.79%, the same as before.

## Checks

| Check | Result |
|---|---|
| Chat template | Same prompt as the live MegaChonk template in 6 of 6 cases |
| Tool calls | 3 of 3: call and result, two calls at once, no call needed |
| Recall | 8 of 8 codes at 116,100 tokens |
| Two conversations taking turns | 16K and 18K tokens fully reused from memory (3.4 to 3.5 s per 250-token reply). One request at a time |
| Memory | 13.9 GiB RAM free, 11,807 MiB VRAM used |

Quality against the f16-KV MXFP4 reference (2 chunks of 4,096, 4,094 positions):

| Arm | KLD | Same top token | Perplexity against the reference |
|---|---:|---:|---|
| IQ3_S on `ncx` | 0.0421 (top 64 tokens) | 92.79% | +2.7% (95% of positions) |
| IQ3_S on `ncx`, one token per batch, chunk 1 only | 0.0360 | 91.21% | +2.0% |
| IQ3_S on llama.cpp (`llama.cpp-chonk-iq`) | 0.0435 | 92.87% | +3.2% |
| MXFP4 with `q8_0` KV, for scale (2026-12-21) | 0.0029 | 98.29% | none |

`ncx` adds no error of its own; the loss is the quant. It is above the 0.013 limit, which is meant for engine and KV changes. The user
accepted the trade on 2026-12-24. Not tested: images, long coding sessions, task-level quality.

## Files

`run.sh`, `run2.sh`, `run4.sh`, `run5.sh`, `run6.sh` to `run8.sh`: the rounds (`run3.sh` was never run). `strata-ncx-0242-topk.patch`: the live engine's changes
on top of v0.2.42. `run7.sh` rebuilds `ids-deep.json`. `kld.py`, `probe.py`, `tmpl.py`, `mkids.py`: scorer, server checks, template comparison, token ids.
The MXFP4 half of `run5.sh` did not start (47.4 of 51.1 GiB RAM free), so there is no MXFP4 row on the short prompts.
