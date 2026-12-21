> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/neon/status.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Neon Optimization Worker Status (`w2-blk8-sparse`)

- **Status:** `READY_FOR_TEST` (isolated patch + unit test written and dry-run verified; no build, GPU, service, or source-tree modifications performed).
- **Target:** RTX 4070 12 GB (`sm_89`) native MXFP4 Strata (`NC_RAW_MMAP_EXPERTS=1`) — exact AVX2 CPU missed-expert decode optimization (`NC_CPU_W2_SPARSE=1`, default **off**).
- **Base audited:**
  - `vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk`
  - `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/split-src/engine/src/nemochonk`
  - Confirmed `nc_cpu_mxfp4.{hpp,cpp}`, `nc_cpu_mxfp4_avx2.cpp`, and `nc_unit_test.cpp` are byte-identical between `src-pre` and `split-src` (differences are only in `nc_engine.{cu,hpp}` and `nc_main.cpp`).

## Audit Findings (P100 Playbook vs Current Source)

1. **PSHUFB LUT (`_mm_shuffle_epi8`) is already implemented** in `nc_cpu_mxfp4_avx2.cpp:114-126` (`mxfp4_block_codes<Raw>`). No `VGATHERDPS` is used.
2. **`blk8` / `blk32` zero-skipping after `clamped_relu2_scalar` is completely absent** from `nc_cpu_mxfp4.cpp` Phase 1 (`W2`, `4096 -> 768`) and `nc_cpu_mxfp4_avx2.cpp`.
3. **Hot-path verification:** Confirmed that during decode (`T == 1`, non-MTP, `NC_RAW_MMAP_EXPERTS=1`), every VRAM-missed expert enters `plan.cpu_groups` (`nc_engine.cu:3212-3228`) with `fmt == ExpertFmt::MXFP4`, `count == 1`, `w2_scale == nullptr`, runs `start_groups_async` -> `CpuMxfp4Pool::run_groups` -> Phase 0 (`W1` + `clamped_relu2_scalar` into `inter_buf_`, ~89% exact `+0.0f` zeros) -> Phase 1 (`W2`, `192` calls to `mxfp4_gemv_4rows` scanning all `128` 32-weight blocks = `1.59 MiB`, 50% of every missed expert's bytes and AVX2 Port-5 decode work).

## Deliverables (under `.local/nemochonk-recovery/replay-20261221/neon/` only)

| File | Description |
|---|---|
| `w2-blk8-sparse.patch` | Isolated unified diff (`-p1` against `split-src` or `src-pre`) adding opt-in `NC_CPU_W2_SPARSE=1` (`blk8`/`blk32` zero-skipping + 8-row strip + raw 8-byte half-block loads + `.rodata` `kHalfE8M0` broadcast table) and bitwise unit test `test_raw_mxfp4_w2_sparse_exact`. |
| `README.md` | Full hot-path trace, design rationale, IEEE-754 exactness proof & caveats, and step-by-step build/unit-test/ABBA verification instructions. |
| `status.md` | This status summary. |

## Verification Checks Performed (Static / Read-Only Only)

- `patch --dry-run -p1 -d .local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/split-src < w2-blk8-sparse.patch` — **PASS** (zero fuzz, zero offset).
- `patch --dry-run -p1 -d vendor/strata-nemochonk-ab/src-pre < w2-blk8-sparse.patch` — **PASS** (zero fuzz, zero offset).
- Verified SHA-256 of all 4 source files in `split-src` unchanged before and after patch generation.
- Confirmed `NC_HAVE_AVX2_TU` is `PRIVATE` in `CMakeLists.txt:115`, so `nc_unit_test.cpp` uses only public `CpuMxfp4Pool::set_w2_sparse(bool)` APIs (no private macro leakage).
- **Not run (owned by supervisor `t14w`):** compilation, `nc_unit_test` execution, decode ABBA timing, and teacher-forced KLD/top-1 verification.
