> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-probe/fix-result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 probe fix pass — receipt (review blockers B1 + B2)

Seat: `nemoprefill-probe` · Dispatch `disp-004` · Review: `review/prefill-probe-static.md`
Mode: targeted source fix and CPU rebuild only. **GPU tests remain UNRUN** — no probe, unit binary,
engine, model, or any GPU executable was started in this pass.

## Exact changes (all in `engine/src/nemochonk/nc_prefill_probe.cu`; converter, timing design, size sweep, and engine code untouched)

### B1 — fail-open early stop (review Q3)
1. **Distinct exit code 9 on early stop** (`main`, final exit): when `g_stopped_early` is true the probe now prints `STOPPED EARLY (partial run) - exit 9, pass=false`, writes the partial receipt, and exits **9** instead of 0.
2. **Top-level `pass` is defense-in-depth false on early stop** (`write_json_and_exit`): `"pass"` is now `exit_code == 0 && !g_stopped_early` — even a hypothetical exit-0-with-stop cannot emit `pass: true`.
3. **Zero-pair sizes cannot look like valid zero-valued measurements** (`run_size`): when `pairs_completed == 0` the size object emits `"summary": null` plus `"summary_note": "stopped before any pair completed; no measurement"` — no median/spread/throughput keys at all — and the human summary prints `no pairs completed (stopped early); no measurement emitted` instead of zero-valued medians.
4. **New per-size `measurement_complete` boolean** (`pairs_completed == pairs_requested`) so partial sizes are machine-checkable; `pairs_completed` / `pairs_requested` / `stopped_early` / `stop_reason` / `stopped_mid_size` are all preserved in partial receipts.
5. **CLI help updated**: exit-code line now lists `| 9 stopped early (partial run; top-level pass=false)`; the file-header comment lists it too.

### B2 — RAM pre-check reserves both per-size allocations (review Q5)
6. `used = n_experts * kPair` is now computed **before** the MemAvailable check, and the pre-check requires `MemAvailable >= floor_b + arena_bytes + used` (pinned arena **and** pageable source), using **overflow-safe subtract-based arithmetic** (`mem_before - floor_b`, then guarded subtractions — no addition that can wrap). The post-allocation floor check is unchanged.
7. **Staging-ring accounting documented** in the code comment: the fixed staging ring (`ring * kPair` pinned, 26.7 MB at ring=8) and device buffers (~57 MB) are allocated once in `main` **before** the sweep, so every per-size MemAvailable reading already reflects them; the pre-check reserves only the new per-size allocations (arena + source).

## Build result
- Clean from-scratch rebuild in the same authorized worktree/build directory with the existing `run-build.sh` (cmake Release, sm_89, `/opt/cuda/bin/nvcc` 13.5, `ninja all -j6`): **PASS, exit 0, 16/16 steps** (`build.log`).
- Warnings: 5, all pre-existing third-party `stb_image.h` `#550-D` in the `nc_engine.cu` TU; **zero from the probe TU**.
- Base re-verified: HEAD `545158e5bb1efe057a134a6117883744731b8b47`; fix2 tracked-diff SHA-256 still `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552`.

## Old → new SHA-256

| Artifact | Old (pre-fix) | New (post-fix) |
|---|---|---|
| `nc_prefill_probe.cu` | `da85e48575f18b0e7c39b2d5fa521fea32032686fa4c4fd19db6eeaa4e2cf0c5` | `1bafa11b6f55b89b1a6239a211ef0de7964aca249ac749c6245849fac1235667` |
| `nc_probe_sha256.hpp` | `58f23f4bb61ea81921a39b79da74eb4121421c2c8c078f0580cc400572143ade` | unchanged |
| `CMakeLists.txt` | `670dee4945c6aba53bdb2e26aededaf10855dbab46208c21912dd74974b33c29` | unchanged |
| increment patch | `730f54683e3ab3fb1e162e8cd916cbb01ff850522be7d34577f584a325e8265e` | `651dbaa0b7c565ede5265db2600b22d8767f444c6cd3c86c46be60e93bb138b0` |
| `nc_prefill_probe` binary | `c7bbea2bcc054143ad7e41d4ee608ef8ab2bfcc84562ea583465ec7c16e485c7` | `9e81aa0317f6404b4a8a17bfe6785539d7687bca109ffbba2410fd7fa1b4fb87` |
| `nc_unit_test` binary | `9c90bc28ee53e4ccc3e26c12ad17f073575e6858b748466a8959ce5028aa1171` | `922fdd9e0df598cde81ea233e115f52bdaa2067c0163cee3431fbe1126a86edb` |
| `strata-nemochonk` binary | `7773a69e64176189b78281285563f159e887e112833614b4848a36df240f9329` | `332a73bee43e5a417c922eafa4eebdc18ef559b02f4905fc1ca8c5a0471a8505` |

**Build non-determinism note**: the post-fix clean rebuild produced different binary hashes even for `nc_unit_test` and `strata-nemochonk`, whose sources are byte-unchanged — clean builds of this tree are not bit-reproducible across build instances (e.g., embedded build timestamps in CUDA fatbins). **Source hashes and the increment patch hash are the stable identity**; binary hashes are per-build-instance. The new increment patch was reverse-apply-checked against the worktree (`git apply --check -R`: OK).

## CPU tests run in this pass (no CUDA, no GPU)
- `sha256_selftest` (FIPS 180-4 vectors + incremental equivalence): **PASS** (`sha256-selftest.log`).
- `json_format_selftest` — updated to cover the B1 behavior, 6 cases validated with `python3 json.loads`: **PASS** (`json-format-selftest.log`). Coverage: full pass (pass=true, measurement_complete=true); stopped+exit 9 (pass=false, stopped_early/stop_reason/pairs_completed preserved, stopped_mid_size flag); **defense case stopped+exit 0 → pass=false**; **zero-pairs size → summary=null, summary_note present, no median keys anywhere, measurement_complete=false**; partial pairs (summary present, measurement_complete=false); empty sizes.
- `json-schema-example.json` regenerated from the post-fix schema (includes `measurement_complete`; `_example_notice` documents exit 9 / pass=false / summary=null semantics; all values synthetic and labeled).

## Explicit confirmation
**No GPU test was run in this pass.** `nc_prefill_probe`, `nc_unit_test`, `strata-nemochonk`, and any model remain built-but-unrun. No commits, no push, no live edits, no service/governor changes, no other worktree edits. The supervisor's planned GPU-window command in `result.md` is unchanged and now exits 9 with `pass: false` on any early stop; the supervisor should additionally reject any receipt with `stopped_early`, skipped sizes, or `pairs_completed != pairs_requested` / `measurement_complete: false`, per the dispatch.
