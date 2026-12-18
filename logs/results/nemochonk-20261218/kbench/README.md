# kbench: grouped MXFP4 expert-kernel bench and a decode profiler

Two standalone tools for the NemoChonk-Nano native engine (`vendor/strata-nemochonk-cand`
@ `545158e`). Both are GPU-window tools: nothing here runs on the shared CPU-only session,
and neither touches engine sources.

| file | what it is |
| --- | --- |
| `kbench.cu` | Timing harness for `k_mxfp4_w1_act_grouped` (`nc_kernels.cu:3363`) and `k_mxfp4_w2_accum_grouped` (`nc_kernels.cu:3453`) at NemoChonk shapes, shipped vs wave-1 patched, with a bitwise equality gate |
| `extract.py` | Slices those two kernels and their device helpers verbatim out of the vendor tree into the three `.cuh` files below, so the bench cannot drift from the shipped code |
| `nc_grouped_common.cuh` | generated: `nc_bf16_to_f32_dev`, `nc_f32_to_bf16_dev`, `nc_bf162_to_f32x2_dev`, `d_bf16_round`, `d_clamped_relu2`, `d_e8m0_to_f32`, `d_e2m1_2x_reg`, `warp_reduce_sum`, `nc_ld_cs_u4`, `nc_prmt_u32`, `GpuExpertGroup` |
| `nc_grouped_base.cuh` | generated: both expert kernels, unpatched |
| `nc_grouped_patched.cuh` | generated: both kernels with `/tmp/nemo-next.87wW99cn/nemocuda.patch` (W1 token-row hoist) applied to a scratch copy |
| `nc_batched_base.cuh` | generated: `k_mxfp4_w1_act_batched` + `k_mxfp4_w2_accum_batched` (`nc_kernels.cu:3274`, `:3309`), the kernels T=1 decode actually runs (`nc_engine.cu:2429`) |
| `cuda_event_trace.cu` | `LD_PRELOAD` launch tracer (CUDA events, nvtx-free) used when Nsight Systems is absent |
| `kbench_q8.cu` | Q8_0 GEMV microbench at the two heaviest decode shapes (GDP fused 18528x3072, LM head 262144x3072); drives the shipped `nc_kquant_linear`, links `libnemochonk_core.a` |
| `nsys.sh` | Profiles steady-state decode of the Strata server: `nsys` when installed, the event shim otherwise |

## kbench.cu

Shapes come from `nc_config.hpp`: `expert_latent_dim` 768, `expert_hidden_dim` 4096,
`num_experts_per_tok` 10, `clamp_scale` 16.0, 17 bytes per 32 MXFP4 weights
(16 packed + 1 e8m0 scale). Two cases, exactly the ones the brief asks for:

- `cnt = 1`: 10 groups of one token (`n_groups=10, count=1`), the single-sequence decode shape.
- `cnt = 8`: 10 groups of eight tokens (80 token-expert pairs), the grouped batch shape.
- T=1 batched path: the two `*_batched` kernels at 10 tasks, all reading the same token row, which is
  what the engine's task packet holds during decode. Reported with GB/s and % of the 455.8 GB/s
  roofline, so the resident-expert arm can be judged against the memory system rather than itself.

Weights are synthetic and deterministic (LCG, e8m0 exponent bytes in `[120,136]` so every
scale is a finite power of two in `[2^-7, 2^9]`). The bench runs the shipped kernels, then
the patched ones, `memcmp`s `inter_out` and `latent_accum`, then reports median/min/p10/p90
us per launch over 200 `cudaEvent`-timed reps after 50 warmups, plus effective GB/s of
expert traffic.

```bash
# build (no GPU needed)
nvcc -O3 -std=c++17 -arch=sm_89 -lineinfo \
     logs/results/nemochonk-20261218/kbench/kbench.cu -o /tmp/kbench

# run, during an idle GPU window
/tmp/kbench            # human readable, exit 0 = variants bitwise identical
/tmp/kbench --csv      # machine readable: kbench,<cnt>,<kernel.variant>,<median>,... ,[GB/s,% roofline]
```

Regenerate the slices after rebasing the engine (the patched slice needs the wave-1 patch
to still apply):

```bash
python3 logs/results/nemochonk-20261218/kbench/extract.py
```

## nsys.sh

```bash
bash logs/results/nemochonk-20261218/kbench/nsys.sh [outdir]
```

It starts the Strata arm exactly as `probe.py` does for `configs/strata.json`
(`--ctx 2048 --chunk 128 --vram-reserve-gb 0.75 --cpu-threads 6 --reasoning low --promote 3`),
waits for `/health`, runs the **steady-state protocol**, stops the server, and prints the
top-20 kernels by total time plus the sync/copy accounting.

Steady-state protocol (why: the per-request expert hit rate climbs 43% -> 66% -> 75% over the
first requests and only then plateaus, so a 64-token probe cannot resolve sub-10% effects):

| phase | count | tokens | traced |
| --- | ---: | ---: | --- |
| warm-up | 2 (`NEMO_WARMUPS`) | 384 (`NEMO_PROBE_TOKENS`) | no |
| probes | 4 (`NEMO_PROBES`) | 384 each | yes |

Greedy (`temperature 0`), `ignore_eos` when the server accepts it (falls back automatically on
a 400), long-output prompt otherwise. `steady-state.md` reports `tg_steady_mean` from the
engine's own `[nc-http] ... tg=<n> (<x> tok/s) hit=<h>%` line (`nc_http_server.hpp:1267-1271`),
the per-probe spread, the warm-up values, and a COMPARABLE / NOT COMPARABLE verdict against a
3.0% spread limit (`NEMO_SPREAD_LIMIT`). Correctness of the six scored prompts is not
duplicated here; that gate stays in `probe.py` and the sweep harness.

Guards before starting: server binary present, both shards present, >= 24 GiB available RAM,
>= 40 GiB free on `NC_SPILL_DIR`, `maintenance/cpu-power-state.sh check`. It does not touch the
router or systemd, and binds loopback only.

**Mode 1, `nsys` installed:** `nsys profile --trace=cuda,nvtx,osrt --sample=none
--cpuctxsw=none` around the server, then
`nsys stats --report cuda_gpu_kern_sum,cuda_api_sum,cuda_gpu_mem_time_sum`. nsys cannot be armed
mid-run, so its trace includes the warm-up generations.

**Mode 2, `nsys` missing (this host, 2026-12-18):** builds `cuda_event_trace.cu` into
`$outdir/cuda_event_trace.so`, runs the server with `LD_PRELOAD`, `NC_TRACE_OUT=$outdir/kernels.csv`
and `NC_TRACE_ARM_FILE=$outdir/armed`. The shim records nothing until the arm file appears, and
`nsys.sh` creates it exactly when warm-up ends, so the kernel census covers the 4 probe
generations only. The shim wraps every `cudaLaunchKernel` / `cudaLaunchKernelExC` in an event
pair, harvests timestamps at the next synchronising call, accounts the host wait inside
`cudaStreamSynchronize` / `cudaDeviceSynchronize`, and counts `cudaMemcpy` / `cudaMemcpyAsync` by
direction and bytes. It flushes on `SIGTERM`, which is how the script stops the server.

Why the fallback works at all: the engine links `libcudart.so.13` dynamically (checked with `ldd`
on `vendor/strata-nemochonk-cand/build/strata-nemochonk`), so symbol interposition applies. The
bias to keep in mind: two extra `cudaEventRecord` calls per launch inflate absolute times and
over-weight the shortest kernels. Use it for the launch census, the sync and copy counts, and
relative ranking; install `nsight-systems` for accurate kernel times.

`nsys` was not installed on 2026-12-18 (`which nsys` empty, nothing under `/opt/cuda/bin`, no
`nsight-systems` package), so mode 2 is what runs today.

## kbench_q8.cu

The Q8_0 GEMV is 6.1 ms of the 10.02 ms per-token weight stream (GDP fused 4.25 ms, LM head 1.88 ms),
so it is timed on its own. No kernel is re-typed: the bench calls the engine's own entry point
`nc_kquant_linear` (which at `M == 1`, `N >= 1024` dispatches to `k_kquant_gemv<Q8_0,1,2,bf16,4>`,
`nc_kquant_kernels.cu:1848-1856`) and the shipped activation-image builder, both from
`libnemochonk_core.a`.

```bash
nc=vendor/strata-nemochonk-cand
nvcc -O3 -std=c++17 -arch=sm_89 --use_fast_math --expt-relaxed-constexpr \
     -DNC_HAVE_AVX2_TU=1 -DSTRATA_SK_X86_TIERS=1 \
     -I "$nc/engine/src/nemochonk" -I "$nc/engine/include" -I "$nc/engine" -I "$nc/engine/src/quant" \
     logs/results/nemochonk-20261218/kbench/kbench_q8.cu \
     "$nc/build/libnemochonk_core.a" -lcublas -lcudart -o /tmp/kbench_q8

/tmp/kbench_q8      # 20 warmup + 100 event-timed reps per shape; prints GB/s and % of 455.8 GB/s
```

It prints median/min us, effective GB/s against the 455.8 GB/s roofline, and a checksum of the first
64 output rows (a wrong activation-image layout shows up as a zero or non-finite checksum).
