> Sanitized archive of `.local/nemochonk-recovery/nemoport2/strata-chonk-prefill.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 9 nemoport2: registered-mmap GPU prefill ring for strata-nemochonk

## Status and scope

- **Implemented Patch A** in `engine/src/nemochonk/nc_engine.cu`: an opt-in, default-off raw-expert H2D ring using the existing bit-exact `k_convert_mxfp4_raw_to_ocp` kernel and the existing grouped MXFP4 prefill kernels.
- **Not implemented:** the chunk-scratch reduction. It is specified as Patch B below because it changes dispatch geometry and needs its own parity/quality gate.
- **CPU-only work only.** No model, benchmark, CUDA unit test, or other GPU execution was run in this seat.
- The supplied `src-pre` was already dirty at HEAD `545158e5bb1efe057a134a6117883744731b8b47` (10 modified files). I preserved that exact working-tree state in a separate baseline worktree and generated only the new delta. **Do not apply the saved pre-existing baseline patch again.** The delivered patch applies to the current `src-pre` working tree, not merely to clean HEAD.
- There is no `nc_gguf.cpp` in this tree. The GGUF implementation audited was `nc_gguf.hpp` plus the GGUF loader paths in `nc_engine.cu`.

## 1. Audit findings

### Existing cold-expert path

`finish_moe_routed()` already has the useful high-level shape:

```text
router/top-k -> cold miss buckets -> plan.cold_pcie
             -> two cold-stage buffers and copy/compute events
             -> grouped GPU MXFP4 kernels -> FP32 latent_accum
```

For GPU cold experts, tokens are grouped per expert in groups of up to 64 (or 8 for shapes that cannot use the TC path), so the GPU path does **not** have the CPU `CpuExpertGroup::token_idx[8]` re-read cap. The CPU path still splits at 8; the recorded 32-token CPU experiment regressed because of AVX2 register pressure, so widening that CPU array is not the right fix.

The remaining transport problem is below that dispatch layer:

- `stage_expert_bytes()` converts/copies each raw expert on the calling host thread.
- `NC_GPU_RAW_CONVERT=1` removes the host nibble conversion, but `upload_expert_raw_async()` still performs host `memcpy` into a pinned ring, then uses **one** `d_raw_stage` device buffer for the H2D and conversion sequence.
- `NC_RAW_MMAP_EXPERTS=1` already maps the GGUF shards read-only and exposes the exact raw 17-byte MXFP4 rows. `nc_kernels.cu:4620` already converts those rows to the same split OCP layout as the host loader.
- The chonk.cpp reference (`ggml/src/ggml-cuda/internal-ops.cu:491-646`) uses streaming `__ldcs uint4` loads from registered host memory on side streams; `src/llama-moe-cache.cpp:854-990` registers mmap weight ranges with a RAM budget. This patch uses the permitted `cudaMemcpyAsync` transport instead of adding a new host-mapped kernel in the first milestone.

### Why chunk 4096 consumes more VRAM

`int Tmax = opts.max_chunk` sizes the initial `GpuCtx` buffers for the largest possible chunk, not for the current request. The largest MoE-related allocations are:

| allocation | size formula for Nano | chunk 512 | chunk 2048 | chunk 4096 |
|---|---:|---:|---:|---:|
| `d_moe_inter` | `T * K * I * 2` = 81,920 B/token | 40.000 MiB | 160.000 MiB | 320.000 MiB |
| `d_moe_inter_q8` | `T * K * act(I)` = 51,200 B/token | 25.000 MiB | 100.000 MiB | 200.000 MiB |
| `d_moe_glat_q8` | `T * K * act(L)` = 9,600 B/token | 4.688 MiB | 18.750 MiB | 37.500 MiB |
| eight hidden-state BF16 buffers | `8 * T * H * 2` = 49,152 B/token | 24.000 MiB | 96.000 MiB | 192.000 MiB |
| `d_gdp_fused` | 37,056 B/token | 18.094 MiB | 72.375 MiB | 144.750 MiB |
| `d_streams` | 36,864 B/token | 18.000 MiB | 72.000 MiB | 144.000 MiB |
| `d_gdp_k` + `d_gdp_k_c` | 36,864 B/token | 18.000 MiB | 72.000 MiB | 144.000 MiB |
| `d_dense_inter` | 24,576 B/token | 12.000 MiB | 48.000 MiB | 96.000 MiB |
| `d_gdp_v` + `d_gdp_v_c` | 18,432 B/token | 9.000 MiB | 36.000 MiB | 72.000 MiB |
| `d_dsa_q` + `d_dsa_o` | 16,384 B/token | 8.000 MiB | 32.000 MiB | 64.000 MiB |
| `d_attn_split_o` | 16,384 B/token | 8.000 MiB | 32.000 MiB | 64.000 MiB |
| `d_fp8_deq` (allocated later) | `2 * max(56,918,016, 43,200*T)` bytes | 108.562 MiB | 168.750 MiB | 337.500 MiB |
| all other initial families | see full table below | 36.696 MiB | 143.009 MiB | 284.759 MiB |

Here `H=3072`, `L=768`, `I=4096`, `K=10`, `E=512`, `act(768)=960`, and `act(4096)=5120`. The `d_fp8_deq` maximum comes from the stacked GDP Q8_0 shape (`18,528 * 3072 = 56,918,016` elements) and `max_linear_io=21,600`; it is not a linear per-token allocation at small chunks.

The load receipt's `kv+scratch` is sampled **before** the later `d_fp8_deq` allocation and before the cold-stage ring. Static formula subtotals are:

| quantity | chunk 512 | chunk 2048 | chunk 4096 |
|---|---:|---:|---:|
| receipt-subtotal formula, excluding later `d_fp8_deq` | 0.216286 GiB | 0.861459 GiB | 1.721688 GiB |
| later `d_fp8_deq` | 0.106018 GiB | 0.164795 GiB | 0.329590 GiB |
| all initial families including `d_fp8_deq` | 0.322305 GiB | 1.026253 GiB | 2.051278 GiB |
| recorded receipt from the older measured build | 0.24 GiB | 0.87 GiB | 1.72 GiB |

The 4096 formula matches the recorded receipt after rounding; small-chunk differences are allocator/runtime overhead and receipt rounding, not a claim of byte-for-byte measured equality. The full static allocation table is in `nemoport2-scratch-audit.txt` beside this report and is reproduced in the appendix below.

<details>
<summary>Full initial-allocation audit (MiB)</summary>

| allocation family | 512 | 2048 | 4096 |
|---|---:|---:|---:|
| `d_streams` | 18.000 | 72.000 | 144.000 |
| eight hidden-state BF16 buffers | 24.000 | 96.000 | 192.000 |
| `d_gdp_fused` | 18.094 | 72.375 | 144.750 |
| `d_dsa_fused` | 4.629 | 18.516 | 37.031 |
| `d_gdp_q/q_c` | 6.000 | 24.000 | 48.000 |
| `d_gdp_k/k_c` | 18.000 | 72.000 | 144.000 |
| `d_gdp_v/v_c` | 9.000 | 36.000 | 72.000 |
| `d_gdp_gate/o/onorm` | 4.500 | 18.000 | 36.000 |
| `d_gdp_decay` | 0.023 | 0.094 | 0.188 |
| `d_gdp_beta` | 0.070 | 0.281 | 0.562 |
| `d_dsa_q/o` | 8.000 | 32.000 | 64.000 |
| `d_dsa_k/v` | 0.500 | 2.000 | 4.000 |
| `d_idx_qin` | 3.000 | 12.000 | 24.000 |
| `d_idx_q` | 0.500 | 2.000 | 4.000 |
| `d_idx_k/kn` | 0.250 | 1.000 | 2.000 |
| `d_idx_w` | 0.004 | 0.016 | 0.031 |
| `d_idx_scores` (constant for these chunks) | 1.000 | 1.000 | 1.000 |
| `d_idx_topk_scratch` (constant) | 0.039 | 0.039 | 0.039 |
| `d_idx_topk` | 4.000 | 16.000 | 32.000 |
| `d_attn_split_o` | 8.000 | 32.000 | 64.000 |
| `d_attn_split_ml` | 0.062 | 0.250 | 0.500 |
| `d_dense_inter` | 12.000 | 48.000 | 96.000 |
| `d_shared_inter` | 4.000 | 16.000 | 32.000 |
| `d_router_logits` | 1.000 | 4.000 | 8.000 |
| `d_topk_ids/wts` | 0.039 | 0.156 | 0.312 |
| `d_latent_in/normed` | 1.500 | 6.000 | 12.000 |
| `d_latent_in_f32/accum/cpu_in` | 4.500 | 18.000 | 36.000 |
| `d_moe_inter` | 40.000 | 160.000 | 320.000 |
| four expert pointer arrays | 0.156 | 0.625 | 1.250 |
| `d_task_tok/wt` | 0.039 | 0.156 | 0.312 |
| `d_groups` | 0.195 | 0.781 | 1.562 |
| `d_act_q8` (constant) | 0.088 | 0.088 | 0.088 |
| `d_moe_lat_q8` | 0.469 | 1.875 | 3.750 |
| `d_moe_glat_q8` | 4.688 | 18.750 | 37.500 |
| `d_moe_inter_q8` | 25.000 | 100.000 | 200.000 |
| `d_router_d2h` (constant) | 0.018 | 0.018 | 0.018 |
| `d_task_pkt` ring (constant) | 0.020 | 0.020 | 0.020 |
| `d_group_pkt` ring (constant) | 0.094 | 0.094 | 0.094 |
| `d_fp8_deq` (later allocation) | 108.562 | 168.750 | 337.500 |

</details>

## 2. Patch A design and exact switches

### Data flow

```text
raw GGUF mmap (read-only)
  -> complete page range registered with cudaHostRegisterPortable (bounded by RAM budget)
  -> two cudaMemcpyAsync copies (w1, w2) on copy_stream into one raw ring slot
  -> existing k_convert_mxfp4_raw_to_ocp on copy_stream
  -> existing cold-stage split-OCP slot
  -> existing grouped MXFP4 kernel on g.stream
  -> existing FP32 latent_accum
```

The raw ring has independent device and pinned-host slots. A slot's event is recorded after H2D **and** conversion, and is awaited before that slot is reused. The existing two cold-stage buffers still provide the pipeline: the next cold batch's copies can run on `copy_stream` while the current batch computes on `g.stream`. This is batch-level overlap; this milestone does not claim a new per-expert kernel scheduler.

A direct copy is used only when all of these are true:

1. the copy is on the GPU that performed registration;
2. source, destination, and byte count satisfy the 16-byte alignment check; and
3. the complete source range is inside a registered page range.

Every other expert uses the pinned-host bounce slot and the same GPU converter. Thus an empty or partial pin budget degrades transport, not weights or math. Direct registration is intentionally limited to the first GPU; other GPUs use the fallback until multi-GPU behavior is validated.

The converter and grouped kernels are unchanged. Direct H2D and bounce H2D therefore produce the same OCP bytes and the same FP32 accumulation order as the existing GPU cold path. This is not a claim of bitwise equality with the CPU AVX2 path; the mandatory quality gate is still required before promotion.

### Environment flags

| variable | meaning |
|---|---|
| `NC_PREFILL_GPU_RING=1` | Master opt-in. Requires a GGUF model with `NC_RAW_MMAP_EXPERTS=1`, `Tmax >= 32`, and `sm >= 80`. It arms the existing cold-stage path even when `STRATA_PCIE_COLD_PREFILL=0`. Unset or `0` preserves the old branch. |
| `NC_PIN_RAW_EXPERTS_GB=<n>` | Maximum registered raw-mmap bytes. Unset uses `min(MemTotal/2 - 4 GiB, MemAvailable - 6 GiB)`, clamped at zero. An explicit value is capped by that same safe automatic budget; `0` disables registration and leaves the pinned-bounce fallback. |
| `NC_PREFILL_GPU_RING_SLOTS=<n>` | Raw slots per GPU, clamped to 2..8; default 4. Each slot has one device raw buffer and one pinned-host fallback buffer. The existing cold-stage batch count is deliberately left unchanged. |

`NC_GPU_RAW_CONVERT` remains independent. When the new ring is off, its original single-device-stage path is unchanged. When the new ring is on, the cold path uses the new ring and implies the existing GPU converter; the older promotion path is not rewritten by this milestone.

The load receipt starts with `[nc] NC_PREFILL_GPU_RING=1:` and reports the pin budget, registered bytes/ranges, and actual ring slots/GPU count. Registration is torn down with `cudaHostUnregister` before the mmap/GPU teardown.

### VRAM cost of Patch A

Each raw slot is `max_eb_total` bytes; Nano's expert size is 3,342,336 B (3.1875 MiB). Four slots therefore add **12.75 MiB device VRAM and 12.75 MiB pinned host RAM per GPU**. The existing cold-stage allocation is not resized by this patch. This is an opt-in transport experiment, not a claimed slot-count win.

## 3. Patch B (design only, not in the patch)

MoE token outputs are independent, so expert evaluation can be tiled while retaining the full-size FP32 `d_latent_accum` and adding each tile in original token order. A safe first Patch B would introduce a separate physical tile size (for example 512) without changing logical `--chunk`:

- tile `d_moe_inter`, `d_moe_inter_q8`, `d_moe_glat_q8`, and the associated group/token workspaces;
- preserve full-size routing IDs and FP32 accumulation, with explicit offset handling in the grouped kernels;
- cap the T-dependent part of `d_fp8_deq` while retaining the constant maximum-weight dequant requirement;
- leave GDP recurrence, DSA/KV ordering, and dense projections for a later, separately verified slice.

At chunk 4096, tiling just the three largest MoE buffers to 512 tokens saves a static **487.8 MiB**; capping the T-dependent dequant term saves another **228.9 MiB**, for **716.8 MiB (0.70 GiB)** total. This is an estimate, not a measured result, and it does not by itself prove the separate 60% scratch-reduction goal. Patch B needs byte-parity tests and the same quality gate before it can be combined with Patch A.

## 4. Prefill ceilings (rooflines, not new measurements)

The recorded working-set estimate is 38.3 GiB of non-resident experts per 512-token chunk. Using `T / (cold_bytes / bandwidth)` and assuming that same cold set is fetched once per chunk gives:

| bandwidth | pp512 ceiling | pp2048 ceiling | pp4096 ceiling |
|---|---:|---:|---:|
| 25 GB/s PCIe | 311 t/s | 1,245 t/s | 2,490 t/s |
| 55 GB/s DDR5 | 685 t/s | 2,739 t/s | 5,478 t/s |

These are deliberately optimistic upper bounds: they assume perfect expert reuse, no GPU/CPU compute, no synchronization, no cache effects, and no scratch/slot penalty. They are **not forecasts**. Recorded reference points are chonk.cpp at 198.1/582.0/658.6 t/s (`auto`) or 319.3/775.1/854.8 t/s (pinned), and Strata's previously recorded 221.9 t/s at pp4096/chunk512 versus 135.5 t/s at pp4096/chunk4096. The first milestone should be judged by a paired bracket against the old GPU lane and an inert off arm, not by these rooflines.

## 5. Exact supervisor A/B bracket

After review, apply and build the patch in a candidate worktree, then set `CAND_BIN` to that binary. The default below is the normal `src-pre` build path. The bracket uses the existing heavy-slot/router guards, warm passes 2 and 3, a frozen profile per arm, and before/after profile hashes.

```bash
R=<L3MS_ROOT>
cd "$R" || exit 1
BIN=${CAND_BIN:-$R/vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk}
MASTER=$R/logs/results/nemochonk-20261218/nemochonk-calibrated-20261218-postwy.eprof
OUT=/tmp/<WORK_DIR>/wave9/ab-ring
MODEL=<MEDIA_ROOT>/models
mkdir -p "$OUT"
export L3MS_GPU_ALLOW=hex
source "$R/bench-models/bench-env.sh"
require_heavy_slot || exit 1
require_router_down || exit 1
exec 8>/tmp/inference-hillclimb.lock
flock -n 8 || { echo 'another inference bench holds the lock' >&2; exit 1; }

base_env=(NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1
          NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1 NC_CPU_THREADS_PREFILL=16)
arm() { # tag chunk [ENV=value ...]
  local tag=$1 chunk=$2
  shift 2
  local profile=$OUT/$tag.eprof log=$OUT/$tag.log
  cp "$MASTER" "$profile"
  sha256sum "$profile" > "$OUT/$tag.eprof.before"
  env "${base_env[@]}" "$@" "$BIN" --model "$MODEL" --ctx 8192 \
      --cpu-threads 10 --cuda-graph 1 --vram-reserve-gb 0.375 \
      --expert-profile "$profile" --promote 3 --chunk "$chunk" \
      --bench --pp 512,2048,4096 --tg 64 --repeats 3 >"$log" 2>&1
  local rc=$?
  sha256sum "$profile" > "$OUT/$tag.eprof.after"
  echo "$tag rc=$rc log=$log"
  grep -E 'NC_PREFILL_GPU_RING|Loaded in|kv\+scratch|^\| Base' "$log" | tail -8
  return "$rc"
}

for chunk in 512 2048 4096; do
  arm "c${chunk}-base-a" "$chunk" STRATA_PCIE_COLD_PREFILL=0 NC_PREFILL_GPU_RING=0 || exit 1
  arm "c${chunk}-oldgpu" "$chunk" STRATA_PCIE_COLD_PREFILL=1 NC_PREFILL_GPU_RING=0 || exit 1
  arm "c${chunk}-ring" "$chunk" STRATA_PCIE_COLD_PREFILL=0 NC_PREFILL_GPU_RING=1 \
      NC_PIN_RAW_EXPERTS_GB=28 NC_PREFILL_GPU_RING_SLOTS=4 || exit 1
  arm "c${chunk}-base-b" "$chunk" STRATA_PCIE_COLD_PREFILL=0 NC_PREFILL_GPU_RING=0 || exit 1
done
bench_router_restore
maintenance/l3ms-ctl.sh health
```

Read the candidate's `[nc] NC_PREFILL_GPU_RING=1:` receipt before interpreting the result. `registered 0.00 GiB` means the run exercised only the pinned-bounce fallback, not direct registered H2D. Compare `oldgpu` with `ring` to isolate transport, and `base-a` with `base-b` to estimate drift. Do not promote on speed alone; run the NemoChonk top-1/KLD quality gate and record the result.

## 6. Verification and completion receipt

- Worktree: detached HEAD `545158e5bb1efe057a134a6117883744731b8b47`; no commit or push was created.
- Delivered diff: `1 file changed, 300 insertions(+), 5 deletions(-)`; patch SHA-256 `d98d50db931a96a2d8c4153f11ec9cfc2669181d1b47502d928c5055ec1e7590`.
- `git -C <L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre apply --check /tmp/<WORK_DIR>/wave9/strata-chonk-prefill.patch`: **PASS**.
- Reverse `git apply --check` against the candidate worktree: **PASS**.
- `bash -n` on the extracted A/B bracket: **PASS**.
- `git diff --check -- engine/src/nemochonk/nc_engine.cu`: **PASS**.
- Configure: `cmake -S /tmp/<WORK_DIR>/wave9/nemoport2-work/engine/src/nemochonk -B /tmp/<WORK_DIR>/wave9/nemoport2-build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc -DCMAKE_CXX_COMPILER=/usr/sbin/c++`: **PASS**.
- Build: `ninja -C /tmp/<WORK_DIR>/wave9/nemoport2-build -j2 strata-nemochonk nc_unit_test`: **PASS**, final receipt `BUILD_EXIT=0` (initial 14/14 steps and final 4/4 rebuild steps). Only the existing `stb_image.h` `#550-D` unused-variable warnings appeared.
- `nc_unit_test`: **NOT RUN**. Its `main()` invokes CUDA tests, and this dispatch explicitly forbids GPU execution. Linking the test binary is not a test pass.
- GPU load, registered-H2D bandwidth, overlap, pp512/pp2048/pp4096, and quality/KLD: **NOT RUN / UNVERIFIED**. The A/B above is the required next verification step.

Remaining risks are the runtime behavior of `cudaHostRegister` on the read-only GGUF mappings, actual direct-copy bandwidth, and any interaction with the existing LRU/promotion path. Multi-GPU direct copies are disabled in favor of the fallback. Patch B and all serving promotion remain unapproved until their own measurements and quality gates pass.
