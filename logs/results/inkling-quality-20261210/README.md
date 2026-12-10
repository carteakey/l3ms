# Inkling 2 Mini: upstream PolyStrata main vs served polystrata-lean (2026-12-10)

Question: upstream main (`v0.2.20-poly.12-75`, our PLE-shard/ASPM + FORCE_BLOCK_DRAFT patches on top)
decodes Inkling 2 Mini about 9% faster than served lean (`v0.2.20-poly.6-60`). Does it change the output?

## Method

- `poly_logits_dump` from each build, same GGUF (`Inkling-2-Mini-GSQ-RCO-IQ3_S`), served env
  (`STRATA_PREFILL_NVFP4=w4a8`, `STRATA_PREFILL_IQ1S=int8`, `STRATA_INK_FAST_CTRL=1`, `STRATA_INK_PRESTAGE=0`),
  `--kv fp8`, loop controllers F32 in every arm (lean's dumper has no `--loop-bf16`).
- 4 chunks of the Qwen4 KLD corpus (`../qwen4-kld-20261209/corpus.txt`), Inkling tokenizer: a 512-token prompt,
  then 256 tokens fed one at a time with a full 200,058-wide logit row each: 1,024 teacher-forced positions.
- Reference: lean. Noise floor: lean run again (`lean2`). Full-vocab KL(lean || arm), top-1 agreement,
  next-token accuracy against the corpus. Scripts: `bench-models/inkling-quality{.sh,-run.sh,.py}`.
- Covers the decode and prompt paths; the verify-window doorbell (`BELL_MULTI`) only runs under speculation,
  and it schedules work rather than changing arithmetic.

## Result (vs lean)

| Arm | top-1 agree | KLD mean | KLD p99 | next-token |
|---|---|---|---|---|
| lean rerun (floor) | 99.12% | 0.0014 | 0.026 | 70.80% |
| main | 97.75% | 0.0047 | 0.039 | 70.31% |
| main rerun | 97.07% | 0.0052 | 0.047 | 70.41% |
| main, `ASYNC_RETURN=0` (planned) | 98.44% | 0.0050 | 0.046 | 70.51% |
| main, all promoted defaults =0 | 98.73% | 0.0025 | 0.034 | 70.60% |
| main, `ASYNC_RETURN=0`, `CPU_IQ8=0` | 97.27% | 0.0047 | 0.046 | 70.41% |
| main, `ASYNC_RETURN=0`, `FDEC_XOR=0` | 97.66% | 0.0049 | 0.048 | 70.51% |
| main, `ASYNC_RETURN=0`, `MOE_FUSED=0` | 97.95% | 0.0051 | 0.051 | 70.31% |
| re-slice v2 (main + patches + prune), `ASYNC_RETURN=0` | 97.46% | 0.0048 | 0.045 | 70.22% |

Main against itself (main vs main rerun): 97.85% top-1, KLD 0.0030, twice lean's run-to-run noise.

## Reading

- No measurable accuracy change: next-token accuracy moves by at most 5 of 1,024 positions; the binomial
  standard error here is about 14 positions (1.4 points).
- A small distribution shift: KLD about 0.0035 above lean's floor, a quarter of llama.cpp's q8_0-KV cost on
  Qwen4 (0.013, `../qwen4-kld-20261209/`). Part of it is main's larger run-to-run noise.
- No single promoted arithmetic path carries it: switching off CPU IQ8, XOR decode attention or fused MoE one
  at a time leaves KLD unchanged; only all defaults off halves it, and that also gives back most of the speed.
- Verdict: pass. Serve main's code with `STRATA_POLY_ASYNC_RETURN=0` (decode 114.0 vs lean 104.6 t/s,
  pp2k 2,376 vs 2,349; `../strata-tuning-ab.jsonl` rows 2026-12-10 10:24-10:34).

Logit dumps (about 5 GB) stay at `/mnt/dev/kld-tmp/inkling/`, not in the repo.

## Outcome: re-slice served (2026-12-10)

`polystrata-lean` was re-cut onto this main (upstream `3649b66fa` + PLE-shard/ASPM + FORCE_BLOCK_DRAFT +
a fresh Metal/SYCL prune) and is now the served build; the old cut is tagged `polystrata-lean-poly6`, its
binaries kept in `vendor/polystrata-lean/build-poly6/`. The re-slice matches main above (row `v2`). Paired
A/B against the old lean (`../lean-v2-ab-20261210-1049.log`): Inkling decode 105.7 -> 113.0 t/s (+7%),
pp2k/pp8k 2,353/2,439 -> 2,379/2,477; Qwen3.8 plat even (67.5 vs 68.5 t/s, pp 1,235/1,779 vs 1,218/1,774).
Both Inkling configs set `STRATA_POLY_ASYNC_RETURN=0`.
