//! The L3MS widget kit: every visual building block a view may use.
//!
//! Views compose these and `theme` styles; they do not draw borders, bars or
//! tables of their own. The rules each widget follows are written down in
//! `docs/tui-design-language.md`, and `tests/golden/widgets-gallery.txt` is
//! the rendered reference.
//!
//! - text: [`clip`], [`compact`], [`ratio`]
//! - lines: [`rule`], [`section`], [`state_strip`], [`key_hints`], [`armed`],
//!   [`fact`]
//! - gauges: [`meter`], [`spark`], [`bar`]
//! - panels: [`Tile`] with [`draw_tiles`], [`Table`] with [`draw_table`],
//!   [`draw_text_section`]
//! - ambience: [`draw_rain`] fills empty space; decoration only

use ratatui::{
    layout::{Constraint, Direction, Layout, Rect},
    style::{Modifier, Style},
    text::{Line, Span},
    widgets::{Block, Borders, Paragraph, Wrap},
    Frame,
};
use unicode_width::UnicodeWidthStr;

use crate::theme::{self, Level};
use crate::ui::glyphs;

// ---------------------------------------------------------------- text

/// Clip to `width` terminal cells, ending in `…` (or `...`/`.` in ASCII mode) when cut.
pub fn clip(text: &str, width: usize) -> String {
    if text.width() <= width {
        return text.to_owned();
    }
    if width == 0 {
        return String::new();
    }
    let suffix = if glyphs::is_ascii() {
        if width >= 4 {
            "..."
        } else {
            "."
        }
    } else {
        "…"
    };
    let suffix_width = suffix.width();
    let budget = width.saturating_sub(suffix_width);
    let mut clipped = String::new();
    for character in text.chars() {
        let cw = unicode_width::UnicodeWidthChar::width(character).unwrap_or(0);
        if clipped.width() + cw > budget {
            break;
        }
        clipped.push(character);
    }
    clipped.push_str(suffix);
    clipped
}

/// `1820`, `26.7k`, `1.2M`.
pub fn compact(count: u64) -> String {
    match count {
        0..=9_999 => count.to_string(),
        10_000..=999_999 => format!("{:.1}k", count as f64 / 1000.0),
        _ => format!("{:.1}M", count as f64 / 1_000_000.0),
    }
}

/// `used / total`, or 0 when the total is unknown.
pub fn ratio(used: u64, total: u64) -> f64 {
    if total == 0 {
        0.0
    } else {
        used as f64 / total as f64
    }
}

fn pad_between(left: Vec<Span<'static>>, right: Span<'static>, width: usize) -> Line<'static> {
    let used: usize = left.iter().map(|span| span.width()).sum();
    let mut spans = left;
    if used + right.width() < width {
        spans.push(Span::raw(" ".repeat(width - used - right.width())));
        spans.push(right);
    }
    Line::from(spans)
}

// ---------------------------------------------------------------- lines

/// A dim full-width rule under a header.
pub fn rule(width: u16) -> Line<'static> {
    Line::from(Span::styled(
        glyphs::rule_str().repeat(width as usize),
        theme::dim(),
    ))
}

/// Section heading: bold title, then an optional dim note.
pub fn section(title: &str, note: Option<String>) -> Line<'static> {
    let mut spans = vec![Span::styled(title.to_owned(), theme::title())];
    if let Some(note) = note {
        spans.push(Span::styled(format!("  {note}"), theme::dim()));
    }
    Line::from(spans)
}

/// `Router  [● Serving]        model · :8080`: the label, then the current
/// state as a bracketed word with a glyph for its level, so it reads without
/// colour. `states` names every state and `active` picks one. `tail` is
/// right-aligned when it fits.
pub fn state_strip(
    label: &str,
    states: &[&str],
    active: usize,
    level: Level,
    tail: &str,
    width: u16,
) -> Line<'static> {
    let state = states.get(active).copied().unwrap_or("?");
    let (glyph, style) = match level {
        Level::Ok => (glyphs::dot_ok(), theme::title()),
        Level::Warn => (
            glyphs::dot_warn(),
            Level::Warn.style().add_modifier(Modifier::BOLD),
        ),
        Level::Critical => (
            glyphs::dot_crit(),
            Level::Critical.style().add_modifier(Modifier::BOLD),
        ),
    };
    let spans = vec![
        Span::styled(format!("{label}  "), theme::dim()),
        Span::styled(format!("[{glyph} {state}]"), style),
    ];
    pad_between(
        spans,
        Span::styled(tail.to_owned(), theme::text()),
        width as usize,
    )
}

/// ` D again ` badge for a confirmation waiting on its second key press.
pub fn armed(keys: &str) -> Span<'static> {
    Span::styled(format!(" {keys} again "), theme::armed())
}

/// `j/k move  Enter open  s stop`: keys in text colour, actions dim.
pub fn key_hints(hints: &[(&str, &str)]) -> Line<'static> {
    let mut spans = Vec::new();
    for (index, (key, action)) in hints.iter().enumerate() {
        if index > 0 {
            spans.push(Span::raw("  "));
        }
        spans.push(Span::styled((*key).to_owned(), theme::text()));
        spans.push(Span::styled(format!(" {action}"), theme::dim()));
    }
    Line::from(spans)
}

/// The [`key_hints`] that fit `width`. Hints come most useful first; they drop
/// from the end, but the last one (`? help`, or the way out) always stays.
pub fn key_hints_fitting<'a>(hints: &[(&'a str, &'a str)], width: usize) -> Option<Line<'static>> {
    let mut shown = hints.to_vec();
    while !shown.is_empty() {
        let line = key_hints(&shown);
        if line.width() <= width {
            return Some(line);
        }
        shown.remove(shown.len().saturating_sub(2));
    }
    None
}

/// Width of the label column in [`fact`] rows.
pub const FACT_LABEL_WIDTH: usize = 9;

/// `server    strata · 0.1.66`: a dim label column, then the value.
pub fn fact(label: &str, value: &str) -> Line<'static> {
    Line::from(vec![
        Span::styled(format!("{label:<FACT_LABEL_WIDTH$} "), theme::dim()),
        Span::styled(value.to_owned(), theme::text()),
    ])
}

/// [`fact`] word-wrapped to `width` with a hanging indent: continuation rows
/// start under the value, not under the label. Each row fits `width`, so a
/// wrapping `Paragraph` and [`wrapped_height`] leave them alone (a single word
/// wider than the value column still breaks there).
pub fn fact_wrapped(label: &str, value: &str, width: u16) -> Vec<Line<'static>> {
    let indent = FACT_LABEL_WIDTH + 1;
    let room = (width as usize).saturating_sub(indent).max(10);
    let mut rows: Vec<String> = vec![String::new()];
    for word in value.split(' ') {
        let current = rows.last_mut().expect("one row");
        let needed = if current.is_empty() {
            word.width()
        } else {
            current.width() + 1 + word.width()
        };
        if needed <= room || current.is_empty() {
            if !current.is_empty() {
                current.push(' ');
            }
            current.push_str(word);
        } else {
            rows.push(word.to_owned());
        }
    }
    rows.into_iter()
        .enumerate()
        .map(|(index, row)| {
            let head = if index == 0 {
                format!("{label:<FACT_LABEL_WIDTH$} ")
            } else {
                " ".repeat(indent)
            };
            Line::from(vec![
                Span::styled(head, theme::dim()),
                Span::styled(row, theme::text()),
            ])
        })
        .collect()
}

/// Rows `lines` take when word-wrapped to `width`: greedy, like the
/// `Paragraph` wrap it sizes for. Lets a view place what follows right
/// below wrapped text instead of guessing.
pub fn wrapped_height(lines: &[Line], width: u16) -> u16 {
    let width = width.max(1) as usize;
    let mut rows = 0usize;
    for line in lines {
        let text: String = line
            .spans
            .iter()
            .map(|span| span.content.as_ref())
            .collect();
        let mut used = 0usize;
        let mut line_rows = 1usize;
        for word in text.split(' ') {
            let word_width = word.width();
            let needed = if used == 0 {
                word_width
            } else {
                used + 1 + word_width
            };
            if needed <= width {
                used = needed;
            } else if word_width > width {
                // A word longer than the row breaks across rows.
                let total = if used == 0 {
                    word_width
                } else {
                    used + 1 + word_width
                };
                line_rows += total.saturating_sub(1) / width;
                used = total % width;
            } else {
                line_rows += 1;
                used = word_width;
            }
        }
        rows += line_rows;
    }
    rows.min(u16::MAX as usize) as u16
}

// ---------------------------------------------------------------- gauges

/// Thin full-width meter: `━━━━────` (or `====----` in ASCII).
pub fn meter(fraction: f64, width: usize, level: Level) -> Line<'static> {
    let filled = ((fraction.clamp(0.0, 1.0) * width as f64).round() as usize).min(width);
    Line::from(vec![
        Span::styled(glyphs::meter_filled().repeat(filled), level.fill()),
        Span::styled(glyphs::meter_empty().repeat(width - filled), theme::dim()),
    ])
}

/// Right-aligned sparkline of the newest `width` values, scaled to `max`.
/// With fewer than two samples there is no trend yet, so it shows the one
/// reading as a [`meter`] instead of an almost empty line.
pub fn spark(values: &[u64], max: u64, width: usize, level: Level) -> Line<'static> {
    let bars_table = glyphs::spark_chars();
    let max = max.max(1);
    if values.len() < 2 {
        let last = values.last().copied().unwrap_or(0);
        return meter(last as f64 / max as f64, width, level);
    }
    let shown = &values[values.len().saturating_sub(width)..];
    let bars: String = shown
        .iter()
        .map(|value| bars_table[((*value).min(max) * 7 / max) as usize])
        .collect();
    Line::from(vec![
        Span::styled(glyphs::rule_str().repeat(width - shown.len()), theme::dim()),
        Span::styled(bars, level.fill()),
    ])
}

/// Two rows: `label            value`, then a solid `█████░░░` (or `#####...`) bar.
pub fn bar(
    label: &str,
    value: &str,
    fraction: f64,
    level: Level,
    width: usize,
) -> [Line<'static>; 2] {
    let label = clip(label, width.saturating_sub(value.width() + 2));
    let head = pad_between(
        vec![Span::styled(label, theme::text())],
        Span::styled(value.to_owned(), level.style()),
        width,
    );
    let filled = ((fraction.clamp(0.0, 1.0) * width as f64).round() as usize).min(width);
    [
        head,
        Line::from(vec![
            Span::styled(glyphs::bar_filled().repeat(filled), level.fill()),
            Span::styled(glyphs::bar_empty().repeat(width - filled), theme::dim()),
        ]),
    ]
}

// ---------------------------------------------------------------- tiles

/// The bottom line of a tile.
#[derive(Debug, Clone, PartialEq)]
pub enum Gauge {
    /// Fraction filled, 0.0–1.0.
    Meter(f64),
    /// Recent values, oldest first, scaled to the given max.
    Spark(Vec<u64>, u64),
    /// Nothing measured.
    Empty,
}

/// A stat tile: rounded box, title, one bold value, one dim detail, a gauge.
#[derive(Debug, Clone, PartialEq)]
pub struct Tile {
    pub title: &'static str,
    pub value: String,
    pub detail: String,
    pub level: Level,
    pub gauge: Gauge,
}

impl Tile {
    /// A tile for a reading the machine did not report.
    pub fn missing(title: &'static str, detail: &str) -> Self {
        Self {
            title,
            value: glyphs::dash().into(),
            detail: detail.into(),
            level: Level::Ok,
            gauge: Gauge::Empty,
        }
    }
}

pub const TILE_HEIGHT: u16 = 5;
pub const TILE_MIN_WIDTH: u16 = 22;

/// Tiles per row for a pane `width` wide: up to five (10 tiles = 5x2 on wide screens).
pub fn tiles_per_row(width: u16) -> usize {
    (width / TILE_MIN_WIDTH).clamp(1, 5) as usize
}

/// Rows of tiles needed for `count` tiles in a pane `width` wide.
pub fn tile_rows(count: usize, width: u16) -> u16 {
    count.div_ceil(tiles_per_row(width)) as u16
}

/// Lay `tiles` out in a grid filling `area` row by row. Tiles that do not fit
/// in the area's height are left out.
pub fn draw_tiles(frame: &mut Frame, area: Rect, tiles: &[Tile]) {
    let per_row = tiles_per_row(area.width);
    let rows = (area.height / TILE_HEIGHT) as usize;
    for (row, chunk) in tiles.chunks(per_row).take(rows).enumerate() {
        let row_area = Rect::new(
            area.x,
            area.y + row as u16 * TILE_HEIGHT,
            area.width,
            TILE_HEIGHT,
        );
        let cells = Layout::default()
            .direction(Direction::Horizontal)
            .constraints(vec![Constraint::Ratio(1, per_row as u32); per_row])
            .spacing(1)
            .split(row_area);
        for (tile, cell) in chunk.iter().zip(cells.iter()) {
            draw_tile(frame, *cell, tile);
        }
    }
}

pub fn draw_tile(frame: &mut Frame, area: Rect, tile: &Tile) {
    let block = Block::default()
        .borders(Borders::ALL)
        .border_set(glyphs::border_set())
        .border_style(theme::border())
        .title(Span::styled(format!(" {} ", tile.title), theme::text()));
    let inner = block.inner(area);
    frame.render_widget(block, area);
    if inner.height == 0 || inner.width == 0 {
        return;
    }
    let width = inner.width as usize;
    let lines = vec![
        Line::from(Span::styled(
            clip(&tile.value, width),
            tile.level.style().add_modifier(Modifier::BOLD),
        )),
        Line::from(Span::styled(clip(&tile.detail, width), theme::dim())),
        match &tile.gauge {
            Gauge::Meter(fraction) => meter(*fraction, width, tile.level),
            Gauge::Spark(values, max) => spark(values, *max, width, tile.level),
            Gauge::Empty => {
                Line::from(Span::styled(glyphs::rule_str().repeat(width), theme::dim()))
            }
        },
    ];
    frame.render_widget(Paragraph::new(lines), inner);
}

// ---------------------------------------------------------------- tables

/// A table column. Width 0 marks the one flexible column.
#[derive(Debug, Clone, Copy)]
pub struct Column {
    pub title: &'static str,
    pub width: usize,
    /// Columns drop on narrow panes from the highest priority number down;
    /// priority 0 never drops.
    pub priority: u8,
    pub right: bool,
}

impl Column {
    pub const fn left(title: &'static str, width: usize, priority: u8) -> Self {
        Self {
            title,
            width,
            priority,
            right: false,
        }
    }

    pub const fn right(title: &'static str, width: usize, priority: u8) -> Self {
        Self {
            title,
            width,
            priority,
            right: true,
        }
    }
}

/// One cell: text and its style.
#[derive(Debug, Clone, PartialEq)]
pub struct Cell {
    pub text: String,
    pub style: Style,
}

impl Cell {
    pub fn new(text: impl Into<String>) -> Self {
        Self {
            text: text.into(),
            style: theme::text(),
        }
    }

    pub fn styled(text: impl Into<String>, style: Style) -> Self {
        Self {
            text: text.into(),
            style,
        }
    }
}

/// A plain, borderless table: dim upper-case header, aligned columns,
/// low-priority columns dropped to fit, optional selected row.
pub struct Table<'a> {
    pub columns: &'a [Column],
    pub rows: &'a [Vec<Cell>],
    pub selected: Option<usize>,
    /// Minimum width of the flexible column before columns drop.
    pub flex_min: usize,
    /// Widest the flexible column grows.
    pub flex_max: usize,
}

/// Indices of the columns that fit in `width`, and the flexible width.
pub fn fit_columns(
    columns: &[Column],
    width: usize,
    flex_min: usize,
    flex_max: usize,
) -> (Vec<usize>, usize) {
    let has_flex = columns.iter().any(|column| column.width == 0);
    let fixed = |shown: &[usize]| -> usize { shown.iter().map(|&i| columns[i].width + 1).sum() };
    let mut shown: Vec<usize> = (0..columns.len()).collect();
    let top = columns
        .iter()
        .map(|column| column.priority)
        .max()
        .unwrap_or(0);
    for drop_level in (1..=top).rev() {
        let need = fixed(&shown) + if has_flex { flex_min + 1 } else { 0 };
        if need <= width {
            break;
        }
        shown.retain(|&i| columns[i].priority < drop_level);
    }
    let flex = if has_flex {
        width
            .saturating_sub(fixed(&shown) + 1)
            .clamp(flex_min.min(width), flex_max)
    } else {
        0
    };
    (shown, flex)
}

/// Draw `table` into `area`. The view scrolls so the selected row stays
/// visible. Returns the number of body rows that fit.
pub fn draw_table(frame: &mut Frame, area: Rect, table: &Table) -> usize {
    if area.height == 0 {
        return 0;
    }
    let width = area.width as usize;
    let (shown, flex) = fit_columns(table.columns, width, table.flex_min, table.flex_max);
    let cell = |index: usize, text: &str| -> String {
        let column = &table.columns[index];
        let width = if column.width == 0 {
            flex
        } else {
            column.width
        };
        let text = clip(text, width);
        let pad = width.saturating_sub(text.width());
        if column.right {
            format!("{}{text} ", " ".repeat(pad))
        } else {
            format!("{text}{} ", " ".repeat(pad))
        }
    };
    let mut lines = vec![Line::from(
        shown
            .iter()
            .map(|&i| Span::styled(cell(i, table.columns[i].title), theme::dim()))
            .collect::<Vec<_>>(),
    )];
    let body = area.height as usize - 1;
    let offset = table
        .selected
        .map_or(0, |selected| (selected + 1).saturating_sub(body));
    for (index, row) in table.rows.iter().enumerate().skip(offset).take(body) {
        let selected = table.selected == Some(index);
        let mut spans: Vec<Span> = shown
            .iter()
            .map(|&i| {
                let item = row.get(i).cloned().unwrap_or_else(|| Cell::new(""));
                let style = if selected {
                    theme::selected()
                } else {
                    item.style
                };
                Span::styled(cell(i, &item.text), style)
            })
            .collect();
        if selected {
            let used: usize = spans.iter().map(|span| span.width()).sum();
            spans.push(Span::styled(
                " ".repeat(width.saturating_sub(used)),
                theme::selected(),
            ));
        }
        lines.push(Line::from(spans));
    }
    frame.render_widget(Paragraph::new(lines), area);
    body
}

/// A section heading over wrapped body text, for prose panels (task state,
/// results, guidance).
pub fn draw_text_section(frame: &mut Frame, area: Rect, title: &str, body: &str, style: Style) {
    if area.height == 0 {
        return;
    }
    let mut lines = vec![section(title, None)];
    lines.extend(
        body.lines()
            .map(|line| Line::from(Span::styled(line.to_owned(), style))),
    );
    frame.render_widget(Paragraph::new(lines).wrap(Wrap { trim: false }), area);
}

/// Bordered modal block with rounded corners and focused border style.
pub fn modal_block<'a>(title: impl Into<String>) -> Block<'a> {
    modal_block_styled(title, theme::border_focused())
}

/// Bordered modal block with rounded corners, dark surface, and a custom border style.
pub fn modal_block_styled<'a>(title: impl Into<String>, border_style: Style) -> Block<'a> {
    Block::default()
        .style(theme::surface())
        .borders(Borders::ALL)
        .border_set(glyphs::border_set())
        .border_style(border_style)
        .title(Span::styled(format!(" {} ", title.into()), theme::title()))
}

/// Fill `area` with digital rain. Views call it for space they have nothing
/// to show in, never under text. `seed` keeps neighbouring fields from
/// raining in step. `L3MS_RAIN=off` turns it off; `ascii` avoids katakana.
pub fn draw_rain(
    frame: &mut Frame,
    area: Rect,
    tick: u64,
    seed: u64,
    rain: crate::ui::brand::Rain,
) {
    if area.width == 0 || area.height == 0 {
        return;
    }
    let lines = crate::ui::brand::rain_lines(area.width, area.height, tick, seed, rain);
    if !lines.is_empty() {
        frame.render_widget(Paragraph::new(lines), area);
    }
}

/// The pane's content area: one column of padding left and right, as every
/// dashboard-style view uses.
pub fn padded(area: Rect) -> Rect {
    Rect::new(
        area.x + 1.min(area.width),
        area.y,
        area.width.saturating_sub(2),
        area.height,
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn clip_counts_cells_and_marks_cuts() {
        assert_eq!(clip("qwen38-flash", 20), "qwen38-flash");
        assert_eq!(clip("qwen38-flash-next-plat", 8), "qwen38-…");
        assert_eq!(clip("abc", 0), "");
    }

    #[test]
    fn wrapped_facts_hang_under_the_value_and_fit_the_width() {
        let text =
            |line: &Line| -> String { line.spans.iter().map(|s| s.content.as_ref()).collect() };
        let lines = fact_wrapped(
            "quality",
            "top-1 94.3% vs llama.cpp f16, same GGUF · floor 99.7%",
            40,
        );
        assert!(lines.len() > 1);
        assert!(text(&lines[0]).starts_with("quality   top-1"));
        for line in &lines[1..] {
            assert!(text(line).starts_with(&" ".repeat(FACT_LABEL_WIDTH + 1)));
        }
        assert!(lines.iter().all(|line| text(line).width() <= 40));
        assert_eq!(wrapped_height(&lines, 40) as usize, lines.len());
        assert_eq!(fact_wrapped("idle", "never unloads", 80).len(), 1);
    }

    #[test]
    fn columns_drop_by_priority_and_keep_the_flex_column() {
        let columns = [
            Column::left("TIME", 8, 0),
            Column::left("MODEL", 0, 0),
            Column::right("CACHED", 6, 2),
            Column::right("TOK/S", 6, 0),
            Column::right("DRAFT", 5, 1),
        ];
        let (wide, flex) = fit_columns(&columns, 80, 10, 28);
        assert_eq!(wide, vec![0, 1, 2, 3, 4]);
        assert_eq!(flex, 28);
        let (narrow, flex) = fit_columns(&columns, 30, 10, 28);
        assert_eq!(narrow, vec![0, 1, 3]);
        assert!(flex >= 10);
    }

    #[test]
    fn wrapped_height_counts_wrapped_rows() {
        let lines = [
            Line::from("short"),
            Line::from("Fastest speculative-decoding Gemma 4 profile on this GPU"),
            Line::from(""),
        ];
        assert_eq!(wrapped_height(&lines, 80), 3);
        assert_eq!(wrapped_height(&lines, 30), 4);
    }

    #[test]
    fn a_single_sample_spark_reads_as_a_meter() {
        let line = spark(&[50], 100, 10, Level::Ok);
        let text: String = line
            .spans
            .iter()
            .map(|span| span.content.as_ref())
            .collect();
        assert_eq!(text, "━━━━━─────");
        let line = spark(&[0, 100], 100, 4, Level::Ok);
        let text: String = line
            .spans
            .iter()
            .map(|span| span.content.as_ref())
            .collect();
        assert_eq!(text, "──▁█");
    }

    #[test]
    fn modal_block_repaints_dark_surface_after_clear() {
        let mut terminal =
            ratatui::Terminal::new(ratatui::backend::TestBackend::new(20, 6)).unwrap();
        terminal
            .draw(|frame| {
                let area = frame.area();
                frame.render_widget(ratatui::widgets::Clear, area);
                frame.render_widget(modal_block("Test"), area);
            })
            .unwrap();
        let buffer = terminal.backend().buffer();
        assert_eq!(buffer[(1, 1)].style().bg, theme::surface().bg);
    }
}
