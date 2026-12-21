# NemoChonk 128K MegaChonk + PR #35176 quality gate (2026-12-21)

## Verdict

**PASS** for the isolated candidate `megachonk-ada@fc700c9` plus `megachonk-sparse-pr35176.patch` on the partial-24 128K serving recipe, and **revalidated with the clean vendor build at `megachonk-ada@76a8362`**. The candidate, clean-vendor rerun, and unpatched control have identical reported KLD, top-1, PPL, and correlation. This is a quality pass, not a measured speed win.

- Reference: `vendor/llama.cpp-master-next/build/bin/llama-perplexity` (`e5d71b589`), f16 KV, same NemoChonk MXFP4_MOE GGUF.
- Shape: `n_ctx=4096`, `batch=4096`, `ubatch=512`; the corpus schedules **2 chunks**, although `--chunks 8` was the requested maximum.
- Exact scored positions: **4094**, read from the reference header (`n_chunk=2`, `n_vocab=262144`). The old 1K gate does not exercise this shape.
- Candidate/control: q8_0 K/V, `--load-mode auto`, `LLAMA_MOE_PIN_LAYERS=24`, `LLAMA_MOE_PIN_RESERVE_MIB=6144`, `LLAMA_MOE_CACHE_DIRECT_IO=0`.
- No `LLAMA_TARGET_GREEDY_ARGMAX` or `LLAMA_DRAFT_GPU_ARGMAX` variable was set.
- Reference base: `.local/nemochonk-recovery/context-128k-20261221/kld-4096/ref-nemo-f16.kld` (2146500612 bytes); it is not duplicated into this receipt.

| Arm | Mean KLD | Max KLD | Median KLD | Same top-1 | PPL(Q) | PPL(base) | Correlation |
|---|---:|---:|---:|---:|---:|---:|---:|
| Reference rerun floor | 0.000000 | 0.000070 | 0.000000 | 100.000% | 4.482596 | 4.481401 | 100.00% |
| Unpatched MegaChonk control | 0.002889 ± 0.000155 | 0.361044 | 0.000555 | 98.290 ± 0.203% | 4.480413 | 4.481401 | 99.93% |
| PR #35176 candidate, partial 24/28 | **0.002889 ± 0.000155** | **0.361044** | **0.000555** | **98.290 ± 0.203%** | **4.480413** | **4.481401** | **99.93%** |
| Clean vendor rerun @ `76a8362`, partial 24/28 | **0.002889 ± 0.000155** | **0.361044** | **0.000555** | **98.290 ± 0.203%** | **4.480413** | **4.481401** | **99.93%** |

Pass rule: KLD is well below the 0.013 q8_0-KV yardstick and candidate top-1 is identical to the matched control. The approximately 1.71% top-1 difference from the f16 reference is the already-characterized q8_0-KV tie-breaking effect, not a new regression from this patch.

## Provenance

- Patch SHA-256: `09002cd67cac23186af3db31d3cd07219701471ab305b79f7502d1ac08358834`
- Control `llama-perplexity` SHA-256: `2e482baa2a36e5cf03463e65d38f4c4ace35de0b3afb1d389f2a8b572dfdb1d7`
- Candidate `llama-perplexity` SHA-256: `54ac582349354b5e4c63de557ad2db71460d8a27410dae0f86d1caf1699b2780`
- Candidate `llama-server` SHA-256: `eb2a8af10c677f33254f73533639ff28cacab4fe878f6b36617ca6b3496c9e1f`
- Clean-vendor `llama-perplexity` SHA-256: `2e482baa2a36e5cf03463e65d38f4c4ace35de0b3afb1d389f2a8b572dfdb1d7`; this launcher is byte-identical to the old vendor control because its own code and RUNPATH did not change.
- Clean-vendor `libllama.so.1.2.0` SHA-256: `08f7ecbbf54289c9d68d53a5fd05cbed9fcd24ab205848d3740ee19251554738` (pre-patch vendor: `45ff717347d6c1e48c475d8e96253023ed44c671bf0d5132ce7077ea6b07efb9`).
- Clean-vendor `libllama-server-impl.so` SHA-256: `152981c832564bd24dd00d3e9813159d311e6d06784792afec7bd18f38d2d1cf`.
- Reference `llama-perplexity` SHA-256: `e09e89f3d40623d8b5bbae23aa916b5c7024bea86105e203eae43d140714192d`
- All arms completed with `swap_peak=0`; isolated candidate start/end MemAvailable was 54,001/54,804 MiB and clean-vendor rerun was 54,101/54,757 MiB.

## 128K retrieval and serving tradeoff

The same candidate passed exact needle retrieval at 21,999 tokens (50.34%) and 129,999 tokens (98.05%) with partial 24/28 pinning. Near-128K result: 25.1 s startup, 323.71 t/s prefill, 39.50 t/s decode, 11,377 MiB peak VRAM, **10,266 MiB minimum MemAvailable**, zero swap. At 22K: 307.50 t/s prefill and 42.00 t/s decode with 12,642 MiB minimum RAM. Result JSON files are under `long-context/`.

The previous 6K full-pin recipe measured about 51.6 t/s steady decode and 1,210 t/s pp4096. The 128K partial-24 recipe trades prefill and some decode for context and RAM safety. Full pin at 129,999 tokens passed retrieval but fell to 3,155 MiB RAM and is rejected for serving. The official-style full-pin `-b 512 -ub 512 --moe-cache-fit -fitt 2304` arm measured 40.65 t/s, 305–320 t/s prefill, 925 slots, and 4,877 MiB minimum RAM; it is also rejected. Its greedy-argmax flags are not part of the promoted recipe.

Deployed live verification also passed: the journal confirmed 131,072 context and 24/28 CUDA_Host-pinned layers, a fresh 22K request returned HTTP 200 at 306.33 t/s prefill and 39.69 t/s decode, and a cached rerun returned the exact needle in final content. See `live/README.md` for the cache distinction and preserved reasoning-budget misses.

256K and above remain unqualified. Vision remains at 6K pending a separate mmproj + 128K test.

## Files

- `kld.jsonl`: machine-readable floor/control/candidate/clean-vendor rows.
- `gate-summary.json`: header-derived shape, hashes, pass decision, and clean-vendor revalidation.
- `reference.log`, `floor.log`, `control-live-megachonk.log`, `candidate-sparse35176-partial24.log`, `vendor-candidate-sparse35176-partial24.log`: complete outputs.
- `vendor-candidate-sparse35176-partial24.{cmd.json,result.json}`: exact clean-vendor command and result.
- `run-kld-4096.py`: exact isolated runner used for the arms.
- `megachonk-sparse-pr35176.patch`: exact three-file candidate patch.
- `live/`: deployed router/journal evidence, smoke, fresh and cached long-prompt results, and the live probe runner.
