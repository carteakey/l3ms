> Sanitized archive of `.local/nemochonk-recovery/tasks/task-008.spec.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Seat nemoadastrata, wave 9: Make carteakey/adastrata self-building for strata-nemochonk (CPU-only, NO GPU)

Repo: `<L3MS_ROOT>`, local `adastrata` checkout at `<L3MS_ROOT>/vendor/polystrata-lean`.
NEVER edit `vendor/polystrata-lean` on its active checked-out branch in place (create a separate scratch worktree or copy under `/tmp/<WORK_DIR>/wave9/adastrata-work`), NEVER push, and NEVER run anything on the GPU.

## Context
- `carteakey/adastrata` (`vendor/polystrata-lean`, unified lean Ada `sm_89` repo) already has branch `nemochonk-engine` (`688ffeeb1`) with 23 files under `engine/src/nemochonk/`, PLUS `polystrata-lean` branch building `strata` (Qwen3.8) and `strata-poly` (Inkling 2 Mini).
- However, `STRATA_BUILD_NEMOCHONK` currently skips because `engine/src/nemochonk` needs `sk_codecs_base.cpp` + `sk_codecs_avx2.cpp` (and any minimal header deps) from upstream Strata (`vendor/strata-nemochonk-ab/src-pre`), which the PolyStrata base doesn't carry.
- Policy (`AGENTS.md`): **adastrata Anti-Bloat Policy** — keep Metal/SYCL/web/unrelated architectures out; bring ONLY the exact minimal files required so one unified branch cleanly builds `strata`, `strata-poly`, AND `strata-nemochonk` (`sm_89`).

## Task
1. Inspect `vendor/polystrata-lean` (branches `polystrata-lean` and `nemochonk-engine`) vs `vendor/strata-nemochonk-ab/src-pre`.
2. Identify the exact minimal set of missing files (`sk_codecs_base.cpp`, `sk_codecs_avx2.cpp`, headers, CMake rules) needed for `strata-nemochonk` + `nc_unit_test` to build cleanly inside `adastrata` alongside `strata` and `strata-poly`, AND sync the latest `src-pre` commits (`NC_CPU_THREADS_PREFILL`, `STRATA_NC_GDP_WY_MIN_T`).
3. Wait until `pgrep -f 'llama-server|llama-perplexity'` is empty before running `cmake --build` in your scratch worktree to verify ALL THREE targets (`strata`, `strata-poly`, `strata-nemochonk`, plus `nc_unit_test`) compile cleanly with zero bloat!

## Deliverables
1. `/tmp/<WORK_DIR>/wave9/adastrata-build.patch` (applies cleanly to `vendor/polystrata-lean` `polystrata-lean` or `nemochonk-engine` — state exact base commit SHA).
2. `/tmp/<WORK_DIR>/wave9/adastrata-build.md` (exact file manifest, byte/LOC count proving zero bloat, compile receipts for all 3 binaries, and merge plan to collapse into a single `polystrata-lean` branch).

Finish with `orcherd done --result-file /tmp/<WORK_DIR>/wave9/adastrata-build.md`.

