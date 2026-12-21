> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-direct.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10: persistent pinned direct-prefill branch

Seat: `nemoprefill`  
Mode: implementation and CPU build only  
Target: measure whether chonk-style direct kernel reads from persistent pinned host memory improve Strata NemoChonk prefill.

## Authorized scope

- Create and edit only the isolated worktree `<L3MS_ROOT>-wt/nemochonk-prefill-port`.
- Create build directory `build-prefill-direct` inside that worktree and compile with the same configuration used for `build-decode-fix2`.
- Write reports and patches under `<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-direct/`.
- Do not run `strata-nemochonk`, `nc_unit_test`, any model benchmark, or any other GPU executable. The supervisor will run the GPU gates after independent review.
- Do not edit the live L3MS tree, `src-pre`, or `nemochonk-decode-port`; do not change services, router, governor, or serving configs; do not commit or push.

## Base and required reading

- Base worktree: `<L3MS_ROOT>-wt/nemochonk-decode-port`.
- Base HEAD: `545158e5bb1efe057a134a6117883744731b8b47`.
- Base tracked-diff SHA-256: `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552`.
- Preserve that worktree and all its build directories unchanged.
- Create the new detached worktree at the same HEAD, then apply the base worktree's tracked binary diff so the new tree starts exactly at fix2.
- Read `AGENTS.md` files on the path, the fix2 source, and these reviews:
  - `.local/nemochonk-recovery/performance-20261219/review/prefill-ring-static.md`
  - `.local/nemochonk-recovery/performance-20261219/review/prefill-ring-addendum.md`
  - `.local/nemochonk-recovery/performance-20261219/PLAN.md`
- Do not apply or build the recovered `nemoport2/strata-chonk-prefill.patch`; its registered PROT_READ mmap path is runtime-dead on this GPU.

## Implementation requirements

Implement the smallest default-off adaptation of revised review item R5:

1. Reuse fix2's persistent alloc-arena span copying, coverage bookkeeping, and per-layer device bases in `setup_miss_fetch_resources`. The intended controls are `NC_PIN_EXPERTS_GB=2`, `NC_PIN_MODE=alloc`, `NC_PIN_RAM_FLOOR_GB=8`, plus a new explicit direct-prefill opt-in such as `NC_PREFILL_DIRECT_PIN=1`. Document the final names.
2. Revised R5 prefers persistent `cudaMallocHost` arenas, matching chonk.cpp. Both `cudaMallocHost` and `cudaHostAlloc(Mapped|Portable)` passed the UVA correctness probe. Either switch the existing alloc mode to `cudaMallocHost` with tests updated, or add a clearly separated prefill allocator mode. Do not use `cudaHostRegister` or PROT_READ mmap registration. Explain the allocator choice in the report.
3. Copy covered raw expert rows into the persistent arena once at load. Enforce MemAvailable >= 8 GiB with the existing clamp. Fail closed with error identity on allocation failure, UVA-identity failure, invalid requested configuration, or zero usable coverage. Never silently continue with an explicitly requested direct mechanism inert.
4. In the existing `finish_moe_routed` cold-PCIe loop, for each fully arena-covered MXFP4 expert, call the existing `nc_convert_mxfp4_raw_to_ocp_gpu` with source pointers based on `m.miss_raw_w1_dev` / `m.miss_raw_w2_dev` plus the expert row offset, writing directly to the existing `d_cold_stage` destination on `copy_stream`. Do not issue the raw-byte H2D copy and do not memcpy that expert through `h_raw_stage`.
5. Uncovered experts must retain the existing bounce/conversion path. Keep the change limited to the direct source and transport; do not add a `__ldcs` variant, new kernel, CUDA graphs, decode overlap, elastic support, or other optimization in this pass.
6. Preserve stream safety: existing `ev_cold_compute` protection before destination reuse, conversion and metadata ordered on `copy_stream`, `ev_cold_copy` recorded after all writes, and the main stream waiting on that event. The persistent arena source must not be rewritten while the GPU reads it. Check and drain CUDA failures according to the fix2 fail-closed pattern.
7. Critical inertness trap: an explicit direct-prefill request must force allocation of the cold-stage path and set an appropriate `cold_min_t` even when `STRATA_PCIE_COLD_PREFILL=0`. In the current source, setting that variable to 0 otherwise leaves `enable_cold_stage` false when decode PCIe fraction is zero, so the new branch would never execute. Roll back any forced state on allocation failure and emit a loud receipt. Document the interaction with the auto probe.
8. Restrict or fail closed for unsupported multi-GPU, peer, elastic, KQUANT, non-raw-mmap, and partial-span cases. Partial budget coverage is valid only when the receipt makes covered versus fallback work unambiguous.
9. Add direct-versus-fallback expert and byte counters, covered layer count, arena bytes, allocator, UVA identity, RAM floor, and per-layer eligibility receipts. Counters must distinguish actual direct converter calls from fallback calls.
10. Add native tests for default-off inertness, direct-versus-bounce byte-exact OCP output, exact span-end and pin-limit boundaries, and fallback coverage. Add failure-injection tests where practical. Do not execute the GPU tests yourself.

## Deliverables

- Incremental source diff relative to the fix2 worktree, not merely a diff relative to upstream HEAD.
- Full tracked diff and SHA-256 hashes for both patches.
- `result.md` containing changed files, exact build command, build pass/fail, target count, new warnings, tests added but not run, final worktree/path state, and any unresolved risks.
- An estimate of coverage at a 2 GiB budget with the current span order: eligible layers, covered experts/bytes, and whether that is enough to detect a pp512 prefill difference. Flag a underpowered arm rather than hiding it.
- Build only. No GPU claim and no performance claim.
