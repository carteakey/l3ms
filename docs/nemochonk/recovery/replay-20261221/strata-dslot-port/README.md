> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/strata-dslot-port/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Adapted `NC_DEVICE_ROUTE=1` Stale `d_slot` Fix Patches (`src-pre`, `src-v3`)

Clean, zero-fuzz, zero-offset adaptations of dslot-evict-fix.patch (local-only evidence: `.local/nemochonk-recovery/replay-20261221/neon-fix/dslot-evict-fix.patch`) for the two affected local Strata NemoChonk checkouts under `vendor/strata-nemochonk-ab/`.

- **Upstream source patch:** `.local/nemochonk-recovery/replay-20261221/neon-fix/dslot-evict-fix.patch`
  - SHA-256: `9a613b4cddb20637ffa32e434db7be1f54613ad800c75bcf2dd86b0b0743ef1a`
- **Generated patches (purely in memory from untouched trees):**
  - `dslot-fix-src-pre.patch` (`24,235` bytes, SHA-256 `c573c877aa44eff09adcfa8c1ed674bb1da3bb7692e29d66d42ccbbdc9bcfc51`)
  - `dslot-fix-src-v3.patch` (`24,235` bytes, SHA-256 `21c39e4b4416142c0ef11703cf323f77112d7c7209e928ed81ead509fe877dfc`)

Both trees remain **untouched**. Only hunk line-number headers in `engine/src/nemochonk/nc_engine.cu` changed relative to `dslot-evict-fix.patch`; every added, removed, and context line is identical.

## Site Audit (`split-src` vs `src-pre` vs `src-v3`)

All 5 `nc_engine.cu` sites, `nc_kernels.cuh`, and `nc_unit_test.cpp` match `split-src` verbatim in code and context. Symbol counts across all three trees are identical (`sync_elastic_moe_slots`: 3, `drain_elastic_gpu`: 3, `commit_moe_promotions`: 4, `finish_moe_routed`: 4, `run_segment`: 2, `slot_to_expert`: 27, `promo_slots`: 5, `elastic_moes`: 8).

| File / Site | `split-src` line | `src-pre` line (offset) | `src-v3` line (offset) | Change |
|---|---:|---:|---:|---|
| `nc_kernels.cuh` helpers (`nc_devroute_invalidate_slot`, `nc_devroute_publish_slot`) | `395` | `395` (`0`) | `395` (`0`) | Add 2 inline helpers |
| `nc_engine.cu` `sync_elastic_moe_slots` | `1247` | `1245` (`-2`) | `1228` (`-19`) | `cudaSetDevice` + invalidate unmapped tail slots |
| `nc_engine.cu` `drain_elastic_gpu` | `1334` | `1332` (`-2`) | `1315` (`-19`) | Publish drained promotions to `d_slot` |
| `nc_engine.cu` `commit_moe_promotions` | `2784` | `2782` (`-2`) | `2765` (`-19`) | Bounds check + `nc_devroute_publish_slot` |
| `nc_engine.cu` `finish_moe_routed` | `3615` | `3569` (`-46`) | `3552` (`-63`) | Invalidate evicted `old_e` on `g.stream` |
| `nc_engine.cu` `seg_graphs_on` key bit 26 | `5560` | `5494` (`-66`) | `5458` (`-102`) | Commit promotions first + fold `dev_r` into bit 26 |
| `nc_unit_test.cpp` `test_device_route_slot_reuse_and_elastic` | `2535` | `2535` (`0`) | `2535` (`0`) | Add 5-phase GPU regression test |
| `nc_unit_test.cpp` `main()` test call | `3203` | `3203` (`0`) | `3203` (`0`) | Invoke `test_device_route_slot_reuse_and_elastic()` |

## Differences vs `split-src`

- **`nc_kernels.cuh`, `nc_unit_test.cpp`, `CMakeLists.txt`:** byte-for-byte identical in both `src-pre` and `src-v3`.
- **`src-pre/engine/src/nemochonk/nc_engine.cu` (`105` diff lines vs `split-src`):** lacks `--pcie-frac` / `pcie_frac_now` fields, cold-expert split logic, slow-link cold-stage gate, and adaptive `pcie_frac_now` selection. None of those overlap any `d_slot` or `seg_graphs_on` hunk.
- **`src-v3/engine/src/nemochonk/nc_engine.cu` (`173` diff lines vs `split-src`):** same `--pcie-frac` omissions as `src-pre`, plus lacks `STRATA_NC_GDP_WY_MIN_T` helper/log (hardcoded `T >= 32`) and `NC_CPU_THREADS_PREFILL` dual-budget pool setup. None overlap any `d_slot` or `seg_graphs_on` hunk.
- **Other files outside patch scope differing from `split-src`:**
  - `src-pre`: `nc_engine.hpp` (`10` diff lines), `nc_main.cpp` (`18` diff lines).
  - `src-v3`: `nc_cpu_mxfp4.cpp` (`82`), `nc_cpu_mxfp4.hpp` (`24`), `nc_engine.hpp` (`10`), `nc_http_server.hpp` (`26`), `nc_main.cpp` (`18`).
- **Build target name note:** `CMakeLists.txt` defines executables `strata-nemochonk` and `nc_unit_test` (not `strata` as shown in the `neon-fix/README.md` example).

## Apply, Build & Test Commands

Existing CMake/Ninja build dirs (both `Release`, `CMAKE_CUDA_ARCHITECTURES=89`, `/opt/cuda/bin/nvcc`):
- `src-pre`: `vendor/strata-nemochonk-ab/src-pre/build-pre`
- `src-v3`: `vendor/strata-nemochonk-ab/build-v3`

### `vendor/strata-nemochonk-ab/src-pre`

```bash
# 1. Dry-run verify (already passed with -F0, zero offset)
patch --dry-run -p1 -F0 -d vendor/strata-nemochonk-ab/src-pre \
  < .local/nemochonk-recovery/replay-20261221/strata-dslot-port/dslot-fix-src-pre.patch

# 2. Apply
patch -p1 -F0 -d vendor/strata-nemochonk-ab/src-pre \
  < .local/nemochonk-recovery/replay-20261221/strata-dslot-port/dslot-fix-src-pre.patch

# 3. Build & run unit test (GPU required)
cmake --build vendor/strata-nemochonk-ab/src-pre/build-pre --target nc_unit_test strata-nemochonk -j
vendor/strata-nemochonk-ab/src-pre/build-pre/nc_unit_test | grep -E 'test_device_route|ALL UNIT TESTS'
```

### `vendor/strata-nemochonk-ab/src-v3`

```bash
# 1. Dry-run verify (already passed with -F0, zero offset)
patch --dry-run -p1 -F0 -d vendor/strata-nemochonk-ab/src-v3 \
  < .local/nemochonk-recovery/replay-20261221/strata-dslot-port/dslot-fix-src-v3.patch

# 2. Apply
patch -p1 -F0 -d vendor/strata-nemochonk-ab/src-v3 \
  < .local/nemochonk-recovery/replay-20261221/strata-dslot-port/dslot-fix-src-v3.patch

# 3. Build & run unit test (GPU required)
cmake --build vendor/strata-nemochonk-ab/build-v3 --target nc_unit_test strata-nemochonk -j
vendor/strata-nemochonk-ab/build-v3/nc_unit_test | grep -E 'test_device_route|ALL UNIT TESTS'
```

End-to-end parity check (after applying and building, when GPU is free): compare `NC_DEVICE_ROUTE=0` vs `NC_DEVICE_ROUTE=1` greedy outputs with `--cuda-graph` and with `--elastic --promote-thresh 3`.
