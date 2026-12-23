# L3MS TUI Headless Mode, Telemetry, Error Capture & Jobs Plan

Recorded 2026-12-23 on `yeti-cachy` from live inspection of `l3ms` and `adastrata` (`/metrics` feed) while running in headless mode (`display-manager` inactive).

---

## 1. Headless / ASCII Mode (`TERM=linux` and Limited Terminals)

### Problem
- When Yeti runs in headless mode (`maintenance/inference-mode.py headless`, `display-manager` inactive), viewing `l3ms` on the Linux virtual console (`TERM=linux` / Ctrl+Alt+F3) hits two limits: the kernel VT font only supports 256-512 glyphs, and it only has a 16-color ANSI palette.
- `src/ui/brand.rs` only had `L3MS_RAIN=ascii|off`, which swaps the katakana digital rain (`ｱｲｳ...`) and nothing else. The rest of the TUI hardcoded rich Unicode and 24-bit `Color::Rgb(...)`:
  - `src/ui/brand.rs`: heavy box wordmark (`╻ ┏━┓┏┳┓┏━┓`), braille spinners, block waves, pulse dots, shade sweeps, stream cursor.
  - `src/ui/widgets.rs`, `src/ui/toolbar.rs`, `src/ui/statusbar.rs`: `BorderType::Rounded`, `━`/`─`, `█`/`░`, `●`/`◐`/`✕`/`·`/`…`/`–`/`°`, toolbar icons (`⟳ ▷ ⚙ ⇩ › │`).
  - `src/theme.rs`: every color hardcoded as `Color::Rgb(...)`.

### Design
- **Separate terminal capability from host headless state:**
  - *Terminal mode* (glyphs + colors) auto-detects from `TERM=linux`, `TERM=vt*`, `TERM=dumb`, `NO_COLOR`, or missing `COLORTERM=truecolor|24bit`, with explicit overrides (`--ascii` CLI flag / `L3MS_ASCII=1` / `L3MS_GLYPHS=ascii|unicode`). SSHing into headless Yeti from a modern terminal still gets full Unicode + truecolor; the local Linux VT automatically gets crisp ASCII + ANSI-16.
  - *Host headless mode* (`systemctl is-active display-manager` == `inactive`) is a status badge, not what forces ASCII.
- **Centralized glyph table (`src/ui/glyphs.rs`) + ANSI-16 fallback in `src/theme.rs`:**
  - Pure-ASCII 3-line `L3MS` wordmark, plain/ASCII tile borders, meters (`=`, `-`), bars (`#`, `.`), sparklines (`._-=+*#`), spinners (`|/-\`), state badges (`*`, `!`, `x`, `o`), ASCII toolbar labels (`[R]`, `[b]`, `[t]`, `[d]`).
  - Default `RainMode::Off` on `TERM=linux` / ASCII mode (unless `L3MS_RAIN` is explicitly set).
  - Map all `theme.rs` tokens to the 16-color ANSI palette when truecolor is unavailable.

---

## 2. Overview Hero & Stat Tiles: Strata Prefill, CPU Temps, and Missing Stats

### Gaps
- `src/ui/overview.rs` draws 8 tiles: `Speed` (decode tok/s), `VRAM`, `GPU load`, `GPU temp`, `Power`, `PCIe`, `CPU` (`%` + threads + governor), `Disk read`.
- `src/activity.rs` (`EngineLive`) only parsed a subset of Strata `GET /metrics` JSON (`live.state`, `live.tok_s`, `requests[].hit_rate`, `requests[].pcie_share`, and `totals.{reused, prompt_tokens, drafts_*}`).

### Additions
1. **Prefill speed (live + recent) for both Strata and llama.cpp:**
   - Parse Strata `live.prefill_tok_s_mean`, `live.prompt_read`, `live.prompt_tokens`, `totals.prompt_ms`, `totals.decode_ms`, `totals.output_tokens`.
   - Show live prompt reading progress in the hero status line (`reading 12.4k/32k`) and add a **Prefill** tile using Strata live/run-average prefill rate or `llama-swap` recent request `prompt_per_second` (already parsed in `RequestRecord`).
2. **CPU temperature (`/sys/class/hwmon`):**
   - Read `coretemp` (`Package id 0`) / `k10temp` (`Tctl`) / `zenpower` directly from `/sys/class/hwmon` in `src/telemetry.rs` (zero subprocess overhead).
   - Surface CPU temp in the CPU tile (with thermal thresholds in `statusbar.rs`).
3. **Additional Strata `/metrics` telemetry:**
   - `hardware.gpu_pcie_rx_mb` on the PCIe tile (MB/s to GPU alongside link gen/width).
   - `engine.expert_slots` / `engine.experts` / `engine.expert_cache_mib` on the VRAM tile when Strata is resident.

---

## 3. `inference-mode` Memory Math on "Memory and disk"

### Gaps
- `memory_bars()` in `src/ui/overview.rs` only plotted `System RAM` (`used / total`), `Swap (zram)` (uncompressed swap capacity), and watched disks.
- `maintenance/inference-mode.py status` computes the real inference memory budget:
  - `MemAvailable`
  - `+ model loaded` (`RssAnon + RssShmem` of running `strata*`/`llama-*` processes — effective free RAM if unloaded)
  - Compressed swap (`zram` `orig_data_size` stored in `mem_used_total` physical RAM via `/sys/block/zram*/mm_stat`)
  - `/tmp` tmpfs usage in RAM (`statvfs("/tmp")`)
  - Headroom warning (e.g., `< 8 GiB` available RAM causes NemoChonk prefill drops).

### Additions
- Extend `SystemMemoryTelemetry` in `src/telemetry.rs` with `model_anon_mib`, `zram_data_mib`, `zram_ram_mib`, `tmpfs_used_mib` (pure Linux `/proc` + `/sys` + `statvfs`).
- Show reclaimable model RAM / effective free RAM on `System RAM`, physical RAM footprint on `Swap (zram)`, and a `/tmp (RAM)` row under **Memory and disk**.

---

## 4. Clarifying `unchecked` in the Overview Header

### Cause
- `src/app.rs` (`refresh_engine_builds`) flags an entire engine checkout under `vendor/` with `unchecked` whenever any enabled `chat` profile using it has `QualityStatus != Verified` in `logs/results/*/kld.jsonl`.

### Improvements
- Distinguish `Unmeasured` (`no-kld`), `Stale` (`kld stale`), and `Regressed` (`kld regressed!`) instead of collapsing all three into `unchecked`.
- Show concise counts when multiple chat profiles share a checkout (e.g., `1/3 no-kld` or `kld stale`) so operators immediately know what the badge means and which state triggered it.

---

## 5. Jobs Section: Ops Launcher, Headless Indicator & Engine Automation

### Gaps
- `src/ui/jobs.rs` is a passive history table + in-memory log; operators cannot launch maintenance/update/hygiene jobs from Jobs itself.
- `maintenance/refresh-llama.sh` still references an outdated `llama.cpp-pr-test-28770-28699-28213` checkout.
- No `HEADLESS` / `DESKTOP` host state indicator in Overview, status bar, or Jobs.

### Additions
- **Host headless/desktop awareness:** Poll `display-manager` active state (plus `desktop-back` timer if armed) and display a `HEADLESS` badge in Overview/statusbar/Jobs.
- **Runnable Ops Jobs catalog inside Jobs:** Quick-launch curated safe/guarded operations right from Jobs:
  - Upstream check (`git fetch` active `vendor/` checkouts + Strata version check, read-only)
  - Inference RAM status (`maintenance/inference-mode.py status`)
  - Safe `/tmp` cleanup (`maintenance/inference-mode.py clean-tmp` / `--yes`)
  - Config & host hygiene (`check-serving-configs.py`, `check-serve-bench-drift.sh`, `cpu-power-state.sh check`)
  - Guarded staged engine refresh (`maintenance/refresh-llama.sh --dry-run` / staged build + smoke via `gpu-slot.sh`, plus `refresh-audio-cpp.sh --dry-run`)
  - Surface any `l3ms-*.timer` systemd user timers in Jobs.

---

## 6. Error Capturing & Persistent Logging

### Gaps
- `App.log` is an in-memory `VecDeque<String>` (300 entries, lost on exit).
- `src/main.rs` has no panic hook to restore the terminal and log panics.
- `~/.l3ms/jobs.json` does not persist job stdout/stderr output for failed jobs.
- Background errors (router HTTP errors, Strata `/metrics` parse failures, telemetry errors, non-2xx inference requests) have no durable audit trail.

### Additions
1. **Append-only structured JSONL log (`~/.l3ms/logs/l3ms.jsonl`, size-rotated)** recording `ts`, `level`, `source`, `message`, and optional `context`.
2. **Panic hook in `src/main.rs`** restoring terminal raw mode / alternate screen before logging panic details to `l3ms.jsonl` and `stderr`.
3. **Per-job output log files (`~/.l3ms/logs/jobs/<id>-<name>.log`)** with a log viewer (`Enter` / `l`) from the Jobs table.
4. **In-TUI error visibility:** Unread error count indicator in the status bar, an `e` errors-only filter in Jobs Activity, and automatic capture of non-2xx router request failures.

---

## Phased Slices

1. **Slice 1 — Terminal/ASCII mode + Headless awareness:** Central `Glyphs` + ANSI-16 `theme.rs` fallback, auto-detect `TERM=linux` + `--ascii`/`L3MS_ASCII`, `HEADLESS`/`DESKTOP` host badge, golden tests for ASCII mode.
2. **Slice 2 — Overview telemetry upgrade:** Strata `prefill_tok_s_mean` + prompt progress + PCIe RX + expert cache, `llama.cpp` prefill speed, `/sys/class/hwmon` CPU temp, and `inference-mode` memory math.
3. **Slice 3 — Header `unchecked` clarity:** Clearer KLD status wording (`no-kld` / `kld stale` / `kld regressed` + counts).
4. **Slice 4 — Error capture & persistent logging:** Panic hook, `~/.l3ms/logs/l3ms.jsonl`, per-job log files + viewer in Jobs, unread error badge & filter.
5. **Slice 5 — Jobs catalog & automated engine updates:** Modernize `refresh-llama.sh` for current `vendor/` engines, add runnable ops catalog + systemd timer visibility inside Jobs.
