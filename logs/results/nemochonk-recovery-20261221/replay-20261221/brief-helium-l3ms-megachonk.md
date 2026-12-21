> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/brief-helium-l3ms-megachonk.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Task: Update L3MS CHANGELOG.md and NemoChonk Patch Catalog for MegaChonk

Read these files first:
- `logs/results/nemochonk-kld-20261221-megachonk/README.md`
- `docs/nemochonk-patch-catalog-20261221.md`
- `CHANGELOG.md`
- `maintenance/nemochonk-chonk-serve.sh`

## Deliverables (ONLY edit `CHANGELOG.md` and `docs/nemochonk-patch-catalog-20261221.md` — do NOT touch `llama-swap.yaml`, `vendor/`, services, or git commit/push; the supervisor will add the vision profile and commit everything together):
1. **`CHANGELOG.md`**: Add a concise Unreleased / 2026-12-21 entry recording the MegaChonk (`carteakey/megachonk @ megachonk-ada`, commit `fc700c9`) promotion into `vendor/llama.cpp-chonk` and `nemochonk-95b-a7b` (alias `megachonk`):
   - Stack: `V3sr/chonk.cpp v1.2.2` + 7 upstream `ggml-org/llama.cpp` cherry-picks (`#35314`, `#34768`, `#33995`, `#34667`, `#35206`, `#35356`, `#35301`) + RAM-safe partial `CUDA_Host` MoE layer pinning (`LLAMA_MOE_PIN_RESERVE_MIB=6144`, split-group `in_graph=1`) + `LLAMA_MOE_CACHE_BORROW=1` split-graph override (`19+9` = `2,075` slots) and `sched_graph_realloc` wipe fix (`15` fills vs `62`).
   - Clean-RAM numbers (`MemAvailable >= 54 GiB`, `ardia=0`, `MemorySwapMax=0`): `27.8 s` boot (`-29%`), `49.6–54.3 t/s` short decode (`6/6`), `51.59 t/s` steady (`54.41 t/s` peak), `328 / 1,029 / 1,210 t/s` `pp512 / pp2048 / pp4096` (`+24.6%` / `+31.8%` vs prior live), and `39.3–43.0 t/s` decode + `827 t/s` `pp4096` at `16/28` partial-pin leaving `26.5 GiB` free RAM (vs `8.3 t/s` `O_DIRECT` cliff).
   - Mandatory 4,088-pos KLD gate PASS (`logs/results/nemochonk-kld-20261221-megachonk/`): `0.002763 ± 0.000109` KLD / `98.043 ± 0.217%` top-1 vs `llama.cpp` f16 KV (identical to 6 decimal places in both full-pin and `16/28` partial-pin modes).
2. **`docs/nemochonk-patch-catalog-20261221.md`**:
   - Add a new top-level section **"MegaChonk vs Strata — Complete Patch, Quality & Upstream-Readiness Matrix (2026-12-21)"** with a clean side-by-side matrix table covering ALL fixes across both engines:
     - **MegaChonk (`carteakey/megachonk @ fc700c9`):** every one of the 9 commits (`#35314`, `#34768`, `#33995`, `#34667`, `#35206`, `#35356`, `partial-pin-split-group`, `#35301`, `BORROW=1 + realloc-wipe fix`), measured impact, quality loss (`None — KLD 0.002763, +0.000023 vs stock q8_0 KV, 98.043% top-1; the ~1.96% top-1 delta vs f16 ref is purely q8_0 KV tie-breaking`), and upstream status (already upstream in `llama.cpp` vs open PR candidates for `V3sr/chonk.cpp`).
     - **Strata (`Niko1221/Strata` / `vendor/strata-nemochonk-ab`):** `dslot-evict-fix.patch` (`NC_DEVICE_ROUTE=1` correctness bug — **YES, open upstream**), `w2-blk8-sparse.patch` (`NC_CPU_W2_SPARSE=1`, dynamic ~89% exact `+0.0f` post-`clamped_relu2` activation sparsity — `0 ULP` bitwise exact, `-18.7%` to `-29.5%` CPU W2 kernel latency, flat on 12 GB RTX 4070 due to ~80% VRAM hit rate, **YES, open upstream for low-VRAM/CPU-bound GPUs**), `slru-mxfp4.patch` (hold / prefill-scan only), `--pcie-frac` split prefill (`420 t/s` pp2048, KLD open).
   - Keep prose tight, factual, zero em dashes, zero guesswork.

When done, report completion cleanly via `orcherd done`.
