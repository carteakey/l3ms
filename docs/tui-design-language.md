# TUI design language

The single source of truth for how the L3MS terminal UI looks and behaves.
When the direction changes, change this file first, then `src/ui/widgets.rs`,
then the views. Earlier directions are archived, not deleted:
[workbench design](workbench-design.md) (layout and shell, still current) and
[interface direction](.archive/interface-direction.md) (palette origin).

## Principles

1. **Utility first.** A view answers "what is the machine doing and what can I
   do next" before anything else. Numbers lead; labels follow; prose is last.
2. **Every state is written down.** Colour reinforces a state and never
   carries it alone: `[Serving]` is bracketed, `● loaded` has a word, a warning
   value keeps its number.
3. **Looking never changes anything.** Monitoring reads only: no polling that
   routes to a model, no stored prompts or outputs. A view that needs a model
   asks first.
4. **One kit.** Views compose the widgets below and `theme` styles. A view that
   needs something new adds it to the kit, with a gallery entry, so the next
   view gets it too.
5. **Degrade by dropping, not breaking.** Narrow panes drop low-priority table
   columns, then tiles, then tab names. Nothing wraps into a mess or panics.
6. **Empty space rains, quietly.** Space a view has nothing for gets digital
   rain (`widgets::draw_rain`), never under text and never carrying meaning.
   `Rain::Full` is for headers and truly empty panes; space beside data gets
   `Rain::Faint` (sparse, dark, few lit heads). Rain holds still while a
   model reads or generates, so nothing moves beside the numbers you are
   reading. `L3MS_RAIN=off` turns it off, `L3MS_RAIN=ascii` avoids katakana.
7. **Two presses for anything destructive.** Load, delete, purge and
   router reload arm on the first press and show an amber `D again` badge
   in the message line; any other key cancels. Hints write them `D×2`.

## Tokens (`src/theme.rs`)

| Token | Use |
| --- | --- |
| `BG`, `TEXT`, `DIM` | near-black surface, pale phosphor text, deep-green labels |
| `PHOSPHOR` | construct green `#00FF41`: focus, selection, healthy fills, the language lane |
| `CYAN` | the media lane |
| `AMBER` | warnings, the decisions lane |
| `RED` | errors and critical readings |
| `Level::{Ok, Warn, Critical}` | severity of a reading; `.style()` for its text, `.fill()` for its gauge |
| `RAIN[0..5]`, `rain(i)` | rain from the bright head to the faded tail; decoration, exempt from contrast |
| `armed()` | amber badge for a confirmation waiting on its second press |

Only `theme.rs` names colours. The test
`ui::golden::colours_are_only_chosen_in_the_theme` fails on `Color::`, `.fg(`
or `.bg(` anywhere else. Thresholds that pick a `Level` live in
`ui::statusbar::THRESHOLDS`, not in views.

## Frame

```
 L3MS   1 Overview  2 Models  3 Chat  4 Jobs  5 Usage  › Bench │ ⟳ reload R  ▷ bench b  ⚙ tune t  ⇩ download d
 <pane: one column of padding left and right>
 <message line: status left, the only key hints right>
 <status bar: resident model, VRAM, RAM, CPU, disk, governor, endpoint>
```

- **Five views, and only five.** Overview (home), Models (list beside
  details), Chat, Jobs (runs above, activity log below), Usage (requests,
  tokens, speed and busy time over days). A new screen must be
  one of these or a utility; adding a sixth view needs a decision-log entry.
- **Utility screens** (Bench, Download, Model files, Maintenance) are
  detours, not places: opened from the toolbar, a model row or Ctrl+P, shown
  as a `› Bench` crumb after the views, and Esc returns to where you were.
  Each is on its way to becoming a short form whose result lands in Jobs.
- **Keys:** bare `1`–`5` switch views whenever no text field has the
  keyboard (F1–F5 and Alt+1–5 also work, but terminals often swallow them).
  On narrow terminals inactive tabs shrink to their numbers.
- **Key hints:** listed once, on the message line, most useful first. Views
  draw none of their own and never repeat a toolbar key. Hints that do not fit
  drop from the end; the last one (`? help`, or the way out) stays.
- **Model list:** beside the Models view only; Tab brings it over any other
  view.
- **Panes have no outer border.** Structure comes from section titles and
  rules; boxes are reserved for stat tiles.

## Widgets (`src/ui/widgets.rs`)

Rendered reference: [`tests/golden/widgets-gallery.txt`](../tests/golden/widgets-gallery.txt).

| Widget | Shape | Rules |
| --- | --- | --- |
| `state_strip` | `Router  [● Serving]        model · :8080` | current state only, bracketed with a level glyph (`●` ok, `◐` warn, `✕` critical); context right-aligned |
| `rule` | dim `────` | under a view header only |
| `section` | **Title**  dim note | starts every block in a pane |
| `fact` | `label     value` | 9-cell dim label column |
| `meter` | `━━━━────` | a fraction of a known limit (VRAM, power, temp) |
| `spark` | `───▁▃▅█` | a trend over time; with under two samples it shows a meter |
| `bar` | label … value, then `████░░░` | memory and disk, two rows each |
| `Tile` | rounded box: value, detail, gauge | one reading per tile, value bold, detail dim; `Tile::missing` says why there is no value |
| `Table` | dim upper-case header, aligned columns | no borders; numbers right-aligned; one flexible column; columns drop by priority; selection highlights the full row |
| `key_hints` | `j/k move  Enter open` | the keys that apply here, in the message line or on a modal's last row |
| `armed` | ` D again ` amber badge | a two-press action waiting for its second key |
| `draw_rain` | falling half-width katakana | fills unused space only; deterministic per tick so goldens hold |
| `draw_text_section` | section title over wrapped text | prose panels (task state, results, guidance) |
| `modal_block` / `modal_block_styled` | rounded bordered box with title | overlays (Palette, Help, Config Editor, Sessions, Quit) |

## Copy

- Plain words, sentence case, no exclamation marks or shouting.
- Missing data says why: `not reported`, `measuring…`, `no model server running`,
  `request log unavailable`, never a blank.
- Units always: `86.5 tok/s`, `11.0 / 12.0 GB`, `49 °C`, `13.1 s`.
- Dash `–` for a value that does not apply in a table cell.

## Guard rails

- **Goldens:** `tests/golden/*.txt` hold text renders of the Overview, the
  Model view and the widget gallery at several sizes. Any visual change shows
  as a diff in review. After an intended change:
  `UPDATE_GOLDEN=1 cargo test -j 4 golden`.
- **Colour lint:** see Tokens.
- **Contrast:** `theme` tests keep text and accents at 4.5:1 or better.

## Changing direction

1. Write the new decision in the log below, with the date and why.
2. Update the principles, tokens or widget rules above.
3. Change `widgets.rs` and its gallery; regenerate goldens and read the diff.
4. Move views over. A view not yet moved is listed under "Not yet on the kit".

## Not yet on the kit

The utility screens (Bench, Download, Model files, Maintenance) still use
bordered `theme::block()` panels. Move each when it is next touched; the
utilities should become forms rather than be restyled.

## Decision log

- **2026-12-23 (VRAM alert)**: Red means something is wrong, so a profile that
  fills the card on purpose must not show it. Free-VRAM limits come from the
  loaded profile's command: 3/4 and 1/2 of its `-fitt` margin (512 when it has
  none), or 1,024 / 768 MiB with `--mmproj-on-demand`, which allocates during a
  request. The tile and the history graph use the same limits, and free VRAM
  never includes what the driver reserves.
- **2026-12-23 (Jobs list)**: Five entries instead of 14. New checks go into
  `maintenance/health-check.sh`, not into the list. The entries that only
  printed a `sudo` command moved to Help.
- **2026-12-23 (Context)**: The Chat header ends with context used against the
  limit. The count comes from the server's last reply. A message that would
  unload the running model needs a second Enter.
- **2026-12-23 (Chat header)**: One line replaces three. It names the model,
  the settings and the message count. The address and system prompt show only
  when changed; a missing connection shows in red. On narrow panes settings
  drop first.
- **2026-12-23 (Overview)**: The router line also shows who has the GPU slot
  and when the model unloads. Speed shows the newest bench number beside it,
  not a percentage: an old bench made a normal speed read as 172%.
- **2026-12-23 (Usage)**: Added a fifth view. The other four show what is
  happening now; Usage shows what happened over time. Cached tokens are always
  separate from tokens in, speed is weighted by tokens and shown per model, and
  busy time counts overlapping requests once. The router forgets its log on
  restart, so `l3ms-usage.timer` saves it to `~/.l3ms/usage.jsonl`: counts and
  timings only, never text.
- **2026-12-23 (later)**: Every shortcut is shown once. `? help` was on the
  Overview four times and each view had its own hint row above the message
  line. That row went back to content.
- **2026-12-23**: Jobs has two more states, `waiting` (in the GPU slot queue,
  with who holds it) and `refused`, both amber with a word. The model picker key
  is `Ctrl+T`: most terminals send `Ctrl+M` as Enter. A request the client
  dropped (499) reads `Left`, dim, and is not an error. Overview keeps
  as many stats as possible: a trim to five tiles was proposed and turned down
  ([review](tui-review-2026-12-23.md)).
- **2026-12-11**: Chat overhaul. The composer is a multiline `ChatComposer`
  (history recall with draft preservation, word and line editing, wrapped
  viewport) with slash commands (`/model`, `/think`, `/temp`, `/max`,
  `/sys`, `/clear`/`/new`, `/save`, `/sessions`, `/prompts`, `/connect`,
  `/detect`, `/overview`, `/models`, `/jobs`, `/help`) parsed on Enter and
  completed with Tab while typing the command token.
  `Shift+Enter`/`Ctrl+J` inserts a newline and bracketed paste inserts
  text without sending. `Ctrl+T` opens a fuzzy model picker modal
  (ranked filter, `Ctrl+L` loads the highlighted model on llama-swap,
  `Ctrl+R` refreshes) instead of cycling models. Replies stream as
  reasoning and content events: `<think>` blocks render as collapsible
  thought blocks (`v` toggles) with per-turn model, tok/s and elapsed
  badges, Markdown rendering for content, and live TTFT/token counts in
  the conversation heading. Construct animations (model-change decode,
  thinking wave, streaming cursor) stay deterministic at `tick = 0` for
  goldens. `Shift+Tab` and `Ctrl+1-5` switch views and `Esc Esc` steps
  back, as before.
- **2026-12-09 (later)**: The Model view says which build runs a profile and
  how well it holds the model, next to how fast it is. `build` is the
  engine checkout's `git describe`, commit date and `upstream +N` against
  local remote refs, with the fetch age so a stale count reads as stale
  (bundles say their `BUILD.json` version); it is read on refresh, never
  per frame, and the TUI never fetches. `quality` is the newest
  teacher-forced top-1 row for the profile (`logs/results/*/kld.jsonl`)
  and always carries its reference and noise floor: a bare `94.3%` reads
  as a failing grade when it is near the floor of what the method can
  show. No colour on it: the figure needs its scale, not a verdict. Bench
  rows gain a `BUILD` column so a speed change can be traced to a refresh.
  Unmeasured profiles say how to measure them.
  Facts that wrap hang under the value (`widgets::fact_wrapped`), never
  under the label column. Bench history also reads the paired A/B rows in
  `logs/results/*.jsonl`, but only an arm that names its profile
  (`"profile"`) joins that profile's history: a switch arm is not the
  served config. The `BUILD` cell is the llama.cpp build number or a
  short commit; the full describe stays in the `build` fact.
- **2026-12-09**: Construct theme ("make it uber cool, matrix"). Palette
  moved to a near-black surface with `#00FF41` phosphor; unused space on
  the Overview, the hero header and the Model view fills with digital
  rain; the wordmark gets a scanline; the hero status line decodes from
  rain glyphs when the router state changes. Alongside: `state_strip`
  shows only the current state (it spent a whole row listing all of
  them); VRAM is a tile again and leaves Memory and disk (still shown
  once), with the prompt-cache share folded into Speed; a refused API
  key is its own `Key rejected` state with the fix, not `Offline`;
  blank tiles drop while the router is down; PCIe below full speed turns
  red only while the GPU works; request token counts use `compact`;
  two-press keys get the `armed` badge and a Help section; Chat shows
  streaming once, with live tok/s; Model view adds a VRAM fit line and a
  bench trend. Same day, after review: full rain was too loud beside the
  requests table, so space next to data gets `Rain::Faint` and all rain
  stops while a model works. Numbers first still wins.

- **2026-12-07 (evening)**: Overview trimmed from nine tiles to a balanced 2×4
  grid (VRAM lives once in Memory and disk with free MiB shown, reclaiming five
  rows for Recent requests, plus Overview key hints and toolbar shortcuts); Chat
  migrated onto the borderless widget kit (`src/ui/chat.rs`) with auto-scroll
  and scrollback; Jobs extracted to `src/ui/jobs.rs`; modals unified onto
  rounded borders (`widgets::modal_block`) with an upgraded Command Palette;
  and `Tune` (`t`) enabled in the toolbar and command registry.
- **2026-12-07 (later)**: The serve-config editor is a modal over Models
  (`e`), not a fifth view. Settings come from the schemas, never typed in
  the TUI: a build's allowed values become a dropdown, numbers get the
  overlay's suggestions plus custom, and every dropdown ends with the
  engine default. Nothing is written without a diff review; saving backs
  up, writes, runs the config check and restores on failure. Restarting
  the server is a separate key because it evicts the resident model.
- **2026-12-07**: Models became a full-width table (the list is the view),
  and the sidebar shows only on Tab. Live engine numbers come from the
  model server's own metrics on the inference port, never through the
  router. Tuning is delegated to an agent in a herdr tab, not built as a
  TUI form.
- **2026-12-06 (later)**: Four views, not nine. Fixed per-feature tabs were
  retired in October and crept back as a nine-tab strip; the user chose
  Overview, Models, Chat and Jobs. Bench, Download, Files and Maint became
  utility screens with Esc back; Log folded into Jobs. Engines are now what
  media profiles route to, not any entry with `proxy:`.
- **2026-12-06**: Utility-dashboard direction, modelled on Strata's own TUI.
  Overview becomes view 1 and the startup view; System view retired into it.
  Bare digits switch views. Panes lose their outer borders; tiles keep
  rounded boxes. Widget kit, goldens and colour lint added so the look lives
  in one place.
- **2026-10-15**: herdr-like shell: sidebar sections, toolbar utilities,
  status bar ([workbench design](workbench-design.md)).
- **Earlier**: Signal / 03 palette ([interface direction](.archive/interface-direction.md)).

## ASCII & Linux console mode (`src/ui/glyphs.rs`, `src/theme.rs`)

When running on a limited console such as the Linux text VT in headless mode
(`TERM=linux`, `vt*`, `dumb`) or when invoked with `l3ms --ascii` /
`L3MS_ASCII=1` / `L3MS_GLYPHS=ascii`:

- Every UI glyph routes through `src/ui/glyphs.rs` and degrades to pure 7-bit
  ASCII (`+ - |` box borders, `=`/`-` meters, `#`/`.` bars, `._-=+*#@`
  sparklines, `|/-\` spinners, `*`/`!`/`x`/`o` dots). There is no wordmark: the toolbar
  badge already says L3MS (2026-12-23).
- Digital rain defaults to `off` on ASCII consoles unless `L3MS_RAIN=ascii` is
  explicitly set; katakana never renders in ASCII mode.
- `src/theme.rs` drops 24-bit RGB tokens to a 16-color Construct ANSI palette
  (`ColorMode::Ansi16`, or `ColorMode::NoColor` when `NO_COLOR` / `L3MS_COLOR=none`
  is set). Over SSH from a modern terminal, Yeti being headless does not force
  ASCII unless requested.
