//! Jobs view: recorded runs table above, activity log below, built from `widgets`.

use std::collections::VecDeque;

use ratatui::{layout::Rect, style::Style, text::Line, widgets::Paragraph, Frame};

use crate::theme;
use crate::ui::{
    glyphs,
    widgets::{self, Cell, Column, Table},
};

pub struct JobTableRow<'a> {
    pub id: u64,
    pub kind: &'a str,
    pub name: &'a str,
    pub status: &'a str,
    pub status_dot: &'static str,
    pub status_style: Style,
    pub started: &'a str,
    pub elapsed: &'a str,
    pub exit: &'a str,
}

pub struct JobsViewData<'a> {
    pub jobs: &'a [JobTableRow<'a>],
    pub running: usize,
    pub selected: Option<usize>,
    pub activity: &'a VecDeque<String>,
    pub activity_title: &'a str,
    pub errors_only: bool,
    pub headless: Option<bool>,
    pub timers: &'a [crate::telemetry::HostTimer],
}

const COLUMNS: &[Column] = &[
    Column::right("ID", 4, 1),
    Column::left("KIND", 10, 2),
    Column::left("NAME", 0, 0),
    Column::left("STATUS", 11, 0),
    Column::left("STARTED", 10, 2),
    Column::right("ELAPSED", 8, 1),
    Column::right("EXIT", 6, 3),
];

pub fn draw(frame: &mut Frame, area: Rect, data: &JobsViewData) {
    let inner = widgets::padded(area);
    if inner.height < 3 {
        return;
    }
    let rows: Vec<Vec<Cell>> = data
        .jobs
        .iter()
        .map(|job| {
            vec![
                Cell::new(job.id.to_string()),
                Cell::new(job.kind.to_owned()),
                Cell::new(job.name.to_owned()),
                Cell::styled(
                    format!("{} {}", job.status_dot, job.status),
                    job.status_style,
                ),
                Cell::new(job.started.to_owned()),
                Cell::new(job.elapsed.to_owned()),
                Cell::new(job.exit.to_owned()),
            ]
        })
        .collect();
    frame.render_widget(
        Paragraph::new(vec![
            widgets::section(
                "Jobs",
                Some({
                    let mut note = format!(
                        "{} recorded{}{} running",
                        rows.len(),
                        glyphs::sep(),
                        data.running
                    );
                    match data.headless {
                        Some(true) => note.push_str(&format!("{}headless", glyphs::sep())),
                        Some(false) => note.push_str(&format!("{}desktop", glyphs::sep())),
                        None => {}
                    }
                    for timer in data.timers {
                        let name = timer.name.strip_suffix(".timer").unwrap_or(&timer.name);
                        let state = match timer.active {
                            Some(true) => "active",
                            Some(false) => "inactive",
                            None => "unknown",
                        };
                        note.push_str(&format!("{}{name} {state}", glyphs::sep()));
                    }
                    note
                }),
            ),
            widgets::rule(inner.width),
        ]),
        Rect { height: 2, ..inner },
    );

    let body_height = inner.height - 3;
    let activity_height = if body_height >= 10 {
        body_height / 3
    } else {
        0
    };
    let body = Rect {
        y: inner.y + 2,
        height: body_height - activity_height,
        ..inner
    };
    let activity = Rect {
        y: body.bottom(),
        height: activity_height,
        ..inner
    };
    if rows.is_empty() {
        frame.render_widget(
            Paragraph::new(Line::styled(
                "No jobs yet. Bench, download, reload and task runs are listed here.",
                theme::dim(),
            )),
            body,
        );
    } else {
        widgets::draw_table(
            frame,
            body,
            &Table {
                columns: COLUMNS,
                rows: &rows,
                selected: data.selected,
                flex_min: 14,
                flex_max: 60,
            },
        );
    }
    if activity.height > 2 {
        let shown = activity.height as usize - 2;
        let mut lines = vec![
            widgets::rule(inner.width),
            widgets::section(
                data.activity_title,
                Some(format!("{} lines", data.activity.len())),
            ),
        ];
        if data.activity.is_empty() {
            let empty = if data.errors_only {
                "No errors captured."
            } else {
                "No activity yet."
            };
            lines.push(Line::styled(empty, theme::dim()));
        }
        let skip = data.activity.len().saturating_sub(shown);
        lines.extend(data.activity.iter().skip(skip).map(|line| {
            let style = if line.starts_with("[error:") {
                theme::error()
            } else if line.starts_with("[warn:") {
                theme::warning()
            } else {
                theme::dim()
            };
            Line::styled(widgets::clip(line, inner.width as usize), style)
        }));
        frame.render_widget(Paragraph::new(lines), activity);
    }
    frame.render_widget(
        Paragraph::new(widgets::key_hints(&[
            ("j/k", "move"),
            ("n", "ops"),
            ("Enter", "log"),
            ("e", if data.errors_only { "all" } else { "errors" }),
            ("s", "stop"),
            ("r", "retry"),
            ("c", "clear jobs"),
            ("C", "clear activity"),
        ])),
        Rect {
            y: inner.bottom() - 1,
            height: 1,
            ..inner
        },
    );
}

/// Centered modal listing curated operational jobs runnable from Jobs (`n`).
pub fn draw_ops_modal(
    frame: &mut Frame,
    area: Rect,
    selected: usize,
    headless: Option<bool>,
    confirm: bool,
) {
    use ratatui::text::Span;
    use ratatui::widgets::Clear;

    if area.width < 30 || area.height < 8 {
        return;
    }
    let width = area.width.saturating_sub(8).clamp(30, 88);
    let height = area
        .height
        .saturating_sub(4)
        .clamp(8, (crate::ops_jobs::OPS_JOBS.len() as u16) + 5);
    let modal = Rect {
        x: area.x + (area.width.saturating_sub(width)) / 2,
        y: area.y + (area.height.saturating_sub(height)) / 2,
        width,
        height,
    };
    frame.render_widget(Clear, modal);
    let title = if confirm {
        "Confirm ops job (Enter again)"
    } else {
        match headless {
            Some(true) => "Run ops job (headless)",
            Some(false) => "Run ops job (desktop)",
            None => "Run ops job",
        }
    };
    let block = widgets::modal_block(title);
    let inner = block.inner(modal);
    frame.render_widget(block, modal);
    if inner.height < 2 || inner.width < 10 {
        return;
    }
    let list_height = inner.height.saturating_sub(1) as usize;
    let offset = (selected + 1).saturating_sub(list_height);
    let mut lines: Vec<Line<'static>> = Vec::with_capacity(list_height);
    let sep = glyphs::sep();
    for (idx, spec) in crate::ops_jobs::OPS_JOBS
        .iter()
        .enumerate()
        .skip(offset)
        .take(list_height)
    {
        let is_sel = idx == selected;
        let marker = if is_sel { glyphs::play_marker() } else { "  " };
        let risk = format!("[{}]", spec.risk.label());
        let text = format!("{marker}{} {risk}{sep}{}", spec.label, spec.summary);
        let clipped = widgets::clip(&text, inner.width as usize);
        let style = if is_sel {
            theme::selected()
        } else if spec.risk == crate::ops_jobs::OpsRisk::Mutating {
            theme::warning()
        } else {
            theme::text()
        };
        lines.push(Line::from(Span::styled(clipped, style)));
    }
    frame.render_widget(
        Paragraph::new(lines),
        Rect {
            height: inner.height.saturating_sub(1),
            ..inner
        },
    );
    let run_action = if confirm { "confirm" } else { "run" };
    frame.render_widget(
        Paragraph::new(widgets::key_hints(&[
            ("j/k", "select"),
            ("Enter", run_action),
            ("Esc", "close"),
        ])),
        Rect {
            y: inner.bottom().saturating_sub(1),
            height: 1,
            ..inner
        },
    );
}
