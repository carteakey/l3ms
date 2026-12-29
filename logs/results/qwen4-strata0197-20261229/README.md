# Strata 0.1.97 on Qwen4, and UD-IQ3_XXS again (2026-12-29)

**Engine `0.1.97` (Control `0.1.97`, release v0.2.45): passes, recommended.** Reads 10 to 16% faster, writes the same, same quality.
**`UD-IQ3_XXS`: works on it, still not worth switching to.** Writes 9 to 10% slower; next-word accuracy tied.

Scripts: `run.sh` (stages soak, engine, quant, think), `prepare.py` (configs), `chat-suite.py` (soak and think). `0.1.97` ran with no env switches.

| Engine, live GSQ quant | 0.1.89 before | 0.1.97 | 0.1.89 after |
|---|---:|---:|---:|
| Read 18K / 42K / 110K (t/s) | 3,687 / 3,632 / 3,469 | 4,025 / 4,162 / 4,022 | 3,649 / 3,655 / 3,487 |
| Write, greedy (t/s) | 234.2 | 244.3 | 248.5 |
| Facts found, each length | 5/5 | 5/5 | 5/5 |
| Next-word accuracy (SE 0.73 pp) | 67.49% | 67.64% | 67.93% |
| Same top word as llama.cpp f16, same GGUF | 95.23% | 95.06% | 95.08% |

| Quant, both on 0.1.97 | GSQ | UD-IQ3_XXS | GSQ again |
|---|---:|---:|---:|
| Write, greedy / sampled (t/s) | 246.5 / 244.2 | 226.1 / 217.0 | 252.2 / 239.6 |
| Read 18K / 42K / 110K (t/s) | 4,047 / 4,234 / 4,070 | 4,052 / 4,204 / 4,042 | 4,087 / 4,236 / 4,063 |
| Expert slots | 6,531 | 5,365 | 6,531 |
| Next-word accuracy | 67.49% | 67.88% | - |
| Same top word as `UD-Q4_K_XL` f16 | 89.04% | 91.12% (paired p < 0.001) | - |

The `UD-Q4_K_XL` reference is also an Unsloth quant, so that last row may favour UD.

**Crash (Strata #10724): the soak proves nothing about it.** All four arms passed 12 of 12 long prompts, but `0.1.89` never entered layer-major
prefill, the faulty path, even without the workaround. So `STRATA_PREFILL_LAYER_MAJOR=0` is untested here. Better evidence for `0.1.97`: it did enter that path,
and UD-IQ3_XXS finished the same sampled long prompts that failed 4 of 4 on `0.1.89` the day before. No GPU faults in the kernel log.

**Thinking kept vs stripped:** no difference between the quants. Both thought on 60 of 60 later turns either way, so this short script (6 turns, at most
about 2.5K tokens) did not reproduce the skipping Unsloth reports. Stripping made replies longer: GSQ 463 to 594 tokens a turn, UD 490 to 618. No FP8 baseline.

**Unexplained:** sampled replies after 8K to 22K prompts fell to 22 to 66 t/s in the first `0.1.89` arm and the first `0.1.97` arm of the engine stage, and were
normal (110 to 220) in later arms. Cache hits and accepted drafts were normal. It affects both engines and was also seen on 2026-12-28, so sampled speeds from the engine stage are not used.
