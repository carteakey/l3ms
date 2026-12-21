> Sanitized archive of `.local/nemochonk-recovery/nemoadastrata/wave9-findings-blocker.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 9 (task-008) — findings: premise is incorrect, blocked on an architectural decision

Seat: nemoadastrata. Base: detached worktree `<L3MS_ROOT>-wt/nemoadastrata` @ `688ffeeb1e59f4b9384ce4da4990ab38bde4f75e` (`nemochonk-engine` tip). Reference: `vendor/strata-nemochonk-ab/src-pre` @ `545158e`. Live checkouts (`vendor/polystrata-lean`, `vendor/adastrata-nc`, main l3ms) untouched. No build run (forbidden this window). **All findings below are unconfirmed static analysis.**

## Verdict
The task premise — "add `sk_codecs_base.cpp` + `sk_codecs_avx2.cpp` + minimal headers + CMake rules and `strata-nemochonk` builds" — is **incorrect**. The vendored engine was only ever built *standalone against the full upstream Strata tree* (per its own README). Inside adastrata it depends on a **newer upstream Strata core generation** across **three shared core headers**, not two missing TUs.

## Evidence
The engine consumes exactly three core `strata/...` headers; **all three differ** between the worktree (PolyStrata base) and src-pre (newer upstream):

| header | worktree | src-pre |
|---|---|---|
| `engine/include/strata/quant/sk_codecs.hpp` | 71 lines | 153 lines |
| `engine/include/strata/spec/suffix_drafter.hpp` | 59 lines | 204 lines |
| `engine/include/strata/kernels/dp4a.hpp` | 55 lines | 43 lines |

Plus implementations: `sk_codecs.cpp` (602 → 1195 lines), `suffix_drafter.cpp` (98 → 2442 lines).

Two independent proofs the worktree's own core cannot satisfy the vendored engine:
1. `nc_engine.cu` (identical to src-pre except the GDP_WY hunks) calls `suffix_drafter->configure_from_env()` (line 4948) and `->observe(...)` (line 5758). The worktree's 59-line `SuffixDrafter` has **neither** method; src-pre's has both (hpp lines 129, 137).
2. `nc_sk_dispatch.cpp` (identical to src-pre) `#include "sk_tiers.hpp"` (**missing** in the worktree) and calls tiered symbols `strata::quant::sk::base::*` / `::avx2::*`. The worktree's `sk_codecs.cpp` is the old monolithic generation with no `STRATA_SK_TIER_NS` mechanism, so it provides no tiered symbols.

## The one sync the task named is real but small
`nc_engine.cu` differs from src-pre by only ~28 lines: the `STRATA_NC_GDP_WY_MIN_T` feature (`nc_gdp_wy_min_t()` + `use_wy` change + a log line). `NC_CPU_THREADS_PREFILL` is **already present** in the worktree (3 occurrences on each side). This sync is confined to the nemochoink dir and is safe.

## Blast radius of "just sync the core files" (option A)
Two of the three divergent headers are load-bearing for the engines that must keep building:
- `suffix_drafter` — used by the main `strata` engine (`program/generate.cpp`), `strata-poly` (`poly/main.cpp`), `cpu.cmake`, `draft_source.hpp`, tests.
- `dp4a.hpp` — used by `strata_gpu_engine.cmake`, `strata_poly.cmake`, `cuda.cmake`, `hip_backend.cmake`, and core headers (`expert_nibble.hpp`, `volta_forever.hpp`, `intrinsics.hpp`, `dense_i8_tc.hpp`, `hip_unsloth_dp4a.hpp`).
- `sk_codecs` — used only by `hy4flash` (`STRATA_BUILD_HY4=OFF` by default) and nemochoink; hy4flash needs only 5 symbols, all present in the new header. Lower risk.

Byte/LOC cost of forking core to src-pre's generation:

| file | worktree | src-pre |
|---|---|---|
| `sk_codecs.hpp` | 2,793 B / 71 | 6,112 B / 153 |
| `sk_codecs.cpp` | 24,036 B / 602 | 53,448 B / 1195 |
| `sk_tiers.hpp` | — | 3,382 B / 35 (new) |
| `sk_codecs_base.cpp` | — | 209 B / 4 (new) |
| `x86/sk_codecs_avx2.cpp` | — | 305 B / 5 (new) |
| `suffix_drafter.hpp` | 2,557 B / 59 | 12,127 B / 204 |
| `suffix_drafter.cpp` | 3,512 B / 98 | 97,919 B / 2442 (28x) |
| `dp4a.hpp` | 3,155 B / 55 | 2,156 B / 43 |
| `nc_engine.cu` | 320,969 B / 5878 | 322,305 B / 5900 |

That is a ~140 KB fork of core files shared with `strata`/`strata-poly`, including a 28x expansion of `suffix_drafter.cpp`. It violates the zero-byte upstream-core rule and would very likely break `strata`/`strata-poly`, which are built against the older APIs. The engine's own README warns against exactly this: *"vendoring them would fork the quant layer, which this repo exists to avoid."*

## Options
- **A) Fork core** to src-pre's generation (the 9 files above). Fast to produce but breaks the zero-byte rule and likely `strata`/`strata-poly`. Not recommended; needs explicit sign-off.
- **B) Port the nemochoink engine onto the PolyStrata base's existing core APIs** — rewrite `nc_sk_dispatch.cpp` onto the PolyStrata quant layer and adapt `nc_engine.cu`'s `SuffixDrafter` (`configure_from_env`/`observe`) and `dp4a` usage to the older core APIs. Preserves zero-byte core; confined to the `engine/src/nemochonk/` dir (the allowed exception). This is the README's stated preferred approach, but it is a substantial port and cannot be verified without a build.
- **C) Defer** the in-tree build; keep building standalone against the Strata tree as today.

## What I did not do
- No patch produced: any patch either forks shared core (breaking `strata`/`strata-poly`) or is a large port I cannot verify this window. Producing one now would be misleading.
- No compile (forbidden this window). No GPU, commit, push, or serving change.

## Current gating (engine/CMakeLists.txt:933-945)
`STRATA_BUILD_NEMOCHONK` is OFF by default; when ON it checks `EXISTS src/quant/sk_codecs_base.cpp` and either `add_subdirectory(src/nemochonk)` or prints the "vendored sources present but not buildable in this tree" skip.

Blocked on a supervisor ruling: A, B, or C.
