//! Usage: what the models did today and over time, from the saved history.

use ratatui::{
    layout::{Constraint, Direction, Layout, Rect},
    text::{Line, Span},
    widgets::Paragraph,
    Frame,
};

use unicode_width::UnicodeWidthStr;

use crate::theme::{self, Level};
use crate::ui::glyphs;
use crate::ui::widgets::{self, compact, ratio, Cell, Column, Gauge, Table, Tile};
use crate::usage::{duration, DayUsage, Totals, UsageRange, UsageReport};

pub struct UsageViewData<'a> {
    /// `None` until the history was read.
    pub report: Option<&'a UsageReport>,
    pub range: UsageRange,
    pub error: Option<&'a str>,
}

const MODEL_COLUMNS: &[Column] = &[
    Column::left("MODEL", 0, 0),
    Column::right("REQS", 6, 1),
    Column::right("FAILED", 6, 4),
    Column::right("IN", 8, 2),
    Column::right("CACHED", 8, 3),
    Column::right("OUT", 8, 0),
    Column::right("READ/S", 7, 4),
    Column::right("TOK/S", 7, 0),
    Column::right("BUSY", 8, 1),
];

fn rate(value: Option<f64>) -> String {
    value.map_or_else(|| glyphs::dash().to_owned(), |rate| format!("{rate:.0}"))
}

pub fn draw(frame: &mut Frame, area: Rect, data: &UsageViewData) {
    let inner = widgets::padded(area);
    if inner.height < 3 || inner.width < 20 {
        return;
    }
    let tail = match data.report {
        Some(report) if report.days.len() < 30 => report
            .days
            .last()
            .map_or_else(String::new, |day| format!("recorded since {}", day.label)),
        Some(_) => String::new(),
        None => format!("reading history{}", glyphs::ellipsis()),
    };
    let mut header = vec![Span::styled("Usage  ", theme::dim())];
    for (index, name) in UsageRange::NAMES.iter().enumerate() {
        header.push(if index == data.range as usize {
            Span::styled(format!("[{name}]"), theme::title())
        } else {
            Span::styled(format!(" {name} "), theme::dim())
        });
        header.push(Span::raw(" "));
    }
    let used: usize = header.iter().map(|span| span.width()).sum();
    let room = (inner.width as usize).saturating_sub(used);
    if tail.width() <= room {
        header.push(Span::styled(format!("{tail:>room$}"), theme::dim()));
    }
    let mut lines = vec![Line::from(header), widgets::rule(inner.width)];
    // The saved history still shows below when the router cannot be read.
    if let Some(error) = data.error {
        lines.push(Line::styled(
            widgets::clip(error, inner.width as usize),
            theme::warning(),
        ));
    }
    let header_height = lines.len() as u16;
    frame.render_widget(
        Paragraph::new(lines),
        Rect {
            height: header_height,
            ..inner
        },
    );
    let Some(report) = data.report else {
        return;
    };
    let body = Rect {
        y: inner.y + header_height,
        height: inner.height - header_height,
        ..inner
    };
    let summary = report.range(data.range);
    let tiles = tiles(&summary.total);
    let tile_rows = widgets::tile_rows(tiles.len(), body.width)
        .min(body.height.saturating_sub(8) / widgets::TILE_HEIGHT);
    let model_rows = summary.models.len().max(1) as u16 + 2;
    let parts = Layout::default()
        .direction(Direction::Vertical)
        .constraints([
            Constraint::Length(tile_rows * widgets::TILE_HEIGHT),
            Constraint::Length(u16::from(tile_rows > 0)),
            Constraint::Max(model_rows),
            Constraint::Length(1),
            Constraint::Min(5),
        ])
        .split(body);
    widgets::draw_tiles(frame, parts[0], &tiles);
    draw_models(frame, parts[2], &summary.models);
    draw_days(frame, parts[4], &report.days);
}

fn tiles(total: &Totals) -> [Tile; 5] {
    let prompt = total.input + total.cached;
    let tile = |title, value, detail, gauge| Tile {
        title,
        value,
        detail,
        level: Level::Ok,
        gauge,
    };
    [
        Tile {
            level: if total.failed > 0 {
                Level::Warn
            } else {
                Level::Ok
            },
            ..tile(
                "Requests",
                total.requests.to_string(),
                format!("{} failed", total.failed),
                Gauge::Meter(ratio(total.requests - total.failed, total.requests)),
            )
        },
        tile(
            "Tokens in",
            compact(total.input),
            format!("read at {} tok/s", rate(total.read_tps)),
            Gauge::Meter(ratio(total.input, prompt)),
        ),
        tile(
            "Cached",
            compact(total.cached),
            format!("{:.0} % of prompts", ratio(total.cached, prompt) * 100.0),
            Gauge::Meter(ratio(total.cached, prompt)),
        ),
        tile(
            "Tokens out",
            compact(total.output),
            format!("written at {} tok/s", rate(total.write_tps)),
            Gauge::Empty,
        ),
        tile(
            "Busy",
            duration(total.busy_secs),
            "answering requests".into(),
            Gauge::Empty,
        ),
    ]
}

/// The row of usage tiles on Overview.
pub fn overview_tiles(report: &UsageReport) -> Vec<Tile> {
    let today = &report.range(UsageRange::Today).total;
    let week = &report.range(UsageRange::Week).total;
    // Oldest first, as sparklines read.
    let spark = |value: fn(&DayUsage) -> u64| {
        let mut values: Vec<u64> = report.days.iter().take(7).map(value).collect();
        values.reverse();
        let max = values.iter().copied().max().unwrap_or(0);
        Gauge::Spark(values, max)
    };
    let [requests, input, _, output, busy] = tiles(today);
    vec![
        Tile {
            title: "Today",
            value: format!("{} requests", requests.value),
            ..requests
        },
        Tile {
            title: "In today",
            detail: format!("+{} cached", compact(today.cached)),
            gauge: spark(|day| day.input),
            ..input
        },
        Tile {
            title: "Out today",
            gauge: spark(|day| day.output),
            ..output
        },
        Tile {
            title: "Busy today",
            ..busy
        },
        Tile {
            title: "Last 7 days",
            value: format!("{} tokens", compact(week.input + week.output)),
            detail: format!("busy {}", duration(week.busy_secs)),
            level: Level::Ok,
            gauge: spark(|day| day.input + day.output),
        },
    ]
}

fn draw_models(frame: &mut Frame, area: Rect, models: &[(String, Totals)]) {
    if area.height < 2 {
        return;
    }
    frame.render_widget(
        Paragraph::new(widgets::section("By model", None)),
        Rect { height: 1, ..area },
    );
    let area = Rect {
        y: area.y + 1,
        height: area.height - 1,
        ..area
    };
    if models.is_empty() {
        frame.render_widget(
            Paragraph::new(Line::styled("No requests in this period.", theme::dim())),
            area,
        );
        return;
    }
    let rows: Vec<Vec<Cell>> = models
        .iter()
        .map(|(model, totals)| {
            vec![
                Cell::new(model.clone()),
                Cell::new(totals.requests.to_string()),
                if totals.failed > 0 {
                    Cell::styled(totals.failed.to_string(), theme::warning())
                } else {
                    Cell::styled("0", theme::dim())
                },
                Cell::new(compact(totals.input)),
                Cell::styled(compact(totals.cached), theme::dim()),
                Cell::new(compact(totals.output)),
                Cell::new(rate(totals.read_tps)),
                Cell::styled(rate(totals.write_tps), theme::title()),
                Cell::new(duration(totals.busy_secs)),
            ]
        })
        .collect();
    widgets::draw_table(
        frame,
        area,
        &Table {
            columns: MODEL_COLUMNS,
            rows: &rows,
            selected: None,
            flex_min: 16,
            flex_max: 40,
        },
    );
}

/// One bar per day, newest first; bars scale to the busiest day shown.
fn draw_days(frame: &mut Frame, area: Rect, days: &[DayUsage]) {
    if area.height < 2 {
        return;
    }
    let shown = &days[..days.len().min(area.height as usize - 1)];
    let tokens = |day: &DayUsage| day.input + day.output;
    let max = shown.iter().map(tokens).max().unwrap_or(0);
    let bar_width = (area.width as usize).saturating_sub(45).clamp(8, 60);
    let mut lines = vec![widgets::section(
        "Tokens per day",
        Some("in + out, cached not counted".into()),
    )];
    for day in shown {
        let mut line = Line::from(vec![Span::styled(
            format!("{} {:>8}  ", day.label, compact(tokens(day))),
            theme::text(),
        )]);
        line.spans
            .extend(widgets::meter(ratio(tokens(day), max), bar_width, Level::Ok).spans);
        line.spans.push(Span::styled(
            format!(
                "  {} in{}{} out",
                compact(day.input),
                glyphs::sep(),
                compact(day.output)
            ),
            theme::dim(),
        ));
        lines.push(line);
    }
    frame.render_widget(Paragraph::new(lines), area);
}
