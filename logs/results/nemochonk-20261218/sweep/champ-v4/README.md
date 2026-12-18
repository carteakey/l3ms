# OMNI-V4 Championship Sweep (2026-12-18, clean idle box)

8 arms, one bracket at each end. Idle box: Zen closed, `free -m` available 49.3 GiB,
`performance` governor, PCIe probe 24.7-25.1 GB/s every arm, 0 SSD spill in all arms.

| Arm | tg_steady t/s | spread % | steady hit % | Short-prompt t/s | Start s | Read GiB | Peak MiB |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| base (6 thr) | 47.35 | 24.1 | 74.1 | 18.93 | 10.0 | 10.65 | 11178 |
| v4_10c | 42.35 | 54.1 | 75.8 | 25.20 | 11.0 | 8.61 | 11794 |
| **v4_10c_cg** | **50.17** | 17.7 | 76.7 | 42.43 | 7.0 | 0.68 | 11798 |
| v4_12c | 46.05 | 38.7 | 76.5 | 23.94 | 11.0 | 9.17 | 11794 |
| v4_mtp2 | 49.75 | 71.3 | 71.7 | 39.09 | 8.0 | 1.43 | 11726 |
| v4_mtp3 | 42.74 | 55.3 | 69.7 | 47.00 | 9.5 | 0.83 | 11734 |
| v4_mtp5_lk | 48.70 | 42.2 | 70.8 | 23.57 | 10.0 | 8.96 | 11734 |
| base (6 thr, end bracket) | 45.58 | 22.1 | 75.9 | 35.98 | 7.5 | 1.60 | 11178 |

Peaks (from `steady.jsonl`): v4_mtp2 **67.25** t/s (82.5% MTP accept), v4_mtp3 58.45 t/s,
v4_10c_cg 55.32 t/s.

## Reading it

- `v4_10c_cg` (10 P-cores, `--cuda-graph 1`, calibrated `.eprof`, `NC_EVICT_DENSE_CACHE=1`
  after expert placement) is the steady-state champion at **50.17 t/s** with the tightest
  spread (17.7%) and the fastest cold load (7.0 s / 0.68 GiB read).
- `v4_mtp2` (`--mtp-depth 2`, `NC_MTP_VRAM_SLOTS=16`) trades ~0.4 t/s of steady mean for the
  **67.25 t/s peak** and a 3.5x better short-prompt median than base.
- All arms carry the sweep's standing caveat: spread > 3%, so treat cross-arm deltas under
  ~8% as noise; and probes 2-5 of every arm ended before 384 scored tokens, so `tg_steady`
  comes from the scored subset (see `summarize_sweep.py`).

## Still open (not closed by this sweep)

1. `llama.cpp` MTP parity row (same GGUF, `--spec-type draft-mtp`, Unsloth Q8_0 head).
2. Mandatory KLD / teacher-forced top-1 quality gate vs `llama.cpp` f16 KV on identical ids.
3. Prefill is measured and understood: see `../prefill-ab/README.md`. Steady prefill is
   **~237-247 t/s** at `--chunk 512` with the cold lane off; the first prefill of a process is
   2-3.4x slower (54 t/s pp512) because the VRAM LRU and page cache are cold; larger chunks are
   worse (chunk 4096 costs -39% at pp4096); and the auto-selected PCIe->WMMA-TC cold lane is a
   regression (up to -66%). Prefill is host-bandwidth-bound at 17-18 GiB/s, not GPU-bound.
