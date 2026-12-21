> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/strata-dslot-port/status.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Strata NemoChonk `d_slot` Patch Adaptation Status

- **Outcome:** Complete (patches generated purely in memory and verified dry-run with zero fuzz and zero offset)
- **Dispatch:** `disp-009`
- **Source patch:** `.local/nemochonk-recovery/replay-20261221/neon-fix/dslot-evict-fix.patch` (SHA-256 `9a613b4cddb20637ffa32e434db7be1f54613ad800c75bcf2dd86b0b0743ef1a`)

## Artifacts Written (only under `.local/nemochonk-recovery/replay-20261221/strata-dslot-port/`)

- `dslot-fix-src-pre.patch` (`24,235` bytes, SHA-256 `c573c877aa44eff09adcfa8c1ed674bb1da3bb7692e29d66d42ccbbdc9bcfc51`)
- `dslot-fix-src-v3.patch` (`24,235` bytes, SHA-256 `21c39e4b4416142c0ef11703cf323f77112d7c7209e928ed81ead509fe877dfc`)
- `README.md` (site table, diffs vs `split-src`, exact apply/build/test commands using actual target `strata-nemochonk` and existing build dirs `src-pre/build-pre` and `build-v3`)
- `status.md` (this file)

## Audit Findings

- Original patch dry-run (`patch --dry-run -p1`) exited `0` on both trees, with line offsets in `engine/src/nemochonk/nc_engine.cu` only:
  - `src-pre`: `-2, -2, -2, -46, -66`
  - `src-v3`: `-19, -19, -19, -63, -102`
- `nc_kernels.cuh`, `nc_unit_test.cpp`, and `CMakeLists.txt` are byte-identical across `split-src`, `src-pre`, and `src-v3`.
- All 5 `nc_engine.cu` hunks (`sync_elastic_moe_slots`, `drain_elastic_gpu`, `commit_moe_promotions`, `finish_moe_routed`, `seg_graphs_on` bit 26) and all related symbol counts (`slot_to_expert`: 27, `promo_slots`: 5, `elastic_moes`: 8, `run_segment`: 2, etc.) match `split-src` identically; only the 5 `@@` hunk headers changed in each adapted patch.
- Non-overlapping `nc_engine.cu` differences vs `split-src`:
  - `src-pre` (`105` diff lines): omits `--pcie-frac` / `pcie_frac_now` split logic and adaptive selection.
  - `src-v3` (`173` diff lines): omits `--pcie-frac` logic, `STRATA_NC_GDP_WY_MIN_T` helper/log (hardcoded `T >= 32`), and `NC_CPU_THREADS_PREFILL` dual-budget pool.
- Note: `CMakeLists.txt` target name is `strata-nemochonk` (plus `nc_unit_test`), not `strata`.

## Verification Commands Run

- `patch --dry-run -p1 -F0 -d vendor/strata-nemochonk-ab/src-pre` (stdin `dslot-fix-src-pre.patch`): exit `0`, zero fuzz, zero offset.
- `patch --dry-run -p1 -F0 -d vendor/strata-nemochonk-ab/src-v3` (stdin `dslot-fix-src-v3.patch`): exit `0`, zero fuzz, zero offset.
- `patch --dry-run -p1 -d vendor/strata-nemochonk-ab/src-pre < .local/nemochonk-recovery/replay-20261221/strata-dslot-port/dslot-fix-src-pre.patch`: exit `0`, clean.
- `patch --dry-run -p1 -d vendor/strata-nemochonk-ab/src-v3 < .local/nemochonk-recovery/replay-20261221/strata-dslot-port/dslot-fix-src-v3.patch`: exit `0`, clean.
- `git -C vendor/strata-nemochonk-ab/src-pre apply --check .../dslot-fix-src-pre.patch`: exit `0` (`OK`).
- `git -C vendor/strata-nemochonk-ab/src-v3 apply --check .../dslot-fix-src-v3.patch`: exit `0` (`OK`).
- `diff -u` vs original `dslot-evict-fix.patch`: only the 5 `@@` line-number headers in `nc_engine.cu` differ.

## Guardrails / Not Run

- No edits to `vendor/` or any tracked repo file; no builds, GPU workloads, services, commits, or subagents run.
- Both `vendor/strata-nemochonk-ab/src-pre` and `vendor/strata-nemochonk-ab/src-v3` remain untouched at their pre-existing dirty state on `545158e5bb1efe057a134a6117883744731b8b47`.
