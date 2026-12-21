> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-probe.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10: bounded direct-converter bandwidth and parity probe

Seat: `nemoprefill-probe`  
Mode: implementation and CPU build only  
Decision gate: determine whether direct kernel reads from persistent pinned host memory are competitive with the existing bounce path before any full-model prefill bracket.

## Why this probe comes first

The independent design review at `review/prefill-direct-design.md` found that a 2 GiB layer-ordered arena covers only 1/28 MoE layers (~3.6% of expert bytes), too little for an end-to-end pp512 measurement. The central unknown is direct-read bandwidth for the actual MXFP4 converter access pattern. The earlier 4 KiB UVA probe proved correctness only.

## Authorized scope

- Create and edit only `<L3MS_ROOT>-wt/nemochonk-prefill-probe` and `<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-probe/`.
- Start from the same fix2 base as `nemochonk-decode-port`: HEAD `545158e5bb1efe057a134a6117883744731b8b47`, tracked-diff SHA `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552`. Create a detached worktree and apply the fix2 tracked diff without changing the base worktree.
- Add a standalone probe target/source and build in `build-prefill-probe`. Do not change engine serving behavior.
- Do not run the probe, `nc_unit_test`, `strata-nemochonk`, any model, or any GPU executable. The supervisor will execute the reviewed binary under the GPU lock.
- Do not edit other worktrees, live configs, services, router, or governor; do not commit or push.

## Required probe behavior

1. Use the exact existing `nc_convert_mxfp4_raw_to_ocp_gpu` implementation from fix2, not a rewritten or simplified kernel. Record source and binary SHA-256 hashes. Reuse the real engine geometry: 28 MoE layers, 512 experts/layer, L=768, I=4096, raw w1 and w2 each 1,671,168 bytes/expert, raw pair and OCP output each 3,342,336 bytes/expert.
2. Use `cudaHostAlloc(Mapped|Portable)` for the persistent pinned arena, matching fix2 and the design review. Assert UVA identity fail-closed and record allocator, device, driver, arena bytes, and MemAvailable before/after.
3. Compare interleaved paired paths on the same stream and destination layout:
   - **Direct:** converter reads raw w1/w2 directly from pinned arena host addresses and writes OCP to device memory; no raw H2D and no per-expert host staging memcpy.
   - **Bounce:** reproduce the existing `upload_expert_raw_async` steady-state path: source-to-pinned-staging host memcpy, raw H2D `cudaMemcpyAsync`, then converter from device raw memory to the same OCP layout.
   - Record component timings where practical (host memcpy, H2D, conversion) so a full-path result can be explained.
4. Match the existing cold-loop call pattern: one converter launch per expert on `copy_stream`, existing destination/event reuse discipline, not one artificially fused giant kernel. Use warmup plus at least six interleaved direct/bounce pairs. Report median, spread, and per-pair deltas, not only a single best run.
5. Sweep bounded arena/work sizes 4 MiB, 64 MiB, 256 MiB, and 1 GiB if runtime remains safely bounded. Use real model raw expert bytes where practical; if deterministic synthetic bytes are used, state that limitation explicitly. Access sizes and launch geometry must match the real model either way.
6. Require byte-exact OCP parity between direct and bounce for every tested expert or a documented exhaustive small-size set plus boundary cases. Test exact span-end and non-multiple-of-ring sizes. Any mismatch invalidates the performance result.
7. Emit machine-readable JSON receipts with per-size iterations, pair deltas, median/spread, raw-byte and effective full-path throughput, parity result, UVA result, source/binary hashes, and RAM receipts. Also print a concise human-readable summary.
8. Keep the probe default-safe: no service listener, no model load, no large allocation beyond the selected bounded size, and a MemAvailable floor of 8 GiB. Fail closed on CUDA/allocation/UVA/parity errors with error identity.

## Acceptance criteria for the supervisor (do not tune the probe to force a pass)

- Direct must beat the bounce full-path median against fresh interleaved pairs, with byte-exact parity and no RAM/CUDA errors. A tie or regression means no full-model investment yet.
- Report direct raw-read bandwidth separately; do not compare it naively to the old `cudaMemcpyAsync` 25 GB/s probe as if they were the same measurement.
- A surprising win must be repeated in a fresh process before any larger arena or pp512 bracket is designed.

## Deliverables

- Probe source and minimal build-system diff relative to fix2.
- `result.md` with exact build command, pass/fail, warnings, source/binary hashes, tests built but not run, and the exact supervisor command planned for the GPU window.
- JSON schema/example with synthetic or compile-time-only values clearly labeled; do not fabricate runtime numbers.
- Expected runtime and a stop rule for an overlong probe.
