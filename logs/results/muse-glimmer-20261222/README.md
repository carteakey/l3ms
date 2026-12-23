# Muse Glimmer 1.5 30B on the RTX 4070 (2026-12-22)

llama.cpp `f5b4584c7` (b13300) vs `strata-glimmer` 0.1.90 (Strata v0.2.38, cuda13). GSQ-RCO quants, 64k context,
greedy, 256 generated tokens, identical prompt ids. One pass per arm, so treat differences of a few percent as noise.
Harness: `ab.py`. Prompt ids, reference tokens and Strata logs: `raw/`.

Decode t/s (prefill t/s at 7.6k tokens in the last column):

| Arm | prose | code | edit | 7.6k prompt | prefill |
|---|---:|---:|---:|---:|---:|
| IQ3_XXS llama.cpp (served profile) | 37.0 | 37.2 | 36.6 | 35.1 | 1228 |
| IQ3_XXS llama.cpp `GGML_CUDA_GRAPH_OPT=1` | 36.6 | 36.4 | 36.3 | 35.0 | 1222 |
| IQ3_XXS llama.cpp `ngram-mod` | 36.5 | 36.4 | 62.5 | 34.2 | 1217 |
| IQ3_XXS Strata, no drafting | 37.1 | 36.9 | 36.9 | 36.5 | 1108 |
| IQ3_XXS Strata, suffix | 36.9 | 38.9 | 66.5 | 33.9 | 1107 |
| IQ3_XXS Strata, DFlash 2 (spills FFN to CPU) | 5.0 | 7.9 | - | - | - |
| IQ2_S Strata, no drafting | 39.2 | 38.9 | 38.3 | 38.4 | 1151 |
| IQ2_S Strata, DFlash 2, default k | 37.8 | 66.0 | 105.9 | 58.2 | 1089 |
| **IQ2_S Strata, DFlash 2, `--draft-k 4`** | **60.9** | **65.9** | **107.4** | **54.3** | **1090** |

IQ3_XXS with the smaller 887 MiB draft (`prakharprasad/Muse-Glimmer-1.5-30B-DFlash2-Q2_K_S-MIX-GGUF`) on Strata, nothing spilled to CPU:

| Arm | prose | code | edit | 7.6k prompt | prefill | global KV layers in VRAM | peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| `--draft-k 4`, auto KV (q4_1) | 51.2 | 77.9 | 82.3 | 54.0 | 1069 | 9/13 | 11,551 |
| default k, auto KV (q4_1) | 41.8 | 79.1 | 71.3 | 51.5 | 1068 | 9/13 | 11,551 |
| **`--draft-k 4 --kv q8_0`** | **46.7** | **72.9** | **87.8** | **64.3** | **978** | 5/13 | 11,553 |

- The remaining global KV layers sit in host RAM, so decode at long context may drop. Not measured past 7.6k tokens.
- IQ3_XXS with the 1.53 GiB ISTA draft still runs out of VRAM with `GLIMMER_KV_RESIDENT=0 --cpu-ffn 0 --prefill-chunk 128`.
- llama.cpp with `draft-dflash2` ran out of VRAM on both quants: IQ3_XXS at 16k, IQ2_S at 32k.
- IQ3_XXS + DFlash 2 + `--cpu-ffn 0` runs out of VRAM at 32k and 64k with q8_0 KV.
- The first IQ3_XXS DFlash 2 arms overlapped another CUDA build. The row above is the clean repeat (prose and code only).
- IQ2_S + DFlash 2 peaked at 11,509 MiB. Strata chose q4_1 global KV, with 1 of 13 global layers in host RAM.

Teacher-forced top-1 against the IQ3_XXS llama.cpp greedy text (1,024 positions): IQ3_XXS Strata 1002 (97.9%),
IQ2_S Strata 913 (89.2%). The second figure compares two different quants, so it is not an accuracy score.

The gate and long-context runs that followed are in `logs/results/muse-glimmer-kld-20261222/`. They changed the choice
from q8_0 to q4_1 KV, because q8_0 is slower than llama.cpp at 53k tokens.
