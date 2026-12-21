> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-pin-fix.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Fix assignment — NemoChonk pin failure and miss-counter receipts

## Authority and constraints

- Work only in `<L3MS_ROOT>-wt/nemochonk-decode-port` and the evidence directory `<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/`.
- Preserve the existing OMNI-V4 + decode-prefetch diff. Do not touch the live repo, serving configs, router, governor, other worktrees, or commits. No push.
- Do not run the engine, model, HTTP server, or any GPU executable. The supervisor runs all GPU tests. CPU configure/build is allowed only when dispatched after the current GPU gate ends.
- Read `review/pin-failure-followup.md`, `review/static.md`, `runs/20261219-184337/mech_c1/`, and `runs/20261219-185349/README.md` first.

## Required engine changes

1. **Fail closed on every requested pin/alloc failure.** Capture the numeric `cudaError_t`, print `cudaGetErrorString(error)` and the code, drain the thread last-error with `cudaGetLastError()`, set `err`, and return false. Cover map `cudaHostRegister`, alloc `cudaHostAlloc`, `cudaHostGetDevicePointer`, and related wave-9 setup calls. Do not continue with a poisoned CUDA error state.
2. **Reject silently inert setups.** Before setup returns true, abort with a clear `err` if pinning was requested but zero bytes were pinned, if no full layer is eligible, or if overlap was requested with zero eligible layers. Budget-limited partial coverage must be distinguished from a CUDA error.
3. **Make HTTP 500 self-diagnosing.** Log the request error to stderr before each 500 response in `nc_http_server.hpp`. Keep normal responses unchanged.
4. **Add opt-in counter receipts.** When `NC_HTTP_MISS_STATS=1`, emit one parseable line after each HTTP request, for example:
   `[nc-miss-stats] lookups=N vram_hits=N peer_hits=N cpu_misses=N gpu_fetches=N promotions=N`
   Use the existing `NcStats` fields. When the env is absent, output and behavior must remain byte-identical to the current candidate. This is for mechanism arms only; do not enable it by default.
5. **Add a device-attribute receipt when pin setup is requested.** Query and print `cudaDevAttrPageableMemoryAccessUsesHostPageTables` and `cudaDevAttrHostRegisterReadOnlySupported` with their numeric results and any error string. Do not add `cudaHostRegisterReadOnly` yet; the supervisor will decide from the probe. Map mode may now fail cleanly with the printed error; alloc mode must remain usable.
6. Carry forward the small static-review hardening only where it is low risk: explicit single-GPU check for overlap, sane env-value clamps, and clearing `miss_fetch_armed` on forward-error paths. Do not refactor unrelated engine code.

## Tests and build evidence

- Add focused CPU/GPU unit coverage where practical for the new guards and fetch-byte equivalence. Do not claim GPU tests ran; the supervisor runs them.
- Preserve the old binary. Configure a **new** build directory `build-decode-fix1` with the same Release sm_89 CUDA settings as `receipts/nemopin-build/result.md`; do not overwrite `build-decode`.
- Build `strata-nemochonk` and `nc_unit_test` with Ninja. Save the complete log, binary SHA-256 values, source diff SHA-256, a standalone post-fix patch, and `git status` under `receipts/nemo-pin-fix1/`.
- Verify default-off source paths are unchanged except for inert error/counter branches. Report exactly what was and was not run.

## Acceptance for the supervisor

- New binary builds without new warnings.
- Native tests pass under the GPU lock, including fetch conversion byte parity if added.
- Default-off teacher-forced parity is rerun on the new binary.
- Forced map/alloc failure aborts load nonzero, prints the error identity, and never starts an HTTP listener.
- Mechanism A/C/B arms emit counter lines only when `NC_HTTP_MISS_STATS=1`; C−A and B−C are measured again with fresh controls.
- Independent review approves the new diff before any promotion discussion.
