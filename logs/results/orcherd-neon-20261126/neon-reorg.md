> Preserved from the local Orcherd report area on 2026-12-21 as `neon-reorg.md`. Historical point-in-time report; host paths and operational IDs are redacted. The reported commit was revalidated as an ancestor of `main`.

# Completion Report: `neon-reorg` — Repo Reorg, Retired Bench Archival & `L2M2`/`L3DS` Purge

- **Branch:** `orcherd/neon-reorg`
- **Commit SHA:** `741814e803c7bad55eaa81d613bfbc1c05149ba9`
- **Commit Message:** `chore: archive retired bench scripts and historical docs, purge L2M2/L3DS labels in src`
- **Coordination Check:** Zero files owned by `neon-stack`, `neon-site`, or `neon-local-ui` were modified. Zero files referenced by `docs/stack-meta.json`, `docs/dashboard-meta.json`, `media-runtimes.json`, `decision-runtimes.json`, or `llama-swap.yaml` were moved.

---

## Summary of Changes

1. **Retired Benchmark Archival (`bench-models/archive/` + `bench-models/README.md`)**
   - Moved **32 retired model benchmark scripts** via `git mv` into `bench-models/archive/`:
     - `gpt-oss-*` (8 scripts: 120B, 20B, Puzzle 88B)
     - `mistral-small-4-119b-strategies.sh` (1 script)
     - `qwen3-coder-next-*` (5 scripts)
     - `qwen3-5-122b-a10b-*` (5 scripts)
     - `qwen3-6-*` (3 scripts)
     - `nemotron-super-120b-*` (5 scripts)
     - `sarvam-30b-*` + `fit-params-sarvam-30b.sh` (3 scripts)
     - `bench-llama-cpp-qwen3-30b-a3b.sh`, `bench-llama-cpp-qwen3-cpu-only.sh` (2 retired `<LAB_ROOT>/models` scripts)
   - Kept all active harnesses, `presets/`, `templates/`, `prompts/`, `logs/`, and every benchmark referenced by `docs/dashboard-meta.json` in `bench-models/`. (No `gemma-4-12b-*` or `*.bak*` files existed in `bench-models/`.)
   - Added `bench-models/README.md` indexing shared runners, active harnesses, and `archive/`.

2. **Historical Docs & Root Clutter Archival (`docs/.archive/` + `docs/README.md`)**
   - Verified references across the repo, then moved **13 unreferenced historical docs** plus **2 stray root files** (`thread.md`, `srv_start.sh`) into `docs/.archive/`:
     - `docs/implementation_plan_v1.md`, `docs/implementation_plan_v2.md`, `docs/code-review-2026-09-03.md`, `docs/code-review-2026-09-28.md`, `docs/checkpoint-2026-10-17.md`, `docs/state-2026-11-12.md`, `docs/tui-color-theme-draft.patch`, `docs/vibe_configuration.md`, `docs/local-inference-experiment-handoff.md`, `docs/monorepo-consolidation-plan.md`, `docs/extraction.md`, `docs/interface-direction.md`, `docs/workbench-plan.md`, `thread.md`, `srv_start.sh`.
   - Updated internal links/doc-comments pointing to archived docs in `docs/workbench-design.md`, `docs/migration/l2m2-prep.md`, `docs/migration/l3ds-prep.md`, `src/theme.rs`, and `src/ui/mod.rs`.
   - Kept `preflight-check.sh` (referenced by `docs/bench-runbook.md` and `docs/slow-tg-investigation.md`) and `mtp_bench*.py` (referenced by `docs/dashboard-meta.json`) at repo root.
   - Refreshed `docs/README.md` to cleanly index all current active docs (including `docs/stack-audit-and-redesign-2026-11-26.md`, `docs/rtx4070-inference-ceilings.md`, `docs/colab-burst-lane.md`, `docs/local-dashboard.md`, and `docs/.archive/`) and removed broken links to gitignored/non-existent `*-local-post.md` drafts.

3. **Safe `L2M2` / `L3DS` Purge in `src/`**
   - Replaced stale `L2M2` / `L3DS` doc comments and validation text with `media` / `decision` terminology in `src/control/requests.rs`, `src/control/native_commands.rs`, and `src/state_store.rs`.
   - Updated `src/cli.rs` and `src/app.rs` to read `L3MS_COMFY_URL` first with silent backward-compatible fallback to `L2M2_COMFY_URL`.
   - Updated `src/state_store.rs` and `src/job_history.rs` to accept `Some("media" | "l2m2")` for Comfy dispatch candidates while preserving existing persisted history serde values (`"l2m2"` / `"l3ds"`) asserted by unit tests.

4. **CI Check (`.github/workflows/rust.yml`)**
   - Verified `.github/workflows/rust.yml` already checks `bench-models/*.sh` cleanly after archiving; no workflow edit required.

---

## `git diff --stat`

```text
 bench-models/README.md                             | 55 ++++++++++++++
 bench-models/{ => archive}/... (32 files)          |  0
 docs/{ => .archive}/... (13 files)                 |  0
 srv_start.sh => docs/.archive/srv_start.sh         |  0
 thread.md => docs/.archive/thread.md               |  0
 docs/README.md                                     | 83 +++++++++++++---------
 docs/migration/l2m2-prep.md                        |  2 +-
 docs/migration/l3ds-prep.md                        |  2 +-
 docs/workbench-design.md                           |  4 +-
 src/app.rs                                         | 32 +++++----
 src/cli.rs                                         |  5 +-
 src/control/native_commands.rs                     |  4 +-
 src/control/requests.rs                            |  2 +-
 src/job_history.rs                                 |  2 +-
 src/state_store.rs                                 |  4 +-
 src/theme.rs                                       |  2 +-
 src/ui/mod.rs                                      |  2 +-
 60 files changed, 141 insertions(+), 58 deletions(-)
```

---

## Verification Results

| Command | Result |
| :--- | :--- |
| `cargo test --locked` | **PASS** — `587 passed; 0 failed; 4 ignored` (lib + bin + doc tests) |
| `cargo clippy --all-targets --locked -- -D warnings` | **PASS** — 0 warnings |
| `cargo fmt --all -- --check` | **PASS for all edited files** (1 pre-existing untouched diff in `src/swap_yaml.rs:572`) |
| `python3 docs/generate_dashboard_data.py` | **PASS** — exited 0, zero diff on `docs/generated-models.js` |
| `python3 -m unittest docs/test_generate_dashboard_data.py` | **11/12 passed; 1 pre-existing failure** (`test_served_generation_profiles_match_dashboard_metadata` missing `inkling-2-mini`, `inkling-2-mini-llama`, `inkling-2-mini-unbound-v2.1`, `nemotron-3.5-bolt` in `docs/dashboard-meta.json`, which is owned by parallel worker `neon-site`). Zero regressions from this branch. |
| `python3 maintenance/check-serving-configs.py` | **PASS** — `Serving config check passed (syntax & invariants).` |
| `for f in bench-models/*.sh; do bash -n "$f"; done` | **PASS** — all 36 active `bench-models/*.sh` scripts passed `bash -n` |

---

## Remaining Phase-2 Move Candidates (Deferred to Avoid Cross-Worker Conflicts)

1. **Root benchmark / utility scripts:**
   - `mtp_bench_gemma.py`, `mtp_bench.py`, `mtp_bench_qwen.py`, `mtpmeter.py`, `sortling.py` -> `bench-models/` or `bench-models/archive/` (after `docs/dashboard-meta.json` updates its `mtp_bench_gemma.py` reference in `neon-site`).
   - `preflight-check.sh` -> `maintenance/` (or retire in favor of `bench-models/bench-env.sh` + `maintenance/host-tuning-check.sh`, updating references in `docs/bench-runbook.md` and `docs/slow-tg-investigation.md`).
   - `configuration.md` -> evaluate for `docs/.archive/` (historical notes referenced in `docs/.archive/code-review-2026-09-28.md`).
2. **Docs subdirectory split (from `docs/stack-audit-and-redesign-2026-11-26.md` §3):**
   - Group active markdown into `docs/architecture/`, `docs/engines/`, `docs/runbooks/`, `docs/posts/` once `neon-site` (`docs/stack-meta.json`, `docs/dashboard-meta.json`) and `neon-stack` (`AGENTS.md`, `README.md`) land so all cross-links can be updated atomically in one pass.
3. **Persisted job history `toolkit` values (`"l2m2"` / `"l3ds"` -> `"media"` / `"decisions"`):**
   - `src/state_store.rs` and `src/job_history.rs` now accept both `"media"` and `"l2m2"`. Once existing `<L3MS_STATE>/jobs.json` compatibility migration is desired, `src/app.rs:4992-4993` and the corresponding assertions in `src/app.rs`, `src/state_store.rs`, and `src/job_history.rs` can be switched to emit `"media"` / `"decisions"` while keeping read support for legacy `"l2m2"` / `"l3ds"`.
4. **Tracked raw logs under `bench-models/logs/results/`:**
   - Tightening `.gitignore` to track only `*.jsonl`/`*.json`/`*.tsv` and untracking any historical raw `.log` files + `windows/run.log`.
