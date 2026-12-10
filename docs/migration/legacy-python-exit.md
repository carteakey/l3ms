# Legacy Python exit checklist

Issue: [#26](https://github.com/carteakey/l3ms/issues/26) (source consolidation).
Branch: `orcherd/muse-py` (not yet merged at time of writing).

`AGENTS.md` retains the legacy Python TUI and downloader until Rust parity
coverage is explicit. This document is that coverage record for the TUI:
`l3ms/` (Textual app, 4,088 lines in `l3ms/app.py`) plus the `l3ms.py`
launcher. `model_downloader/` is out of scope and stays: the Rust binary
shells out to it (`src/downloader_command.rs:11`,
`src/config_store.rs:14`). Root `sortling.py` is covered in its own section.

## Verdict

**Do not retire `l3ms/` yet.** Two blockers remain (live-smoke gate and
missing render goldens), two features have no Rust equivalent (mouse input,
bench binary selector), and the launcher plus docs still present the Python
TUI as the supported fallback (`README.md:418`, `README.md:421`-`423`).
`sortling.py` did retire: see the sortling section.

## Caller audit

Searched Rust `src/`, `maintenance/`, `bench-models/`, `.github/`,
`tests/`, systemd units, packaging files, and docs for imports of the
`l3ms` Python package and for references to `sortling.py`.

### `l3ms/` package — callers

| Caller | Reference |
| --- | --- |
| `l3ms.py:11` | `from l3ms.script_store import command_for_script` |
| `l3ms.py:132` | `from l3ms import L3MSApp` (lazy, in `launch_tui`) |
| `l3ms/__init__.py:10` | lazy `from .app import L3MSApp` |
| `l3ms.py:136` | install hint naming `requirements-tui.txt` |

No other code calls the package. Rust never imports it; the only Python
boundary Rust uses is `model_downloader/download_hf_model.py`
(`src/downloader_command.rs:11`, interpreter pick in `src/settings.rs:155`).
No CI step compiles or tests `l3ms/` (`.github/workflows/rust.yml` covers
`model_downloader`, `media-models`, `decision-models`, `maintenance` only,
and there is no `pyproject.toml`/`setup.py`/`pytest.ini`). No systemd unit
starts the TUI (`maintenance/systemd/l3ms-dashboard.service:17` runs the
dashboard server, not `l3ms.py`).

Docs still route users to it, which counts as a caller for retirement
purposes: `README.md:418`-`423` (install `requirements-tui.txt`, run
`python3 l3ms.py`), `README.md:562`-`563` (tree listing),
`ARCHITECTURE.md:179` ("The legacy Textual application is `l3ms.py` and
`l3ms/app.py`"), and the migration-boundary paragraph in
`ARCHITECTURE.md` ("The Python TUI remains available as a fallback ... should
only be retired after live llama-swap smoke verification passes").
Historical `CHANGELOG.md` mentions (`l3ms.py --run/--list/--quickstart`
entries) are records, not callers.

### `sortling.py` — callers

None. No imports, scripts, CI steps, or units reference it. The only
outside mention is a planning note (`docs/stack-audit-and-redesign-2026-11-26.md:138`)
that proposed moving stray root scripts; `docs/dashboard-meta.json` and
`docs/README.md` do not reference it.

## Sortling: archived

`git mv sortling.py _archive/sortling.py` with `_archive/README.md` stating
why. Evidence: the local copy is `__version__ = "0.2.0"` (`sortling.py:45`,
2,245 lines); `~/repos/sortling/sortling.py` is `0.3.0` (3,402 lines, 41
additional top-level defs, 17 commits). The local-only names are not newer
work: `ask_choice` survives upstream as `ask_choice = select`
(`~/repos/sortling/sortling.py:2776`), and the five local CLI flags
(`--vision-min-text-chars`, `--progress-width`, `--max-consecutive-timeouts`,
`--retry-timeouts`, `--retry-backoff-sec`; local `sortling.py:2102`-`2111`)
survive upstream as `RunOptions` fields with identical defaults
(`vision_min_text_chars: int = 400`, `retry_timeouts: int = 1`,
`retry_backoff_sec: float = 1.2`, `max_consecutive_timeouts: int = 3`,
`progress_width: int = 32`). Upstream dropped the parser flags, not the
behavior. No callers here, upstream equal-or-newer: archived per the task.

## Parity checklist

Legacy screens are the seven tabs in `MainScreen.compose` (`l3ms/app.py:3427`,
tabs at lines 3432-3444) plus three modal screens. Rust screens are the
eight `View` variants (`src/app.rs:312`): Overview, Model, Chat, Jobs
(primary, F1-F4/digits) and Bench, Download, Browser, Maintenance (utility,
opened from toolbar, sidebar, model rows, or palette; `src/app.rs:309`).

| Legacy feature | Rust equivalent | Test evidence | Status |
| --- | --- | --- | --- |
| Shell + tab nav F1-F7, Alt+1-7 (`L3MSApp.BINDINGS:3475`) | `View` enum + sidebar/toolbar (`src/app.rs:312`, `src/ui/shell.rs`, `src/ui/sidebar.rs`) | `stack_catalog_keyboard_and_palette_navigation_are_read_only` (`src/app.rs`) | Parity, different keys |
| Workbench: model list/filter, load/unload, details, log (`WorkbenchPanel:2903`) | Overview + Model views (`src/ui/overview.rs`, `src/ui/model_view.rs`, `src/llama_swap.rs`) | `golden_overview` (`src/ui/golden.rs:88`), `golden_model_view` (`:135`), `lifecycle_model_actions_use_encoded_scoped_routes_once` (`src/llama_swap.rs`) | Parity |
| Model Ops run mode: llama-swap load/unload (`RunPanel:960`) | Model view load/unload (`src/app.rs`, `src/llama_swap.rs`) | `golden_model_view`; `parses_sorts_and_normalizes_models` | Parity |
| Model Ops bench mode: list/filter/start/stop, extra args | Bench view (`src/app.rs:1831`, `src/script_store.rs`) | `inventory_matches_authoritative_entrypoints_and_pretty_names` (`src/script_store.rs`); no Bench golden | Parity, no golden |
| Bench binary selector + `LLAMA_SERVER` override (`collect_llama_binaries:454`, `refresh_binary_selector:1105`, env at `:1370`) | None found in `src/`; bench scripts resolve binaries themselves | None | **Missing** (escape hatch only) |
| Script editor with versions, save/restore/reload (`RunPanel:1262`; `l3ms/script_store.py:54`-`87`) | Bench + Maintenance editors (`src/script_editor.rs`, `src/script_store.rs`) | `save_writes_buffer_and_snapshots_previous_content`, `restore_replaces_content_and_snapshots_the_displaced_script` (`src/script_editor.rs`) | Parity |
| Chat: detect/connect, port, model select (`ChatPanel:2156`) | Chat view, endpoint draft/commit (`src/ui/chat.rs`, `src/chat.rs`, `src/app.rs`) | `golden_chat` (`src/ui/golden.rs:197`) | Parity |
| Chat params: system prompt, temp, max tokens, `/think` toggle (`src/chat.rs:37` mirrors legacy checkbox) | Chat params (`src/chat.rs`, `src/app.rs:3965`) | `payload_includes_parameters_system_prompt_and_thinking_prefix` (`src/chat.rs:703`) | Parity |
| Chat streaming send + cancel | Streaming chat (`src/chat.rs`, cancel in `src/app.rs:3168`) | `golden_chat`; `src/chat.rs` unit tests | Parity |
| Chat sessions: save/load/list/clear (`ChatHistoryScreen:3273`; `~/.l3ms` JSON/Markdown) | Chat history store (`src/chat_history.rs`, `src/state_store.rs`) | `save_list_and_restore_use_legacy_compatible_store` (`src/chat_history.rs`) | Parity |
| Chat prompt load (single system-prompt field) | Prompt library picker (`src/prompt_store.rs`) | `saves_lists_loads_and_deletes_prompts` (`src/prompt_store.rs`) | Parity (Rust wider) |
| Model Browser: scan/filter, 6 sorts, GGUF details (`ModelBrowserPanel:1712`) | Browser view (`src/app.rs:1184` `BrowserSort`, `:7342` draw) + `src/gguf.rs` | `directory_scan_is_sorted_recursive_and_keeps_parse_errors`, `parses_v3_arrays_and_architecture_parameter_count` (`src/gguf.rs`); no Browser golden | Parity, no golden |
| Download: config CRUD/validate/versions (`DownloadPanel:461`; `l3ms/config_store.py:73`-`148`) | Download view + typed store (`src/config_store.rs`, `src/download_ui.rs`) | `validates_raw_structure_with_python_compatible_messages`, `save_snapshots_previous_bytes_and_restore_is_contained` (`src/config_store.rs`); no Download golden | Parity, no golden |
| Download run: selected/enabled, disk space (`DownloadPanel` buttons) | Supervised downloader + preflight (`src/downloader_command.rs:11`, `src/download_preflight.rs`) | `explicit_non_empty_override_wins_over_repository_venv` (`src/downloader_command.rs`); Python `model_downloader/test_*.py` in CI | Parity (Rust wider: preflight) |
| Maintenance: list/run/stop + editor (`MaintenancePanel:2523`) | Maintenance view, shared editor state (`src/script_editor.rs`) | `one_state_type_loads_bench_and_maintenance_scripts` (`src/script_editor.rs`); no Maintenance golden | Parity, no golden |
| Jobs: history (cap 200), stop, retry, clear (`JobsPanel:2715`; `jobs.json`) | Jobs view (`src/ui/jobs.rs`, `src/job_history.rs`, `src/state_store.rs`) | `golden_jobs` (`src/ui/golden.rs:236`), `legacy_job_rows_round_trip_without_changing_their_json_shape`, `bounds_jobs_to_the_most_recent_200_rows` (`src/state_store.rs`) | Parity |
| Help `?` (`HelpScreen:3256`) | Contextual help overlay (`src/app.rs:9212` `draw_help`, `?` at `:2674`) | `src/app.rs` overlay tests (e.g. `show_help` at `:14055`) | Parity |
| Command palette Ctrl+P (`CommandPaletteScreen:3361`) | Executable palette (`src/app.rs`, `src/commands.rs`) | `stack_catalog_keyboard_and_palette_navigation_are_read_only` | Parity |
| Launcher CLI: `--run/--bench/--list/--quickstart/--extra` (`l3ms.py:145`-`208`) | Rust CLI dispatch (`src/cli.rs:340`-`405`, `interactive_run`/`interactive_bench`) | `src/cli.rs` test suite (32 tests) | Parity (Rust wider: `--list results/prompts/stack`, profiles) |
| Mouse input (Textual inherent: clicks, buttons, tables) | None; no mouse capture or mouse-event handling under `src/` | None | **Missing** (keyboard-first design) |
| Theme (`l3ms/app.tcss`, static Textual CSS) | Fixed Rust theme (`src/theme.rs`) | `colours_are_only_chosen_in_the_theme` (`src/ui/golden.rs:420`) | Parity (static both sides) |

Stores map one-to-one: `l3ms/config_store.py` to `src/config_store.rs`,
`l3ms/llama_swap.py` (`SwapModel`, list/load/unload, auth headers) to
`src/llama_swap.rs`, `l3ms/script_store.py` to `src/script_store.rs`.
On-disk formats are compatible by test (`legacy_job_rows_round_trip...`,
`save_list_and_restore_use_legacy_compatible_store`), so `~/.l3ms` state
written by one TUI reads in the other during the overlap period.

## Retirement blockers

Blocking retirement of `l3ms/`:

1. **Live smoke gate (documented).** `ARCHITECTURE.md` migration boundary:
   the Python TUI "should only be retired after live llama-swap smoke
   verification passes," and the readiness table keeps Textual as fallback
   until "live authenticated Chat smoke coverage on KPC" completes.
   `README.md` likewise lists "complete live smoke coverage" and the green
   verification matrix as outstanding (`CAR-97` in progress). Offline unit
   and golden tests do not satisfy this gate.
2. **Missing render goldens.** `tests/golden/` covers Overview, Model,
   Chat, Jobs, and widgets only. Bench, Download, Browser, and Maintenance
   have unit tests but no golden render tests, so layout regressions there
   would not trip CI. Close by adding goldens before retiring the fallback.

Not blocking (recorded gaps):

- Mouse input: absent in Rust by design (`README.md` TUI scope is
  keyboard-first; `ARCHITECTURE.md` readiness table already records
  Textual's mouse advantage). Revisit only if mouse use becomes a
  requirement.
- Bench binary selector / `LLAMA_SERVER` override: bench scripts in
  `bench-models/` resolve their own vendor binaries; the TUI selector was
  an override convenience. Port only if cross-vendor bench A/B work needs
  it in the TUI.

## Retirement steps (when blockers clear)

1. Pass the live llama-swap + authenticated Chat smoke on KPC; record it in
   `docs/migration/status.md`.
2. Add goldens for Bench, Download, Browser, Maintenance views.
3. Remove `l3ms/`, `l3ms.py`, `l3ms/app.tcss`, and `requirements-tui.txt`;
   update `README.md:418`-`423` and `README.md:562`-`563` and the
   `ARCHITECTURE.md` migration boundary. Keep `model_downloader/` and
   `requirements-downloader.txt`.
4. Full verify: `cargo test --all-targets --locked`, CI Python discovers,
   `python3 maintenance/check-serving-configs.py`, shell syntax checks.

