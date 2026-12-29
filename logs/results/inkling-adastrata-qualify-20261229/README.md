# Inkling 2 Mini Qualification: adastrata develop vs polystrata-lean (2026-12-29)

## 1. Pin & Setup

- **Source / Tag:** `carteakey/adastrata` `develop` at `4385774e8` (`v0.2.20-poly.12-90-g4385774e8`; last PolyStrata engine commit `bff707d4d`) vs live `polystrata-lean` at `d0dfb7d29` (`v0.2.20-poly.12-78-gd0dfb7d29`)
- **Hardware & Power State:** RTX 4070 12 GB (`sm_89`, driver `620.85.02`), i5-12600K (`governor=performance`, `EPP=performance`, `no_turbo=0`), 64 GB DDR5-5200 (`MemAvailable` `47.0–50.9 GiB` during KLD chunks and `>= 34.5 GiB` before router stop; `llama-swap.service` stopped via `maintenance/gpu-slot.sh run --router-down`). Full frontmatter in [`run.log`](run.log) and [`bracket-run.log`](bracket-run.log).
- **Model / Profile:** `inkling-2-mini` (`Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf` + `dflash2-Inkling-2-Mini-Q8_0.gguf`, 256K elastic FP8 KV, `--loop-bf16 --lock-experts --threads 12 --window 4 --lookup 3`)
- **Served Env (identical across all arms):** `STRATA_PREFILL_NVFP4=w4a8`, `STRATA_PREFILL_IQ1S=int8`, `STRATA_INK_FAST_CTRL=1`, `STRATA_INK_PRESTAGE=0`, `STRATA_FORCE_BLOCK_DRAFT=1`, `STRATA_POLY_ASYNC_RETURN=0`
- **Build & Interface Gate:** `cuobjdump --list-elf` confirms `sm_89` only on both `strata-poly` and `poly_logits_dump`; `interfaces.py` confirms 79/79 documented flags and 92/92 rodata flags identical (`added: []`, `removed: []`); `ada_profile.py inkling` reports `inkling compatible`.

## 2. Measured Results

### 2a. Full-Vocabulary Teacher-Forced Quality Gate (`poly_logits_dump`, 200,058 vocab)

Interleaved `served1 -> develop1 -> served2 -> develop2`, 4 chunks × (512-token prompt + 256 single-token decode steps) = **1,024 full-vocabulary logit rows per arm** (`--kv fp8 --loop-bf16 --lock-experts --threads 12`, [`kld.jsonl`](kld.jsonl)):

| Arm | Build | PCIe probe (`c0..c3`) | top-1 agree vs `served1` | KLD mean | KLD p99 | Next-token acc | Status |
|---|---|---|---:|---:|---:|---:|---|
| `served1` (live ref) | `polystrata-lean` (`d0dfb7d29`) | **`3.4` (`c0`, 9 swaps)**; `24.6` (`c1..c3`, 63 swaps) | 100.00% | 0.000000 | 0.00000 | 70.41% | reference |
| `served2` (live floor) | `polystrata-lean` (`d0dfb7d29`) | `24.6–24.8 GB/s` (63–64 swaps) | **98.24%** | **0.004202** | **0.03841** | **70.51%** | noise floor |
| `develop1` (candidate) | `adastrata` `develop` (`4385774e8`) | `24.6–24.8 GB/s` (63 swaps) | **98.15%** | **0.002713** | **0.02858** | **70.70%** | **PASS** |
| `develop2` (repeat) | `adastrata` `develop` (`4385774e8`) | `24.6–24.8 GB/s` (63–64 swaps) | **98.24%** | **0.003704** | **0.03743** | **70.51%** | **PASS** |
| `develop1` vs `develop2` | `adastrata` `develop` (`4385774e8`) | warm | 98.34% | 0.003086 | 0.02794 | 70.51% | self-consistency |

- **Pass bar check:** Next-token accuracy (`70.70%` / `70.51%`) is within `+0.29` / `+0.10` points of `served1` (`70.41%`), well inside the `~1.4`-point binomial standard error (`n=1,024`). Full-vocab KLD (`0.002713` / `0.003704`) is **below** the live `polystrata-lean` run-to-run noise floor (`0.004202`) and less than one-third of the `0.013` `q8_0`-KV yardstick.

### 2b. Private-Router Bracketed Speed & Cold-Link Check (`bench_ada.sh`)

Private router (`127.0.0.1:18080`, engine `127.0.0.1:18089`), `inkling-before -> inkling-candidate -> inkling-after`, `TG_WARMUP=6`, `TG_PROBES=4` (384 tokens greedy) + `20,697`-token `Copperfin` recall ([`bracket-arms.jsonl`](bracket-arms.jsonl), [`bracket-summary.jsonl`](bracket-summary.jsonl)):

| Arm | Binary | Pre-launch `link.py` | Engine `PCIe H2D probe` | Expert swaps | Steady decode (tok/s) | `probe_ttft` (s) | 20.7K `notes_ttft` (s) | Min free VRAM | Checks |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| `inkling-before` | Live `polystrata-lean` (`d0dfb7d29`) | 24.99 GB/s | **3.3 GB/s (FAIL)** | **9** | **111.73** | 0.862 | 16.099 | 286 MiB | `notes: pass`, `link: FAIL` |
| `inkling-candidate` | `adastrata` `develop` (`bff707d4d`) | 24.93 GB/s | **24.6 GB/s (PASS)** | **63** | **122.60** | **0.335** | 13.487 | 276 MiB | `notes: pass`, `link: PASS`, DFlash 2 active (`258/327..254/326`) |
| `inkling-after` | Live `polystrata-lean` (`d0dfb7d29`) | 24.94 GB/s | **6.7 GB/s (FAIL)** | **17** | **117.60** | 0.401 | 11.456 | 286 MiB | `notes: pass`, `link: FAIL` |

Combined with the earlier `2026-12-29` integration bracket (`logs/results/adastrata-integration-20261229/`, where `develop` hit `124.15 tok/s` vs the one warm live control at `124.52 tok/s`), **5 of 6** fresh starts of live `polystrata-lean` dropped below `20 GB/s` (`3.3–6.7 GB/s`, crippling swap budgets to `9–17` and losing `5–11 tok/s`), whereas `develop` (`bff707d4d`) passed **100%** of starts at `24.6–24.8 GB/s` (`63–64` swaps).

## 3. Mechanism (Why)

Between `polystrata-lean` (`d0dfb7d29`) and `develop` (`4385774e8`), the only non-NemoChonk engine diff is commit `bff707d4d` (`engine/src/poly/engine.cpp`, 9 lines), which retries a cold PCIe H2D bandwidth probe (`< 20 GB/s`) for up to `1.5 s` before choosing the expert swap budget. No math, quantization, attention, MoE, or KV cache kernel changed.

During normal server launch, CPU model loading and `--lock-experts` pinning leave the RTX 4070 idle long enough for PCIe ASPM to down-clock back to Gen1 even when `link.py` warmed the card seconds earlier. The unpatched 4-transfer probe finishes before link wakeup, locking in `9–17` swaps for the lifetime of the server and depressing steady decode (`111.7–117.6 tok/s`). The bounded 1.5 s retry wakes the link cleanly to Gen4 (`24.6 GB/s`, `63` swaps, `122.6–124.2 tok/s`) with zero quality shift (`KLD 0.00271 / 0.00370` inside the `0.00420` live noise floor).

## 4. Verdict & Revisit Condition

- **Verdict:** **Promoted (`inkling-2-mini` only).** All qualification gates (clean `sm_89` build, exact 79-flag CLI parity, `ada_profile.py` compatibility, full-vocabulary KLD inside live noise floor, 20.7K recall, DFlash 2 acceptance, and cold-link recovery fixing a real 5/6-start live regression) passed.
- **Revisit only if:** Any future commit modifies PolyStrata CUDA/CPU math, DFlash 2 drafting, KV precision, or `engine/src/poly/` beyond `bff707d4d`.

## 5. Serving Impact & Links

- **Serving impact:** Switched `"exe"` in `vendor/polystrata-lean/polystrata-inkling2-iq3s-256k.json` (and tracked mirror `maintenance/configs/strata/polystrata-inkling2-iq3s-256k.json`) from `vendor/polystrata-lean/build/strata-poly` to `vendor/adastrata-integration/build/strata-poly` (`bff707d4d`). `vendor/polystrata-lean/build/strata-poly` (`d0dfb7d29`) and `qwen38-flash-next-plat` remain untouched on disk for instant rollback (restore `"exe"` back to `vendor/polystrata-lean/build/strata-poly` and run `systemctl --user restart llama-swap.service`).
- **Model living page:** [`docs/inkling-2-mini-optimization.md`](../../../docs/inkling-2-mini-optimization.md)
- **Fork ledger:** `vendor/adastrata-integration/docs/ADA_FIXES.md`
- **Raw artifacts:** [`kld.jsonl`](kld.jsonl), [`run.log`](run.log), [`bracket-arms.jsonl`](bracket-arms.jsonl), [`bracket-summary.jsonl`](bracket-summary.jsonl), [`bracket-run.log`](bracket-run.log); dense float32 logit dumps remain in `/mnt/dev/kld-tmp/inkling/{served1,served2,develop1,develop2}/` (not committed).
