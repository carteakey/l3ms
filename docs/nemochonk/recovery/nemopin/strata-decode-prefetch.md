> Sanitized archive of `.local/nemochonk-recovery/nemopin/strata-decode-prefetch.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 9 (seat nemopin): pinned host + overlapped GPU decode-miss fetch for strata-nemochonk

Port of chonk.cpp's `--load-mode none` breakthrough (100% pinned `CUDA_Host` expert memory +
`cache_fill` `__ldcs uint4` streaming fetch on a side stream + `LLAMA_NEMOCHONK_MOE_PREFETCH=1`
router-then-fetch overlap) to the Strata native NemoChonk engine
(`vendor/strata-nemochonk-ab/src-pre`, engine `nc_engine.cu` / `nc_kernels.cu`).

Status: **implemented, patch applies clean, compile-checked (sm_89, CPU-only). NOT run on GPU**
(the dispatch forbids GPU use; the A/B command below is for the supervisor to run).

Deliverables:
- `strata-decode-prefetch.patch` — 4 files, +764/-6, `git apply --check` clean against `src-pre`
  (verified in the read-only tree; the tree was never modified).
- this report.

## 1. What chonk.cpp does (reference read)

- `vendor/llama.cpp-chonk/ggml/src/ggml-cuda/internal-ops.cu:491-646` (`cache_fill`): a side-stream
  kernel copies missing expert rows **directly from pinned host memory at its host address**
  (`__ldcs uint4` streaming loads, 4 loads in flight), gated on
  `ggml_cuda_internal_host_mapped` (device pointer == host pointer, i.e. UVA zero-copy).
- `vendor/llama.cpp-chonk/src/models/nemochonk.cpp:265`: with `can_prefetch`, the MoE router runs
  first and the mixer lambda is passed *into* `build_moe`, so the miss fill is enqueued on the side
  stream right after the router and overlaps the GDP mixer + shared FFN.
- Result on this box: 29.5 -> 49.33 t/s steady decode (46.48 t/s cold q0), 854.8 t/s pp4096,
  on only 4,608 MiB MoE cache, zero `.eprof` calibration.

## 2. What strata-nemochonk does today (gap)

`nc_engine.cu` (`queue_moe_router` -> `run_gdp_mixer`/`queue_moe_shared` -> `sync_and_dispatch_moe`
-> `finish_moe_routed`): the router + top-k run on `g.stream` and the ids are D2H'd; the host waits
on `ev_router` in `sync_and_dispatch_moe`, and every miss (expert with `expert_to_slot[e] < 0`)
becomes a `CpuExpertGroup` executed by the AVX2 pool (`cpu_pool->start_groups_async`) or, for
`T >= cold_stage_min_t` / `NC_DECODE_PCIE_FRAC`, a staged PCIe lane (`upload_expert_raw_async` ->
`k_convert_mxfp4_raw_to_ocp` on `copy_stream`). For `T <= 6` decode there is **no** direct
pinned-host zero-copy fetch: a miss costs a full CPU AVX2 expert GEMV on the host threads.

The engine already has every ingredient the port needs: `NC_RAW_MMAP_EXPERTS=1` (raw 17-byte GGUF
MXFP4 rows mmapped read-only), the byte-exact GPU converter `k_convert_mxfp4_raw_to_ocp`
(unit-tested bitwise vs the CPU converter in `nc_unit_test.cpp:3151`), a non-blocking `copy_stream`,
and the `NC_DEVICE_ROUTE=1` device slot table (`d_slot`) that lets a kernel see misses without the
host.

## 3. Design (opt-in, default off; disabled = byte-identical behavior)

### Flags (all parsed next to `NC_DEVICE_ROUTE` in `NcEngine::load`)

| Flag | Default | Meaning |
|---|---|---|
| `NC_PIN_EXPERTS_GB=<N>` | 0 (off) | GiB budget for pinning raw expert row spans |
| `NC_PIN_MODE=map\|alloc` | `map` | `map`: `cudaHostRegister` the mmap ranges in place; `alloc`: copy rows into one `cudaHostAlloc` buffer |
| `NC_PIN_RAM_FLOOR_GB=<N>` | 8 | alloc mode only: clamp the buffer so `MemAvailable - bytes >= floor` (from `/proc/meminfo`) |
| `NC_DECODE_GPU_MISS_OVERLAP=1` | 0 (off) | enable the overlapped GPU miss fetch |
| `NC_DECODE_GPU_MISS_MAX=<1..8>` | 3 | max claims per layer-step (hard cap `NC_MISS_MAX_CLAIMS = 8`) |

Prerequisite: `NC_RAW_MMAP_EXPERTS=1`. Receipts at load:
`[nc] pin_experts: mode=... budget=... pinned=... in N range(s); X/Y MoE layer(s) eligible` and
`[nc] decode_miss_overlap: up to K pinned raw miss(es)/layer fetched+converted on copy_stream ...`.
Loud receipts (feature stays off) when: no raw-mmap MXFP4 layer, budget 0, `--elastic` on
(the expert->slot table can be revoked under the fetch), peer GPU active (runtime gate).

### Pinning (`Impl::setup_miss_fetch_resources`, runs once after all MoE layers are placed)

- Collects every raw-mmap MXFP4 MoE layer (trunk blocks + MTP head) and its two raw spans
  (w1 rows, w2 rows; per layer 2 x 512 x 1,671,168 B ~ 1.59 GiB on NemoChonk Nano 95B).
- **map mode**: page-rounds each span, pads one page each side (clamped to the shard mapping) so the
  fetch kernel's aligned 32 B read window can never reach unpinned pages, sorts + merges
  overlapping/abutting ranges, then `cudaHostRegister(Mapped|Portable)` in address order until the
  budget (a partial last range is allowed; coverage checks are exact). UVA identity is verified per
  layer (`cudaHostGetDevicePointer(p) == p`, the same contract chonk.cpp checks); a layer whose w1
  and w2 spans are not each fully inside one registered range is ineligible.
- **alloc mode**: one `cudaHostAlloc(Mapped|Portable)` buffer of `min(budget, total span bytes)`
  clamped by the MemAvailable floor; spans memcpy'd in order; per-span offsets recorded.
- Eligible layers get `miss_pin_limit = E`, device-readable raw bases, registered bounds, and (when
  overlap is on) a `d_slot` device table seeded from `expert_to_slot` (shared with
  `NC_DEVICE_ROUTE`; `commit_moe_promotions` already publishes to any non-null `d_slot`).
- Per GPU: transient pool `d_miss_ocp` (`miss_max_claims` x max layer `eb.total()`), claim buffer
  `d_miss_claim` + pinned readback `h_miss_claim`, events `ev_miss_router` / `ev_miss_claim` /
  `ev_miss_fetch`. On NemoChonk Nano: 3 x 3,342,336 B ~ 9.6 MiB per GPU.
- `unload()` calls `release_pin_resources()` after the GPUs drain (`cudaHostUnregister` /
  `cudaFreeHost`, idempotent); `GpuCtx::free_all` destroys the pool events/readback.

### Runtime path (per MoE layer-step, `T` in 1..6)

1. `queue_moe_router`: after `nc_moe_router_topk`, records `ev_miss_router` on `g.stream`
   (earliest moment the ids exist on device). At the end of the function, if the layer-step is
   eligible (`miss_overlap_layer`: overlap on, `!capturing`, `T <= 6`, `K <= 16`, pinned raw MXFP4
   layer with `d_slot`, single GPU, pool ready; for `T > 1` also `T*K + miss_max_claims <=
   GpuGroupPacket::MAX_TASKS` so the grouped packet cannot overflow):
   - `copy_stream` waits `ev_miss_router`, then runs `k_miss_claim` (single warp): claims misses
     from `d_tids` + `d_slot` in (token, k) order, dedup, cap `miss_max_claims`, writes ids +
     count to `d_miss_claim`;
   - D2H of the claim to `h_miss_claim`, record `ev_miss_claim`;
   - `k_miss_fetch_convert` (fused): re-derives the **same** claim list (one shared
     `__device__ nc_miss_claim_ids`, so claim and fetch can never disagree), then for each claimed
     expert reads its raw 17-byte blocks **zero-copy from the pinned host rows** through an aligned
     32 B `__ldcs uint4` window (byte-load fallback near the registered edge) and writes the split
     OCP layout into transient slot `c` of `d_miss_ocp` — the nibble math is the same expression as
     `k_convert_mxfp4_raw_to_ocp`, so a fetched slot is **bitwise identical** to a load-time
     conversion (zero approximation);
   - record `ev_miss_fetch`; set `m.miss_fetch_armed`.
   All of this is queued while the host goes on to queue `run_gdp_mixer` + `queue_moe_shared` on
   `g.stream`: the PCIe pull overlaps the **entire** mixer + shared FFN, not just its tail.
2. `sync_and_dispatch_moe`: after the `ev_router` sync, if armed, syncs `ev_miss_claim` (tiny; the
   claim ran right after top-k, long done) and reads the **device's** claim readback into
   `plan.miss_claim_ids[0..count)`. The device table is authoritative: the host `expert_to_slot`
   array can diverge from `d_slot` on eviction (promotion launch clears only the host entry), so
   the plan never replicates the claim host-side. In both plan loops (T==1 task packet, T=2..6
   grouped) a claimed id is executed from its transient slot (`d_miss_ocp + c * eb.total()`, split
   planes per `eb`) **no matter what the host slot array believes** — the fetched bytes are the
   ground truth either way; unclaimed misses keep today's CPU AVX2 path (overflow runs in parallel,
   as the brief asks), and promotion/heat bookkeeping is identical to a CPU miss. New stat:
   `NcStats::gpu_miss_fetches`.
3. `finish_moe_routed`: `cudaStreamWaitEvent(g.stream, ev_miss_fetch)` before the expert kernels
   (a stream wait, not a host sync — usually ~free because the fetch hid under the mixer), then the
   normal `nc_mxfp4_experts_gpu_batched` / `_grouped` launch executes resident + transient tasks
   together on GPU CUDA/tensor cores.

### Safety arguments (why the shared pool and the tables cannot race)

- One fetch in flight per GPU: `copy_stream` serializes fetches, and fetch(N+1) waits
  `ev_miss_router(N+1)`, which is recorded on `g.stream` after `finish_moe_routed(N)`, which itself
  waits `ev_miss_fetch(N)`. So a single shared transient pool is race-free across layers and steps.
- `d_slot` publishes from `commit_moe_promotions` are queued on `g.stream` before `ev_miss_router`
  (claim sees them) and after `finish`'s fetch wait (next step's publishes cannot land mid-fetch).
- Claim readback vs host array divergence (eviction clears only the host entry): claimed -> fetched
  ground-truth bytes executed on GPU; unclaimed -> host state machine unchanged. Every divergence
  case executes each (token, k) contribution exactly once with correct bytes.
- `NC_DEVICE_ROUTE` interaction: **mutually exclusive per step** (an armed miss-overlap step skips
  the devroute launch and `dev_routed` is forced false in the plan), so two device-side consumers of
  `d_slot` never both claim an id.
- CUDA graphs: `miss_arm` requires `!capturing`; under `--cuda-graph` segment capture/replay
  `queue_moe_router` is not host-executed, so no fetch is ever armed and misses fall back to the
  CPU path (same class of limitation as the host-side `commit_moe_promotions`). **The overlap arm
  must be A/B'd with `--cuda-graph 0`.**
- `--elastic` + overlap: refused at load with a receipt (table can be revoked under the fetch).
- Disabled (default): every new runtime branch is guarded by flags that are off; no event is
  recorded, no pool exists, no host sync is added — the decode path is byte-identical.

## 4. Overlap timing math (RTX 4070, PCIe 4.0 x16 ~25 GB/s achievable)

Model geometry read from the GGUF header (shard 1 of
`NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE`): E=512 experts, K=10 top-k, expert hidden I=4096,
moe latent L=768, 40 blocks, H=3072.

- One expert raw bytes: w1 = 4096 x (768/32) x 17 B = 1,671,168 B; w2 = 768 x (4096/32) x 17 B =
  1,671,168 B; **total 3,342,336 B (~3.19 MiB)** per expert (identical to `eb.total()`: 16 B packed
  + 1 B scale per 32-weight block).
- One claim fetch: 3.19 MiB / 25 GB/s ~ **134 us** of PCIe time; the fused convert writes 3.19 MiB
  to VRAM on-chip (~5 us at ~700 GB/s) hidden under the read; kernel overhead ~7 us class.
- N claims share the bus: ~N x 134 us, all on `copy_stream` under the mixer.
- Overlap window: from top-k done to the expert launch in `finish_moe_routed` = down_proj + D2H +
  GDP mixer + wide write + shared FFN. A T=1 layer step on this engine is ~250-500 us total
  (40 layers at ~50-100 t/s decode), and the post-router portion is the majority of it.
  -> **1 claim (~134 us) hides almost fully; 2 claims (~267 us) mostly; 3+ spills** — hence
  `NC_DECODE_GPU_MISS_MAX=3` default (brief suggested 2-4).
- vs today's CPU AVX2 miss: the same 6.29M-weight expert GEMV costs ~100-200 us of host-thread time
  (and occupies the CPU pool); the GPU path moves the math to CUDA/tensor cores (~7-15 us) after a
  fetch that hides under the mixer. Expected win is largest exactly where chonk.cpp won: cold decode
  with a small VRAM expert cache and many misses per layer.
- Pinning budget guide: one MoE layer's raw spans ~1.59 GiB (w1 815.6 MiB + w2 815.6 MiB), so
  `NC_PIN_EXPERTS_GB=8` pins ~5 layers (map mode pins whole merged ranges; layers beyond the budget
  keep the CPU miss path). `alloc` mode at 8 GiB needs MemAvailable >= 16 GiB (8 GiB floor).

## 5. Compile receipt (CPU-only, no GPU touched)

- Scratch copy: `/tmp/<WORK_DIR>/wave9/work/src` (rsync of `src-pre` minus `.git`/
  `build-pre`; `src-pre` itself never modified — `git status` there is untouched by this work).
- Waited for `pgrep -f 'llama-server|llama-perplexity'` to be empty (the chonk-ab run4 KLD gate and
  the port-41567 server were running at dispatch time; both had exited before the build).
- Configure: `cmake -S src/engine/src/nemochonk -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
  -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc` (CUDA 13.5.79, host GCC
  16.2.1) — mirrors `src-pre/build-pre`.
- `ninja nemochonk_core` (target resolved from `ninja -t targets`) -> **exit 0**: all 10 steps, including `nc_kernels.cu.o` and `nc_engine.cu.o`
  (the two modified CUDA TUs), linked `libnemochonk_core.a` (8,452,686 B). Only warnings are
  pre-existing third-party `stb_image.h` #550-D notes. Symbols verified in the objects with `nm`:
  `k_miss_claim`, `k_miss_fetch_convert`, `nc_miss_claim_gpu`, `nc_miss_fetch_convert_gpu`,
  `Impl::setup_miss_fetch_resources`.
- `ninja all` (adds `nc_main.cpp.o`, `nc_unit_test.cpp.o`, server + test links): **exit 0**
  (`NINJA-ALL-EXIT=0`) — `strata-nemochonk` and `nc_unit_test` both link against the patched core.
- Patch check: `cd vendor/strata-nemochonk-ab/src-pre && git apply --check -v
  /tmp/<WORK_DIR>/wave9/strata-decode-prefetch.patch` -> clean on all 4 files (re-verified
  after the build; `src-pre` working tree untouched, still shows only its pre-existing dirty files).

## 6. A/B test command (for the supervisor — needs the GPU, not run here)

Build the patched tree (example: apply the patch to a scratch copy of `src-pre`, configure as in
section 5, `ninja all` -> `build/strata-nemochonk`), then on an idle GPU (stop llama-swap first per
the repo runbook; gate on `maintenance/cpu-power-state.sh check`):

```bash
BIN=/path/to/patched/build/strata-nemochonk
MODEL=<MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf
BASE_ENV="NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_EVICT_DENSE_CACHE=1"
BASE_ARGS="--model $MODEL --ctx 2048 --vram-reserve-gb 0.375 --cpu-threads 10 --cuda-graph 0 --promote 3"

# Arm A (control, today's miss path; NC_DEVICE_ROUTE kept off so both arms share one router path):
env $BASE_ENV NC_DEVICE_ROUTE=0 $BIN $BASE_ARGS --bench --pp 512 --tg 256

# Arm B (wave 9: pinned rows + overlapped GPU miss fetch, 3 claims/layer):
env $BASE_ENV NC_DEVICE_ROUTE=0 NC_PIN_EXPERTS_GB=8 NC_DECODE_GPU_MISS_OVERLAP=1 NC_DECODE_GPU_MISS_MAX=3 \
    $BIN $BASE_ARGS --bench --pp 512 --tg 256

# Arm C (ablation: pinning only, overlap off — isolates the fetch from any pinning side effect):
env $BASE_ENV NC_DEVICE_ROUTE=0 NC_PIN_EXPERTS_GB=8 NC_DECODE_GPU_MISS_OVERLAP=0 \
    $BIN $BASE_ARGS --bench --pp 512 --tg 256
```

Read: `[nc] pin_experts:` / `[nc] decode_miss_overlap:` receipts at load (eligible layer count),
the bench table's `tg (tok/s)` and `VRAM Hit%`, and the engine stats line (`gpu_miss_fetches` vs
`cpu_expert_misses`) — arm B should show misses moving from `cpu_expert_misses` to
`gpu_miss_fetches` on the eligible layers. Sweep `NC_DECODE_GPU_MISS_MAX=1,2,3,4` and
`NC_PIN_EXPERTS_GB=4,8,16` to find the knee; compare cold q0 (first 32 tokens) separately, that is
where chonk.cpp's win was largest. Quality gate before any promotion: `bench-models/nemochonk-kld.sh`
with the same env (the fetched slots are bitwise-identical conversions, so top-1 should match the
control exactly; anything else means a bug, not noise). Note `--cuda-graph 1` (the OMNI-V4 champion
default) makes the overlap inert by design — A/B with `--cuda-graph 0`, and treat graph+overlap
compatibility as follow-up work (a device-side claim consumed inside the graph).

## 7. Limits / not done

- Not run on GPU (dispatch constraint): the fetch kernel, the claim readback timing, and the pinning
  receipts are compile-verified only. First boot on hardware should watch for: UVA identity receipt,
  eligible-layer count vs budget, and `cudaHostRegister` failures on ranges another library pinned.
- Layer-granular eligibility: a layer is eligible only when both raw spans are fully pinned, so the
  budget buys whole layers (~1.59 GiB each on this model). Finer per-expert prefix eligibility is a
  small follow-up (the claim kernel already takes `pin_limit`).
- `--cuda-graph` segment capture does not carry the fetch (falls back to CPU misses); `--elastic`
  and peer-GPU configurations keep the CPU path by design.
- The host still syncs `ev_router` + `ev_miss_claim` per armed layer-step (the claim event is
  normally already signaled; measured cost expected ~1-2 us). A fully host-sync-free variant would
  need the plan itself on device (beyond this wave).

