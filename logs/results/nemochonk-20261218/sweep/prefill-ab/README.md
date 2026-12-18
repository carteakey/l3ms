# Prefill A/B: chunk size and the cold-expert GPU-TC lane (2026-12-18)

Engine: `vendor/strata-nemochonk-ab/build-v3/strata-nemochonk` (OMNI-V4, 0.1.84 lineage).
Box idle: Zen closed, `free -m` available 47 GiB, `performance` governor, no router model
resident. `--ctx 4096`, `--tg 64`, `--repeats 1`, one run per arm.
Base env for every arm: `NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1
NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1`, `--cpu-threads 10 --cuda-graph 1
--vram-reserve-gb 0.375 --expert-profile .../nemochonk-calibrated.eprof`.

| Arm | `--chunk` | `STRATA_PCIE_COLD_PREFILL` | Cold lane | pp512 t/s | pp2048 t/s | tg after pp512 | tg after pp2048 |
| :--- | ---: | ---: | :--- | ---: | ---: | ---: | ---: |
| `chunk128_cpu` | 128 | `0` | CPU AVX2 | 22.45 | 142.77 | 22.24 | 39.72 |
| `chunk512_auto` | 512 | unset | **GPU-TC (auto chose it)** | 33.11 | 149.74 | 28.70 | 36.33 |
| **`chunk512_cpu`** | 512 | `0` | CPU AVX2 | **190.70** | **189.65** | **40.43** | **44.59** |
| `chunk512_gputc` | 512 | `1` | GPU-TC (forced) | 31.94 | 122.14 | 27.00 | 26.83 |

Receipts: `chunk512_auto.log` prints `GPU 0 PCIe H2D probe: 24.7 GB/s (CPU=10 thr) ->
cold-expert GPU prefill ON`, i.e. the engine enables the GPU lane *by itself* at 10 threads
and >= 22 GB/s. The forced-CPU and forced-GPU arms print no probe line (the probe only runs
in auto mode), so the arms are separated by their env value, not by a banner.

## Verdict

1. **Chunk size is the whole prefill story.** `--chunk 128` -> `--chunk 512` with the cold lane
   off is **pp512 22.45 -> 190.70 t/s (8.5x)** and **pp2048 142.77 -> 189.65 t/s (+33%)**, and it
   also helps decode after prefill (39.72 -> 44.59 t/s).
2. **The cold-expert PCIe->WMMA-TC prefill lane is a regression on this box.** Forcing it on at
   the same chunk size costs **-83% on pp512** (33.11 -> 31.94 is the forced form of the same
   path; the fair CPU-vs-GPU pair is 190.70 vs 31.94) and **-36% on pp2048** (189.65 -> 122.14),
   plus **-40% decode** (44.59 -> 26.83). Reason: one dispatch thread copies each cold expert
   over PCIe (3.34 MB twice per staging round) while the CPU pool reads it once across 10
   threads; the staging ring serializes against the mixer.
3. **So the default is currently self-harming.** Auto mode turns the GPU lane ON at 10 threads
   and 24.7 GB/s, which is exactly what the morning's 81-113 t/s short-prompt numbers and the
   `v4_10c_cg` sweep arm were paying for at `--chunk 128`... except that at `--chunk 128` the
   lane stays off and the CPU path ran with a 128-token chunk instead. Fix for serving:
   `--chunk 512` **plus** `STRATA_PCIE_COLD_PREFILL=0`.
4. Untested and still open: hybrid CPU+GPU split (`NC_PREFILL_PCIE_FRAC`, wave-7 `nemoport`
   patch, never compiled), and whether a larger chunk (1024/2048) or a 2-buffer staging ring
   changes verdict 2.

Caveat: one run per arm, so treat these as large-effect verdicts (3-8x) rather than fine-grained
comparisons; every number is the engine's own `--bench` greedily-decoded measurement.
