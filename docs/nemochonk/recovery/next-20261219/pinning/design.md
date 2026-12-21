> Sanitized archive of `.local/nemochonk-recovery/next-20261219/pinning/design.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 1 (nemopin): design the smallest useful partial-pinning experiment for chonk.cpp

CPU-only, read-only design audit. No builds, inference, GPU work, service changes, commits, pushes,
worktrees or dispatches were performed. Router left as found (`inactive`). All evidence is from
reading the pinned checkout and the run3 logs; nothing was executed on the GPU.

## 0. Starting state and drift check

Verified at audit time against the dispatch's expected identities — **all match, no source drift**:

| Input | Expected | Observed | Drift |
|---|---|---|---|
| `vendor/llama.cpp-chonk` HEAD | `e5d71b5898c758d9eb3f5a1ab464c41848afb9e7` | same | none |
| chonk working diff SHA-256 | `92767bf9…d5125321` | same | none |
| `vendor/strata-nemochonk-ab/src-pre` HEAD | `545158e5bb1efe057a134a6117883744731b8b47` | same | none |
| src-pre working diff SHA-256 | `5ffaa30a…de64284` | same | none |
| `bench-models/nemochonk-kld.sh` SHA-256 | `68545b65…34871c1` | same | none |
| router | `inactive` at dispatch | `inactive` now | none (an earlier pause notice said active; current state matches the dispatch) |
| MemAvailable | 48,461 MiB at dispatch | 48,575 MiB now (49,741,360 kB) | +114 MiB, normal fluctuation |

Consequence for the RAM math below: the host currently has **less** available RAM than the 56,676 MiB
the full-pin repeat would need (section 5), so a full `-lm none` repeat is not safely runnable now.

## 1. Requested switches vs initialized groups vs actual execution

Traced in `vendor/llama.cpp-chonk` at `e5d71b58` (working diff `92767bf9…`):

**Requested (launcher/env).** `maintenance/nemochonk-chonk-serve.sh` exports
`LLAMA_NEMOCHONK_GDP3=compact`, `LLAMA_NEMOCHONK_MOE_PREFETCH=1` and picks `--load-mode none` when
MemAvailable ≥ `NEMOCHONK_PIN_MIN_MIB` (default 50000), else `auto`. The run3 arms
(`logs/results/nemochonk-20261218/chonk-ab/run3/driver.log`) additionally set
`LLAMA_MOE_CACHE_STATS=1`. `GGML_CUDA_REGISTER_HOST` is **never set** by any launcher.

**Initialization defaults (engine):**
- `ggml/src/ggml-cuda/ggml-cuda.cu:189` — `ggml_cuda_register_host_enabled()`: on Linux the default
  is **0 (off)**, comment: "pinning the mmap'd model hung or slowed some Linux systems (#6149), and
  the open kernel modules cannot pin read-only memory". Windows defaults to 1.
- `ggml/src/ggml-cuda/ggml-cuda.cu:3334` — `ggml_backend_cuda_register_host_buffer()` returns false
  immediately when that default is off, so `moe_cache_pins::pin()`
  (`src/llama-moe-cache.cpp:905`) pins **0 bytes** under `-lm auto` on this host unless
  `GGML_CUDA_REGISTER_HOST=1` is set explicitly. `pin()` also refuses outright when
  `load_mode != LLAMA_LOAD_MODE_AUTO` (`:907`) — i.e. under `-lm none` this registration path never
  runs at all.
- `ggml/src/ggml-cuda/ggml-cuda.cu:171` — `ggml_cuda_host_malloc()` is real `cudaMallocHost`;
  failure returns nullptr and the caller
  (`ggml_backend_cuda_host_buffer_type_alloc_buffer`, `:1915`) **silently falls back to a pageable
  CPU buffer** (DEBUG log only). `get_max_size` is 4 GiB (`:1930`), a splitting hint, not a hard cap.
- `src/llama-moe-cache.cpp:1090` — `enabled()` requires the env to be exactly `"1"`:
  `LLAMA_NEMOCHONK_MOE_PREFETCH` defaults **OFF** when unset (`:1095`).
- `src/llama-moe-cache.cpp:1396` — `LLAMA_MOE_CACHE_IN_GRAPH` defaults **ON** when unset, but is
  forced off when a trace is active or Hadamard-rotated experts exist.
- `src/llama-moe-cache.cpp:1107` — `max_in_graph = 8` (matches the log's "ubatches of up to 8 tokens").

**Actual execution (run3 logs, `chonk-ab/run3/`):**
- Pinned arm `chonk_pinned_ub4096` (`-lm none`, cache 4608 MiB, cpu-share 0.00, prefetch=1):
  `chonk_pinned_ub4096.log:145` `CUDA_Host model buffer size = 46512.00 MiB` (the whole model in
  pinned host allocations); `:177` `init_dev: 28 layers: ubatches of up to 8 tokens look up and fill
  the cache within the graph`; `:188` `borrow_create: … moved 9 layers (mxfp4) to the compute
  buffer, 631 slots`; `:189` the borrowed 9 layers also in-graph. Exit stats (`:1078-1080`):
  `ubatch <= 8: hits = 584001, misses = 149510 (0 on the CPU), hit rate = 79.62%, uploaded =
  476563.12 MiB`. Driver summary: steady_mean **49.33 t/s**, cold q0 tg **46.48 t/s**, pp4096
  **850-855 t/s** at prompt_n=4325 (note: 4,325 actual tokens under the 4,096 label), min_ram
  **1,553 MiB**, start avail **50,037 MiB**.
- Auto arm `chonk_cpushare25_ub4096` (`-lm auto`): `chonk_cpushare25_ub4096.log:234` `impl: 44.62
  GiB of mmap'd host experts, 49.12 GiB of memory available, direct I/O off` and **zero** occurrences
  of "look up and fill" (grep count 0) — no `pinning … in place` message either. So in auto mode on
  this host: 0 bytes registered, experts pageable mmap, host-side lookup with staged uploads.
  Driver summaries: auto steady_mean **27.04-27.71 t/s**, min_ram **47,721-48,718 MiB**, auto pp4096
  **659.58 t/s** (the launcher quotes ~29.5 t/s decode and ~659 t/s pp4096 for auto — the pp figure
  matches the measurement exactly, the decode figure is slightly optimistic vs these two arms).

**Whole-group eligibility** — `src/llama-moe-cache.cpp:2101` `supports_in_graph()`: a group is
in-graph eligible only if **every** expert tensor of **every** layer in the group is either in the
device's host buffer type or registered in `pins` (`:2134`). Groups are formed per device + identical
expert layout + scale rows (`:1298-1321`); all 28 MoE layers share one layout, so they form **one
group** — eligibility is all-or-nothing across all 28 layers. `lookup_in_graph()` (`:2285`) further
requires ubatch 1..8 tokens, enough slots, borrowed banks present, and spare host threads for the
carry path. `can_prefetch()` (`:2938-2949`, the brief's L2944) requires prefetch=1 **and**
`lookup_in_graph` — prefetch cannot execute without the in-graph path.

**Borrowed compute-buffer groups** — `borrow_create()` (`:2646`): moves whole layers (last layers
first) into a second group whose slots live in the device **compute buffer** (VRAM banks), for
ubatches up to `borrow_n_tokens` (31 in run3). This is a VRAM-side split; it runs in both auto and
pinned arms (auto log `:245` moved 8 layers) and is independent of host pinning. It preserves
GPU-side caching of those layers' experts during small ubatches.

**Verdict on the launcher's 61% comment** (`maintenance/nemochonk-chonk-serve.sh:7`, "auto mode pins
about 61% of the experts"): **unverified and contradicted by the engine default and the logs.** The
number matches the *budget formula* in `pin()` (`:960`): `ram_total/2 - 4 GiB` = 61.63/2 - 4 =
26.8 GiB, and 26.8/44.62 = 60.1% ≈ "about 61%" — but that budget only applies when registration is
enabled, which defaults to off on Linux (ggml-cuda.cu:189). The run3 auto log shows no pinning
message and no in-graph line: **0% pinned in practice**. `INFERENCE-REVIEW-20261219.md` §2 reached
the same conclusion independently. Treat any auto-mode pinning claim as false until a log line
proves otherwise.

## 2. Bounded staging vs pinning complete layers in separate groups

Checklist accounting (per layer: w1 + w2 matrices, 512 experts each, MXFP4):

- **Pinned bytes**: measured from the logs — 45,696 MiB host experts / 28 layers = **1,632 MiB per
  fully pinned layer** before overhead (matches the brief). Per expert slot: 4,606.30 MiB / 1,444
  slots = 3.19 MiB (3,342,336 B), consistent with 2 x 4096x768/32 x 17 B matrices.
- **Page alignment**: registration pins whole 4 KiB pages. `pin()` registers each tensor's exact
  `[data, data+nbytes)` range (`:978-984`, "each weight is pinned exactly"); GGUF tensor data
  pointers are not page-aligned in general, so whether `cudaHostRegister` accepts them as-is or
  rounds is **unverified** (no failure appears in the logs because registration never ran). For
  whole-layer pinning from an mmap, ranges must be page-rounded outward, which can pull in neighbour
  bytes.
- **Both matrices**: a layer is only fully pinned when w1 *and* w2 (and their scale rows) are
  pinned; a half-pinned layer neither activates in-graph (all-or-nothing per group anyway) nor gets
  fast uploads for its unpinned half.
- **Duplicated pages**: page-rounded ranges of adjacent layers/tensors can share boundary pages.
  `cudaHostRegister` is process-global and not ref-counted (`src/llama-moe-cache.cpp:853`); a second
  overlapping registration fails (`cudaErrorHostMemoryAlreadyRegistered`), and `pin()`'s table is
  keyed by exact pointer, so overlaps would surface as a partial-pin WARN, not a clean merge. Any
  whole-layer design must coalesce ranges before registering (same lesson as the recovered Strata
  patch).
- **Pageable fallback**: under `-lm none`, a failed `cudaMallocHost` silently degrades to a pageable
  CPU buffer (ggml-cuda.cu:1915-1927, DEBUG log only) — an arm can silently become an auto-like run.
  Detection: the load log must say `CUDA_Host model buffer size = …`, not `CPU model buffer size`.
  Under auto+registration, failure surfaces as the WARN `pinned X of Y MiB of mmap'd weights`
  (`src/llama-moe-cache.cpp:993-996`).
- **Allocation failure**: the pinned arm's single 46,512 MiB host allocation succeeded on this box,
  but on a busier host it can fail and silently fall back (above). The engine's auto-mode pin budget
  (`ram_total/2 - 4 GiB`, also capped by `ram_free - 4 GiB` at pin time, `:960-972`) has **no env
  override** — the launcher cannot cap it today.
- **Teardown**: `moe_cache_pins` is ref-counted and process-global (`:854-901`); the destructor
  unregisters after the impl's downloads (`:1720-1726`), and CUDA_Host buffers free via
  `cudaFreeHost` (ggml-cuda.cu:1911). Pinned pages return to reclaimable RAM at exit — teardown is
  clean, but a crash leaves them until process death.
- **Prompt-cache growth**: KV + indexer + recurrent caches are anon RAM that grows with context and
  slots (run3 pinned log: 25.51 MiB KV + 6.38 MiB indexer KV + 30.19 MiB recurrent at ctx 6144, plus
  a 288.13 MiB CUDA_Host compute buffer and 2,034.35 MiB CUDA0 compute buffer). Small next to the
  46.5 GiB model, but under `-lm none` they compete with pinned model pages for the same RAM, so the
  8 GiB everyday target must hold at **peak** context, not just after load.

**Comparison:**
- *Bounded staging (status quo auto)*: pageable mmap sources; miss uploads go through staged copies;
  no in-graph lookup (all-or-nothing group fails); 27.04-27.71 t/s measured decode; RAM = reclaimable
  page cache (run3 auto arms kept min_ram = 47,721-48,718 MiB available).
- *Whole-layer pinning in separate groups*: each pinned layer costs 1,632 MiB of **unreclaimable**
  RAM and buys async-DMA uploads for its miss bytes; but with the current binary the single
  all-or-nothing group means in-graph lookup activates only when **all 28 layers** are pinned
  (45,696 MiB) — i.e. partial pinning today cannot activate in-graph at all. Activating in-graph for
  a subset requires a code change that splits groups by pinning status (out of scope here; design
  only). The existing `borrow_create` split is VRAM-side and does not help host pinning.

## 3. Feasible whole-layer budgets and layer selection by measured miss bytes

Budgets at 1,632 MiB/layer (28 layers, 45,696 MiB total), against an 8 GiB available-RAM target:

| Pinned layers | Pinned bytes | MemAvailable needed at start (pinned + 8 GiB target + 4 GiB margin) |
|---|---|---|
| 5 | 8,160 MiB | 20,448 MiB (~20.0 GiB) |
| 10 | 16,320 MiB | 28,608 MiB (~27.9 GiB) |
| 16 (engine default budget 26.8 GiB) | 26,112 MiB | 38,400 MiB (37.5 GiB) |
| 22 (max today at 48,575 MiB available) | 35,904 MiB | 48,192 MiB (~47.1 GiB) |
| 28 (full) | 45,696 MiB | 57,984 MiB (~56.6 GiB) with margin; the brief's drop-based estimate is **56,676 MiB** without the extra 4 GiB margin (section 5) |

**Layer selection by measured miss bytes**: `LLAMA_MOE_CACHE_TRACE=<path>`
(`src/llama-moe-cache.cpp:1178, :1386, :1683-1715`) writes an `MCT1` binary trace: a header with
per-group layer lists, `host_bytes`, buffer alignment and per-tensor `nb[2]`, then one record per
lookup `(il, n_used, ids[])`. The code comment states it is "for a simulator of the cache". Replaying
one auto-mode decode run through a simulator yields **per-layer selected-expert counts**; multiplying
by 3.19 MiB/expert gives per-layer miss bytes, which rank layers for pinning. Caveats: the trace
forces the host path (`in_graph = trace == nullptr && …`, `:1396`), so it measures host-path routing
— the correct baseline for sizing — and the current binary pins in layer order with no env for layer
selection, so the trace ranking is only actionable once a selection mechanism exists (patch) or when
checking whether the default order happens to cover the hot layers.

## 4. Observable counters and the RAM admission rule

**Counters that prove which path executed** (all exist in the current binary):
1. Load log: `CUDA_Host model buffer size = …` vs `CPU model buffer size = …` (pinned vs silent
   pageable fallback under `-lm none`); `pinning … in place` / `pinned X of Y MiB` (registration
   under auto); `N layers: ubatches of up to 8 tokens look up and fill the cache within the graph`
   (in-graph activation — all-or-nothing per group); `borrow_create: … moved N layers … to the
   compute buffer` (VRAM bank split).
2. `LLAMA_MOE_CACHE_STATS=1` exit lines (`log_stats`, `:2875`): hits/misses/(on CPU)/hit rate/
   uploaded MiB for `ubatch <= 8` and `ubatch > 8`, large-batch copies, direct-I/O bytes, and
   per-device compute-buffer `filled N times` (borrowed banks).
3. `LLAMA_MOE_CACHE_TRACE` file: per-layer selected ids for miss-byte attribution.
4. Driver telemetry already recorded in run3: avail before/after load, min_ram, peak VRAM; plus the
   plan's required PCIe probe ≥ 20 GB/s and CPU governor check.

**RAM admission rule (proposed; additive — never weakens the existing `NEMOCHONK_PIN_MIN_MIB=50000`
check):**
- Full `-lm none` (diagnostic only): require MemAvailable ≥ **56,676 MiB** before start. Derivation:
  the observed run3 drop was 50,037 − 1,553 = 48,484 MiB; adding the 8 GiB (8,192 MiB) everyday
  target gives 56,676 MiB. This is an estimate from one observation, not a guarantee — re-derive
  from each run's own drop and keep a watchdog that aborts the arm if MemAvailable falls below
  8 GiB during the run.
- Partial pinning (if ever approved): require MemAvailable ≥ pinned bytes + 8 GiB + 4 GiB margin at
  start; the engine's own budget (`ram_total/2 − 4 GiB`, no env override) caps pinned bytes at
  ~26.8 GiB on this 61.63 GiB box; the launcher must verify headroom because it cannot cap the
  engine budget today.
- Everyday configuration: `-lm auto` (reclaimable page cache) unless the full-pin admission rule
  passes; distinguish clearly between a **diagnostic full-pin run** (approved GPU window, watchdog,
  isolated) and the **everyday serving config** (auto, router-safe).

## 5. The one recommended next experiment

**Arm T — trace + stats measurement on the existing auto configuration (no code change, no
registration, no RAM risk):**

Run the existing `build/bin/llama-server` binary once with the run3 `chonk_cpushare25_ub4096`
workload shape (`-lm auto`, `-c 6144 -b 4096 -ub 4096`, cache 4608 MiB, cpu-share 0.25, same
template/greedy IDs) plus `LLAMA_MOE_CACHE_TRACE=<path>` and `LLAMA_MOE_CACHE_STATS=1`, inside the
plan's first-window preflight (GPU lock, router state, governor, RAM, swap, disk; PCIe probe ≥ 20
GB/s; control–candidate–control).

- **Expected memory trade-off**: none beyond the auto footprint (run3 auto arms kept min_ram =
  47,721-48,718 MiB available); the trace file is small (per-lookup id lists). Safe under the
  current RAM pressure.
- **Expected performance trade-off**: none intended — it is the measurement baseline; the trace
  forces the host path, so its speed is not comparable to in-graph arms (do not substitute it for a
  skipped pinned arm, per the plan).
- **What it proves / produces**: (a) per-layer miss bytes via the MCT1 replay → the layer ranking
  any whole-layer pinning budget needs (section 3); (b) the auto-baseline counters
  (hits/misses/uploaded MiB per ubatch class) that every pinned arm must be compared against;
  (c) whether the default pin order (layer 0..27) would cover the hot layers — if miss bytes
  concentrate in late layers, the engine's budget-order pinning wastes most of its budget, which
  argues for the group-split/selection patch over the env-var diagnostic.
- **Counters that prove the intended path executed**: the trace file exists and parses (MCT1 magic,
  header layer count = 28); the stats exit lines appear; the log shows `direct I/O off/on` and no
  `look up and fill` line (confirming the host path was measured, not the in-graph path).

**Why not the alternatives right now:** the full `-lm none` repeat needs ≥ 56,676 MiB available
(currently 48,575 MiB — fails its own admission rule); a `GGML_CUDA_REGISTER_HOST=1` diagnostic arm
would test partial pinning with zero code change but is excluded by this audit's "do not force
registration on this host" constraint and by the engine budget's missing env cap (it would pin up to
~26.8 GiB with no launcher-side cap); a group-split patch needs a build, which is not authorized in
this wave. Arm T is the smallest step that is fully compliant, immediately runnable in the next
approved GPU window, and unblocks every later pinning decision with measured per-layer miss bytes.
If the supervisor reads "do not force registration" as permitting a single explicitly-approved
diagnostic process, the natural follow-up after Arm T is the registration diagnostic arm under the
section-4 admission rule — but that needs explicit approval, not this audit.

## 6. Uncertainties

- Whether `cudaHostRegister` accepts the non-page-aligned per-tensor ranges `pin()` passes, or
  rounds them (no log evidence either way; registration never ran on this host).
- The 56,676 MiB full-pin admission figure is a one-observation estimate (brief's own caveat);
  re-derive from each run's measured drop.
- The 61% launcher comment's origin is inferred (budget formula match at 60.1%); no document
  records where the number came from.
- Per-layer miss bytes from the trace reflect host-path routing; in-graph routing may select
  different experts (the plan notes batched scoring can bypass the small-batch graph path) — use
  real decode, not batched scoring, for the trace run.
- The borrowed-group bank behavior under partial host pinning is untested (no run exists); the
  design assumes borrow_create is independent of host pinning, which the two run3 logs support but
  do not prove for mixed configurations.
