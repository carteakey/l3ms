> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/pin-failure-followup.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Pin-failure follow-up — mech_c1 map-mode arm (NC_PIN_EXPERTS_GB=2) runtime review

Reviewer seat: senior CUDA review (read-only) · Performed 2026-12-19 · Follow-up to `static.md` / `result.md` (disp-021)
Object: candidate worktree `<L3MS_ROOT>-wt/nemochonk-decode-port` (binary sha256 `84981ec6…`, uncommitted candidate diff vs HEAD `545158e`) + original patch `nemopin/strata-decode-prefetch.patch`
Evidence: `runs/20261219-184337/mech_c1/{mech_c1.log,driver.log,arm.json}`, `mech_a1/{mech_a1.log,arm.json}`, `ABORTED.json`, kernel journal (read-only `journalctl -k`), `/proc/driver/nvidia/version`, `uname -r`, local CUDA header `/opt/cuda/include/cuda_runtime_api.h`
Constraints honored: read-only. No builds, no GPU jobs, no source edits, no service/governor changes, no commits, no worker dispatch. Citation convention: `E:L` = candidate `engine/src/nemochonk/nc_engine.cu`, `H:L` = `nc_http_server.hpp`, `K:L` = `nc_kernels.cu`.

---

## 1. What the receipts prove (facts, not hypotheses)

| # | Fact | Source |
|---|---|---|
| 1 | mech_c1 = mech_a1 **plus exactly one change**: `NC_PIN_EXPERTS_GB=2`. Same binary (`84981ec6…`), same remaining env, same profile sha. | `mech_c1/arm.json` vs `mech_a1/arm.json` |
| 2 | mech_a1 (no pin) served 19+ requests, correctness 7/7, median 53.84 t/s. The candidate binary is healthy without pinning. | `mech_a1/mech_a1.log`, `ABORTED.json` |
| 3 | In mech_c1 the **first** `cudaHostRegister` attempt failed: `failed at 0x7f2d92007000 (855650304 bytes)`, then `pinned=0.00 GiB in 0 range(s); 0/28 MoE layer(s) eligible`. | `mech_c1/mech_c1.log` |
| 4 | The kernel journal line matches the userspace failure **exactly**: `Cannot map memory with base addr 0x7f2d92007000 and size of 0x33003 pages` — 0x33003 = 208,899 pages × 4096 B = 855,650,304 B, same address, same second (18:52:46). The refusal came from the NVIDIA kernel driver's map/pin path, not from userspace validation. | `journalctl -k` |
| 5 | The engine **continued loading** after the failure (`Loaded in 5.32s`, VRAM experts placed, HTTP listener started) and the **first HTTP request returned 500**. | `mech_c1/mech_c1.log`, `mech_c1/driver.log` |
| 6 | No CUDA error string or numeric code was printed anywhere; the harness did not record the 500 response body. The exact `cudaError_t` is **not in any receipt**. | `mech_c1.log`, `driver.log`, `H:894-953` |
| 7 | Environment: kernel `7.3.9-1-cachyos`, **NVIDIA Open Kernel Module 620.85.02**; model shards are `PROT_READ, MAP_SHARED` mmaps of ext4 files on local NVMe (`<MEDIA_ROOT>`); MemAvailable ≈ 49.5 GiB before/after the arm. | `/proc/driver/nvidia/version`, `uname -r`, `E:920`, `df -T`, `arm.json` |
| 8 | The failed range ≈ **one layer's w-span plus page padding**: 1,671,168 B/expert × 512 = 855,638,016 B; +3 pages (padding/rounding) = 855,650,304 B. It was the first range in address order; the 2 GiB budget was not yet binding. | arithmetic on `mech_c1.log` + `E:2726-2766` |

**Static-review correction:** `static.md` Q5 called the map-mode registration failure "fail-closed (break + loud receipt)". Runtime disproves this: the `break` exits the registration loop but `setup_miss_fetch_resources` then falls through to `return true` (E:2936), load continues, and the process goes on to serve — with a poisoned CUDA thread state (§4). The fail-closed **hook exists** (`if (!setup_miss_fetch_resources(...)) return false;` at E:5441-5443) but the registration-failure path never uses it.

## 2. Defect chain in the candidate (all confirmed in source)

1. **Fail-open on requested-pin failure** — E:2768-2773: on `cudaHostRegister != cudaSuccess` it prints a receipt without the error string and `break`s; setup returns `true` (E:2936). Same pattern in alloc mode: `cudaHostAlloc` failure (E:2824-2825) and `cudaHostGetDevicePointer` failure (E:2820-2821) print "staying on the CPU miss path" and continue.
2. **No error identity** — none of the wave-9 failure receipts print `cudaGetErrorString` / the numeric code, so the driver's refusal reason is unrecoverable from logs (fact 6).
3. **No last-error drain** — the code checks `cudaHostRegister`'s **return value** but never clears the calling thread's CUDA last-error. Per documented CUDA semantics, a failed runtime call leaves the per-thread last-error set until `cudaGetLastError()` reads it; successful calls in between do not clear it.
4. **Serving with zero eligibility** — when pinning was requested and 0/28 layers became eligible, load still succeeds and the HTTP listener starts; an arm whose mechanism is silently inert is indistinguishable from a working arm except by reading receipts.
5. **Receipt gap in the harness** — `steady.py post()` raises on HTTP 500 without recording the response body, and the prefill 500 paths in `H:894-953` do not log `err` to stderr. This is why fact 6 holds and why this failure cost a full arm to diagnose.

## 3. Likely cause of the `cudaHostRegister` failure — assessment

**Not provable from current receipts:** the exact `cudaError_t` code (never printed). No error code is asserted anywhere below.

**Ruled out by evidence:** page alignment and zero size (satisfied by construction, E:2752-2766; base is page-aligned, size is a page multiple); RAM pressure (≈49.5 GiB available vs an 816 MiB request, fact 7); budget clamping (first range 816 MiB < 2 GiB, fact 8); double registration inside this process (the binary is a single translation unit — `build-decode/CMakeFiles/strata-nemochonk.dir/` contains only `nc_main.cpp.o` — and the only `cudaHostRegister` call site in it is the wave-9 one at E:2768; `cudaHostAlloc` buffers cannot overlap the shard VMA).

**Leading hypothesis (code + documentation supported, not proven):** the registered memory is `PROT_READ` (`E:920`) and the registration flags are only `cudaHostRegisterMapped | cudaHostRegisterPortable` (E:2768-2769) — **`cudaHostRegisterReadOnly` is not passed**. The local CUDA header documents (`cuda_runtime_api.h:5115-5120`): *"On platforms without `cudaDevAttrPageableMemoryAccessUsesHostPageTables`, this flag is required in order to register memory mapped to the CPU as read-only."* That attribute is a unified-memory datacenter-platform feature; an RTX 4070 (sm_89, PCIe) on the **open** kernel module 620.85.02 almost certainly lacks it, in which case registering these read-only shard pages without the flag is exactly the documented failure case, and the kernel journal line (fact 4) is the driver's map path refusing the range. A secondary possibility is an open-module version-specific defect in the user-page pin path on file-backed `MAP_SHARED` pages (this driver family has a known issue class there, e.g. NVIDIA/open-gpu-kernel-modules#732 — different backing type, cited only as evidence the path is version-fragile). **Discriminating receipts required:** the printed `cudaGetErrorString`, plus a one-line device-attribute probe (`cudaDevAttrPageableMemoryAccessUsesHostPageTables`, `cudaDevAttrHostRegisterReadOnlySupported`) during the next GPU window. Note the trap documented in the same header comment: passing `cudaHostRegisterReadOnly` on a device lacking `cudaDevAttrHostRegisterReadOnlySupported` errors with `cudaErrorNotSupported` — so the flag must be gated on the attribute query, not added blindly.

## 4. Likely cause of the first-request HTTP 500 — assessment

**Leading hypothesis (mechanism visible in source, consistent with all receipts):** the stale per-thread CUDA last-error left by the failed `cudaHostRegister` (defect 3) surfaces at the first `cudaGetLastError()` executed on the main thread after setup. Load and the HTTP accept loop are single-threaded (`H:713-720`, no worker threads), and the only `cudaGetLastError` sites in this binary are at E:796, 1200, 4274, 4324, 4425/4429, 4623, **5917**, 6388 — all of the pre-5917 ones execute **before** setup (VRAM_TRIM, PCIe probe, P2P) or are not executed in this configuration (graph capture off, MTP=0). The first one reached in the request path is `E:5917` inside `NcEngine::forward_input_impl` (E:5875, behind `forward_tokens` E:5760): after the `nc_embed_to_wide_streams` launch it reads `cudaGetLastError()` and, on any non-success, sets `err = "CUDA launch error: " + cudaGetErrorString(ke)` and returns false (E:5915-5926) → the HTTP layer sends 500 with that body (`H:894-953`). This explains every observation: load succeeded (load-path checks are return-code based, `NC_CUDA_CHECK` E:72-80), the **first** request failed (first launch-check in the request path), mech_a1 was healthy (no failed registration, no stale error), and `NC_DECODE_GPU_MISS_OVERLAP=0` was irrelevant (the failure is not in the miss-fetch path at all).

**Alternative not excluded:** a genuine context-level after-effect of the driver-level map refusal (the open module emitted a kernel-space map failure, fact 4). Both alternatives share the same fixes (§7) and the same missing receipt (the error string). **Do not quote a root cause for the 500 until the 500 body or a stderr error-string receipt exists.**

## 5. Is `NC_PIN_MODE=alloc` + `NC_PIN_RAM_FLOOR_GB=8` a sound minimal alternative?

**Yes — conditionally.** Assessment:

- **Avoids the failing path entirely.** Alloc mode never calls `cudaHostRegister` on foreign VMAs; `cudaHostAlloc` memory is driver-allocated pinned memory (E:2796), so the open-module user-page pin refusal (fact 4) does not apply. It also sidesteps map mode's non-reclaimable-file-page interaction with the base env's `NC_EVICT_DENSE_CACHE=1`.
- **The RAM floor logic is sound** (E:2786-2795): `want` is clamped to `MemAvailable − floor`, page-rounded, with a loud clamp receipt. On this box (≈49.5 GiB available) a 2 GiB budget with an 8 GiB floor does not clamp; post-copy MemAvailable ≈ 47.5 GiB, far above the floor. The floor is evaluated once at setup — acceptable for a bench arm, noted for long runs.
- **Cost vs map mode:** alloc mode **copies** the rows (budget GB of extra host RAM + a one-time memcpy at load, well under a second at 2 GiB) instead of pinning in place. Eligibility granularity is unchanged (full-span copy required, E:2863-2866): 2 GiB → layer 0's w1+w2 (≈1.59 GiB) fits, the next span is partial → **1/28 eligible**, same expectation as map mode.
- **UVA identity is checked** (`dev == buf`, E:2801) — required for the fetch kernel's bounds math; holds on UVA platforms.
- **Condition:** alloc mode's own failure paths are **equally fail-open today** (defect 1: E:2820-2825) and a failed `cudaHostAlloc` leaves the same stale last-error (defect 3) → same 500 poisoning. Alloc mode is only sound **after** the §7 fixes land; with them, an alloc failure becomes a clean load abort with a printed error string.

## 6. Recommended minimal source changes (fail-closed; exact locations in the candidate)

1. **Print the error identity and abort on requested-pin registration failure** — E:2768-2773:
```cpp
const cudaError_t reg_err = cudaHostRegister((void*)lo, (size_t)(reg_hi - lo),
                                             cudaHostRegisterMapped | cudaHostRegisterPortable);
if (reg_err != cudaSuccess) {
    std::fprintf(stderr, "[nc] pin_experts: cudaHostRegister failed at %p (%llu bytes): %s (%d)\n",
                 (void*)lo, (unsigned long long)(reg_hi - lo),
                 cudaGetErrorString(reg_err), (int)reg_err);
    (void) cudaGetLastError();   // drain the thread last-error (defect 3)
    err = std::string("pin_experts: cudaHostRegister failed: ") + cudaGetErrorString(reg_err);
    return false;                // fail closed: pinning was explicitly requested
}
```
Budget exhaustion never produces an error return, so "any error ⇒ abort" is unambiguous and preserves partial-coverage-by-budget as a separate, non-error path.
2. **Same treatment in alloc mode** — E:2796 (`cudaHostAlloc`), E:2801/E:2820 (`cudaHostGetDevicePointer`): print `cudaGetErrorString`, drain last-error, `return false` with `err`.
3. **Zero-eligibility guard** — before `return true` at E:2936: if `decode_miss_overlap` was requested and `eligible_layers == 0`, set `err` and `return false` (the requested mechanism would be silently inert); if `pin_experts_gb > 0` and `pinned_bytes == 0`, likewise abort (covers the floor-clamped-to-zero case).
4. **Make the 500 self-diagnosing** — `H:894-953`: add one `std::fprintf(stderr, "[nc-http] request failed: %s\n", err.c_str());` before each 500 send (or a single helper), so engine logs carry the cause.
5. **Harness receipt** — `harness/sweep/steady.py post()`: catch `HTTPError`, record `e.code` + `e.read()` body into `driver.log`/`ledger.jsonl`.
6. **Map-mode viability (only after the attribute probe receipt exists):** gate `cudaHostRegisterReadOnly` on `cudaDevAttrHostRegisterReadOnlySupported` and require it when the mapping is `PROT_READ` and the platform lacks `cudaDevAttrPageableMemoryAccessUsesHostPageTables` (per the header doc cited in §3). Do not add the flag unconditionally.
7. **Carry forward the still-valid static-review hardening:** clamp `atof` env values before double→u64 conversion; explicit `gpus.size() == 1` in `miss_overlap_layer` (E:888-893); clear `miss_fetch_armed` on forward-error paths.

## 7. Required receipts/tests before any re-arm

1. New failure receipts include `cudaGetErrorString` + numeric code for every wave-9 CUDA call (map and alloc modes).
2. Device-attribute probe on GPU 0: `cudaDevAttrPageableMemoryAccessUsesHostPageTables`, `cudaDevAttrHostRegisterReadOnlySupported` (decides map-mode viability; run in the next GPU window).
3. Load receipt `mode=… pinned=… in N range(s); X/28 eligible` with X matching the budget expectation (2 GiB → 1 layer), plus MemAvailable **before setup / after setup / after first decode** (arm.json currently records only before/after the whole arm).
4. First request succeeds (no 500); correctness 7/7 exact vs the paired control; HTTP error bodies recorded by the harness.
5. Default-off parity re-run on the **patched** binary (all wave-9 flags unset → identical receipts/behavior to control binary `035dbdf0…`), then a fresh arm A control on the patched binary.
6. Arm ladder on the patched binary, one change at a time: C−A isolates pinning (alloc mode, overlap off); B−C isolates the overlap fetch (alloc pin + `NC_DECODE_GPU_MISS_OVERLAP=1`, `MISS_MAX=1..3`). Never report B−A.
7. Failure-injection test: forced registration/alloc failure ⇒ load aborts nonzero with a clear `err`, and no HTTP listener starts.
8. Unit test: extend `test_gpu_raw_convert_matches_host` (`nc_unit_test.cpp:3150`) to the fetch kernel — fetched transient-slot bytes must equal the load-time conversion for the same expert, in both pin modes; plus `gpu_miss_fetches > 0` only on eligible layers and a corresponding `cpu_expert_misses` drop in arm B.

## 8. Explicitly not proven

- The exact `cudaError_t` behind the registration refusal (no receipt prints it).
- That the 500 body was `CUDA launch error: …` from the stale last-error (leading hypothesis, §4) rather than a context-level after-effect.
- That `cudaHostRegisterReadOnly` would succeed on this device (attribute probe pending; the flag itself can error with `cudaErrorNotSupported`).
- Any performance delta: mech_c1 produced no timing data; mech_a1/cand_off/ref rows are controls, not mechanism evidence.
