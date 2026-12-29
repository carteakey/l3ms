# Qwen3.8-Flash-Next Bracketed Comparison: adastrata develop vs polystrata-lean (2026-12-29)

## 1. Pin & Setup

- **Source / Tag:** `carteakey/adastrata` `develop` (`ba0171802`; zero `strata` source diff from `polystrata-lean` `d0dfb7d29`) vs live `vendor/polystrata-lean/build/strata` (`d0dfb7d29`)
- **Hardware & Power State:** RTX 4070 12 GB (`sm_89`, driver `620.85.02`), i5-12600K (`governor=performance`, `EPP=performance`, `no_turbo=0`), 64 GB DDR5-5200 (`MemAvailable` `50.3–51.1 GiB` per arm with `llama-swap.service` stopped via `maintenance/gpu-slot.sh run --router-down`). Full frontmatter in [`run.log`](run.log).
- **Model / Profile:** `qwen38-flash-next-plat` (`Qwen3.8-Flash-Next-UD-IQ2_XS` + external `Q8_0` PLE mmap + `--spec 4` MTP `rt`, `--kv k8v4 --kv-grow --max-context 131072 --pcie-frac 0.30 --expert-cache auto`)
- **Served Env (identical across all 3 arms):** `STRATA_PREFILL_CPU_SHARE_MAX=3072`, `STRATA_ADAPT_FETCH=1`, `STRATA_PREFILL_LEND_PCT=40`, `STRATA_HC_Q8=1`
- **Protocol:** Private router (`127.0.0.1:18080`, engine `127.0.0.1:18089`), `qwen38-before -> qwen38-candidate -> qwen38-after` via `bench_ada.sh`, `TG_WARMUP=6`, `TG_PROBES=4` (384 tokens greedy) + `19,803`-token `Copperfin` recall ([`arms.jsonl`](arms.jsonl), [`summary.jsonl`](summary.jsonl)).

## 2. Measured Results

| Arm | Binary | Expert cache / PLE probe | `tg_steady_mean` (tok/s) | `probe_ttft` (s) | 19.8K `notes_ttft` (s) | Min free VRAM | Pinned H2D | Checks |
|---|---|---|---:|---:|---:|---:|---:|---|
| `qwen38-before` | Live `polystrata-lean/build/strata` | 2,619 slots / 43,800 rows/s | **70.77** (`71.03, 59.93, 80.93, 71.18`) | 0.351 | 14.722 | 108 MiB | 25.00 GB/s | `notes: pass` |
| `qwen38-candidate` | `adastrata-integration/build/strata` | 2,619 slots / 43,853 rows/s | **68.09** (`70.49, 57.14, 77.22, 67.50`) | 0.365 | 14.772 | 108 MiB | 24.94 GB/s | `notes: pass` |
| `qwen38-after` | Live `polystrata-lean/build/strata` | 2,619 slots / 43,876 rows/s | **71.06** (`72.66, 60.52, 79.39, 71.67`) | 0.348 | 14.673 | 108 MiB | 24.92 GB/s | `notes: pass` |

- **Controls stability:** Both live controls agreed tightly (`70.77` vs `71.06 tok/s`, spread `0.29 tok/s`), clearing the noisy `57.65–73.14` spread seen in the earlier integration run (`logs/results/adastrata-integration-20261229/`).
- **Candidate delta:** `-2.83 tok/s` (`-4.0%` vs `70.92` control mean) despite identical startup geometry (`2,619` expert slots, `6` CPU pool threads, `764` borrowed slots, `108 MiB` min free VRAM, `14.77 s` vs `14.72/14.67 s` 19.8K prefill). In the earlier `2026-12-29` run, the same `develop` binary hit `71.96 tok/s`.

## 3. Mechanism (Why)

Zero `strata` source files differ between `polystrata-lean` (`d0dfb7d29`) and `develop` (`ba0171802`), and both binaries were compiled with identical CUDA `13.5` / GCC `16.2.1` `-O3 -DNDEBUG` `sm_89` flags. Both allocate the exact same `2,619` expert cache slots and `108 MiB` min free VRAM and read the 54.4 GB NVMe PLE table at `43.8K rows/s`. The `-2.8 tok/s` dip in this bracket tracks normal Qwen3.8 greedy non-determinism + speculation/suffix-draft path divergence (`probe2` triggered 29 suffix windows on candidate vs 6 on controls) and minor per-probe host scheduling variance at `min_perf_pct=17`.

## 4. Verdict & Revisit Condition

- **Verdict:** **Hold on `develop` (no promotion needed).** Because `develop` contains zero Qwen3.8 source changes relative to `polystrata-lean` and measured slightly below the tight live controls (`68.09` vs `70.77 / 71.06 tok/s`), `qwen38-flash-next-plat` stays on `vendor/polystrata-lean/build/strata`. Full teacher-forced KLD against `ref-llama-f16.kld` is deferred until `develop` actually introduces a Qwen3.8 patch worth promoting.
- **Revisit only if:** A real Qwen3.8 Ada optimization is ported to `develop` (e.g. a validated Strata kernel or PLE prefetch improvement).

## 5. Serving Impact & Links

- **Serving impact:** Serving unchanged (`vendor/polystrata-lean/build/strata` remains live for `qwen38-flash-next-plat` and `qwen38-flash-next-plat-vision`).
- **Model living page:** [`docs/qwen38-flash-next-internal.md`](../../../docs/qwen38-flash-next-internal.md)
- **Fork ledger:** `vendor/adastrata-integration/docs/ADA_FIXES.md`
- **Raw artifacts:** [`arms.jsonl`](arms.jsonl), [`summary.jsonl`](summary.jsonl), [`run.log`](run.log)
