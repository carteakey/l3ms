//! Chat view: borderless header strip, settings summary, scrollable
//! conversation stream, and inline composer built from `widgets`.

use ratatui::{
    layout::{Constraint, Direction, Layout, Rect},
    text::{Line, Span},
    widgets::{Paragraph, Wrap},
    Frame,
};
use unicode_width::{UnicodeWidthChar, UnicodeWidthStr};

use crate::theme::{self, Level};
use crate::ui::{brand, widgets};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ChatConnection {
    Disconnected,
    Connecting,
    Connected(usize),
}

impl ChatConnection {
    fn index(self) -> usize {
        match self {
            Self::Disconnected => 0,
            Self::Connecting => 1,
            Self::Connected(_) => 2,
        }
    }

    fn level(self) -> Level {
        match self {
            Self::Disconnected => Level::Warn,
            Self::Connecting => Level::Warn,
            Self::Connected(_) => Level::Ok,
        }
    }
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
}

const STATES: [&str; 3] = ["Disconnected", "Connecting", "Connected"];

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
    let inner = widgets::padded(area);
    if inner.height < 5 || inner.width < 16 {
        return;
    }
    let width = inner.width;
    let inline_edit = matches!(
        data.edit_focus,
        ChatEditFocus::Endpoint | ChatEditFocus::SystemPrompt
    );
    let settings_height = if inline_edit { 2 } else { 1 };
    let parts = Layout::default()
        .direction(Direction::Vertical)
        .constraints([
            Constraint::Length(2),
            Constraint::Length(settings_height),
            Constraint::Min(2),
            Constraint::Length(1),
            Constraint::Length(1),
            Constraint::Length(1),
        ])
        .split(inner);

    let model_label = data.selected_model.unwrap_or("—");
    let tail = match data.connection {
        ChatConnection::Connected(n) => format!("{model_label} · {n} models · {}", data.endpoint),
        ChatConnection::Connecting => {
            format!(
                "{} connecting · {}",
                brand::spinner(data.tick),
                data.endpoint
            )
        }
        ChatConnection::Disconnected => format!("{model_label} · {}", data.endpoint),
    };
    frame.render_widget(
        Paragraph::new(vec![
            widgets::state_strip(
                "Chat",
                &STATES,
                data.connection.index(),
                data.connection.level(),
                &tail,
                width,
            ),
            widgets::rule(width),
        ]),
        parts[0],
    );

    let sys_summary = if data.system_prompt.trim().is_empty() {
        "—".to_owned()
    } else {
        widgets::clip(
            data.system_prompt.trim(),
            (width as usize).saturating_sub(42).max(8),
        )
    };
    let mut settings_lines = vec![Line::from(vec![
        Span::styled("model ", theme::dim()),
        Span::styled(model_label.to_owned(), theme::text()),
        Span::styled("  temp ", theme::dim()),
        Span::styled(format!("{:.1}", data.temperature), theme::text()),
        Span::styled("  max ", theme::dim()),
        Span::styled(data.max_tokens.to_string(), theme::text()),
        Span::styled("  thinking ", theme::dim()),
        Span::styled(
            if data.thinking { "on" } else { "off" },
            if data.thinking {
                theme::good()
            } else {
                theme::dim()
            },
        ),
        Span::styled(format!("  system: {sys_summary}"), theme::dim()),
    ])];
    if inline_edit {
        let (label, value) = match data.edit_focus {
            ChatEditFocus::Endpoint => ("endpoint ", data.endpoint),
            ChatEditFocus::SystemPrompt => ("system   ", data.system_prompt),
            _ => ("", ""),
        };
        let budget = (width as usize).saturating_sub(label.width() + 2);
        let (shown, shown_width) = tail_window(value, budget);
        settings_lines.push(Line::from(vec![
            Span::styled(label, theme::title()),
            Span::styled(format!(" {shown} "), theme::badge()),
        ]));
        let cursor_x = parts[1]
            .x
            .saturating_add(label.width() as u16 + 1 + shown_width as u16)
            .min(parts[1].right().saturating_sub(1));
        frame.set_cursor_position((cursor_x, parts[1].y + 1));
    }
    frame.render_widget(Paragraph::new(settings_lines), parts[1]);

    draw_conversation(frame, parts[2], data);

    let sep_style = if data.edit_focus == ChatEditFocus::Message {
        theme::border_focused()
    } else {
        theme::dim()
    };
    frame.render_widget(
        Paragraph::new(Line::from(Span::styled(
            "─".repeat(width as usize),
            sep_style,
        ))),
        parts[3],
    );

    let prompt_prefix = "› ";
    let spin = brand::spinner(data.tick);
    // The conversation heading carries the waiting/streaming state; the
    // prompt line only shows the spinner so the input stays roomy.
    let status_suffix = if data.pending {
        format!("  {spin}")
    } else {
        String::new()
    };
    let input_budget =
        (width as usize).saturating_sub(prompt_prefix.width() + status_suffix.width() + 1);
    let (shown_input, shown_input_width) = tail_window(data.input, input_budget);
    let prompt_style = if data.edit_focus == ChatEditFocus::Message {
        theme::title()
    } else {
        theme::dim()
    };
    let mut composer_spans = vec![
        Span::styled(prompt_prefix, prompt_style),
        Span::styled(shown_input.to_owned(), theme::text()),
    ];
    if !status_suffix.is_empty() {
        composer_spans.push(Span::styled(status_suffix, theme::warning()));
    }
    frame.render_widget(Paragraph::new(Line::from(composer_spans)), parts[4]);
    if data.edit_focus == ChatEditFocus::Message {
        let cursor_x = parts[4]
            .x
            .saturating_add(prompt_prefix.width() as u16 + shown_input_width as u16)
            .min(parts[4].right().saturating_sub(1));
        frame.set_cursor_position((cursor_x, parts[4].y));
    }

    let hints = if data.edit_focus == ChatEditFocus::Message {
        widgets::key_hints(&[
            ("Enter", "send"),
            ("Esc", "leave box"),
            ("Tab", "models"),
            ("PgUp/Dn", "scroll"),
        ])
    } else {
        widgets::key_hints(&[
            ("i/Enter", "compose"),
            ("j/k", "model"),
            ("PgUp/Dn", "scroll"),
            ("t", "think"),
            ("[/]", "temp"),
            ("o", "sessions"),
            ("Alt+S", "save"),
        ])
    };
    frame.render_widget(Paragraph::new(hints), parts[5]);
}

fn draw_conversation(frame: &mut Frame, area: Rect, data: &ChatViewData) {
    if area.height == 0 {
        return;
    }
    let mut note_parts = vec![format!("{} messages", data.turns.len())];
    let spin = brand::spinner(data.tick);
    if data.pending && data.streaming.is_empty() {
        note_parts.push(format!("{spin} waiting…"));
    } else if data.pending || !data.streaming.is_empty() {
        note_parts.push(match data.live_tok_s.filter(|rate| *rate > 0.0) {
            Some(rate) => format!("{spin} streaming · {rate:.1} tok/s"),
            None => format!("{spin} streaming…"),
        });
    } else if data.scroll_from_bottom > 0 {
        note_parts.push(format!("scrolled ↑{}", data.scroll_from_bottom));
    }
    frame.render_widget(
        Paragraph::new(widgets::section(
            "Conversation",
            Some(note_parts.join(" · ")),
        )),
        Rect { height: 1, ..area },
    );
    let body = Rect {
        y: area.y + 1,
        height: area.height.saturating_sub(1),
        ..area
    };
    if body.height == 0 {
        return;
    }
    let mut lines = Vec::new();
    for turn in data.turns {
        let (label, style) = if turn.role == "user" {
            ("you", theme::speaker_user())
        } else {
            (turn.role, theme::speaker_assistant())
        };
        lines.push(Line::from(Span::styled(label.to_owned(), style)));
        if turn.content.is_empty() {
            lines.push(Line::raw(""));
        } else {
            for content_line in turn.content.lines() {
                lines.push(Line::from(Span::styled(
                    content_line.to_owned(),
                    theme::text(),
                )));
            }
        }
        lines.push(Line::raw(""));
    }
    if !data.streaming.is_empty() {
        lines.push(Line::from(Span::styled(
            format!("{spin} assistant · streaming"),
            theme::speaker_assistant(),
        )));
        let stream_lines: Vec<&str> = data.streaming.lines().collect();
        if stream_lines.is_empty() {
            lines.push(Line::from(Span::styled("▍", theme::title())));
        } else {
            let last_idx = stream_lines.len() - 1;
            for (idx, content_line) in stream_lines.into_iter().enumerate() {
                if idx == last_idx && data.pending {
                    lines.push(Line::from(vec![
                        Span::styled(content_line.to_owned(), theme::text()),
                        Span::styled("▍", theme::title()),
                    ]));
                } else {
                    lines.push(Line::from(Span::styled(
                        content_line.to_owned(),
                        theme::text(),
                    )));
                }
            }
        }
    } else if data.pending {
        lines.push(Line::from(Span::styled(
            format!("{spin} assistant · thinking…"),
            theme::speaker_assistant(),
        )));
        lines.push(Line::from(Span::styled(
            brand::signal_wave(data.tick, true, false, 18),
            theme::dim(),
        )));
    }
    if lines.is_empty() {
        if data.connection == ChatConnection::Connecting {
            lines.push(Line::from(Span::styled(
                format!("{spin} Connecting to {}…", data.endpoint),
                theme::warning(),
            )));
            lines.push(Line::raw(""));
        } else if body.height >= 9 && body.width >= 44 {
            let caption = match data.connection {
                ChatConnection::Connected(n) => format!("ready · {n} models"),
                ChatConnection::Connecting => "connecting…".into(),
                ChatConnection::Disconnected => "disconnected".into(),
            };
            lines.extend(brand::logo_lines(
                data.tick,
                false,
                data.connection == ChatConnection::Disconnected,
                &caption,
            ));
            lines.push(Line::raw(""));
        }
        lines.push(Line::from(Span::styled(
            "Press i or Enter to compose a message.",
            theme::dim(),
        )));
        lines.push(Line::from(Span::styled(
            "Connect with Ctrl+G, detect with Ctrl+B, or pick a model with ↑/↓.",
            theme::dim(),
        )));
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

    pub(crate) fn sample<'a>(turns: &'a [ChatTurn<'a>]) -> ChatViewData<'a> {
        ChatViewData {
            connection: ChatConnection::Connected(4),
            endpoint: "http://127.0.0.1:8080/v1",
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
        }
    }

    #[test]
    fn empty_chat_shows_system_dash_and_guidance() {
        let text = render(100, 24, &sample(&[]));
        assert!(text.contains("[● Connected]"), "{text}");
        assert!(text.contains("system: —"), "{text}");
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
        assert!(conn_view.contains("⠙ connecting ·"), "{conn_view}");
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
        assert!(stream_view.contains("Hello world▍"), "{stream_view}");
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
    fn narrow_and_tiny_sizes_do_not_panic() {
        let turns = [ChatTurn {
            role: "user",
            content: "hello",
        }];
        let _ = render(60, 18, &sample(&turns));
        let _ = render(12, 4, &sample(&turns));
    }
}
