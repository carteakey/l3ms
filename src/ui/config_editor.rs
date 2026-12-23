//! The serve-config editor panel: grouped settings on the left, the
//! selected setting (or its dropdown, or the value being typed) on the
//! right, then the diff review and the save result. State and keys live in
//! `serve_editor` and `app.rs`; this only draws.

use ratatui::{
    layout::{Constraint, Direction, Layout, Rect},
    text::{Line, Span},
    widgets::{Clear, Paragraph, Wrap},
    Frame,
};

use crate::serve_config::Kind;
use crate::serve_editor::{Mode, Row, ServeEditor, Source};
use crate::theme;

use super::glyphs;
use super::widgets::{clip, fact, key_hints, modal_block, rule, section};

const LABEL_WIDTH: usize = 24;

/// Draw the editor over `area` (the caller sizes and clears nothing).
/// `applying` is the apply step's progress line, if one is running.
pub fn draw(frame: &mut Frame, area: Rect, editor: &ServeEditor, applying: Option<&str>) {
    frame.render_widget(Clear, area);
    let file = editor
        .source
        .path()
        .file_name()
        .map(|name| name.to_string_lossy().into_owned())
        .unwrap_or_default();
    let sep = glyphs::sep();
    let title = format!("Serve config{sep}{}{sep}{file}", editor.id);
    let block = modal_block(title);
    let inner = block.inner(area);
    frame.render_widget(block, area);
    let inner = Rect::new(
        inner.x + 1.min(inner.width),
        inner.y,
        inner.width.saturating_sub(2),
        inner.height,
    );
    let [head, body, foot] = Layout::default()
        .direction(Direction::Vertical)
        .constraints([
            Constraint::Length(2),
            Constraint::Min(1),
            Constraint::Length(2),
        ])
        .areas(inner);
    frame.render_widget(Paragraph::new(header(editor, head.width)), head);
    match &editor.mode {
        Mode::Review { diff } => draw_review(frame, body, diff),
        Mode::Saved(_) => draw_saved(frame, body, editor, applying),
        _ => {
            let wide = body.width >= 90;
            let [list, detail] = Layout::default()
                .direction(if wide {
                    Direction::Horizontal
                } else {
                    Direction::Vertical
                })
                .constraints([Constraint::Percentage(55), Constraint::Percentage(45)])
                .areas(body);
            draw_list(frame, list, editor);
            let detail = if wide {
                Rect::new(
                    detail.x + 2,
                    detail.y,
                    detail.width.saturating_sub(2),
                    detail.height,
                )
            } else {
                detail
            };
            draw_detail(frame, detail, editor);
        }
    }
    frame.render_widget(Paragraph::new(footer(editor)), foot);
}

fn header(editor: &ServeEditor, width: u16) -> Vec<Line<'static>> {
    let kind = match editor.source {
        Source::Yaml { .. } => "llama.cpp flags",
        Source::Strata { .. } => "Strata args + env",
    };
    let build = match (&editor.schema.build, &editor.schema.rev) {
        (Some(build), Some(rev)) => format!("{build} @ {rev}"),
        (Some(build), None) => build.clone(),
        (None, _) => "no schema for this build: overlay types only".into(),
    };
    let changed = editor
        .fields
        .iter()
        .filter(|field| editor.is_changed(field))
        .count();
    let state = if changed > 0 {
        Span::styled(format!("  {changed} changed"), theme::accent())
    } else {
        Span::styled("  no changes".to_owned(), theme::dim())
    };
    vec![
        Line::from(vec![
            Span::styled(format!("{kind}{}", glyphs::sep()), theme::dim()),
            Span::styled(build, theme::text()),
            state,
        ]),
        rule(width),
    ]
}

fn draw_list(frame: &mut Frame, area: Rect, editor: &ServeEditor) {
    let rows = editor.rows();
    let selected_row = rows
        .iter()
        .position(|row| *row == Row::Field(editor.selected))
        .unwrap_or(0);
    let height = area.height as usize;
    // Keep the selection on screen, with its group heading when it fits.
    let offset = (selected_row + 2).saturating_sub(height);
    let width = area.width as usize;
    let lines: Vec<Line> = rows
        .iter()
        .enumerate()
        .skip(offset)
        .take(height)
        .map(|(index, row)| match row {
            Row::Group(group) => section(group, None),
            Row::Field(at) => {
                let field = &editor.fields[*at];
                let changed = editor.is_changed(field);
                let marker = if changed {
                    format!("{} ", glyphs::dot_ok())
                } else {
                    "  ".to_owned()
                };
                let label = clip(&field.spec.label, LABEL_WIDTH);
                let (value, value_style) = match (&field.value, &field.spec.kind) {
                    (Some(_), Kind::Toggle) => ("on".to_owned(), theme::text()),
                    (Some(value), _) => (value.clone(), theme::text()),
                    (None, _) => (
                        field
                            .spec
                            .default
                            .as_ref()
                            .map(|d| format!("default {d}"))
                            .unwrap_or_else(|| "default".into()),
                        theme::dim(),
                    ),
                };
                let value_width = width.saturating_sub(LABEL_WIDTH + 4);
                let mut line = Line::from(vec![
                    Span::styled(
                        marker,
                        if changed {
                            theme::accent()
                        } else {
                            theme::dim()
                        },
                    ),
                    Span::styled(format!("{label:<LABEL_WIDTH$} "), theme::text()),
                    Span::styled(
                        clip(&value, value_width),
                        if field.spec.supported {
                            value_style
                        } else {
                            theme::error()
                        },
                    ),
                ]);
                if index == selected_row {
                    let used = line.width();
                    if used < width {
                        line.spans.push(Span::raw(" ".repeat(width - used)));
                    }
                    line = line.style(theme::selected());
                }
                line
            }
        })
        .collect();
    frame.render_widget(Paragraph::new(lines), area);
}

fn kind_text(kind: &Kind) -> String {
    match kind {
        Kind::Choice(choices) => format!("one of {}", choices.join(", ")),
        Kind::Number => "number".into(),
        Kind::Text => "text".into(),
        Kind::Toggle => "on / off".into(),
    }
}

fn draw_detail(frame: &mut Frame, area: Rect, editor: &ServeEditor) {
    let Some(field) = editor.selected_field() else {
        frame.render_widget(
            Paragraph::new(Line::styled("No editable settings", theme::dim())),
            area,
        );
        return;
    };
    let spec = &field.spec;
    let mut lines = vec![section(&spec.label, Some(spec.key.clone())), Line::raw("")];
    match &editor.mode {
        Mode::Pick { choices, at } => {
            lines.push(Line::styled("Choose a value", theme::dim()));
            let width = area.width as usize;
            for (index, choice) in choices.iter().enumerate() {
                let text = format!("  {}", choice.label(spec.default.as_deref()));
                let line = if index == *at {
                    let text = clip(&text, width);
                    let pad =
                        width.saturating_sub(unicode_width::UnicodeWidthStr::width(text.as_str()));
                    Line::styled(format!("{text}{}", " ".repeat(pad)), theme::selected())
                } else {
                    Line::styled(text, theme::text())
                };
                lines.push(line);
            }
            frame.render_widget(Paragraph::new(lines), area);
            return;
        }
        Mode::Type { buffer, fresh } => {
            let style = if *fresh {
                theme::selected()
            } else {
                theme::badge()
            };
            lines.push(Line::from(vec![
                Span::styled("value  ", theme::dim()),
                Span::styled(format!(" {buffer}{}", glyphs::cursor_bar()), style),
            ]));
            if !spec.suggest.is_empty() {
                lines.push(Line::styled(
                    format!("suggested: {}", spec.suggest.join(", ")),
                    theme::dim(),
                ));
            }
            lines.push(Line::styled(
                format!(
                    "typing replaces the old value{sep}Backspace edits it{sep}empty Enter removes",
                    sep = glyphs::sep(),
                ),
                theme::dim(),
            ));
            lines.push(Line::raw(""));
        }
        _ => {}
    }
    if spec.flags.len() > 1 {
        lines.push(fact("flags", &spec.flags.join("  ")));
    }
    lines.push(fact(
        "value",
        field.value.as_deref().unwrap_or("not set (engine default)"),
    ));
    if editor.is_changed(field) {
        let was = editor.original_value(field);
        lines.push(fact("was", was.as_deref().unwrap_or("not set")));
    }
    if let Some(default) = &spec.default {
        lines.push(fact("default", default));
    }
    lines.push(fact("type", &kind_text(&spec.kind)));
    if !spec.supported {
        lines.push(Line::styled(
            format!(
                "not parsed by {}: the check will reject it",
                editor.schema.build.as_deref().unwrap_or("this build")
            ),
            theme::error(),
        ));
    }
    if !spec.help.is_empty() {
        lines.push(Line::raw(""));
        lines.push(Line::styled(spec.help.clone(), theme::text()));
    }
    if let Some(note) = &spec.note {
        lines.push(Line::raw(""));
        lines.push(Line::from(vec![
            Span::styled("note  ", theme::warning()),
            Span::styled(note.clone(), theme::text()),
        ]));
    }
    if let Some(measured) = editor.matrix_note() {
        lines.push(Line::raw(""));
        lines.push(Line::from(vec![
            Span::styled("tuning matrix  ", theme::accent()),
            Span::styled(measured, theme::text()),
        ]));
    }
    frame.render_widget(Paragraph::new(lines).wrap(Wrap { trim: false }), area);
}

fn diff_line(line: &str) -> Line<'static> {
    let style = if line.starts_with('+') {
        theme::good()
    } else if line.starts_with('-') {
        theme::error()
    } else {
        theme::text()
    };
    Line::styled(line.to_owned(), style)
}

fn draw_review(frame: &mut Frame, area: Rect, diff: &[String]) {
    let mut lines = vec![
        section("Review", Some(format!("{} changed lines", diff.len()))),
        Line::raw(""),
    ];
    lines.extend(diff.iter().map(|line| diff_line(line)));
    lines.push(Line::raw(""));
    lines.push(Line::styled(
        "Saving backs the file up to .local/backups/, writes it and runs check-serving-configs.py --local-paths; a failed check puts the old file back.",
        theme::dim(),
    ));
    frame.render_widget(Paragraph::new(lines).wrap(Wrap { trim: false }), area);
}

fn draw_saved(frame: &mut Frame, area: Rect, editor: &ServeEditor, applying: Option<&str>) {
    let Mode::Saved(outcome) = &editor.mode else {
        return;
    };
    let (title, style) = match (
        outcome.rollback_error.is_some(),
        outcome.restored,
        outcome.reverted,
        outcome.passed,
    ) {
        (true, _, _, _) => (
            "Check failed and rollback FAILED: file was NOT restored",
            theme::error(),
        ),
        (false, true, _, _) => ("Check failed: the old file is back", theme::error()),
        (false, _, true, _) => ("Reverted to the backup", theme::warning()),
        (false, _, _, true) => (
            if glyphs::is_ascii() {
                "Saved | check passed"
            } else {
                "Saved · check passed"
            },
            theme::good(),
        ),
        _ => ("Saved, but the check failed", theme::error()),
    };
    let mut lines = vec![Line::styled(title, style), Line::raw("")];
    if let Some(error) = &outcome.rollback_error {
        lines.push(fact("rollback error", error));
    }
    lines.extend([
        fact("backup", &outcome.backup.display().to_string()),
        Line::raw(""),
        Line::styled("check-serving-configs.py --local-paths", theme::dim()),
    ]);
    lines.extend(
        outcome
            .check
            .iter()
            .map(|line| Line::styled(format!("  {line}"), theme::text())),
    );
    lines.push(Line::raw(""));
    match applying {
        Some(progress) => lines.push(Line::styled(progress.to_owned(), theme::accent())),
        None if outcome.rollback_error.is_some() => lines.push(Line::styled(
            "Rollback failed; restore the original file from the backup path above before reloading llama-swap.",
            theme::error(),
        )),
        None if outcome.passed && !outcome.restored && !outcome.reverted => lines.push(Line::styled(
            "The running server still has the old settings. a restarts llama-swap (evicting whatever is loaded) and smoke-tests this model with a 64-token request.",
            theme::dim(),
        )),
        None => {}
    }
    frame.render_widget(Paragraph::new(lines).wrap(Wrap { trim: false }), area);
}

fn footer(editor: &ServeEditor) -> Vec<Line<'static>> {
    let message = editor
        .message
        .as_ref()
        .map(|message| Line::styled(message.clone(), theme::warning()))
        .unwrap_or_default();
    let hints = match &editor.mode {
        Mode::Browse => key_hints(&[
            ("j/k", "move"),
            ("Enter", "change"),
            ("i", "type"),
            ("x", "default"),
            ("u", "undo"),
            ("s", "review & save"),
            ("Esc", "close"),
        ]),
        Mode::Pick { .. } => key_hints(&[("j/k", "move"), ("Enter", "pick"), ("Esc", "back")]),
        Mode::Type { .. } => key_hints(&[("Enter", "set"), ("Esc", "cancel")]),
        Mode::Review { .. } => key_hints(&[("Enter/y", "save"), ("Esc", "back to editing")]),
        Mode::Saved(outcome) if outcome.rollback_error.is_some() => key_hints(&[
            ("u", "retry restore"),
            ("e", "edit again"),
            ("Esc", "close"),
        ]),
        Mode::Saved(outcome) if outcome.restored || outcome.reverted => {
            key_hints(&[("e", "edit again"), ("Esc", "close")])
        }
        Mode::Saved(_) => key_hints(&[
            ("a", "apply: restart + smoke"),
            ("u", "revert"),
            ("e", "edit again"),
            ("Esc", "close"),
        ]),
    };
    vec![message, hints]
}

#[cfg(test)]
mod tests {
    use super::*;
    use ratatui::{backend::TestBackend, Terminal};

    fn render(editor: &ServeEditor, width: u16, height: u16) -> String {
        let mut terminal = Terminal::new(TestBackend::new(width, height)).unwrap();
        terminal
            .draw(|frame| draw(frame, frame.area(), editor, None))
            .unwrap();
        let buffer = terminal.backend().buffer();
        (0..height)
            .map(|y| {
                (0..width)
                    .map(|x| buffer[(x, y)].symbol().to_owned())
                    .collect::<String>()
                    .trim_end()
                    .to_owned()
            })
            .collect::<Vec<_>>()
            .join("\n")
    }

    /// The real primary Strata config, when this host has it: groups,
    /// current values and env switches all show, and nothing is marked
    /// changed on open.
    #[test]
    fn draws_the_primary_strata_config() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
        let config = root.join("vendor/polystrata-lean/strata-ud-iq2_xs-ple_q8.json");
        if !config.exists() {
            return;
        }
        let mut editor =
            ServeEditor::open(root, "qwen38-flash-next-plat", Some(&config), None).unwrap();
        let screen = render(&editor, 120, 36);
        if std::env::var("SHOW").is_ok() {
            println!("{screen}");
        }
        assert!(screen.contains("Context & KV"));
        assert!(screen.contains("no changes"));
        assert!(screen.contains("k8v4"));
        editor.move_selection(1);
        editor.activate();
        let screen = render(&editor, 120, 36);
        if std::env::var("SHOW").is_ok() {
            println!("{screen}");
        }
        assert!(screen.contains("Choose a value"));
    }
}
