# NemoChonk 128K Cache-Borrow A/B & 24-vs-26 Essay First-Divergence Diagnostic (2026-12-21)

Controlled 3-arm diagnostic (`run-diag.py`, `MemorySwapMax=0`, `swap_peak=0`, `ardia=0`, `MemAvailable = 53.4–54.6 GiB`) on live `carteakey/megachonk @ 76a8362` at the deployed 128K serving shape (`-c 131072 -b 4096 -ub 512 --cache-ram 0 --moe-cache-mib 4608 --load-mode auto`, `LLAMA_MOE_PIN_RESERVE_MIB=6144`, `LLAMA_MOE_CACHE_DIRECT_IO=0`).

## 1. Results Summary

| Arm | Pin Layers | `BORROW` | Boot | Steady Mean (`3×384`) | Essay (`384`) | Hit % (`ub<=8`) | Peak VRAM | Min RAM | Swap | Essay Hash |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `pin24_b0` | `24/28` | `0` | `25.91 s` | `41.82 t/s` | `37.58 t/s` | `69.93%` | `11,361 MiB` | `13,363 MiB` | `0` | `ef7e2eb405ac` |
| `pin26_b0` | `26/28` | `0` | `27.06 s` | `43.77 t/s` | `39.10 t/s` | `69.91%` | `11,369 MiB` | `10,064 MiB` | `0` | `04add33b869a` |
| `pin24_b1` | `24/28` | `1` (`+333` slots / 5L) | `26.53 s` | `42.52 t/s` | `39.36 t/s` | `74.97%` | `11,367 MiB` | `13,230 MiB` | `0` | `ef7e2eb405ac` |

## 2. Decisions Closed

1. **Production `LLAMA_MOE_CACHE_BORROW` flipped to default `0` (`LLAMA_MOE_CACHE_BORROW="${LLAMA_MOE_CACHE_BORROW:-0}"`) in `maintenance/nemochonk-chonk-serve.sh`:**
   - At 128K `-ub 512`, `BORROW=1` added only **`+0.70 t/s` (`+1.7%`)** on steady decode (`42.52` vs `41.82 t/s`) and matched `pin24_b0` bit-for-bit across all 384 essay tokens (`diverged: false`, hash `ef7e2eb405ac`).
   - Trading `0.7 t/s` to eliminate the unsoaked long-session Issue #9 / same-address compute-buffer reuse risk cleanly resolves `IMPLEMENTATION-GAPS-20261221.md` Section 1 while leaving `BORROW=1` opt-in for experiments.
2. **`24/28` vs `26/28` greedy essay hash diff confirmed benign near-tie FP rounding (zero `in_graph=1` bug):**
   - Exact first divergence between `pin24_b0` and `pin26_b0` occurred at **token #100** (`"... 16th c table clocks,"`):
     - `pin24_b0`: `' di'` (`lp = -1.81187`, `p = 0.1633`) vs `' dial'` (`lp = -1.83171`, `p = 0.1601`)
     - `pin26_b0`: `' dial'` (`lp = -1.81685`, `p = 0.1625`) vs `' di'` (`lp = -1.83978`, `p = 0.1589`)
     - Ranks #3–#5 were identical (`' balance'`, `' alarm'`, `' watches'`).
   - `24/28` remains deployed (preserves `+3.3 GiB` extra host RAM headroom over `26/28`).
