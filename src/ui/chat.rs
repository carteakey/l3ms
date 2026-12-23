//! Chat view: one header line, scrollable
//! conversation stream, and inline composer built from `widgets`.

use ratatui::{
    layout::{Constraint, Direction, Layout, Rect},
    style::{Modifier, Style},
    text::{Line, Span},
    widgets::{Paragraph, Wrap},
    Frame,
};
use unicode_width::{UnicodeWidthChar, UnicodeWidthStr};

use crate::theme::{self, Level};
use crate::ui::statusbar::{level, Metric};
use crate::ui::{brand, glyphs, widgets};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ChatConnection {
    Disconnected,
    Connecting,
    Connected,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ChatEditFocus {
    None,
    Message,
    Endpoint,
    SystemPrompt,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ChatTurn<'a> {
    pub role: &'a str,
    pub content: &'a str,
}

pub struct ChatViewData<'a> {
    pub connection: ChatConnection,
    pub endpoint: &'a str,
    /// The endpoint is not the one L3MS started with, so it is worth showing.
    pub endpoint_changed: bool,
    pub selected_model: Option<&'a str>,
    pub system_prompt: &'a str,
    pub temperature: f64,
    pub max_tokens: u32,
    pub thinking: bool,
    pub turns: &'a [ChatTurn<'a>],
    pub streaming: &'a str,
    pub input: &'a str,
    pub pending: bool,
    pub edit_focus: ChatEditFocus,
    /// Lines scrolled up from the bottom (`0` = follow tail).
    pub scroll_from_bottom: usize,
    /// Monotonic animation frame counter (`0` in static renders).
    pub tick: u64,
    /// The model server's live decode rate while it generates, if reported.
    pub live_tok_s: Option<f64>,
    /// Tokens the conversation took at the last reply.
    pub context_used: Option<u64>,
    /// The model's context size, when its serving config gives one.
    pub context_limit: Option<u64>,
}

/// Per-turn metadata for the assistant turn at the same index in
/// `ChatViewData::turns`. All fields are optional; a missing entry or an
/// empty `reasoning` renders exactly like the plain view.
#[derive(Debug, Clone, Copy, PartialEq, Default)]
pub struct ChatTurnMeta<'a> {
    pub model: Option<&'a str>,
    pub reasoning: &'a str,
    pub tok_s: Option<f64>,
    pub elapsed_secs: Option<f64>,
}

/// Enhanced chat inputs that `draw` does not know about. Kept separate so
/// existing `ChatViewData` construction in `app` and the golden tests stays
/// untouched; `draw` renders with `ChatViewExtras::default()`.
#[derive(Debug, Clone, Default)]
pub struct ChatViewExtras<'a> {
    /// `loaded`, `loading`, or any other state label for the model pill;
    /// `None` derives the glyph from the connection state.
    pub model_state: Option<&'a str>,
    /// Ticks since the selected model last changed; below 12 the model name
    /// plays the decode transition.
    pub model_changed_age: Option<u64>,
    /// Reasoning text streaming right now, shown like a turn thought block.
    pub streaming_reasoning: &'a str,
    /// Whether thought blocks are expanded (`true`) or collapsed (`false`).
    pub show_reasoning: bool,
    /// Seconds spent waiting for the first token of the pending reply.
    pub pending_elapsed_secs: Option<f64>,
    /// Time to first token for the streaming reply, once known.
    pub ttft_secs: Option<f64>,
    /// Tokens streamed so far for the pending reply, once reported.
    pub stream_tokens: Option<u64>,
    /// Composer lines for the multi-line input box (1..=4 rows shown).
    pub composer_lines: Option<&'a [String]>,
    /// Composer cursor as `(line_index, display_column)`.
    pub composer_cursor: Option<(usize, usize)>,
    /// Slash-command suggestions as `(name, summary)` pairs.
    pub slash_suggestions: &'a [(&'a str, &'a str)],
    /// Per-turn metadata aligned with `ChatViewData::turns` by index.
    pub turn_meta: &'a [ChatTurnMeta<'a>],
}

/// Tail-slice `text` so its display width fits within `budget` cells.
/// Returns `(visible_slice, display_width_of_slice)`.
fn tail_window(text: &str, budget: usize) -> (&str, usize) {
    if budget == 0 {
        return ("", 0);
    }
    if text.width() <= budget {
        return (text, text.width());
    }
    let mut width = 0usize;
    let mut start = text.len();
    for (idx, ch) in text.char_indices().rev() {
        let w = ch.width().unwrap_or(0);
        if width + w > budget {
            break;
        }
        width += w;
        start = idx;
    }
    (&text[start..], width)
}

pub fn draw(frame: &mut Frame, area: Rect, data: &ChatViewData) {
    draw_enhanced(frame, area, data, &ChatViewExtras::default());
}

pub fn draw_enhanced(frame: &mut Frame, area: Rect, data: &ChatViewData, extras: &ChatViewExtras) {
    let inner = widgets::padded(area);
    if inner.height < 5 || inner.width < 16 {
        return;
    }
    let width = inner.width;
    let inline_edit = matches!(
        data.edit_focus,
        ChatEditFocus::Endpoint | ChatEditFocus::SystemPrompt
    );
    let composer_rows: u16 = match extras.composer_lines {
        Some(lines) => lines.len().clamp(1, 4) as u16,
        None => 1,
    };
    let banner_rows: u16 = if data.scroll_from_bottom > 0 { 1 } else { 0 };
    let slash_rows: u16 = extras.slash_suggestions.len().min(4) as u16;
    // Rows: header, field being edited, conversation, scrollback banner, slash
    // suggestions, separator, composer.
    let parts = Layout::default()
        .direction(Direction::Vertical)
        .constraints([
            Constraint::Length(2),
            Constraint::Length(u16::from(inline_edit)),
            Constraint::Min(2),
            Constraint::Length(banner_rows),
            Constraint::Length(slash_rows),
            Constraint::Length(1),
            Constraint::Length(composer_rows),
        ])
        .split(inner);

    let model_label = data.selected_model.unwrap_or("no model");
    let display_label = match extras.model_changed_age {
        Some(age) if age < 12 => brand::decode(model_label, age, data.tick),
        _ => model_label.to_owned(),
    };
    let pill_glyph = if data.selected_model.is_none() && extras.model_state.is_none() {
        match data.connection {
            ChatConnection::Connecting => glyphs::dot_warn(),
            _ => glyphs::dot_empty(),
        }
    } else {
        match extras.model_state {
            Some("loaded") => glyphs::dot_ok(),
            Some("loading") => glyphs::dot_warn(),
            Some(_) => glyphs::dot_empty(),
            None => match data.connection {
                ChatConnection::Connected => glyphs::dot_ok(),
                ChatConnection::Connecting => glyphs::dot_warn(),
                ChatConnection::Disconnected => glyphs::dot_empty(),
            },
        }
    };
    let mut header = vec![Span::styled(
        format!("{pill_glyph} {display_label}"),
        theme::model_pill(),
    )];
    match data.connection {
        ChatConnection::Connected => {}
        ChatConnection::Connecting => header.push(Span::styled(
            format!(
                "  {} connecting to {}",
                brand::spinner(data.tick),
                data.endpoint
            ),
            theme::warning(),
        )),
        ChatConnection::Disconnected => header.push(Span::styled(
            format!("  not connected to {}", data.endpoint),
            theme::error(),
        )),
    }
    // Settings fill what the model, a connection problem and the message
    // count leave free; the ones at their default do not show.
    let mut settings = vec![
        ("temp ", format!("{:.1}", data.temperature)),
        ("max ", data.max_tokens.to_string()),
        (
            "thinking ",
            if data.thinking { "on" } else { "off" }.to_owned(),
        ),
    ];
    if data.endpoint_changed && data.connection == ChatConnection::Connected {
        settings.push(("at ", data.endpoint.to_owned()));
    }
    let system = data.system_prompt.trim();
    if !system.is_empty() {
        settings.push(("system: ", widgets::clip(system, 40)));
    }
    let note = conversation_note(data, extras);
    let full = width as usize;
    let mut used: usize = header.iter().map(Span::width).sum();
    let mut context = context_spans(data);
    let mut context_width: usize = context.iter().map(Span::width).sum();
    if used + 2 + note.width() + context_width > full {
        context.clear();
        context_width = 0;
    }
    for (label, value) in settings {
        let needed = 2 + label.width() + value.width();
        if used + needed + 2 + note.width() + context_width > full {
            break;
        }
        used += needed;
        header.push(Span::styled(format!("  {label}"), theme::dim()));
        header.push(Span::styled(value, theme::text()));
    }
    let note = widgets::clip(&note, full.saturating_sub(used + 2 + context_width));
    header.push(Span::raw(
        " ".repeat(full.saturating_sub(used + note.width() + context_width)),
    ));
    header.push(Span::styled(note, theme::dim()));
    header.extend(context);
    frame.render_widget(
        Paragraph::new(vec![Line::from(header), widgets::rule(width)]),
        parts[0],
    );
    if inline_edit {
        let (label, value) = match data.edit_focus {
            ChatEditFocus::Endpoint => ("endpoint ", data.endpoint),
            ChatEditFocus::SystemPrompt => ("system   ", data.system_prompt),
            _ => ("", ""),
        };
        let budget = (width as usize).saturating_sub(label.width() + 2);
        let (shown, shown_width) = tail_window(value, budget);
        let field = Line::from(vec![
            Span::styled(label, theme::title()),
            Span::styled(format!(" {shown} "), theme::badge()),
        ]);
        frame.render_widget(Paragraph::new(field), parts[1]);
        let cursor_x = parts[1]
            .x
            .saturating_add(label.width() as u16 + 1 + shown_width as u16)
            .min(parts[1].right().saturating_sub(1));
        frame.set_cursor_position((cursor_x, parts[1].y));
    }

    draw_conversation(frame, parts[2], data, extras);

    if banner_rows == 1 {
        frame.render_widget(
            Paragraph::new(Line::from(Span::styled(
                format!(
                    "{} scrolled {} lines{}End jump to latest",
                    glyphs::arrow_up(),
                    data.scroll_from_bottom,
                    glyphs::sep(),
                ),
                theme::dim(),
            ))),
            parts[3],
        );
    }
    if slash_rows > 0 {
        let slash_lines: Vec<Line<'static>> = extras
            .slash_suggestions
            .iter()
            .take(4)
            .enumerate()
            .map(|(index, (name, summary))| {
                if index == 0 {
                    Line::from(Span::styled(
                        format!("  /{name}   {summary}"),
                        theme::selected(),
                    ))
                } else {
                    Line::from(vec![
                        Span::styled(format!("  /{name}"), theme::text()),
                        Span::styled(format!("   {summary}"), theme::dim()),
                    ])
                }
            })
            .collect();
        frame.render_widget(Paragraph::new(slash_lines), parts[4]);
    }

    let sep_style = if data.edit_focus == ChatEditFocus::Message {
        theme::border_focused()
    } else {
        theme::dim()
    };
    let (mode_label, mode_style) = if data.edit_focus == ChatEditFocus::Message {
        ("COMPOSE", theme::mode_compose())
    } else {
        ("NAV", theme::mode_nav())
    };
    let mode_pill = format!(" {mode_label} ");
    let rule_width = (width as usize).saturating_sub(mode_pill.width());
    frame.render_widget(
        Paragraph::new(Line::from(vec![
            Span::styled(mode_pill, mode_style),
            Span::styled(glyphs::rule_str().repeat(rule_width), sep_style),
        ])),
        parts[5],
    );

    let prompt_prefix = glyphs::prompt_prefix();
    let spin = brand::spinner(data.tick);
    // The header carries the waiting/streaming state; the
    // prompt line only shows the spinner so the input stays roomy.
    let status_suffix = if data.pending {
        format!("  {spin}")
    } else {
        String::new()
    };
    let prompt_style = if data.edit_focus == ChatEditFocus::Message {
        theme::title()
    } else {
        theme::dim()
    };
    let show_placeholder = data.input.is_empty()
        && extras
            .composer_lines
            .is_none_or(|l| l.iter().all(|s| s.is_empty()));
    let placeholder = format!(
        "Message {}{}",
        data.selected_model.unwrap_or("model"),
        glyphs::ellipsis(),
    );
    let composer_area = parts[6];
    if let Some(lines) = extras.composer_lines {
        let start = lines.len().saturating_sub(4);
        let shown = &lines[start..];
        if show_placeholder {
            let mut spans = vec![
                Span::styled(prompt_prefix, prompt_style),
                Span::styled(placeholder, theme::dim()),
            ];
            if !status_suffix.is_empty() {
                spans.push(Span::styled(status_suffix, theme::warning()));
            }
            frame.render_widget(Paragraph::new(Line::from(spans)), composer_area);
            if data.edit_focus == ChatEditFocus::Message {
                frame.set_cursor_position((composer_area.x + 2, composer_area.y));
            }
        } else {
            let last_row = shown.len().saturating_sub(1);
            let composer_lines: Vec<Line<'static>> = shown
                .iter()
                .enumerate()
                .map(|(index, line)| {
                    let prefix = if index == 0 { prompt_prefix } else { "  " };
                    let mut spans = vec![
                        Span::styled(prefix, prompt_style),
                        Span::styled(line.clone(), theme::text()),
                    ];
                    if index == last_row && !status_suffix.is_empty() {
                        spans.push(Span::styled(status_suffix.clone(), theme::warning()));
                    }
                    Line::from(spans)
                })
                .collect();
            frame.render_widget(Paragraph::new(composer_lines), composer_area);
            if data.edit_focus == ChatEditFocus::Message {
                let (cursor_line, cursor_col) = extras
                    .composer_cursor
                    .unwrap_or_else(|| (lines.len().saturating_sub(1), usize::MAX));
                let line_index = cursor_line.min(lines.len().saturating_sub(1));
                let row = line_index.saturating_sub(start).min(last_row);
                let col_width = lines
                    .get(line_index)
                    .map(|line| cursor_col.min(line.width()))
                    .unwrap_or(0);
                let cursor_x = composer_area
                    .x
                    .saturating_add(prompt_prefix.width() as u16 + col_width as u16)
                    .min(composer_area.right().saturating_sub(1));
                frame.set_cursor_position((cursor_x, composer_area.y + row as u16));
            }
        }
    } else if show_placeholder {
        let mut spans = vec![
            Span::styled(prompt_prefix, prompt_style),
            Span::styled(placeholder, theme::dim()),
        ];
        if !status_suffix.is_empty() {
            spans.push(Span::styled(status_suffix, theme::warning()));
        }
        frame.render_widget(Paragraph::new(Line::from(spans)), composer_area);
        if data.edit_focus == ChatEditFocus::Message {
            let cursor_x = composer_area
                .x
                .saturating_add(prompt_prefix.width() as u16)
                .min(composer_area.right().saturating_sub(1));
            frame.set_cursor_position((cursor_x, composer_area.y));
        }
    } else {
        let input_budget =
            (width as usize).saturating_sub(prompt_prefix.width() + status_suffix.width() + 1);
        let (shown_input, shown_input_width) = tail_window(data.input, input_budget);
        let mut composer_spans = vec![
            Span::styled(prompt_prefix, prompt_style),
            Span::styled(shown_input.to_owned(), theme::text()),
        ];
        if !status_suffix.is_empty() {
            composer_spans.push(Span::styled(status_suffix, theme::warning()));
        }
        frame.render_widget(Paragraph::new(Line::from(composer_spans)), composer_area);
        if data.edit_focus == ChatEditFocus::Message {
            let cursor_x = composer_area
                .x
                .saturating_add(prompt_prefix.width() as u16 + shown_input_width as u16)
                .min(composer_area.right().saturating_sub(1));
            frame.set_cursor_position((cursor_x, composer_area.y));
        }
    }
}

/// ` · 31.2k / 256k ━━────`: how full the model's context is.
fn context_spans(data: &ChatViewData) -> Vec<Span<'static>> {
    let Some(used) = data.context_used else {
        return Vec::new();
    };
    let sep = Span::styled(glyphs::sep(), theme::dim());
    let used_text = widgets::compact(used);
    let Some(limit) = data.context_limit else {
        return vec![
            sep,
            Span::styled(format!("{used_text} tokens"), theme::dim()),
        ];
    };
    let fraction = widgets::ratio(used, limit);
    let level = level(Metric::ContextPercent, fraction * 100.0);
    let style = if level == Level::Ok {
        theme::dim()
    } else {
        level.style()
    };
    // Context sizes are set in units of 1024.
    let limit_text = if limit % 1024 == 0 {
        format!("{}k", limit / 1024)
    } else {
        widgets::compact(limit)
    };
    let mut spans = vec![
        sep,
        Span::styled(format!("{used_text} / {limit_text} "), style),
    ];
    spans.extend(widgets::meter(fraction, 10, level).spans);
    spans
}

/// `2 messages · streaming · 76.5 tok/s`: the right end of the header.
fn conversation_note(data: &ChatViewData, extras: &ChatViewExtras) -> String {
    let sep = glyphs::sep();
    let ell = glyphs::ellipsis();
    let mut note_parts = vec![format!("{} messages", data.turns.len())];
    let spin = brand::spinner(data.tick);
    if data.pending && data.streaming.is_empty() && extras.streaming_reasoning.is_empty() {
        note_parts.push(format!("{spin} waiting{ell}"));
    } else if data.pending && data.streaming.is_empty() {
        note_parts.push(format!("{spin} thinking{ell}"));
    } else if data.pending || !data.streaming.is_empty() {
        let mut note = match data.live_tok_s.filter(|rate| *rate > 0.0) {
            Some(rate) => format!("{spin} streaming{sep}{rate:.1} tok/s"),
            None => format!("{spin} streaming{ell}"),
        };
        if let Some(ttft) = extras.ttft_secs {
            note.push_str(&format!("{sep}ttft {ttft:.1}s"));
        }
        if let Some(tokens) = extras.stream_tokens {
            note.push_str(&format!("{sep}{tokens} tok"));
        }
        note_parts.push(note);
    } else if data.scroll_from_bottom > 0 {
        note_parts.push(format!(
            "scrolled {}{}",
            glyphs::arrow_up(),
            data.scroll_from_bottom
        ));
    }
    note_parts.join(sep)
}

fn draw_conversation(frame: &mut Frame, body: Rect, data: &ChatViewData, extras: &ChatViewExtras) {
    if body.height == 0 {
        return;
    }
    let spin = brand::spinner(data.tick);
    let mut lines = Vec::new();
    for (index, turn) in data.turns.iter().enumerate() {
        let (label, style) = if turn.role == "user" {
            ("you", theme::speaker_user())
        } else {
            (turn.role, theme::speaker_assistant())
        };
        let meta = extras.turn_meta.get(index);
        let mut header_spans = vec![Span::styled(label.to_owned(), style)];
        if turn.role != "user" {
            if let Some(meta) = meta {
                let mut badge = String::new();
                if let Some(model) = meta.model {
                    badge.push_str(model);
                }
                if let Some(rate) = meta.tok_s {
                    if !badge.is_empty() {
                        badge.push_str(glyphs::sep());
                    }
                    badge.push_str(&format!("{rate:.1} tok/s"));
                }
                if let Some(elapsed) = meta.elapsed_secs {
                    if !badge.is_empty() {
                        badge.push_str(glyphs::sep());
                    }
                    badge.push_str(&format!("{elapsed:.1}s"));
                }
                if !badge.is_empty() {
                    header_spans.push(Span::styled(format!("  {badge}"), theme::dim()));
                }
            }
        }
        lines.push(Line::from(header_spans));
        if turn.role != "user" {
            if let Some(meta) = meta {
                if !meta.reasoning.is_empty() {
                    lines.extend(reasoning_lines(meta.reasoning, extras.show_reasoning));
                }
            }
        }
        if turn.content.is_empty() {
            lines.push(Line::raw(""));
        } else if turn.role == "user" {
            for content_line in turn.content.lines() {
                lines.push(Line::from(Span::styled(
                    content_line.to_owned(),
                    theme::text(),
                )));
            }
        } else {
            lines.extend(render_markdown_lines(turn.content, theme::text()));
        }
        lines.push(Line::raw(""));
    }
    if !data.streaming.is_empty() {
        lines.push(Line::from(Span::styled(
            format!("{spin} assistant{}streaming", glyphs::sep()),
            theme::speaker_assistant(),
        )));
        if !extras.streaming_reasoning.is_empty() {
            lines.extend(reasoning_lines(
                extras.streaming_reasoning,
                extras.show_reasoning,
            ));
        }
        let mut stream_lines = render_markdown_lines(data.streaming, theme::text());
        if stream_lines.is_empty() {
            stream_lines.push(Line::raw(""));
        }
        if data.pending {
            if let Some(last) = stream_lines.last_mut() {
                last.spans.push(Span::styled(
                    brand::stream_cursor(data.tick).to_owned(),
                    theme::title(),
                ));
            }
        }
        lines.extend(stream_lines);
    } else if data.pending && !extras.streaming_reasoning.is_empty() {
        lines.push(Line::from(Span::styled(
            format!(
                "{spin} assistant{}thinking{}",
                glyphs::sep(),
                glyphs::ellipsis()
            ),
            theme::speaker_assistant(),
        )));
        lines.push(Line::from(brand::thinking_wave(data.tick, 18)));
        lines.extend(reasoning_lines(
            extras.streaming_reasoning,
            extras.show_reasoning,
        ));
    } else if data.pending {
        lines.push(Line::from(Span::styled(
            format!(
                "{spin} assistant{}thinking{}",
                glyphs::sep(),
                glyphs::ellipsis()
            ),
            theme::speaker_assistant(),
        )));
        let mut sweep = brand::loading_sweep(data.tick, 20);
        if let Some(elapsed) = extras.pending_elapsed_secs {
            sweep.push(Span::styled(format!(" {elapsed:.1}s"), theme::dim()));
        }
        lines.push(Line::from(sweep));
    }
    if lines.is_empty() {
        if data.connection == ChatConnection::Connecting {
            lines.push(Line::from(Span::styled(
                format!(
                    "{spin} Connecting to {}{}",
                    data.endpoint,
                    glyphs::ellipsis()
                ),
                theme::warning(),
            )));
            lines.push(Line::from(brand::loading_sweep(data.tick, 22)));
            lines.push(Line::raw(""));
        } else if body.height >= 9 && body.width >= 44 {
            lines.extend(brand::logo_shimmer(data.tick));
            lines.push(Line::from(Span::styled(
                "local inference workbench",
                theme::text(),
            )));
            lines.push(Line::raw(""));
        }
        lines.push(Line::from(Span::styled(
            "Press i or Enter to compose a message.",
            theme::dim(),
        )));
        if !data.pending && data.connection != ChatConnection::Connecting && body.width >= 76 {
            lines.push(Line::raw(""));
            lines.extend(brand::rain_lines(
                body.width.min(76),
                2,
                data.tick,
                11,
                brand::Rain::Faint,
            ));
        }
    }
    let total_rows = widgets::wrapped_height(&lines, body.width) as usize;
    let visible_rows = body.height as usize;
    let max_scroll = total_rows.saturating_sub(visible_rows);
    let scroll_y = max_scroll.saturating_sub(data.scroll_from_bottom);
    frame.render_widget(
        Paragraph::new(lines)
            .style(theme::text())
            .wrap(Wrap { trim: false })
            .scroll((scroll_y.min(u16::MAX as usize) as u16, 0)),
        body,
    );
}

/// Thought block lines for `reasoning`: one collapsed summary line, or the
/// expanded header plus one guttered line per reasoning line.
fn reasoning_lines(reasoning: &str, show_reasoning: bool) -> Vec<Line<'static>> {
    if reasoning.is_empty() {
        return Vec::new();
    }
    if !show_reasoning {
        let count = reasoning.lines().count().max(1);
        return vec![Line::from(Span::styled(
            format!(
                "{} Thought ({count} lines{}v expand)",
                glyphs::fold_closed(),
                glyphs::sep(),
            ),
            theme::thinking(),
        ))];
    }
    let mut lines = vec![Line::from(Span::styled(
        format!("{} Thought", glyphs::fold_open()),
        theme::thinking(),
    ))];
    for line in reasoning.lines() {
        lines.push(Line::from(vec![
            Span::styled(glyphs::fence_mid(), theme::thinking()),
            Span::styled(line.to_owned(), theme::thinking()),
        ]));
    }
    lines
}

/// Lightweight Markdown for assistant content: fenced code blocks with a
/// corner tag and gutter, `#` headings, `-` and `*` bullets, and inline
/// code and bold spans. Anything unrecognised renders as plain text.
fn render_markdown_lines(content: &str, base_style: Style) -> Vec<Line<'static>> {
    if content.is_empty() {
        return vec![Line::raw("")];
    }
    let mut lines = Vec::new();
    let mut in_fence = false;
    for raw_line in content.lines() {
        let trimmed = raw_line.trim_start();
        if let Some(rest) = trimmed.strip_prefix("```") {
            if in_fence {
                lines.push(Line::from(Span::styled(
                    glyphs::fence_bot(),
                    theme::code_fence(),
                )));
                in_fence = false;
            } else {
                let language = rest.trim();
                let header = if language.is_empty() {
                    glyphs::fence_top().to_owned()
                } else {
                    format!("{} {language}", glyphs::fence_top())
                };
                lines.push(Line::from(Span::styled(header, theme::code_fence())));
                in_fence = true;
            }
            continue;
        }
        if in_fence {
            lines.push(Line::from(vec![
                Span::styled(glyphs::fence_mid(), theme::code_fence()),
                Span::styled(raw_line.to_owned(), theme::code_inline()),
            ]));
            continue;
        }
        let hashes = trimmed.chars().take_while(|c| *c == '#').count();
        if (1..=6).contains(&hashes) && trimmed[hashes..].starts_with(' ') {
            lines.push(Line::from(Span::styled(
                trimmed[hashes..].trim().to_owned(),
                theme::title(),
            )));
            continue;
        }
        if let Some(rest) = trimmed
            .strip_prefix("- ")
            .or_else(|| trimmed.strip_prefix("* "))
        {
            let mut spans = vec![Span::styled(glyphs::bullet(), base_style)];
            spans.extend(inline_spans(rest, base_style));
            lines.push(Line::from(spans));
            continue;
        }
        lines.push(Line::from(inline_spans(raw_line, base_style)));
    }
    if in_fence {
        lines.push(Line::from(Span::styled(
            glyphs::fence_bot(),
            theme::code_fence(),
        )));
    }
    if lines.is_empty() {
        lines.push(Line::raw(""));
    }
    lines
}

/// Inline spans for one Markdown line: backtick code in the code style and
/// double-asterisk spans in bold. Unclosed markers stay literal.
fn inline_spans(text: &str, base_style: Style) -> Vec<Span<'static>> {
    let mut spans = Vec::new();
    let mut rest = text;
    let mut bold = false;
    while !rest.is_empty() {
        let tick_index = rest.find('`');
        let star_index = rest.find("**");
        let next = match (tick_index, star_index) {
            (Some(a), Some(b)) => Some(a.min(b)),
            (Some(a), None) => Some(a),
            (None, b) => b,
        };
        let Some(index) = next else {
            let style = if bold {
                base_style.add_modifier(Modifier::BOLD)
            } else {
                base_style
            };
            spans.push(Span::styled(rest.to_owned(), style));
            break;
        };
        if index > 0 {
            let style = if bold {
                base_style.add_modifier(Modifier::BOLD)
            } else {
                base_style
            };
            spans.push(Span::styled(rest[..index].to_owned(), style));
            rest = &rest[index..];
            continue;
        }
        if rest.starts_with("**") {
            if rest[2..].contains("**") {
                bold = !bold;
            } else {
                let style = if bold {
                    base_style.add_modifier(Modifier::BOLD)
                } else {
                    base_style
                };
                spans.push(Span::styled("**".to_owned(), style));
            }
            rest = &rest[2..];
            continue;
        }
        // Backtick at the front.
        if let Some(close) = rest[1..].find('`') {
            let mut style = theme::code_inline();
            if bold {
                style = style.add_modifier(Modifier::BOLD);
            }
            spans.push(Span::styled(rest[1..1 + close].to_owned(), style));
            rest = &rest[1 + close + 1..];
        } else {
            spans.push(Span::styled("`".to_owned(), base_style));
            rest = &rest[1..];
        }
    }
    if spans.is_empty() {
        spans.push(Span::styled(String::new(), base_style));
    }
    spans
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use ratatui::{backend::TestBackend, Terminal};

    fn render(width: u16, height: u16, data: &ChatViewData) -> String {
        let mut terminal = Terminal::new(TestBackend::new(width, height)).unwrap();
        terminal
            .draw(|frame| draw(frame, frame.area(), data))
            .unwrap();
        crate::ui::golden::buffer_text(terminal.backend().buffer())
    }

    fn render_enhanced(
        width: u16,
        height: u16,
        data: &ChatViewData,
        extras: &ChatViewExtras,
    ) -> String {
        let mut terminal = Terminal::new(TestBackend::new(width, height)).unwrap();
        terminal
            .draw(|frame| draw_enhanced(frame, frame.area(), data, extras))
            .unwrap();
        crate::ui::golden::buffer_text(terminal.backend().buffer())
    }

    pub(crate) fn sample<'a>(turns: &'a [ChatTurn<'a>]) -> ChatViewData<'a> {
        ChatViewData {
            connection: ChatConnection::Connected,
            endpoint: "http://127.0.0.1:8080/v1",
            endpoint_changed: false,
            selected_model: Some("qwen38-flash-next-plat"),
            system_prompt: "",
            temperature: 0.7,
            max_tokens: 2048,
            thinking: true,
            turns,
            streaming: "",
            input: "",
            pending: false,
            edit_focus: ChatEditFocus::None,
            scroll_from_bottom: 0,
            tick: 0,
            live_tok_s: None,
            context_used: None,
            context_limit: None,
        }
    }

    #[test]
    fn header_is_one_line_and_shows_only_what_changed() {
        let first = |width, data: &ChatViewData| -> String {
            render(width, 24, data).lines().next().unwrap().to_owned()
        };
        let plain = first(100, &sample(&[]));
        assert!(plain.contains("thinking on"), "{plain}");
        assert!(plain.trim_end().ends_with("0 messages"), "{plain}");
        assert!(
            !plain.contains("system") && !plain.contains("http"),
            "{plain}"
        );
        let changed = ChatViewData {
            endpoint_changed: true,
            system_prompt: "Be brief",
            ..sample(&[])
        };
        let line = first(150, &changed);
        assert!(line.contains("at http://127.0.0.1:8080/v1"), "{line}");
        assert!(line.contains("system: Be brief"), "{line}");
        let down = ChatViewData {
            connection: ChatConnection::Disconnected,
            ..sample(&[])
        };
        let line = first(100, &down);
        assert!(line.contains("not connected to http://127"), "{line}");
        // Narrow: settings go before the message count does.
        let line = first(40, &sample(&[]));
        assert!(
            line.contains("0 messages") && !line.contains("temp"),
            "{line}"
        );
    }

    #[test]
    fn header_shows_how_full_the_context_is() {
        let first = |width, used, limit| -> String {
            let data = ChatViewData {
                context_used: Some(used),
                context_limit: limit,
                ..sample(&[])
            };
            render(width, 24, &data).lines().next().unwrap().to_owned()
        };
        let line = first(120, 31_200, Some(262_144));
        assert!(line.contains("0 messages · 31.2k / 256k ━"), "{line}");
        assert!(line.contains("temp 0.7"), "{line}");
        // Settings give way to the meter, the meter to the message count.
        let line = first(66, 31_200, Some(262_144));
        assert!(line.contains("/ 256k") && !line.contains("temp"), "{line}");
        let line = first(40, 31_200, Some(262_144));
        assert!(
            line.contains("0 messages") && !line.contains("256k"),
            "{line}"
        );
        assert!(first(120, 900, None).contains("· 900 tokens"));
        assert_eq!(level(Metric::ContextPercent, 79.0), Level::Ok);
        assert_eq!(level(Metric::ContextPercent, 80.0), Level::Warn);
        assert_eq!(level(Metric::ContextPercent, 95.0), Level::Critical);
    }

    #[test]
    fn empty_chat_shows_guidance() {
        let text = render(100, 24, &sample(&[]));
        assert!(text.contains("local inference workbench"), "{text}");
        assert!(text.contains("Press i or Enter to compose"), "{text}");
    }

    #[test]
    fn loading_connecting_and_streaming_render_spinners() {
        let connecting = ChatViewData {
            connection: ChatConnection::Connecting,
            selected_model: None,
            tick: 1,
            ..sample(&[])
        };
        let conn_view = render(100, 20, &connecting);
        assert!(conn_view.contains("⠙ connecting to"), "{conn_view}");
        assert!(conn_view.contains("⠙ Connecting to"), "{conn_view}");

        let waiting = ChatViewData {
            pending: true,
            streaming: "",
            tick: 2,
            ..sample(&[])
        };
        let wait_view = render(100, 20, &waiting);
        assert!(wait_view.contains("⠹ assistant · thinking…"), "{wait_view}");
        assert!(wait_view.contains("⠹ waiting…"), "{wait_view}");

        let streaming = ChatViewData {
            pending: true,
            streaming: "Hello world",
            tick: 3,
            ..sample(&[])
        };
        let stream_view = render(100, 20, &streaming);
        assert!(
            stream_view.contains("⠸ assistant · streaming"),
            "{stream_view}"
        );
        assert!(
            stream_view.contains(&format!("Hello world{}", brand::stream_cursor(3))),
            "{stream_view}"
        );
    }

    #[test]
    fn long_conversation_auto_scrolls_to_tail_and_supports_scrollback() {
        let turns: Vec<ChatTurn<'static>> = (1..=20)
            .map(|i| ChatTurn {
                role: if i % 2 == 1 { "user" } else { "assistant" },
                content: match i {
                    1 => "turn-01-oldest",
                    20 => "turn-20-newest",
                    _ => "middle line",
                },
            })
            .collect();
        let tail_view = render(90, 20, &sample(&turns));
        assert!(tail_view.contains("turn-20-newest"), "{tail_view}");
        assert!(!tail_view.contains("turn-01-oldest"), "{tail_view}");

        let scrolled_up = ChatViewData {
            scroll_from_bottom: 200,
            ..sample(&turns)
        };
        let top_view = render(90, 20, &scrolled_up);
        assert!(top_view.contains("turn-01-oldest"), "{top_view}");
        assert!(top_view.contains("scrolled ↑200"), "{top_view}");
    }

    #[test]
    fn enhanced_markdown_fence_heading_bullet_and_inline_render() {
        let turns = [ChatTurn {
            role: "assistant",
            content: "# Speed\nbefore\n```rust\nlet x = 1;\n```\nafter `code` and **bold**\n- first\n* second",
        }];
        let text = render_enhanced(100, 24, &sample(&turns), &ChatViewExtras::default());
        assert!(text.contains("Speed"), "{text}");
        assert!(text.contains("┌ rust"), "{text}");
        assert!(text.contains("│ let x = 1;"), "{text}");
        assert!(text.contains("└"), "{text}");
        assert!(text.contains("after code and bold"), "{text}");
        assert!(text.contains("• first"), "{text}");
        assert!(text.contains("• second"), "{text}");
    }

    #[test]
    fn enhanced_thought_blocks_collapse_expand_and_carry_badges() {
        let turns = [
            ChatTurn {
                role: "user",
                content: "hi",
            },
            ChatTurn {
                role: "assistant",
                content: "answer",
            },
        ];
        let meta = [
            ChatTurnMeta::default(),
            ChatTurnMeta {
                model: Some("qwen38-flash-next-plat"),
                reasoning: "line one\nline two",
                tok_s: Some(42.5),
                elapsed_secs: Some(1.5),
            },
        ];
        let collapsed = ChatViewExtras {
            turn_meta: &meta,
            show_reasoning: false,
            ..Default::default()
        };
        let text = render_enhanced(100, 24, &sample(&turns), &collapsed);
        assert!(text.contains("▸ Thought (2 lines · v expand)"), "{text}");
        assert!(text.contains("42.5 tok/s"), "{text}");
        assert!(text.contains("qwen38-flash-next-plat"), "{text}");
        assert!(!text.contains("│ line one"), "{text}");

        let expanded = ChatViewExtras {
            show_reasoning: true,
            ..collapsed
        };
        let text = render_enhanced(100, 24, &sample(&turns), &expanded);
        assert!(text.contains("▾ Thought"), "{text}");
        assert!(text.contains("│ line one"), "{text}");
        assert!(text.contains("│ line two"), "{text}");
    }

    #[test]
    fn enhanced_streaming_reasoning_and_waiting_sweep_render() {
        let waiting = ChatViewData {
            pending: true,
            tick: 0,
            ..sample(&[])
        };
        let extras = ChatViewExtras {
            pending_elapsed_secs: Some(2.5),
            ..Default::default()
        };
        let text = render_enhanced(100, 20, &waiting, &extras);
        assert!(text.contains("assistant · thinking…"), "{text}");
        assert!(text.contains("█▓▒"), "{text}");
        assert!(text.contains("2.5s"), "{text}");

        let reasoning = ChatViewData {
            pending: true,
            tick: 0,
            ..sample(&[])
        };
        let extras = ChatViewExtras {
            streaming_reasoning: "pondering this",
            show_reasoning: true,
            ..Default::default()
        };
        let text = render_enhanced(100, 20, &reasoning, &extras);
        assert!(text.contains("◆"), "{text}");
        assert!(text.contains("▾ Thought"), "{text}");
        assert!(text.contains("│ pondering this"), "{text}");
    }

    #[test]
    fn enhanced_decode_transition_placeholder_banner_and_suggestions() {
        let base = ChatViewData {
            tick: 5,
            edit_focus: ChatEditFocus::Message,
            scroll_from_bottom: 7,
            ..sample(&[])
        };
        let composer = vec![String::new()];
        let suggestions = [("/think", "toggle reasoning"), ("/model", "switch model")];
        let extras = ChatViewExtras {
            model_changed_age: Some(1),
            composer_lines: Some(&composer),
            composer_cursor: Some((0, 0)),
            slash_suggestions: &suggestions,
            ..Default::default()
        };
        let text = render_enhanced(110, 26, &base, &extras);
        let settings_line = text.lines().next().unwrap_or("");
        assert!(settings_line.contains("● qwen3"), "{text}");
        assert!(text.contains("Message qwen38-flash-next-plat…"), "{text}");
        assert!(
            text.contains("↑ scrolled 7 lines · End jump to latest"),
            "{text}"
        );
        assert!(text.contains("/think"), "{text}");
        assert!(text.contains("toggle reasoning"), "{text}");
        assert!(text.contains("COMPOSE"), "{text}");
    }

    #[test]
    fn enhanced_multiline_composer_and_nav_mode_render() {
        let data = ChatViewData {
            input: "hello world",
            edit_focus: ChatEditFocus::None,
            ..sample(&[])
        };
        let composer = vec!["hello".to_owned(), "world".to_owned()];
        let extras = ChatViewExtras {
            composer_lines: Some(&composer),
            composer_cursor: Some((1, 5)),
            ..Default::default()
        };
        let text = render_enhanced(100, 24, &data, &extras);
        assert!(text.contains("hello"), "{text}");
        assert!(text.contains("world"), "{text}");
        assert!(text.contains("NAV"), "{text}");
    }

    #[test]
    fn narrow_and_tiny_sizes_do_not_panic() {
        let turns = [ChatTurn {
            role: "user",
            content: "hello",
        }];
        let _ = render(60, 18, &sample(&turns));
        let _ = render(12, 4, &sample(&turns));
        let composer = vec!["a".to_owned(), "b".to_owned()];
        let extras = ChatViewExtras {
            composer_lines: Some(&composer),
            composer_cursor: Some((1, 1)),
            slash_suggestions: &[("/x", "demo")],
            streaming_reasoning: "thinking",
            ..Default::default()
        };
        let _ = render_enhanced(12, 4, &sample(&turns), &extras);
        let _ = render_enhanced(20, 8, &sample(&turns), &extras);
        let _ = render_enhanced(60, 18, &sample(&turns), &extras);
    }
}
