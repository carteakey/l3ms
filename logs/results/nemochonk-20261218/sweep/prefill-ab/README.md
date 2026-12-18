# Prefill: why it is slow, and what the measurements actually say (2026-12-18)

Engine: `vendor/strata-nemochonk-ab/build-v3/strata-nemochonk` (OMNI-V4). Box idle: Zen closed,
`performance` governor, router stopped, `--ctx 8192`, `--cpu-threads 10 --cuda-graph 1
--vram-reserve-gb 0.375 --expert-profile .../nemochonk-calibrated.eprof`,
`NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1
NC_EVICT_DENSE_CACHE=1`.

## CORRECTION (supersedes the first version of this file)

The first pass at this A/B compared `--chunk 128` against `--chunk 512` across separate
processes and reported "chunk size is the whole prefill story, 8.5x (22.45 -> 190.70 t/s)".
That was wrong: each arm was the *first* prompt of its own process, so the comparison mixed
chunk size with how warm the OS page cache happened to be from the previous arm. The second
arm inherited a mostly-warm 49.7 GiB shard set and its "first" prompt ran at 190 t/s, while a
genuinely cold first prompt runs at 22-25 t/s at any chunk size.

The fixed-shape result is the `--repeats` protocol below: same process, same prompt, three
passes. Steady prefill is ~237-247 t/s and chunk 512 is the best chunk, not the lever.

## Measurement 1: repeats inside one process (chunk 512, cold lane off)

| pp | pass 1 | pass 2 | pass 3 | VRAM hit % (1/2/3) |
| ---: | ---: | ---: | ---: | :--- |
| 512 | 54.34 | **236.81** | **227.61** | 55.4 / 68.6 / 72.6 |
| 2048 | 82.11 | **247.43** | **245.94** | 56.0 / 63.1 / 66.3 |

The first prefill of a process is 3.4x (pp512) to 2.0x (pp2048) slower than the second. That is
the "prefill is bad" you see in practice: it is the first request after a model load.

## Measurement 2: chunk size, one process per chunk (`--pp 512,2048,4096`)

| `--chunk` | pp512 | pp2048 | pp4096 | VRAM slots |
| ---: | ---: | ---: | ---: | :--- |
| **512** | 25.30 | **161.90** | **221.91** | 72/512 |
| 1024 | 25.50 | 116.40 | 179.84 | 72/512 |
| 2048 | 37.11 | 148.93 | 152.27 | 72/512 |
| 4096 | 27.70 | 127.28 | 135.50 | 65/512 |

Larger chunks are worse, not better: at pp4096, 512 beats 4096 by +64%. The first-prompt
column is noise-dominated by the cold-start effect in measurement 1 (all four are 25-37 t/s).

## Measurement 3: the cold-expert PCIe->WMMA-TC lane, repeats protocol

| Arm | pass 1 | pass 2 | pass 3 |
| :--- | ---: | ---: | ---: |
| CPU AVX2 only (`STRATA_PCIE_COLD_PREFILL=0`) | 54.34 | 236.81 | 227.61 |
| GPU-TC cold lane (`STRATA_PCIE_COLD_PREFILL=1`) | 26.81 | 35.94 | 84.24 |

The lane still loses badly under the fixed protocol (up to 6.6x), so that verdict holds and is
stronger than before. Auto mode picks it by itself at 10 threads and 24.7 GB/s
(`cold-expert GPU prefill ON` in `chunk512_auto.log`), which is why serving must set
`STRATA_PCIE_COLD_PREFILL=0`.

## Why prefill is slow

1. **Every chunk re-streams the whole non-resident expert set.** Only 73 of 512 experts per
   layer fit in 12 GB, so a 512-token chunk touches essentially all 512 per layer: 44.625 GiB
   of routed weights, of which **38.3 GiB is not in VRAM** and must come from DDR5. Measured
   host stream at steady state: **17.7 GiB/s (pp512), 18.5 GiB/s (pp2048), 16.6 GiB/s
   (pp4096)**. Prefill t/s is that bandwidth divided by 75 MiB/token.
2. **The CPU gather reaches only ~18 of the ~55-60 GB/s DDR5 can deliver.** Three causes:
   10 threads on a 6P+4E part (the 6 E-cores contribute nothing today), an AVX2 nibble-unpack
   gather rather than a linear read, and the down-projection tiles (`K=4096`) running 2.6-2.9x
   slower per byte than the up-projection tiles (`K=768`) in nemoquant's cold-DDR5 microbench.
3. **The first pass is worse than steady state.** VRAM hit rate ramps 55% -> 72% as the LRU
   fills, page cache is cold, and promotions churn: 54 t/s on the first pp512, 237 on the second.
4. **Nothing about this is GPU-bound.** The dense core plus attention is ~10 ms per token; the
   GPU sits mostly idle during prefill because the weights it would need are on the host. That is
   also why adding the GPU as a second cold-expert lane failed: one dispatch thread copies each
   3.34 MB expert over PCIe twice per staging round while ten AVX2 threads read it once.

## Where the headroom is

- Bandwidth ceiling at DDR5's practical 55 GB/s is **~685 t/s**, 3x today's 237. Getting there
  means fixing the CPU gather, not the GPU path.
- Ranked levers: (1) use all 16 threads / all 10 cores for the cold pool and retest, (2) fix the
  `K=4096` tile efficiency (tiling, prefetch, or a pre-swizzled on-disk expert layout so the
  CPU never unpacks nibbles), (3) only then a *batched, double-buffered* PCIe lane as a second
  stream instead of a replacement (the current per-expert lane is a -60% regression).
- Do not raise `--chunk` past 512 and do not turn on the auto GPU-TC lane. Both cost.

Caveat: three passes per arm, one process per configuration, engine-reported greedy timings, no
KLD gate. Treat the ratios as solid and the third decimal as noise.

## Measurement 4: is ~240 t/s the physical cap? No.

Prefill is bound by the CPU cold-expert path, and that path is not saturated. Same flags, warm pass
(second repeat), chunk 512, pp 2048:

| `--cpu-threads` | pp2048 t/s |
| ---: | ---: |
| 1 | 35.26 |
| 6 | 207.53 |
| 10 | 267.51 |
| 16 | **287.93** |

Still climbing at 16 threads (the 6 E-cores are worth +7.6%), so `--cpu-threads 10` is leaving
performance on the floor at prefill time. Bonus: at 16 threads the auto PCIe probe reports
`CPU=16 thr -> cold-expert GPU prefill OFF (CPU AVX2)`, i.e. the losing lane disables itself.

Ceiling from bandwidth: 38.3 GiB of non-resident experts per 512-token chunk against DDR5's real
45-55 GB/s is 0.70-0.85 s, i.e. **570-730 t/s**, and ~1,000 t/s with the PCIe lane used as a second
stream instead of a replacement. Today sits at ~20 GiB/s aggregate, 35-40% of that.

Three implementation reasons it is not there yet:

1. **Cold-expert groups cap at 8 tokens.** `CpuExpertGroup` holds `token_idx[8]`, the AVX2 kernel
   holds `__m256 acc[8]`, and the engine cuts `for (i = 0; i < cb.size(); i += 8)`. Upstream
   `RubenTorney/Strata` (verified at `origin/feat/nemochonk-nano-95b`, and in all 19 commits we are
   behind) has the same cap, so there is nothing to cherry-pick. Above chunk 512 an expert's cold
   tokens exceed 8, so its 3.19 MiB is re-read once per 8 tokens; that is why chunk 1024/2048/4096
   get *slower* (180/152/135 t/s) instead of amortizing.
2. **Chunk size eats expert slots.** At `--chunk 4096` the load receipt reads
   `kv+scratch=1.72 GiB, experts=4.27 GiB (49/512 slots = 9.6%)` against `0.24 GiB / 73 slots` at
   chunk 512. 23 slots/layer of resident experts are traded for activation scratch.
3. **Per-read efficiency.** 3.19 GiB/s per thread-group is instruction- and latency-bound, not
   DRAM-bound; nemoquant's cold-DDR5 bench already showed `K=4096` tiles running 2.6-2.9x worse
   per byte than `K=768`.

Ranked next moves: prefill-only thread override (`--cpu-threads` is global, decode wants 10), lift
the 8-token group cap behind a switch, keep chunk at 512 until scratch stops stealing slots, then a
batched double-buffered PCIe lane as a second stream.

## Measurement 5: the 32-token cold-expert group is a REGRESSION (rejected)

Hypothesis: `CpuExpertGroup::MAX_TOKENS = 8` forces a re-read of an expert's 3.19 MiB once per
8 cold tokens, so widening it to 32 should make chunk >512 amortise. Built and bracketed
(control, candidate, control, candidate; `--repeats 3`, warm passes only; control tree diff sha
`a5e871a52b860bb8` = the pinned one, candidate `8ad0e7578ba1f7e9`):

| chunk | control (v3) warm mean | 32-token group | delta |
| ---: | ---: | ---: | ---: |
| 512 | **194.56** t/s | 151.21 t/s | **-22%** |
| 2048 | **140.12** t/s | 105.00 t/s | **-25%** |

Verdict: reject. Cause is register pressure, not amortisation: the AVX2 multi-token kernel keeps
one `__m256` accumulator per token, so `acc[32]` needs 32 of the 16 available YMM registers and
spills to the stack on every block. 8 accumulators is the register optimum, so the group cap was
never an arbitrary limit. `nc_unit_test` passed in both arms, and the naive crash on the first
attempt (`*** stack smashing detected ***`) was the pool's own `x_ptrs[8]`/`om[8]`/`act_ptrs[8]`
stack arrays still sized for 8.

What this rules out: buying prefill by widening the group. The re-read has to be fixed with cache
locality (block-major loop: for each weight block, iterate the 8-token sub-groups while the weights
are still in L1) or by keeping the group at 8 and lifting the token count per *visit* another way.
The surviving measured win is still the switch: `--cpu-threads 16` at chunk 512 (287.93 vs 267.51,
+7.6%), which needs a prefill-only override because decode wants 10.

## Measurement 6: prefill-only CPU thread budget is a WIN (+19% / +8.6%)

`--cpu-threads` is one global knob and it is tuned for decode (10 P-cores). Prefill wants the 6
E-cores too. The candidate adds `NC_CPU_THREADS_PREFILL`, sizes the pool for the larger budget, and
lets each dispatch pick: batches of >= 32 tokens use the prefill budget, everything else keeps the
decode budget. Out-of-budget workers park on the condition variable.

Bracketed (control, candidate, control, candidate; `--repeats 3`, warm passes only; control tree diff
sha `a5e871a52b860bb8`, candidate `8ad0e7578ba1f7e9` -> now superseded by the same tree plus this):

| chunk | control pp warm mean | prefill-16 | delta | control decode | candidate decode |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 512 | 182.8 t/s | **217.9 t/s** | **+19.2%** | 40.2 | 41.3 |
| 2048 | 157.6 t/s | **171.1 t/s** | **+8.6%** | 39.3 | 42.5 |

Inertness control (same candidate binary, `NC_CPU_THREADS_PREFILL` unset): 178.2 vs 182.8 control,
-2.5% inside noise, so the patch does nothing until the knob is set.

The first attempt was a loss and worth recording: idle-but-woken workers only yielded instead of
sleeping, so six surplus threads spun during every decode dispatch and took decode from 43 to 22 t/s.
Parking them on the condition variable (re-checking the epoch predicate under the lock) restored decode
and kept the prefill gain. Candidate is pushed as `nemochonk-engine` in `carteakey/adastrata`.

## Measurement 7: the register warp scan is WORSE than chunked WY on Ada (rejected)

Upstream commit `2800c85` env-ifies the threshold at which the GDP recurrence switches from the
register-resident warp scan (`k_gdp_recurrence_warp128x8`, the kernel decode already uses) to the
chunked WY-materialisation prefill kernel (`nc_gdp_wy_prefill`, which spends `gdp_wy_bytes` of
scratch per layer to walk the recurrence blockwise). Upstream defaults it per arch: `sm >= 90` gets
512, everything else 2048. Our tree hardcoded `T >= 32`, so the register path had never been
measured at prefill lengths, and a per-arch default of 2048 would have moved our sm_89 box two
chunks' worth of tokens onto it. Ported as `STRATA_NC_GDP_WY_MIN_T` (clamped 0..99999, default 32 =
today's behaviour, so an unset env is inert) and bracketed in
`ab-wy/` (`control`, `99999`, `control`, `99999`, `512`, `control`; `--repeats 3`, warm passes only,
`NC_CPU_THREADS_PREFILL=16` on every arm so the thread budget is fixed):

| chunk | pp | control (WY at T>=32) | no WY (99999) | delta |
| ---: | ---: | ---: | ---: | ---: |
| 512 | 512 | **192.72 t/s** (sd 7.53, n=6) | 177.44 t/s (sd 18.57, n=4) | **-7.9%** |
| 512 | 2048 | **210.99 t/s** (sd 4.76, n=6) | 198.53 t/s (sd 11.18, n=4) | **-5.9%** |
| 1024 | 2048 | **193.69 t/s** (sd 8.65, n=4) | 191.07 t/s (n=2) | -1.4% |

Plumbing control (`STRATA_NC_GDP_WY_MIN_T=512` at chunk 512, where every step is exactly 512 tokens
so it must reproduce the control): 195.35 (pp512) and 212.61 (pp2048), inside the control spread,
so the knob routes as intended rather than being ignored.

Verdict: reject the port as a default flip, keep it as a documented experiment hook (default 32).
Two things make this a real result rather than a shrug:

1. The register path is not just slower, it is noisier (sd 18.57 vs 7.53 at pp512). Its per-step
   spread is 153.52-227.92 against the control's 184.12-203.32, which is what an on-chip recurrence
   that scales with the longest serial dependency looks like next to a blockwise one, not a win
   hiding in the variance.
2. The regression also shows up in the decode columns of the same passes (41.88 -> 35.69 t/s after
   pp512, 44.01 -> 41.79 after pp2048) even though `use_wy` never applies below 32 tokens. Decode is
   not on that code path, so read those columns as machine state, not as a decode effect: the arms
   are not interchangeable evidence for anything but the prefill number.

What it rules out: upstream's `sm_89 -> 2048` default would cost this box roughly 6-8% of prefill,
and the "run the recurrence in registers, it is the same kernel decode uses" intuition does not
survive at 512-token chunks. WY from 32 tokens stays.

**Gotcha found while running this**: any bench run given `--expert-profile` rewrites that file on
exit (`eprof: flushed 28 x 512 hit counts`), so a sweep silently re-calibrates the profile its own
later arms are scored with. Freeze a copy per championship (`cp nemochonk-calibrated.eprof
nemochonk-calibrated-<date>.eprof`) before an A/B, which this run did not do: the current
`nemochonk-calibrated.eprof` is the last arm's counts (same prompt shape and same 28x512 layout, so
the coverage it produces is comparable, but it is no longer the 6,221-token calibration run).
