> Sanitized archive of `.local/nemochonk-recovery/tasks/task-013.spec.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Seat nemokldwire, wave 9: Close all nemo-review measurement & KLD gate hygiene blockers (CPU-only, NO GPU)

Repo: `<L3MS_ROOT>`.
NEVER run anything on the GPU. Read `/tmp/<WORK_DIR>/wave8/nemo-review.result` first!

## Context
`nemo-review` identified 4 concrete measurement/gate defects blocking clean promotion:
1. `bench-models/nemochonk-kld.sh` does not yet pass `--paired-with` to `bench-models/qwen4-strata-kld.py`, and `_attach_pairing()` uses `json.loads()` on a whole file instead of handling multi-row `kld.jsonl` safely.
2. `strata-nemochonk` (`nc_engine.cu:3640-3679`) rewrites `--expert-profile` on `unload()` even when `NC_EPROF_SAVE` is unset. We need BOTH:
   - a tiny opt-in engine patch `NC_EPROF_READONLY=1` (skips `flush_expert_profile()` on `unload()`), AND
   - per-arm frozen `.eprof` copy + before/after SHA-256 logging in `bench-models/nemochonk-kld.sh`.
3. `steady.py` (in `logs/results/nemochonk-20261218/sweep/` or `bench-models/` — find it) computes `hit_pct` over ALL HTTP rows instead of applying the same validity mask as `tg_steady_mean`, and `logs/results/nemochonk-20261218/sweep/champ-v4/table.md` still marks arms "not comparable" while `README.md` crowns `50.17`.
4. `src-pre`'s `comp=`/`rate_n=` logging diff is bundled with `autosave_expert_profile()` + `<csignal>`; split out the clean logging-only patch.

## Task
Produce clean, verified patches (do NOT commit directly to `main`; write patches under `/tmp/<WORK_DIR>/wave9/kld-hygiene/` and test offline with synthetic JSONL/fake-exec fixtures):
1. `kld-gate-wiring.patch` (for `<L3MS_ROOT>`: `bench-models/qwen4-strata-kld.py`, `bench-models/nemochonk-kld.sh`, `steady.py` validity mask fix, regenerated `champ-v4/table.md` if deterministic from raw JSONL).
2. `eprof-readonly.patch` (for `src-pre`: `NC_EPROF_READONLY=1` + clean `comp=`/`rate_n=` logging split).
3. Offline verification log proving: JSONL pairing works, mismatched token digests are rejected, per-arm profile hashes stay identical, and `git apply --check` passes for both patches.

## Deliverables
1. `/tmp/<WORK_DIR>/wave9/kld-hygiene/kld-gate-wiring.patch`
2. `/tmp/<WORK_DIR>/wave9/kld-hygiene/eprof-readonly.patch`
3. `/tmp/<WORK_DIR>/wave9/kld-hygiene-report.md` (summary + offline test receipts).

Finish with `orcherd done --result-file /tmp/<WORK_DIR>/wave9/kld-hygiene-report.md`.

