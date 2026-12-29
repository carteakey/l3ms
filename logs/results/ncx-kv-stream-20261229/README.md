# NemoChonk `--kv-resident 8192` (`48e66ea35`) Bracketed A/B on RTX 4070 (2026-12-29)

Evaluated upstream Strata `48e66ea35` (`--kv-resident` streamed host-pinned DSA KV + `--kv-grow`) ported onto `carteakey/adastrata` `develop` as tag [`cand/2026-12-29/ncx-kv-stream`](https://github.com/carteakey/adastrata/releases/tag/cand/2026-12-29/ncx-kv-stream) (`cc31959af`, opt-in gated via `NCX_KV_RESIDENT=8192`).

- **Hardware:** RTX 4070 12 GB (`sm_89`), i5-12600K (`governor=performance`), 64 GB DDR5-5200.
- **Profile:** `nemochonk-95b-a7b-iq3s-vision` (`GSQ-RCO-IQ3_S`, 128K `q8_0` KV, DMTP-5, `NCX_SPEC_CPU=0`, `NCX_SPEC_SAMPLED=1`).
- **Baseline:** `vendor/strata-ncx-0244/build-ada/strata-nemochonk` (stock elastic VMM KV).
- **Candidate:** `vendor/adastrata-ncx-kvstream/build-ncx/strata-nemochonk` (`cc31959af`) + `NCX_KV_RESIDENT=8192` (`8,192` VRAM resident cells = `50.0 MiB`, full 131,072 cells = `0.78 GiB` in pinned host RAM, bulk prompt DMA ON).

## Bracketed Private-Router Results

Run through `maintenance/gpu-slot.sh run --router-down` via `.agents/skills/adastrata-cherry-pick/scripts/bench_ada.sh` (`6` warmups + `4` 384-token probes + 18,054-token Copperfin recall + vision + recovery + image history per fresh start).

| Arm | Hot expert slots | Steady decode (tok/s) | 18K notes TTFT (s) | Min free VRAM (MiB) | Link (pinned / engine GB/s) | Response hashes | Checks (notes / img / hist / rec) |
|---|---:|---:|---:|---:|---|---|---|
| `nemochonk-before` (stock elastic KV) | 2,850 | **78.89** | **9.271** | 167 | 24.95 / 25.0 | baseline (14/14) | pass |
| `nemochonk-candidate` (`NCX_KV_RESIDENT=8192`) | 2,815 (-35) | **78.28** | **12.269** (+3.0 s / +31%) | **313** (+146–162) | 24.95 / 24.6 | **14/14 exact** | pass |
| `nemochonk-after` (stock elastic KV) | 2,850 | **78.17** | **9.440** | 151 | 24.95 / 24.9 | **14/14 exact** | pass |

## Why It Lost at 128K `q8_0`

1. **No expert-slot gain:** At 128K `q8_0` (`0.78 GiB` max KV), stock `ncx-0244` already enables elastic VMM KV (`state 0.04 GiB` at load, `2,850` hot slots / `6.80 GiB`). Enabling `--kv-resident 8192` disables elastic KV and reserves `50.0 MiB` upfront (`state 0.09 GiB`), dropping hot slots by 35 to `2,815` (`6.72 GiB`).
2. **+31% slower 18K prefill:** Once the 18,054-token prompt exceeds the 8,192-cell VRAM resident cache, host-pinned KV streaming contends on PCIe with expert slab uploads (`28.64 GiB` in `12.06 s = 2.38 GiB/s` vs `28.55 GiB` in `9.07 / 9.24 s = 3.15 / 3.09 GiB/s` on the controls).
3. **Only advantage:** `+146 to +162 MiB` more minimum free VRAM during long prompts (`313 MiB` vs `151–167 MiB`), with `14/14` exact response hash parity and neutral short-context decode (`78.28` inside `78.17–78.89`).

## Verdict

**Not carried into `develop` for 128K `q8_0` serving.** Keep preserved on tag `cand/2026-12-29/ncx-kv-stream` (`cc31959af`). Revisit only if serving contexts well beyond 128K (256K–1M) or `BF16` KV where full KV exceeds ~1.25 GiB and starves VRAM. Serving unchanged.
