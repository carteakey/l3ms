//! Jobs view: recorded runs table above, activity log below, built from `widgets`.

use std::collections::VecDeque;

use ratatui::{layout::Rect, style::Style, text::Line, widgets::Paragraph, Frame};

use crate::theme;
use crate::ui::{glyphs, widgets::{self, Cell, Column, Table}};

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
                    if data.headless == Some(true) {
                        note.push_str(&format!("{}headless", glyphs::sep()));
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
