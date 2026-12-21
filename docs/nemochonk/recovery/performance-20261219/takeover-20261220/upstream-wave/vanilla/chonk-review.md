> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/vanilla/chonk-review.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Stock chonk.cpp (upstream V3sr v1.2.2) — one immediate recommendation

Seat `vanilla-chonk`, task `task-037`. Read-only review; no GPU, service, build, or git changes.

## Recommendation (ONE change)

Replace the current vanilla arm's `-b 512 -ub 512 --moe-cache-fit -fitt 2304` with the
measured run3/run4 `chonk_pinned_ub4096` flag set:

```
-b 4096 -ub 4096 --moe-cache-mib 4608 --moe-cache-cpu-share 0.00
```

Keep everything else in the vanilla cmd (`-c 6144 -ctk q8_0 -ctv q8_0 -fa on -fit off
-cmoe -ngl all --cache-ram 0 --no-warmup`, env `LLAMA_NEMOCHONK_GDP3=compact`,
`LLAMA_NEMOCHONK_MOE_PREFETCH=1`). Flags only, no build, no new complexity. All flags
verified present in the upstream v1.2.2 binary's own `--help` (`chonk-help` lines 29, 31,
87, 128, 132): `-b/--batch-size`, `-ub/--ubatch-size`, `-lm/--load-mode`,
`--moe-cache-mib`, `--moe-cache-cpu-share`.

## Local evidence (same native MXFP4 GGUF on <MEDIA_ROOT>, RTX 4070 12 GB)

`logs/results/nemochonk-20261218/chonk-ab/` run3 + run4, 6/6 exact on every arm:

| arm | load mode | -b/-ub | cache MiB | steady dec t/s | pp2048 | pp4096 |
|---|---|---|---|---|---|---|
| run4 `pinned_ub512` | `-lm none` | 512/512 | 5888 | 47.89 | 316.7 | – |
| run4 `pinned_ub2048` | `-lm none` | 2048/2048 | 5376 | 49.50 | 595.8 | 662.2 |
| run3 `pinned_ub4096` | `-lm none` | 4096/4096 | 4608 | 49.33 (short med 49.10) | 775.1 | 854.8 |
| run3 `cpushare25_ub512` | `-lm auto` | 512/512 | 5888 | 27.71 | 181.3 | – |
| run3 `cpushare25_ub4096` | `-lm auto` | 4096/4096 | 4608 | 27.04 | 577.9 | 659.6 |

- ub512 → ub4096 is a **2.45x TTFT/prefill win pinned** (pp2048 316.7 → 775.1 t/s) and
  **3.2x under auto** (181.3 → 577.9), with decode neutral-to-positive (47.89 → 49.33
  pinned). It also needs *less* MoE-cache VRAM (4608 vs 5888 MiB), which matters on 12 GB.
- Exact proven cmd (`run3/driver.log` line 45): `-c 6144 -b 4096 -ub 4096 --load-mode none
  --moe-cache-mib 4608 --moe-cache-cpu-share 0.00` (plus `-ngl 99 --cpu-moe
  -ot token_embd\.weight=CPU -t 10 -tb 16 -fa on -ctk q8_0 -ctv q8_0 --fit off`);
  startup 57.4 s, peak VRAM 11742 MiB, min RAM 1553 MiB.
- `maintenance/nemochonk-chonk-serve.sh` already encodes this recipe ("The serving recipe
  is the measured `-c 6144 -b 4096 -ub 4096 --moe-cache-mib 4608` arm").

## Caveats from the runs in progress (vanilla/, 18:45–18:51 UTC)

- **Decode lever status:** the big decode win is `-lm none` (auto 27–29.5 → pinned 49.33
  t/s, +67–82%), but the vanilla stock arm already carries `-lm none` and just **failed
  the RAM guard**: it started at MemAvailable 49593 MiB, below the 50000 MiB floor for
  pinning 46512 MiB of weights; RAM fell to 7862 MiB in ~9 s and the load died
  (`RuntimeError('load failed')`, `stock.log`). Keep `-lm none` behind the
  MemAvailable >= 50000 MiB gate (`nemochonk-chonk-serve.sh` implements exactly this);
  until RAM recovers, run `-lm auto` — the ub4096 change still pays there (659.6 t/s
  pp4096), so it is usable immediately in the currently-running `chonk-auto` arm.
- Do **not** follow the fitter's printed hint that `--moe-cache-cpu-share` "may be faster":
  the cpu-share 0.25 arms measured ~27 t/s decode and the proven king uses 0.00. Bigger
  cache did not help decode once pinned (5888 MiB = 47.89 vs 4608 = 49.33), so neither
  `--moe-cache-mib` nor `--moe-cache-fit` (which picked 3891 MiB) is the lever.
- MTP-2 draft is neutral on 12 GB even pinned (run4 `pinned_mtp2_q2k`: 47.90 t/s) — shelve
  it; do not add a draft model.
- Upstream v1.2.2 release notes (`chonk.cpp.json`) offer nothing decode/TTFT-relevant for
  this box: no GFNI instructions in the release ELFs, the #9 fix targets 256K-context
  cache-borrow correctness we do not use, vision is irrelevant.
- Quality gate: KLD 0.003345 / 97.994% top-1 (run4, 8 chunks) was measured under
  `-lm auto`; the pinned KLD rerun is still open, so pinned numerics remain unproven
  until rerun.
