# Qwen3.8-Flash-Next: route tail skip on the plat tier (2026-12-16)

Question: `STRATA_ROUTE_TAIL_SKIP=6` or `7` buys decode speed on 12 GB cards. Inkling 2 Mini has nothing
to skip (2,892 of 3,072 experts are resident, `../inkling-2-mini-optimization.md`). Does the Qwen3.8 plat
tier, whose GPU cache holds 2,667 slots against a much larger expert set, gain enough to pay for the
quality cost? And what is the cost, measured?

Answer: the speed is real and large, about +31%. The quality cost is also real, about -1.9 points of top-1
agreement against llama.cpp f16, which is 4.5 binomial standard errors. **Rejected.** `strata-lean` keeps
`STRATA_ROUTE_TAIL_SKIP=0` (`3733343d`).

## Speed

Bracketed through `bench-models/bench-strata-tuning-ab.sh`, one engine build
(`vendor/polystrata-lean/build/strata`, 0.1.66), production config, arms differ only in
`STRATA_ROUTE_TAIL_SKIP`. `tg_steady` is the mean of the last four of six 256-token coding probes.

| arm | resident budget | tg_steady | spread | vs its control |
| :--- | :--- | ---: | ---: | ---: |
| `auto0` | auto (production) | 51.97 | 3.3 | - |
| `auto6` (`=6`) | auto | **68.53** | 2.8 | **+31.8%** |
| `auto0` (closing control) | auto | 52.40 | 7.0 | - |
| `ts0` | 26 GiB | 45.77 | 2.6 | - |
| `ts7` (`=7`) | 26 GiB | 57.37 | 4.5 | +25.3% |
| `ts6` (`=6`) | 26 GiB | 63.20 | 7.1 | +38.1% |
| `ts0` (closing control) | 26 GiB | 43.93 | 9.0 | - |

The two `auto0` controls agree within 0.43 t/s (0.8%), so the auto-budget delta is the skip alone. The
absolute level sits below the 59.07 / 57.50 t/s morning pair (`base` rows of this file, 00:57 and 01:07)
because the box carried less free RAM at 03:00. The ratio is what the skip earns.

A smaller host complement also gains on its own: 26 GiB pinned (`--resident-budget-gib 26`) drops the
baseline to ~45 t/s, and the skip then recovers past the auto-budget baseline. Skipping cold experts is
cheaper than keeping them in RAM, which is why the skip pays more at 26 GiB (+38%) than at auto (+32%).

## Quality

`bench-models/qwen4-strata-kld.sh` with a Qwen3.8 reference built by `bench-models/qwen38-kld-ref.sh`:
llama.cpp master `b13300`, f16 K/V, `llama-perplexity --kl-divergence-base` on the same
`UD-IQ2_XS` GGUF plus the Q8_0 PLE table, `-c 1024 --chunks 8` (PPL 4.1824), positions 512..1022 of each
chunk. Strata reads the first 513 tokens through its served prefill and is then forced along the
remaining 511 with `--spec-follow`, recording each verify window's argmax (`--window-hashes`). 4,088
scored positions. Metric is top-1 agreement, because this pack cannot dump full logits (`--dump-logits`
stays empty on the native path), so KLD is not available here.

| arm | top-1 vs llama.cpp f16 | SE | outside the reference's top-5 | delta |
| :--- | ---: | ---: | ---: | ---: |
| `tail0` (served) | 93.57% | 0.38 pp | 0.17% | - |
| `tail6` (`=6`) | 91.59% | 0.43 pp | 0.32% | **-1.98 pp** |
| `tail7` (`=7`) | 91.88% | 0.43 pp | 0.32% | **-1.86 pp** |
| `tail0` (rerun, noise floor) | 93.74% | 0.38 pp | 0.12% | +0.17 pp |

The floor is 0.17 pp. Both skip rungs sit about 1.9 pp lower, roughly 4.5 SE, so this is not run-to-run
noise. Ranks 6 and 7 cost the same within their standard errors: the loss is a step, not a slope.

The gate in `AGENTS.md` is "next-token accuracy within the binomial standard error and KLD well under the
q8_0-KV yardstick". A 1.9 pp drop fails the first half outright. Upstream's own note claims KL 1e-3 for
rank 7 and 1.3e-2 to 2.6e-2 for rank 6; a top-1 cost of 1.9 pp at both rungs is not consistent with a
1e-3 KL, so treat upstream's rank-7 claim as unverified for this architecture and pack.

## By-product: the first quality number for this tier

Until now the Qwen3.8 plat tier had no teacher-forced gate at all, only speed rows. The served build
(`v0.2.20-poly.12-77-g29f07d8e8`, 0.1.66) reads **93.6% top-1** against same-GGUF llama.cpp f16, with
0.17% of its picks outside the reference's top-5. Compare Qwen4 on IQ3_XXS at 95.28% (2026-12-15). The
reference and the chunk token files stay at `/mnt/dev/kld-tmp/qwen38/` (1.0 GB), outside the repo.

## Reproduce

```bash
# reference (llama.cpp f16 K/V, one time)
L3MS_GPU_ALLOW='hex' bash bench-models/qwen38-kld-ref.sh
# quality ladder
export W=/mnt/dev/kld-tmp/qwen38 D=$PWD/logs/results/qwen38-tailskip-20261216
export PROFILE_ID=qwen38-flash-next-plat L3MS_GPU_ALLOW='hex'
for arm in tail0 tail6 tail7 tail0; do bash bench-models/qwen4-strata-kld.sh $arm 8; done
# speed ladder
FORCE=1 L3MS_GPU_ALLOW='hex' ARMS='auto0 auto6 ts6 auto0' \
  ENGINE=$PWD/vendor/polystrata-lean/build/strata bash bench-models/bench-strata-tuning-ab.sh
```
