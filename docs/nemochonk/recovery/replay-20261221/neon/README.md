> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/neon/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Exact AVX2 W2 `blk8`/`blk32` Zero-Skipping for Raw MXFP4 Decode (`NC_CPU_W2_SPARSE=1`)

## 1. Hot-Path Verification (`split-src/engine/src/nemochonk`)

Inspected both `vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk` and `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/split-src/engine/src/nemochonk`. The CPU expert files (`nc_cpu_mxfp4.{hpp,cpp}`, `nc_cpu_mxfp4_avx2.cpp`, `nc_unit_test.cpp`) are byte-identical across both trees.

### What is already present vs missing
- **PSHUFB LUT is already implemented:** `mxfp4_block_codes<Raw>` (`nc_cpu_mxfp4_avx2.cpp:114-126`) already uses `_mm_shuffle_epi8(lut_2x, ...)` in registers (no `VGATHERDPS`), and in `Raw == true` (`NC_RAW_MMAP_EXPERTS=1`) skips the `unpacklo/unpackhi` shuffle.
- **`blk8`/`blk32` zero-skipping is absent:** Neither `CpuMxfp4Pool` Phase 1 (`W2`) nor `nc_cpu_mxfp4_avx2.cpp` inspects `inter_buf_` for exact zeros produced by `clamped_relu2_scalar`.

### Exact call chain hit on RTX 4070 native MXFP4 decode
1. `nc_engine.cu:3212-3228` (`plan_moe_routed`): for single-token decode (`T == 1`, `use_pcie_cold == false`), every VRAM-missed expert is pushed to `plan.cpu_groups` with `fmt = ExpertFmt::MXFP4`, `count = 1`, and (under `NC_RAW_MMAP_EXPERTS=1`) `w1_scale = w2_scale = nullptr`.
2. `nc_engine.cu:3408` -> `cpu_pool->start_groups_async(...)` -> `CpuMxfp4Pool::run_groups` (`nc_cpu_mxfp4.cpp:1505`).
3. **Phase 0 (`W1`, `768 -> 4096`):** computes `inter_buf_[ioff * 4096 + r] = clamped_relu2_scalar(...)` (`nc_cpu_mxfp4.cpp:1264-1296`). Because of capped squared-ReLU (`if (x <= 0.0f) return 0.0f`), ~89% of `inter_buf_` entries are exact `+0.0f` (~45.6% all-zero `blk8` sub-blocks, ~21% each all-zero `lo`/`hi` halves, ~9.9% all-zero `blk32` blocks as measured on NemoChonk Nano 95B).
4. **Phase 1 (`W2`, `4096 -> 768`):** `nc_cpu_mxfp4.cpp:1405-1431` scans `768` rows (`24` tiles × `32` rows = `192` calls to `mxfp4_gemv_4rows`) over all `128` 32-weight blocks (`1.59 MiB` raw MXFP4 = **50% of every missed expert**). Today it unconditionally executes all 4 `vpmovsxbd` + 2 `vpsrldq` + 2 `vpshufb` + 4 `vcvtdq2ps` + 5 `vfmadd231ps` + scale shift/broadcast per block (7–9 Port-5 shuffle uops per 17 bytes on Alder Lake Golden Cove), even when `inter_buf_` sub-blocks are identically zero.

## 2. Optimization Design (`w2-blk8-sparse.patch`)

Everything is strictly gated behind **`NC_CPU_W2_SPARSE=1`** (default `0`; unset/0 runs the exact original code path with zero perturbation for single-binary ABBA).

1. **Single-pass active block mask between Phase 0 and Phase 1 (`nc_mxfp4_build_blk8_mask_avx2_impl`):**
   - For each group with `fmt == ExpertFmt::MXFP4 && count == 1`, scans `inter_buf_` once (128 blocks = 256 bytes of output) using `_mm256_cmp_ps(v, zero, _CMP_NEQ_UQ)` + `_mm256_movemask_ps` and compacts non-zero blocks into `NcBlk8Entry { uint16_t b; uint8_t mask; }` (`mask ∈ 1..15`, strict ascending `b`).
   - Completely skips `mask == 0` (`blk32` all-zero, ~9.9% of blocks — zero weight bytes touched across all 768 rows) and skips all of Phase 1 for a tile if `n_active == 0`.
2. **Compile-time mask-specialized 8-row strip kernel (`nc_mxfp4_gemv_8rows_sparse_avx2_impl`):**
   - Processes 8 rows per strip (exact divisor of `TILE = 32` and `H = 768`; stays well within Golden Cove's L1D/L2 hardware prefetcher stream budget) and switches on `active[idx].mask` (`1..15`) **once per 8 rows** instead of branching per `blk8` per row, eliminating inner-loop branch mispredictions and halving `x` loads vs 4-row strips.
   - In `Raw == true` (raw 17-byte GGUF layout, where `payload[0..7]` holds weights `0..7` & `16..23` and `payload[8..15]` holds weights `8..15` & `24..31`):
     - `(Mask & 0x0A) == 0` (`Mask ∈ {1, 4, 5}`): 8-byte `_mm_loadl_epi64(payload)` only, **zero `_mm_srli_si128`**.
     - `(Mask & 0x05) == 0` (`Mask ∈ {2, 8, 10}`): 8-byte `_mm_loadl_epi64(payload + 8)` only, **zero `_mm_srli_si128`**.
     - `(Mask & 0x03) == 0` or `(Mask & 0x0C) == 0`: skips the unused `lo` or `hi` `PSHUFB` decode completely.
     - Every zero `blk8` (~45.6% of all sub-blocks) skips `vpmovsxbd` (Port 5), `vpsrldq` (Port 5), `vcvtdq2ps`, and `vfmadd231ps`.
3. **Zero-Port-5 scale broadcast (`kHalfE8M0`):**
   - Compile-time `constexpr` 256-float table in `.rodata` (zero static initializers, bit-exact for all `e ∈ 0..255` including subnormal `e = 1 -> 2^-127`) replaces `shl + vmovd + vmulss + reg-vbroadcastss` with a single load-port `_mm256_broadcast_ss(&kHalfE8M0.v[e])`.
4. **Also covers `count == 1` cold experts during prefill** automatically without perturbing `count > 1` multi-token loops.

## 3. Exactness Proof & Caveats

- **Bitwise exact (`0 ULP`, `std::memcmp == 0`)** against the dense AVX2 W2 path under all of the following conditions (all hold on NemoChonk MXFP4 serving):
  1. **Default IEEE-754 round-to-nearest-even** (`CMakeLists.txt` compiles `nc_cpu_mxfp4_avx2.cpp` with `-O3 -mavx2 -mfma -mf16c`, no `-ffast-math`).
  2. **Finite scales `e != 255`:** In OCP/GGUF MXFP4, `e = 255` is reserved for NaN (`e8m0_to_f32_avx2(255) = +Inf`). If synthetic random bytes ever placed `e = 255` on a block where `mask == 0`, the dense path would produce `0.0f * +Inf = NaN`, whereas skipping the zero block avoids touching that block. Real MXFP4 model weights never contain `e = 255`.
  3. **Preserved accumulation order:** Active blocks `b` are visited in strict ascending order `0..n_blocks-1`, and active sub-blocks within each block are evaluated in exact ascending order `0 -> 1 -> 2 -> 3`.
  4. **Signed zero (`-0.0f`):** `acc` starts at `+0.0f` and is updated only via `fmadd(ba, +vs, acc)` (`vs > 0`). In round-to-nearest-even, `(-0.0f) + (+0.0f) = +0.0f` and `a + (-a) = +0.0f`, so `acc` can never become `-0.0f`; any skipped `w * (±0.0f)` sub-block leaves `acc` bitwise identical.
  5. **`NaN` / `±Inf` safety:** Mask construction uses `_CMP_NEQ_UQ`, so any `NaN` or `±Inf` in `x` sets its mask bit and is never dropped. (In addition, `clamped_relu2_scalar` guarantees `inter_buf_` is always finite and `>= +0.0f`.)
- **Scope:** Applies only to `ExpertFmt::MXFP4` with `count == 1` on x86-64 AVX2+FMA (`NC_HAVE_AVX2_TU`). `count > 1`, `KQUANT`, `S_K`, ARM64 NEON, and scalar paths are untouched.

## 4. Verification Instructions (for Supervisor `t14w`)

### Step 1 — Apply to an isolated copy of `split-src`
```bash
# Example: apply onto an isolated copy of split-src (do not dirty the reference tree)
patch -p1 -d <isolated-split-src-copy> < .local/nemochonk-recovery/replay-20261221/neon/w2-blk8-sparse.patch
```

### Step 2 — Build (`sm_89`, Release) and run unit tests
```bash
cmake -G Ninja -S <isolated-split-src-copy>/engine/src/nemochonk -B <build-dir> \
  -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_BUILD_TYPE=Release
cmake --build <build-dir> -j4 --target strata-nemochonk nc_unit_test
<build-dir>/nc_unit_test
```
Confirm these lines pass with `bitwise equal`:
- `test_raw_mxfp4_cpu_equals_converted`
- `test_raw_mxfp4_w2_sparse_exact[all16-masks]: raw=0 ocp=0 cross=0 (bitwise equal)`
- `test_raw_mxfp4_w2_sparse_exact[all-zero]: raw=0 ocp=0 cross=0 (bitwise equal)`
- `test_raw_mxfp4_w2_sparse_exact[nano-768x4096]: raw=0 ocp=0 cross=0 (bitwise equal)`

### Step 3 — Single-binary off/on/off decode ABBA (RTX 4070 12 GB, native MXFP4)
Use the **same binary**, fresh cloned copy of the frozen `.eprof` per arm, matched file residency (`read_bytes` logged), `NC_RAW_MMAP_EXPERTS=1`, `--cuda-graph 1`, `--cpu-threads 10`, `--chunk 128`, 6 warm-ups + 6×384-token probes:
1. **Control (off before):** `NC_CPU_W2_SPARSE=0` (confirm banner absent in engine log).
2. **Candidate (on):** `NC_CPU_W2_SPARSE=1` (confirm `[nc] NC_CPU_W2_SPARSE=1: exact AVX2 blk8/blk32 zero-skipping enabled for W2 MXFP4` in engine log).
3. **Control (off after):** `NC_CPU_W2_SPARSE=0`.

Also confirm `NC_CPU_W2_SPARSE=1` passes the mandatory teacher-forced top-1 / KLD gate on identical token IDs before any promotion.
