# chonk 2.4.2 for MXFP4: port in progress (2026-12-26)

- Branch `megachonk-v2.4.2-ada` in `vendor/llama.cpp-chonk-v242`, on this PC only. Live stays 2.1.0.
- `build.sh` builds it, `serve.sh` is a private launcher with two settings 2.4.2 needs: `CHONK_PIN_BUDGET_GIB=64` (else it may keep only 13 to 15 of 28 layers in fast RAM; calculated, not observed) and `CHONK_MM_SMALL_K=1`.
- Builds without errors or fixes at `ab5cbf0` (about 35 minutes, 4.1 GB of RAM at most).
- Unit tests: CPU 41 passed, 6 need the GPU. GPU: attention, matrix multiply and norm tests all pass; 39 of 42 chonk tests pass, 1 does not apply to this card, 2 fail (`test-moe-cache-ops`, `test-chonk-moe-cache-ops`).
- The 2 failures are the same 16 cases, and upstream's own `src/` fails them too. 15 are an outdated test. 1 (`borrow`) refills the cache more often than expected with correct output, cause not found; `serve.sh` keeps borrowing off.
- Not covered by any test: the K=3 kernels behind `CHONK_MM_SMALL_K=1`. Compare output with it on and off.
- Left to do, on a quiet PC with 56 GB of RAM free: old against new for speed, pictures, tools, recall and KLD. Startup must report `selected 28/28`. Then try `CHONK_GPU_SPARSE_DOWN=1`, and reading pictures on the GPU (`--mmproj-on-demand`, three or more large pictures in a row).
- Separate finding on the live 2.1.0: the CPU split also works with pictures, 56 against 42 tok/s (one pass, `NEMOCHONK_CPU_SPLIT` is still off for pictures in the launcher). Needs a quality check with pictures first.

## Real MXFP4 model against live 2.1.0 (Dec 26, 2:51 to 3:20 AM, `run.sh`, `kld.sh`, old/new/old/new)

| | 2.1.0 | 2.4.2 |
|---|---:|---:|
| Write 900 tokens | 55.2, 56.0 | 53.5, 56.0 |
| Read 16K to 18K | 1,030 to 1,059 | 1,032 to 1,060 |
| Read 116K, hidden codes | 1,030 tok/s, 8 of 8 | 1,030 tok/s, 8 of 8 |
| KLD 1K / 4K (limit 0.013) | 0.003257 / 0.002890 (Dec 23) | 0.003257 / 0.002890 |

- All 28 layers pinned. All tool checks pass. **No speed or quality reason to switch for text.**
- `CHONK_GPU_SPARSE_DOWN=1`: 44 to 46 tok/s, slower. Leave off.
- Pictures, 1288x728: 46.2 s with the encoder on the CPU, 5.6 to 7.9 s with `--mmproj-on-demand` (GPU), 9 of 9 checks, also after 50K tokens. Lowest free VRAM 104 MiB with `-fitt 512`: needs a larger `-fitt` before daily use.
- Open: does 2.1.0 do the same with a larger `-fitt`? It ran out of GPU memory on Dec 23.
- `check.py` here fixes an endless loop in the older harness (`b.guard` replaced by a function that calls it).
