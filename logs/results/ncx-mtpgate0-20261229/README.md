# NemoChonk IQ3_S Sampled DMTP-5 Gate A/B: NCX_SPEC_MTPGATE=0 vs Stock (2026-12-29)

## 1. Pin & Setup

- **Source / Tag:** Live `vendor/strata-ncx-0244/build-ada/strata-nemochonk` (`3f4f6c064`, archived at `archive/2026-12-29/ncx-0244`; identical `ncx_arch.hpp` policy in `adastrata` `develop`)
- **Hardware & Power State:** RTX 4070 12 GB (`sm_89`, driver `620.85.02`), i5-12600K (`governor=performance`, `EPP=performance`, `no_turbo=0`), 64 GB DDR5-5200 (`MemAvailable` `>= 43,000 MiB` before every arm with `llama-swap.service` stopped via `maintenance/gpu-slot.sh run --router-down`). Full frontmatter in [`run.log`](run.log).
- **Model / Profile:** `nemochonk-95b-a7b-iq3s-vision` (`NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf`, 128K `q8_0` elastic KV, DMTP-5, `NCX_SPEC_CPU=0`, `NCX_SPEC_SAMPLED=1`)
- **Baseline vs Candidate:** Stock 12 GB Ada default (`NCX_SPEC_MTPGATE` unset -> `spec_gate_sampled = 1.0`) vs **`NCX_SPEC_MTPGATE=0`** (`spec_gate_sampled = 0.0`, zero-compile env override)
- **Protocol:** Private router (`127.0.0.1:18080`, engine `127.0.0.1:18089`) bracketed `stock-before -> mtpgate0 -> stock-after` via [`ab.py`](ab.py). Per arm: 6 × 128-token warmups, 4 × 384-token daily-sampled probes (`temperature=1.0, top_p=1.0, min_p=0.005, seed=42`), 2 × 384-token narrower-sampled probes (`temperature=1.0, top_p=0.95, top_k=20, seed=42`), 2 × 384-token greedy probes (`temperature=0.0`), and 18K `Copperfin` recall. Raw data in [`arms.jsonl`](arms.jsonl) and [`summary.jsonl`](summary.jsonl).

## 2. Measured Results

| Arm | Hot slots | Host link | Daily sampled (`top_p=1.0, min_p=0.005`, 4 prompts) | Daily MTP used / tok-per-cycle | Tight sampled (`top_p=0.95, top_k=20`, 2 prompts) | Tight MTP used / tok-per-cycle | Greedy (2 prompts) | 18K TTFT / recall | Min free VRAM | Response hashes |
|---|---:|---:|---:|---|---:|---|---:|---|---:|---|
| `stock-before` | 2,849 | 24.7 GB/s | **71.97 tok/s** (`69.73, 74.08, 72.90, 71.17`) | 13.0% (`178/1,374`, 52.1% acc, `1.115` t/c) | **72.97 tok/s** (`73.12, 72.82`) | 7.9% (`57/719`, 54.8% acc, `1.065` t/c) | 77.22 tok/s | 9.443 s / pass | 168 MiB | baseline (15/15) |
| `mtpgate0` (`NCX_SPEC_MTPGATE=0`) | 2,849 | 24.3 GB/s | **72.60 tok/s** (`70.19, 76.04, 69.86, 74.32`) | **52.1%** (`558/1,070`, 54.6% acc, **`1.432`** t/c) | **77.36 tok/s** (`80.64, 74.08`) | **55.7%** (`308/553`, 59.3% acc, **`1.385`** t/c) | 75.81 tok/s | 9.379 s / pass | 168 MiB | **15/15 exact** |
| `stock-after` | 2,849 | 24.9 GB/s | **71.58 tok/s** (`70.20, 73.58, 71.71, 70.85`) | 8.0% (`115/1,430`, 49.2% acc, `1.071` t/c) | **74.37 tok/s** (`76.13, 72.61`) | 14.1% (`97/690`, 58.6% acc, `1.110` t/c) | 75.92 tok/s | 9.467 s / pass | 168 MiB | **15/15 exact** |

- **Daily sampling delta (`top_p=1.0, min_p=0.005`):** `+0.82 tok/s` (`+1.1%` vs `71.78` control mean); mixed across prompts (Rust `+3.3`, prose `+2.2`, Python `+0.2`, JSON `-2.4` tok/s).
- **Tight sampling delta (`top_p=0.95, top_k=20`):** `+3.69 tok/s` (`+5.0%` vs `73.67` control mean; Python LRU jumped `73.12 / 76.13 -> 80.64 tok/s`).
- **Bit-for-bit lossless verification:** Every one of the 15 prompts across all 3 arms — including all 6 `temperature=1.0, seed=42` sampled generations — produced identical SHA-256 response digests, proving Target Direct Sample Match (`NCX_SPEC_SAMPLED=1`) stays lossless even as DMTP-5 usage increases ~5×.

## 3. Mechanism (Why)

In `engine/src/nemochonk/ncx/ncx_arch.hpp:408-410`, `arch_vram_rules()` sets `spec_gate_sampled = 1.0` on 12 GB Ada cards (`11.0 <= gib < 22.0`) and `0.0` on 24 GB cards. When `spec_gate_sampled = 1.0`, any sampled MTP cycle whose EMA speed ratio dips below `1.0×` plain decode locks out DMTP-5 for `mtp_probe_every = 24` tokens, which kept stock DMTP-5 active on only `8–13%` of cycles.

Setting `NCX_SPEC_MTPGATE=0` removes that lockout and raises DMTP-5 utilization to `52–56%` (`+31%` tokens/cycle: `1.09 -> 1.43`). On a 12 GB RTX 4070 (`2,849` hot slots, `~73%` hit rate), however, each extra verified window row pulls additional distinct cold experts over PCIe. At the wider daily sampling acceptance rate (`54.6%`, `top_p=1.0, min_p=0.005`), the extra PCIe transfer cost nearly cancels the accepted-token gain (`+1.1%` net, regressing on high-entropy JSON). When tighter sampling (`top_p=0.95, top_k=20`) lifts acceptance to `59.3%`, the accepted tokens clear the PCIe cost (`+5.0%` net, `+6.0` tok/s on Python code). This confirms upstream's `spec_gate_sampled = 1.0` default on 12 GB Ada is physically justified for wide `top_p=1.0` sampling.

## 4. Verdict & Revisit Condition

- **Verdict:** **Not promoted as default** for the daily `top_p=1.0, min_p=0.005` config (`+1.1%` mean with per-prompt regressions on high-entropy JSON). Kept documented as a **zero-compile lossless opt-in (`NCX_SPEC_MTPGATE=0`)** for tighter `top_k <= 20` / `top_p <= 0.95` code-focused sampled workloads (`+5.0%`).
- **Revisit only if:** Default client sampling tightens to `top_k <= 20` / lower temperature, or a VRAM/quant change raises hot-slot hit rate well above 80% so multi-row verification fetches fewer cold experts over PCIe.

## 5. Serving Impact & Links

- **Serving impact:** Serving unchanged (`vendor/strata-ncx-0244/strata-nemochonk-iq3s-vision.json` keeps default `spec_gate_sampled = 1.0`). `llama-swap.service` restored `active` (`health: OK`) after the run.
- **Model living page:** [`docs/nemochonk-95b-a7b-internal.md`](../../../docs/nemochonk-95b-a7b-internal.md) (`[E21]`)
- **Fork ledger:** `vendor/adastrata-integration/docs/ADA_FIXES.md`
- **Raw artifacts:** [`ab.py`](ab.py), [`arms.jsonl`](arms.jsonl), [`summary.jsonl`](summary.jsonl), [`run.log`](run.log)
