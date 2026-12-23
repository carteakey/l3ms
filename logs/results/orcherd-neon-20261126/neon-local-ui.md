> Preserved from the local Orcherd report area on 2026-12-21 as `neon-local-ui.md`. Historical point-in-time report; host paths and operational IDs are redacted. The reported commit was revalidated as an ancestor of `main`.

# Completion Report — Local Live Control Dashboard (`:8085`)

- **Seat:** `neon-local-ui`
- **Branch:** `orcherd/neon-local-ui`
- **Commit SHA:** `9bbe8233023520a3530e374f9c3fe9e1b6de4cec`
- **Push status:** Local worktree branch only (not pushed; waiting for `AUTHORIZED: push`)

## `git diff --stat`

```text
 docs/local-dashboard.md                    |   58 ++
 maintenance/systemd/l3ms-dashboard.service |   26 +
 tools/local-dashboard/router_client.py     | 1130 ++++++++++++++++++++++++++++
 tools/local-dashboard/server.py            |  360 +++++++++
 tools/local-dashboard/static/app.js        |  630 ++++++++++++++++
 tools/local-dashboard/static/favicon.svg   |    5 +
 tools/local-dashboard/static/index.html    |  226 ++++++
 tools/local-dashboard/static/styles.css    |  410 ++++++++++
 tools/local-dashboard/telemetry.py         |  569 ++++++++++++++
 tools/local-dashboard/test_server.py       |  662 ++++++++++++++++
 10 files changed, 4076 insertions(+)
```

## Summary of Deliverables

1. **Telemetry Module (`tools/local-dashboard/telemetry.py`)**
   - Pure Python 3 stdlib parsers and thread-safe `TelemetryCollector`:
     - GPU metrics via `nvidia-smi` CSV (`vram_used_mib`, `vram_total_mib`, `vram_pct`, `util_pct`, `temp_c`, `power_w`, `power_limit_w`).
     - DDR5 RAM + swap/zram via `/proc/meminfo` and optional `/sys/block/zram0/mm_stat`.
     - Alder Lake P-core (`0-11`) vs E-core (`12-15`) load deltas from `/proc/stat`.
     - CPU frequency governor health check (`healthy: true` iff all cores are `performance`; alerts on `powersave`/mixed), plus `vm.swappiness`, THP active mode, and cached `ananicy-cpp`/`scx` checks.
     - Active inference PID `/proc/<pid>/io` `read_bytes` delta rate (NVMe spill detector).
     - Local filesystem usage via `df -hlT` only (`/`, `/home`, `<DEV_ROOT>`), cached to avoid polling overhead and guaranteed never to hang on unreachable NFS mounts.

2. **Router, Catalog, Log & Bench Client (`tools/local-dashboard/router_client.py`)**
   - Server-side `LLAMA_SWAP_API_KEY` loading from env -> `systemctl --user show llama-swap.service --property=Environment --value` -> `<repo-root>/.env` (matching `maintenance/l3ms-ctl.sh`). Never exposed to browsers.
   - Defensive secret scrubbing (`scrub_secrets`) covering the loaded key, `Bearer ...`, `l3ms-...`, and `LLAMA_SWAP_API_KEY=...` patterns across all log outputs and upstream error strings.
   - Stdlib `llama-swap.yaml` parser handling `macros:`, `models:` (including block and inline `aliases:`, `unlisted: true`, `ttl:`, `env:`, `metadata:`, `cmd: |` and `cmd: >-`), `groups:`, `hooks.on_startup.preload`, and ignoring commented retired blocks.
   - Active engine config inspector reading Strata/PolyStrata JSON (`args`, `STRATA_*` env flags, `vision`, `sampling`, log path) and summarizing CLI flags for `llama.cpp`/media/decision profiles.
   - Bounded `llama-swap` actions: `/running`, `/v1/models`, `wake` (`/upstream/<id>/`), `unload` (`/unload` with fallback to `POST /api/models/unload`), and `smoke` (`max_tokens=64` for LLM/reasoning models, plus embeddings/health/ComfyUI `system_stats` paths).
   - Bounded log tailer (`journalctl --user -u llama-swap.service` and active Strata/PolyStrata `.log`) and `logs/results/*.jsonl` normalizer (`inkling-refresh-ab.jsonl`, `strata-tuning-ab.jsonl`, `qwen38-refresh-ab.jsonl`, `strata-tuning-diag.jsonl`).

3. **HTTP/SSE Server & Signal/03 Frontend (`tools/local-dashboard/server.py`, `tools/local-dashboard/static/`)**
   - `ThreadingHTTPServer` CLI (`--host`, `--port`, `--repo-root`, `--swap-url`) serving `/`, `/static/*` (with traversal protection), `/health`, `/api/telemetry`, `/api/events` (2s SSE stream with graceful disconnect & shutdown handling), `/api/router`, `/api/models/<id>/wake`, `/api/models/unload`, `/api/models/<id>/smoke`, `/api/logs`, and `/api/benches`.
   - Signal/03 dark phosphor green (`#a9e8bd`), amber (`#e8c58a`), mineral blue (`#92cfda`), dark grid (`#090e10`), JetBrains Mono UI with Live Silicon Header Strip (flashing amber governor alert when not `performance`), Active Resident Hero Panel + Engine Inspector + deep links (`:8089 Chat UI`, `ComfyUI`), grouped Model Switcher Grid with eviction confirmation banner and inline Smoke result toasts, and Live Log Tailer / JSONL Bench History tabs.
   - Zero `L2M2` / `L3DS` branding.

4. **Systemd User Unit & Docs**
   - `maintenance/systemd/l3ms-dashboard.service` (not installed/started during tests).
   - `docs/local-dashboard.md` with manual launch, systemd install steps, security notes, and endpoint reference.

## Verification Results

All required checks passed cleanly with zero warnings:

- `python3 -m unittest tools/local-dashboard/test_server.py -v` — **15/15 passed (`OK`, 4.539s)**
  - Covered `nvidia-smi` CSV, `/proc/meminfo` + zram, `/proc/stat` P/E-core deltas, governor/THP, `df -hlT` invocation & thresholds, `/proc/<pid>/io` spill rate, `llama-swap.yaml` parsing (including `aliases:`, `groups:`, `unlisted:`), JSONL bench variants, secret loading & scrubbing, path traversal protection, live HTTP CRUD + wake/smoke (`max_tokens=64`)/unload against mock `llama-swap` on `127.0.0.1:0`, and live `/api/events` SSE streaming.
- `python3 -m py_compile tools/local-dashboard/server.py tools/local-dashboard/telemetry.py tools/local-dashboard/router_client.py` — **exit 0**
- `node --check tools/local-dashboard/static/app.js` — **JS syntax OK**
- Read-only validation against repository `llama-swap.yaml` and `logs/results/*.jsonl` — parsed 37 models, inspected `qwen38-flash-next-plat` & `inkling-2-mini` JSON configs (`STRATA_*` env + vision), parsed 176 runs across 4 JSONL files, and collected a live host telemetry snapshot (`gpu=True`, `gov=performance`, 3 local disks).
- Branding grep across owned files — **zero** `L2M2`/`L3DS` strings in product code, unit file, or docs (only negative assertions in `test_server.py`).

## What Was Not Run / Caveats

- Live systemd unit installation/activation (`systemctl --user enable --now l3ms-dashboard.service`) and mutating calls (`wake`/`unload`/`smoke`) against the live `:8080` `llama-swap` instance were intentionally skipped per task constraints.
- When `l3ms-dashboard.service` is installed after merge, `LLAMA_SWAP_API_KEY` will be read automatically in-process from `llama-swap.service` without duplicating secrets into the dashboard unit file.
