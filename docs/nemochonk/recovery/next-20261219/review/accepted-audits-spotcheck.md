> Sanitized archive of `.local/nemochonk-recovery/next-20261219/review/accepted-audits-spotcheck.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Independent spot-check of the accepted Wave 1 audits

Status: pass, with one logging clarification for `nemopin`.
Scope: read-only source, commit-diff, and existing-log checks. No build, GPU job, model launch, or serving change ran.

## `nemopin`: pinning and in-graph cache audit

Confirmed against `vendor/llama.cpp-chonk` at `e5d71b5898c758d9eb3f5a1ab464c41848afb9e7`:

- Linux host registration defaults off. `ggml/src/ggml-cuda/ggml-cuda.cu:188-196` sets `def = 0` outside Windows, and `ggml_backend_cuda_register_host_buffer` returns `false` when disabled at `:3334-3337`.
- The mmap pin path only runs for `LLAMA_LOAD_MODE_AUTO`, unless `--no-host` is set. `src/llama-moe-cache.cpp:905-910` returns zero otherwise.
- `LLAMA_NEMOCHONK_MOE_PREFETCH` is opt-in. `src/llama-moe-cache.cpp:1090-1095` requires the environment variable to equal `1`.
- `LLAMA_MOE_CACHE_IN_GRAPH` defaults on, but that does not make every group eligible. See `src/llama-moe-cache.cpp:1393-1397`, `:1638-1645`, and `:2100-2140`.
- Group formation combines layers only when device, tensor layout, and scale rows match. `src/llama-moe-cache.cpp:1300-1321` appends every matching layer to the same group.
- In-graph eligibility checks every expert in the group. An expert must use the device host buffer type or be explicitly pinned, and the fill operation must be supported. One ineligible expert rejects the whole group.
- Existing run3 logs support the auto-versus-pinned distinction. The auto arm has zero `look up and fill` and zero `pinning ... in place` lines. The pinned arm logs `CUDA_Host model buffer size = 46512.00 MiB` and in-graph lookup messages.

Logging clarification:

- The pinned log first reports 28 layers with in-graph lookup, then reports that `borrow_create` moved 9 layers to the compute buffer and initialized in-graph lookup for those 9.
- `borrow_create` erases the moved layers from the source group at `src/llama-moe-cache.cpp:2710-2713`. The final arrangement is therefore 19 source-group layers plus 9 borrowed-group layers, not 28 followed by only 9 active layers.
- The source group keeps its already initialized device state; the borrowed group receives its own state at `:2737-2747`.
- Future benchmark arms should record final per-group membership explicitly. The current two log lines alone do not print the final 19-layer source-group size.

The audit's central conclusion stands: partial pinning cannot activate in-graph lookup for only part of the current all-layer group without a group-split change.

## `nemoadastrata`: upstream overlap audit

Confirmed against the bare upstream repository and `vendor/strata-nemochonk-ab/src-pre`:

- Defer `f44ec65` for the current pure-MXFP4 model. Its new grouped tensor-core path is gated by `m.is_kquant` and `nc_kquant_grouped_tc_supported`. The existing MXFP4 path already selects up to 64-token groups when shape and SM conditions pass.
- The local loader sets `m.is_kquant = false` when both routed expert matrices are `MXFP4_BLK`. The local decode planner already has the 64-token MXFP4 group path.
- Do not directly port upstream commit `655888e` as a raw-mmap pinning solution. Its registration loop skips layers with no `host_arena` or zero `host_arena_bytes`.
- The local raw-mmap implementation explicitly leaves `host_arena` empty and points CPU-resident experts into the read-only GGUF mmap. A direct port can therefore pin zero bytes or recreate a second host arena instead of pinning the bytes actually used.

## Remaining verification limit

These checks validate the audits' source-level conclusions. They do not prove runtime coverage for the recovered Strata prefetch patch, and they do not replace the Wave 3 paired GPU measurements.
