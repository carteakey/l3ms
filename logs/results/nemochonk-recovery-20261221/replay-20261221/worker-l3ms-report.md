> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/worker-l3ms-report.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# L3MS Post-Promotion Docs, Schema & d_slot Audit Report

- **Branch / HEAD:** `main` @ `dec3d57` (working tree left uncommitted per guardrail; pre-existing dirty files preserved untouched)
- **Dispatch:** `disp-008`

## Deliverables Completed

1. **Regenerated stale serve schemas** (`python3 maintenance/gen-serve-schema.py`):
   - `schemas/serve/polystrata-lean-strata.json`: 218 flags, `rev: be488820fd -> d0dfb7d299`
   - `schemas/serve/polystrata-lean-strata-poly.json`: 96 flags, `rev: be488820fd -> d0dfb7d299`
2. **Updated `docs/nemochonk-patch-catalog-20261221.md`:**
   - Appended `## 2026-12-21 Finalized Outcomes` covering:
     - Promoted `ggml-org/llama.cpp` PR #35314 (`mm-small-k`) in `vendor/llama.cpp-chonk` (`51.78 t/s` steady decode `+4.60%`, `919.55 t/s` `pp4096` `+8.08%`, `KLD 0.002763 ± 0.000109` / `98.043 ± 0.217%` top-1 over 4,088 positions, identical in pinned and auto modes; `logs/results/nemochonk-kld-20261221-chonk-tinyk/`).
     - Verified `NC_DEVICE_ROUTE=1` stale `d_slot` correctness patch (`.local/nemochonk-recovery/replay-20261221/neon-fix/dslot-evict-fix.patch`, `test_device_route_slot_reuse_and_elastic: PASS`, `54.08–54.57 t/s` live decode mean on ~55 GiB RAM).
     - Read-only `d_slot` audit of `vendor/strata-nemochonk-ab/` (results below).
     - Archived unpromoted default-off experiments: `NC_CPU_W2_SPARSE=1` (`-29.5%` synthetic 89%-zero W2 at `K=768`, `187.87 -> 132.37 µs`; `-18.7%` at `K=4096`, `185.22 -> 150.53 µs`; flat live 95B decode `38.04 / 43.00 / 42.78 t/s`) and `NC_SLRU=1` (`-38.3%` synthetic `trace-75of512` misses `1876 -> 1157`, `-1.3%` mean on alternating short-prompt 95B decode `54.08 / 53.58 / 54.57 t/s`).
3. **Updated `CHANGELOG.md`:**
   - Added `### Changed (NemoChonk 95B-A7B promoted PR #35314 mm-small-k, 2026-12-21)` under `## [Unreleased]` recording the promotion, A/B/A metrics, KLD receipt, `llama-swap.yaml` update, schema regeneration, and patch catalog / `d_slot` audit.

## `vendor/strata-nemochonk-ab/` Read-Only `d_slot` Audit

| Checkout | `NC_DEVICE_ROUTE` / `d_slot` | Status |
|---|---|---|
| `src/` | Absent (0 hits) | Not affected |
| `srcq/` | Absent (0 hits) | Not affected |
| `src-pre/` | Present (`commit_moe_promotions` publish only, `nc_engine.cu:2788–2793`) | **Missing** `d_slot` invalidation in `finish_moe_routed` & `sync_elastic_moe_slots`, `d_slot` publish in `drain_elastic_gpu`, and `dev_r` bit in `seg_graphs_on` |
| `src-v3/` | Present (`commit_moe_promotions` publish only, `nc_engine.cu:2771–2776`) | **Missing** `d_slot` invalidation in `finish_moe_routed` & `sync_elastic_moe_slots`, `d_slot` publish in `drain_elastic_gpu`, and `dev_r` bit in `seg_graphs_on` |

## Verification

- `python3 maintenance/gen-serve-schema.py`: exit 0 (updated 2 stale schemas; all 8 builds ok).
- `python3 maintenance/check-serving-configs.py --local-paths && python3 maintenance/gen-serve-schema.py --check`: exit 0 (`Serving config check passed (with local path verification; scripts: 99 supported, 49 experimental, 36 archive).`; all 8 schemas `ok`).
- `git diff --stat CHANGELOG.md schemas/`:
  - `CHANGELOG.md` (+13 lines total vs HEAD, including 7 added by this task alongside pre-existing uncommitted Unreleased lines)
  - `schemas/serve/polystrata-lean-strata-poly.json` (1 insertion, 1 deletion)
  - `schemas/serve/polystrata-lean-strata.json` (1 insertion, 1 deletion)
  - `docs/nemochonk-patch-catalog-20261221.md` (untracked; +17 lines appended)

## Guardrails / Not Run

- No GPU workloads run, `llama-swap.service` not restarted, `vendor/` not modified, no `git commit` or `git push`.
- Remaining note: `vendor/strata-nemochonk-ab/{src-pre,src-v3}` still need `dslot-evict-fix.patch` applied before any future `NC_DEVICE_ROUTE=1` run on those trees.
