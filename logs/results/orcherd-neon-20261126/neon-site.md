> Preserved from the local Orcherd report area on 2026-12-21 as `neon-site.md`. Historical point-in-time report; host paths and operational IDs are redacted. The reported commit was revalidated as an ancestor of `main`.

# neon-site Completion Report: `l3ms.carteakey.dev` Public Dashboard Redesign

- **Branch:** `orcherd/neon-site`
- **Commit SHA:** `fdb2e2629237bd42e5d12f09eb19b00da7c0bfb2` (`fdb2e26`)
- **Push Status:** Not pushed (branch-only, awaiting `AUTHORIZED: push`)

## Summary of Changes

1. **Refreshed `docs/dashboard-meta.json` (`2026-11-26`)**:
   - Updated host specs to `RTX 4070 12GB (sm_89)`, `i5-12600K (6P+4E)`, `64GB DDR5 (4x16 @ 4800 MT/s)`, `CachyOS / CUDA 13.5 / Driver 620.73.04`.
   - Updated `qwen38-flash-next-plat` to `73.0 t/s` (`pp2k` 1,136 / `pp8k` 1,888 t/s, `STRATA_HC_Q8=1`, `STRATA_ADAPT_FETCH=1`, `STRATA_PREFILL_LEND_PCT=40`, `STRATA_PREFILL_CPU_SHARE_MAX=3072`, startup preload).
   - Removed `"Preload"` tag and `"Current startup preload"` summary from `gemma-4-26b-qat-mtp`.
   - Added `inkling-2-mini` (`77.5 t/s` fresh / `99.7 t/s` code edits, `pp2k` 1,833 / `pp8k` 2,296 / `pp20k` 2,270 t/s, `polystrata-4070` `v0.2.20-poly.5` + `#313`, 256k elastic FP8 KV, `STRATA_PREFILL_NVFP4=w4a8`, CPU `strata-vision`), `inkling-2-mini-llama` (`68.7 t/s`), `inkling-2-mini-unbound-v2.1` (`tps: null`), and `nemotron-3.5-bolt` (`tps: null`).
   - Kept `qwen3-8-27b-iq3-xxs` as the confirmed pure-VRAM dense 27B tier (`10.2 GiB VRAM`, `0.0 GiB RAM`, `262k` context, `36.7 t/s`).
   - Added structured `role`, `tier`, `engine`, `modalities`, `vramGb`, `ramGb`, `diskGb` fields, 7-role `spotlight`, `roofline` baselines and 4K-256K scaling, `inklingProgression` (`5.89 -> 77.5 / 99.7 t/s`), updated Qwen3.8 `progression` (`6.5 -> 73.0 t/s`), Inkling 5-engine shootout + Qwen3.8 strata-lean ladder + ComfyUI Turbo vs Base benchmarks, `colabBurst`, `hardwareTuning`, and updated `archived` profiles with disk reclaimed.

2. **Created `docs/engines-meta.json`**:
   - Documented all 9 engines (`strata-lean`, `polystrata-4070`, `llama.cpp-inkling2-lean`, `llama.cpp-master`, `llama.cpp-d3`, `ComfyUI`, `audio.cpp`, `speech.cpp`, `llama-swap`) with target models, build architecture, PR/commit stacks, 11 promoted switches with measured gains, and 16 empirically rejected switches in the graveyard.

3. **Upgraded `docs/generate_dashboard_data.py` & `docs/stack-meta.json` & regenerated `docs/generated-models.js`**:
   - Added support for native `aliases:` (both block lists and inline arrays), `cmd: >-` / `cmd: |-`, `macros:`, `groups:`, and `hooks.on_startup.preload`.
   - Added engine-aware portable recipes: Strata/PolyStrata profiles parse local JSON engine configs when present (sanitizing all host paths, logs, and Tailscale hosts/IPs) with clean fallback when `vendor/` is absent, emitting `Portable Strata / PolyStrata Recipe`; `llama-server` profiles emit `Portable llama.cpp command`.
   - Extracted co-resident embeddings (`embeddinggemma-2`) and embedded `engines`, `roofline`, `inklingProgression`, `colabBurst`, `hardwareTuning`, and `spotlight` into `docs/generated-models.js` (13 measured, 3 unmeasured, 1 embedding, 11 media, 9 decision profiles).

4. **Redesigned `docs/index.html` into 5 Crisp Tabs**:
   - Header + Inline SVG 3-Tier Residency Strip (`Co-Resident E-cores` / `Exclusive Local Burst 12 GB + 64 GB + NVMe` / `Remote Colab Burst`), keeping the Signal / 03 dark phosphor/amber terminal palette (WCAG AA >= 4.5 verified across all panels), zero CDN dependencies, responsive desktop + mobile layouts, and full keyboard tab navigation (`ArrowLeft`, `ArrowRight`, `Home`, `End`).
   - `[1] Stack`: 7-card Active Primary Stack spotlight, unified search + Tier / Modality / Engine filter pills, VRAM+RAM segmented memory footprint bars, ranked language table + mobile cards, engine-aware expandable recipes with copy button, plus unmeasured, embeddings, media, and decisions sections.
   - `[2] Engines`: 9 engine/kernel cards, engine-filterable Promoted Switches table, and collapsible 16-entry Rejected Switches Graveyard.
   - `[3] Roofline & Evolution`: Dual-Track Evolution inline SVG chart (Qwen3.8 `6.5 -> 73.0 t/s` and Inkling 2 Mini `5.9 -> 77.5 / 99.7 t/s` toggle + table), RTX 4070 Silicon Roofline SVGs (hardware microbench bars + 4K-256K context scaling curves + active GB/tok cards), and interactive Head-to-Head Engine Shootouts.
   - `[4] Hardware & Tuning`: Measured silicon microbench table, CachyOS / Alder Lake P-core vs E-core pinning & zram/NVMe hygiene cards, and Colab Burst Lane (`L4 / A100 / G4 / H100`) overview.
   - `[5] Archive`: Retired profiles with disk reclaimed plus Community Runs section.
   - Purged all `L2M2` and `L3DS` strings and used zero em dashes in prose.

## `git diff --stat`

```text
 docs/dashboard-meta.json             | 1455 ++++++++++++---------
 docs/engines-meta.json               |  357 ++++++
 docs/generate_dashboard_data.py      |  395 +++++-
 docs/generated-models.js             | 2346 ++++++++++++++++++++++++++++------
 docs/index.html                      | 1700 ++++++++++++++++++------
 docs/stack-meta.json                 |  129 +-
 docs/test_dashboard.cjs              |   95 +-
 docs/test_generate_dashboard_data.py |  127 +-
 8 files changed, 5098 insertions(+), 1506 deletions(-)
```

## Verification Results

- `python3 docs/generate_dashboard_data.py`: **PASS** (`13 measured, 3 unmeasured, 1 embedding, 11 media, and 9 decision profiles`)
- `python3 -m unittest -v docs/test_generate_dashboard_data.py`: **PASS** (`Ran 15 tests in 0.011s - OK`)
- `node docs/test_dashboard.cjs`: **PASS** (`Dashboard DOM fixtures passed: 5-tab navigation, unified filters, engines, roofline SVGs, dual-track evolution, and escaping.`)
- `rg -i 'l2m2|l3ds' docs/index.html docs/generated-models.js`: **PASS** (0 matches)
- `rg '—' docs/index.html docs/dashboard-meta.json docs/engines-meta.json docs/stack-meta.json docs/generated-models.js`: **PASS** (0 matches)

## Caveats

- `docs/generated-models.js` currently reflects the active `llama-swap.yaml` on `0b04b4a` (where `vendor/strata-lean/*.json` and `vendor/polystrata/*.json` are present locally). When `neon-stack` merges its `aliases:` refactor into `llama-swap.yaml`, re-running `python3 docs/generate_dashboard_data.py` will pick up native `aliases:` blocks automatically with no code changes required.
- Note that `docs/probe_dashboard_browser.cjs` (not in `neon-site` owned files) was not modified.
