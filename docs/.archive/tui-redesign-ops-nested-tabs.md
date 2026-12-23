# L3MS TUI Architecture Redesign: Unified Ops & Nested Tabs

> **Historical design proposal — not current TUI state.**
>
> Restored 2026-12-23 from a personal notes archive as a local archival copy
> (the original is preserved unchanged outside this repo). The sketch is
> undated; its content matches the late-2026-09 codebase (it cites 259 passing
> tests). It proposes condensing the then-7 flat tabs into 4 domain tabs with
> nested sub-tabs. The later [workbench design](../workbench-design.md)
> proposal (2026-10-15) supersedes the tab layout, and Section 6's
> "Implementation Status" describes the codebase at the time of writing, not
> today. Kept for history — do not treat as current canonical guidance.

## 1. The Core Problem: Interface Fragmentation

Today, `l3ms` has **7 flat top-level tabs** (`F1–F7`), which scatters operational workflows across separate screens:

```mermaid
graph TD
    subgraph Current Flat Structure (7 Tabs)
        F1[F1: Workbench<br/>Model list + fast actions]
        F2[F2: Model Ops<br/>Run mode = duplicate model list<br/>Bench mode = script editor]
        F3[F3: Chat<br/>Inference client]
        F4[F4: Model Browser<br/>Local GGUF scanner]
        F5[F5: Download<br/>HF downloader & queue]
        F6[F6: Jobs<br/>Background job table]
        F7[F7: Maintenance<br/>System scripts + editor]
    end

    F1 -.->|Duplicate functionality| F2
    F2 -.->|Separate from execution| F6
    F4 -.->|Separate storage stages| F5
    F2 -.->|Identical UI pattern| F7
```

### Key Friction Points
1. **Workbench vs. Model Ops**: Model Ops (in `Run` mode) is an exact duplicate of Workbench's models table.
2. **Disconnected Monitoring**: Launching a benchmark or maintenance script requires switching to `F6: Jobs` to inspect execution duration and exit codes.
3. **Split Script Editors**: Bench scripts (`bench-models/*.sh`) and Maintenance scripts (`maintenance/*.sh`) use identical split-pane editors, but live under `F2` and `F7`.
4. **Disjointed Storage**: Exploring local GGUFs (`F4: Browser`) and downloading new quants (`F5: Download`) are split into two top-level tabs.

---

## 2. The "Cool" Solution: 4 Domain Tabs + Nested Sub-Tabs

Instead of 7 flat tabs, we condense the interface into **4 high-level domain workspaces** with **sub-tab pill navigation**:

```
┌── L3MS ── v0.7.0 ────────────────────────────────────────────── http://localhost:8080 ──┐
│ [F1: OPERATIONS]        [F2: CHAT]        [F3: STORAGE]        [F4: MAINTENANCE]        │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

```mermaid
graph TD
    App[L3MS Main TUI]
    App --> Op[F1: Operations]
    App --> Chat[F2: Chat]
    App --> Store[F3: Storage]
    App --> Maint[F4: Maintenance]

    Op --> Op1["[1] Serve (llama-swap)"]
    Op --> Op2["[2] Bench (bench-models)"]
    Op --> Op3["[3] Jobs (active & history)"]

    Store --> St1["[1] GGUF Browser (local)"]
    Store --> St2["[2] Downloader (HuggingFace)"]

    Maint --> Mt1["[1] Scripts"]
    Maint --> Mt2["[2] Systemd / Telemetry"]
```

---

## 3. The Ultimate "LLM Workbench": Ops + Live Hardware Telemetry

A true homelab LLM workbench needs to bridge **model operations** with **real-time hardware saturation** (VRAM geometry, GPU compute spikes, memory pressure, and SSD spill traffic).

```
┌── L3MS ── v0.9.0 ────────────────────────────────────────────── http://localhost:8080 ──┐
│ [F1: WORKBENCH]         [F2: CHAT]        [F3: STORAGE]        [F4: MAINTENANCE]        │
├──────────────────────────┬──────────────────────────────────────────────────────────────┤
│ MODELS (llama-swap)      │ HARDWARE & GPU MONITOR · NVIDIA RTX 4070 (12 GB)             │
├──────────────────────────┤ VRAM:  [██████████████░] 11.68 / 12.28 GiB (95%)  Temp: 44°C│
│ ● qwen38-flash-next-mtp  │ GPU:   [██████░░░░░░░░]  42%              Power: 115W/200W  │
│ ○ qwen38-flash-next-exp  │ RAM:   [████████████░░]  54.5 / 64.0 GiB   Fan:  52%        │
│ ○ qwen38-flash-next      │ PLE IO: 4.8 KB/token (No SSD thrash, expert weights hot)     │
│ ○ gemma-4-26b-a4b-vision │                                                              │
│                          │ GPU UTIL (Last 60s):                                         │
│                          │   ▅ ▂   ▃▆████▇▅▃▂     ▂▅███▇▅  42%                          │
│                          │ VRAM HISTORY:                                                │
│                          │ ░░░░░░██████████████████████████ 11.68 GiB                   │
├──────────────────────────┼──────────────────────────────────────────────────────────────┤
│ FAST ACTIONS & PROFILE   │ OPERATIONS & BENCHMARKS                                      │
├──────────────────────────┤ [1] Benchmarks   [2] Jobs & Logs (1 active)                  │
│ Quant:   AtomicChat AD   ├──────────────────────────────────────────────────────────────┤
│ Context: 32,768 tokens   │ ▶ bench-llama-qwen38-flash-next-build-ab.sh                  │
│ Fit:     --fit-target 512│   bench-matrix-12gb.sh                                       │
│ Status:  SERVING (:8080) │   bench-context-scaling.sh                                   │
│                          │                                                              │
│ [r/Enter] Swap  [s] Stop │ [b] Run Bench  [e] Edit Script  [Ctrl+U] Full-screen editor  │
├──────────────────────────┴──────────────────────────────────────────────────────────────┤
│ [F1–F4] domains │ [Tab] cycle panes │ [r] load/run │ [s] stop │ [?] help │ [q] quit     │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

### What This Gives You:
1. **Integrated `nvidia-smi` Stream**: Real-time VRAM allocation, GPU core utilization, temperature, and wattage directly from the driver without leaving the TUI.
2. **GPU & VRAM Sparkline Charts**: Ratatui `Sparkline` widgets tracking inference bursts (prompt processing spikes vs steady token generation vs idle).
3. **SSD Spill / Hot-Expert Monitor**: Direct visibility into `/proc/<pid>/io` read traffic (from `AGENTS.md`) to catch if expert pages are thrashing from NVMe under memory pressure.
4. **Instant Action Feedback**: Swap a model on the left with `r`, watch VRAM unmap and reload in the GPU pane, then kick off a benchmark script on the bottom right.

---

## 4. Nested Sub-Tabs for Full-Screen Focus

When you need deep focus (e.g., editing a 300-line benchmark script, tailing a job log, or reviewing full GGUF layer tables), pressing **`F1`** or **`Tab`** expands nested sub-tabs:

- `[1: Dashboard]` (The 4-pane Workbench command center above)
- `[2: Bench Editor]` (Full-screen script editor with diffs, versions, and syntax linting)
- `[3: Job Terminal]` (Full-screen live execution output with stop & retry)

---

## 4. Deep-Focus Sub-Views (When You Need Full Width)

When you need deep focus (e.g., editing a 300-line benchmark script, tailing a job log, or reviewing full GGUF layer tables), pressing **`[` / `]`** or **`1–3`** switches between the compact command-center dashboard and full-width views:

- **`[1: Overview]`**: The 4-pane Workbench command center with live `nvidia-smi` telemetry and sparklines.
- **`[2: Bench Editor]`**: Full-width script editor with diffs, versions, and syntax linting.
- **`[3: Jobs & Logs]`**: Full-width live execution output with stop & retry controls.

---

## 5. Ergonomics & Keybinding Map

| Scope | Keybinding | Action |
| :--- | :--- | :--- |
| **Top Domain Tabs** | `F1`–`F4` or `Alt+1`–`4` | Switch top-level domain (`Operations`, `Chat`, `Storage`, `Maintenance`) |
| **Sub-Tabs** | `1`–`3` (when not typing) or `[` / `]` | Switch nested sub-views inside current domain |
| **Quick Ops** | `r` / `s` | Run / Load, Stop / Unload across any active op |
| **Palette** | `Ctrl+P` | Unified fuzzy finder across all actions, models, and scripts |
| **Cycle Panels** | `Tab` / `Shift+Tab` | Jump between Ops list / sub-views and detail panes |

---

## 6. Implementation Status (Completed)

1. **Hardware & System Telemetry Engine (`src/telemetry.rs`)**:
   - `GpuTelemetry`, `SystemMemoryTelemetry`, and `ServerIoTelemetry` structs implemented.
   - Non-blocking background thread sampling with `nvidia-smi` queries, `/proc/meminfo` system memory parsing, and `/proc/<pid>/io` read-byte and spill-rate calculation.
   - 9 unit tests in `src/telemetry.rs` verifying parser correctness.

2. **Modular Workbench Views (`src/app.rs`)**:
   - `WorkbenchLayout` enum supporting 6 distinct layouts:
     - `Dashboard`: 4-quadrant command center (Models table, GPU performance monitor, fast actions/profile, quick bench ops).
     - `SplitVertical`: 2-column view (Models table + GPU monitor & sparklines).
     - `Classic`: 2-column view (Models table + fast actions).
     - `FocusBench`: Full-screen benchmark scripts list & inline editor.
     - `FocusJobs`: Full-screen job supervisor and logs.
     - `FocusGpu`: Deep full-screen GPU and host hardware analyzer with dual sparklines and VRAM gauge.
   - `Sparkline` line charts of 60-second rolling GPU utilization and VRAM history.
   - SSD spill detection alerts when `llama-server` read rates exceed 1 MB/s (indicating hot expert re-faults from NVMe).

3. **Ergonomic Keybindings & Palette**:
   - `v` / `workbench.cycle-layout` cycles layouts sequentially.
   - `1` through `6` jump directly to each of the 6 workbench layouts.
   - `b` triggers immediate execution of the highlighted benchmark script.
   - All 259 unit/integration tests passing; zero clippy warnings (`cargo clippy -- -D warnings`).
