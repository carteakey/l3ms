# Unsloth UD-IQ3_XXS (Dynamic v3.5) vs the live GSQ-RCO-IQ3_XXS (2026-12-28)

**Correction, 2026-12-29:** the crash below matches a known Strata `0.1.89` bug (#10724), not a fault of this quant; the live quant hit it too. See the [retest on `0.1.97`](../qwen4-strata0197-20261229/README.md).

**Verdict: not promoted.** Strata `0.1.89` crashes on long prompts with this quant, and it is about 9% slower. Quality is level to slightly better.

Same engine (`0.1.89` / Control `0.1.90`), DFlash 2 drafter, `Q8_0` engram, K/V and settings; only the first shard differs.
Files: `prepare.sh` builds the pack, `run.sh` runs quality (`ud`, `cur1`) then speed (`cur1`, `ud`, `cur2`).

| | live, before | UD-IQ3_XXS | live, after |
|---|---:|---:|---:|
| Expert slots / average expert | 6,100 / 1.128 MiB | 5,011 / 1.337 MiB | 6,100 / 1.128 MiB |
| Write, greedy (t/s) | 250.4 | 228.3 | 251.0 |
| Read 18K / 42K / 111K (t/s) | 3,714 / 3,712 / 3,532 | 3,472 / 3,445 / 3,322 | 3,726 / 3,733 / 3,562 |
| Planted facts found, 18K / 42K / 111K | 5/5 each | 5/5 each | 5/5 each |
| Sampled prose / code / JSON / edit (t/s) | not used | 169 / 238 / 263 / 386 | 180 / 273 / 297 / 426 |
| Sampled 8K and 16K prompts | not used | **4 of 4 failed** | 4 of 4 ran |

| Quality, 4,088 positions | live | UD-IQ3_XXS |
|---|---:|---:|
| Next-word accuracy (SE 0.73 pp) | 67.69% | 68.03% |
| Same top word as `UD-Q4_K_XL` f16 | 89.46% | 91.27% (paired p = 0.0002) |
| Pick outside the reference's top 5 | 0.73% | 0.46% |

The reference is also an Unsloth quant, so the agreement gain may partly be family resemblance. Next-word accuracy has no such lean and is a tie.

**Crash:** `prefill: the PLE rows' upload failed: an illegal memory access was encountered`, kernel `Xid 31` MMU faults at 20:34:29 and 20:34:37.
The second was the first request after an automatic engine restart. Just before it the engine logs `expert blobs must be in device memory ... (expert 8: (nil))`.
Four long prompts failed from two crashes. The greedy pass read prompts up to 111K without a fault, so it is not every long prompt. Cause not isolated;
`STRATA_PREFILL_LAYER_MAJOR=0` is an untested idea.

**Caveats:** `cur1` sampled is discarded (88 t/s overall, long prompts at 11 to 35 t/s, cause unknown). Other programs were briefly busy
(`speed/other-load.txt`). UD overall sampled speed is not comparable because its long prompts are missing. The UD files were on `/home`, the live ones on `/mnt/dev`.
