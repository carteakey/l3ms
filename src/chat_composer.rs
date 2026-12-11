use unicode_width::{UnicodeWidthChar, UnicodeWidthStr};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct SlashCommandSpec {
    pub name: &'static str,
    pub usage: &'static str,
    pub summary: &'static str,
}

pub const SLASH_COMMANDS: &[SlashCommandSpec] = &[
    SlashCommandSpec {
        name: "/model",
        usage: "/model [filter]",
        summary: "Show or select a model.",
    },
    SlashCommandSpec {
        name: "/think",
        usage: "/think [on|off|toggle]",
        summary: "Toggle reasoning display.",
    },
    SlashCommandSpec {
        name: "/temp",
        usage: "/temp [value]",
        summary: "Show or set sampling temperature.",
    },
    SlashCommandSpec {
        name: "/max",
        usage: "/max [tokens]",
        summary: "Show or set maximum output tokens.",
    },
    SlashCommandSpec {
        name: "/sys",
        usage: "/sys [prompt]",
        summary: "Show or set the system prompt.",
    },
    SlashCommandSpec {
        name: "/clear",
        usage: "/clear",
        summary: "Clear the conversation.",
    },
    SlashCommandSpec {
        name: "/new",
        usage: "/new",
        summary: "Start a new conversation.",
    },
    SlashCommandSpec {
        name: "/save",
        usage: "/save",
        summary: "Save the current session.",
    },
    SlashCommandSpec {
        name: "/sessions",
        usage: "/sessions",
        summary: "List saved sessions.",
    },
    SlashCommandSpec {
        name: "/prompts",
        usage: "/prompts",
        summary: "List saved prompts.",
    },
    SlashCommandSpec {
        name: "/connect",
        usage: "/connect [endpoint]",
        summary: "Connect to a chat server endpoint.",
    },
    SlashCommandSpec {
        name: "/detect",
        usage: "/detect",
        summary: "Detect a running chat server.",
    },
    SlashCommandSpec {
        name: "/overview",
        usage: "/overview",
        summary: "Show the workbench overview.",
    },
    SlashCommandSpec {
        name: "/models",
        usage: "/models",
        summary: "List available models.",
    },
    SlashCommandSpec {
        name: "/jobs",
        usage: "/jobs",
        summary: "Show background jobs.",
    },
    SlashCommandSpec {
        name: "/help",
        usage: "/help",
        summary: "Show help.",
    },
];

#[derive(Debug, Clone, PartialEq)]
pub enum ParsedSlashCommand {
    Model(Option<String>),
    Think(Option<bool>),
    Temp(Option<f64>),
    MaxTokens(Option<u32>),
    SystemPrompt(Option<String>),
    Clear,
    Save,
    Sessions,
    Prompts,
    Connect(Option<String>),
    Detect,
    Overview,
    Models,
    Jobs,
    Help,
}

/// Parse a slash command typed into the composer.
///
/// Returns `None` when the input is not a recognized command, or when a
/// numeric or toggle argument is invalid or out of range.
pub fn parse_slash_command(input: &str) -> Option<ParsedSlashCommand> {
    let trimmed = input.trim_start();
    if !trimmed.starts_with('/') {
        return None;
    }
    let mut parts = trimmed.splitn(2, char::is_whitespace);
    let command = parts.next()?.to_ascii_lowercase();
    let arg = parts
        .next()
        .map(str::trim)
        .filter(|value| !value.is_empty());
    match command.as_str() {
        "/model" => Some(ParsedSlashCommand::Model(arg.map(ToOwned::to_owned))),
        "/think" => match arg {
            None => Some(ParsedSlashCommand::Think(None)),
            Some(value) if value.eq_ignore_ascii_case("on") => {
                Some(ParsedSlashCommand::Think(Some(true)))
            }
            Some(value) if value.eq_ignore_ascii_case("off") => {
                Some(ParsedSlashCommand::Think(Some(false)))
            }
            Some(value) if value.eq_ignore_ascii_case("toggle") => {
                Some(ParsedSlashCommand::Think(None))
            }
            Some(_) => None,
        },
        "/temp" => match arg {
            None => Some(ParsedSlashCommand::Temp(None)),
            Some(value) => {
                let parsed: f64 = value.parse().ok()?;
                if parsed.is_finite() && (0.0..=10.0).contains(&parsed) {
                    Some(ParsedSlashCommand::Temp(Some(parsed)))
                } else {
                    None
                }
            }
        },
        "/max" => match arg {
            None => Some(ParsedSlashCommand::MaxTokens(None)),
            Some(value) => {
                let parsed: u32 = value.parse().ok()?;
                if parsed > 0 {
                    Some(ParsedSlashCommand::MaxTokens(Some(parsed)))
                } else {
                    None
                }
            }
        },
        "/sys" => Some(ParsedSlashCommand::SystemPrompt(arg.map(ToOwned::to_owned))),
        "/clear" | "/new" => Some(ParsedSlashCommand::Clear),
        "/save" => Some(ParsedSlashCommand::Save),
        "/sessions" => Some(ParsedSlashCommand::Sessions),
        "/prompts" => Some(ParsedSlashCommand::Prompts),
        "/connect" => Some(ParsedSlashCommand::Connect(arg.map(ToOwned::to_owned))),
        "/detect" => Some(ParsedSlashCommand::Detect),
        "/overview" => Some(ParsedSlashCommand::Overview),
        "/models" => Some(ParsedSlashCommand::Models),
        "/jobs" => Some(ParsedSlashCommand::Jobs),
        "/help" => Some(ParsedSlashCommand::Help),
        _ => None,
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ComposerViewport {
    pub lines: Vec<String>,
    pub cursor_row: usize,
    pub cursor_col: usize,
    pub total_lines: usize,
    pub scroll_row: usize,
}

/// Standalone multiline chat composer: text buffer with a UTF-8
/// char-aligned cursor, submission history, a wrapped viewport, and
/// slash-command helpers. It has no dependency on the app shell.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ChatComposer {
    buffer: String,
    cursor: usize,
    history: Vec<String>,
    history_pos: Option<usize>,
    draft_before_history: String,
}

impl ChatComposer {
    pub fn new() -> Self {
        Self {
            buffer: String::new(),
            cursor: 0,
            history: Vec::new(),
            history_pos: None,
            draft_before_history: String::new(),
        }
    }

    pub fn text(&self) -> &str {
        &self.buffer
    }

    pub fn is_empty(&self) -> bool {
        self.buffer.is_empty()
    }

    pub fn cursor_byte(&self) -> usize {
        self.cursor
    }

    pub fn set_text(&mut self, text: impl Into<String>) {
        self.buffer = text.into();
        self.cursor = self.buffer.len();
        self.clear_history_browsing();
    }

    pub fn clear(&mut self) {
        self.buffer.clear();
        self.cursor = 0;
        self.clear_history_browsing();
    }

    fn clear_history_browsing(&mut self) {
        self.history_pos = None;
        self.draft_before_history.clear();
    }

    pub fn insert_char(&mut self, ch: char) {
        let mut encoded = [0_u8; 4];
        let text = ch.encode_utf8(&mut encoded);
        self.buffer.insert_str(self.cursor, text);
        self.cursor += text.len();
    }

    pub fn insert_str(&mut self, s: &str) {
        let normalized = s.replace("\r\n", "\n").replace('\r', "\n");
        self.buffer.insert_str(self.cursor, &normalized);
        self.cursor += normalized.len();
    }

    pub fn insert_newline(&mut self) {
        self.insert_char('\n');
    }

    fn prev_boundary(&self, pos: usize) -> usize {
        self.buffer[..pos]
            .char_indices()
            .last()
            .map(|(index, _)| index)
            .unwrap_or(0)
    }

    fn next_boundary(&self, pos: usize) -> usize {
        match self.buffer[pos..].chars().next() {
            Some(ch) => pos + ch.len_utf8(),
            None => pos,
        }
    }

    fn char_before(&self, pos: usize) -> Option<char> {
        self.buffer[..pos].chars().last()
    }

    fn char_at(&self, pos: usize) -> Option<char> {
        self.buffer[pos..].chars().next()
    }

    pub fn backspace(&mut self) -> bool {
        if self.cursor == 0 {
            return false;
        }
        let start = self.prev_boundary(self.cursor);
        self.buffer.replace_range(start..self.cursor, "");
        self.cursor = start;
        true
    }

    pub fn delete_forward(&mut self) -> bool {
        if self.cursor >= self.buffer.len() {
            return false;
        }
        let end = self.next_boundary(self.cursor);
        self.buffer.replace_range(self.cursor..end, "");
        true
    }

    fn word_left_target(&self, mut pos: usize) -> usize {
        while pos > 0 {
            let ch = self.char_before(pos).unwrap_or(' ');
            if !ch.is_whitespace() {
                break;
            }
            pos = self.prev_boundary(pos);
        }
        while pos > 0 {
            let ch = self.char_before(pos).unwrap_or(' ');
            if ch.is_whitespace() {
                break;
            }
            pos = self.prev_boundary(pos);
        }
        pos
    }

    fn word_right_target(&self, mut pos: usize) -> usize {
        while pos < self.buffer.len() {
            let ch = self.char_at(pos).unwrap_or(' ');
            if !ch.is_whitespace() {
                break;
            }
            pos = self.next_boundary(pos);
        }
        while pos < self.buffer.len() {
            let ch = self.char_at(pos).unwrap_or(' ');
            if ch.is_whitespace() {
                break;
            }
            pos = self.next_boundary(pos);
        }
        pos
    }

    /// Delete the previous whitespace run and word before the cursor.
    pub fn delete_word_back(&mut self) -> bool {
        let target = self.word_left_target(self.cursor);
        if target == self.cursor {
            return false;
        }
        self.buffer.replace_range(target..self.cursor, "");
        self.cursor = target;
        true
    }

    fn line_start(&self, pos: usize) -> usize {
        self.buffer[..pos]
            .rfind('\n')
            .map(|index| index + 1)
            .unwrap_or(0)
    }

    fn line_end(&self, pos: usize) -> usize {
        self.buffer[pos..]
            .find('\n')
            .map(|index| pos + index)
            .unwrap_or(self.buffer.len())
    }

    /// Delete from the current line start to the cursor, or from the
    /// buffer start when the cursor is already at a line start.
    pub fn kill_to_start(&mut self) -> bool {
        let start = self.line_start(self.cursor);
        let start = if start == self.cursor { 0 } else { start };
        if start == self.cursor {
            return false;
        }
        self.buffer.replace_range(start..self.cursor, "");
        self.cursor = start;
        true
    }

    /// Delete from the cursor to the current line end, or the newline
    /// itself when the cursor is already at a line end.
    pub fn kill_to_end(&mut self) -> bool {
        let end = self.line_end(self.cursor);
        if end > self.cursor {
            self.buffer.replace_range(self.cursor..end, "");
            return true;
        }
        if self.cursor < self.buffer.len() {
            let next = self.next_boundary(self.cursor);
            self.buffer.replace_range(self.cursor..next, "");
            return true;
        }
        false
    }

    pub fn move_left(&mut self) -> bool {
        if self.cursor == 0 {
            return false;
        }
        self.cursor = self.prev_boundary(self.cursor);
        true
    }

    pub fn move_right(&mut self) -> bool {
        if self.cursor >= self.buffer.len() {
            return false;
        }
        self.cursor = self.next_boundary(self.cursor);
        true
    }

    pub fn move_home(&mut self) {
        self.cursor = self.line_start(self.cursor);
    }

    pub fn move_end(&mut self) {
        self.cursor = self.line_end(self.cursor);
    }

    pub fn move_word_left(&mut self) {
        self.cursor = self.word_left_target(self.cursor);
    }

    pub fn move_word_right(&mut self) {
        self.cursor = self.word_right_target(self.cursor);
    }

    fn column_width(&self, start: usize, pos: usize) -> usize {
        UnicodeWidthStr::width(&self.buffer[start..pos])
    }

    fn byte_at_column(&self, start: usize, end: usize, target: usize) -> usize {
        let mut width = 0_usize;
        for (offset, ch) in self.buffer[start..end].char_indices() {
            if width >= target {
                return start + offset;
            }
            let ch_width = UnicodeWidthChar::width(ch).unwrap_or(0);
            if width + ch_width > target {
                return start + offset;
            }
            width += ch_width;
        }
        end
    }

    fn recall_older(&mut self) -> bool {
        if self.history.is_empty() {
            return false;
        }
        let index = match self.history_pos {
            None => {
                self.draft_before_history = self.buffer.clone();
                self.history.len() - 1
            }
            Some(0) => return false,
            Some(pos) => pos - 1,
        };
        self.history_pos = Some(index);
        self.buffer = self.history[index].clone();
        self.cursor = self.buffer.len();
        true
    }

    fn recall_newer(&mut self) -> bool {
        let Some(pos) = self.history_pos else {
            return false;
        };
        if pos + 1 < self.history.len() {
            self.history_pos = Some(pos + 1);
            self.buffer = self.history[pos + 1].clone();
        } else {
            self.history_pos = None;
            self.buffer = std::mem::take(&mut self.draft_before_history);
        }
        self.cursor = self.buffer.len();
        true
    }

    /// Move up one line preserving the column, or recall older history
    /// when already on the first line.
    pub fn move_up(&mut self) -> bool {
        let start = self.line_start(self.cursor);
        if start == 0 {
            return self.recall_older();
        }
        let column = self.column_width(start, self.cursor);
        let prev_end = start - 1;
        let prev_start = self.line_start(prev_end);
        self.cursor = self.byte_at_column(prev_start, prev_end, column);
        true
    }

    /// Move down one line preserving the column, or recall newer
    /// history when already on the last line while browsing.
    pub fn move_down(&mut self) -> bool {
        let end = self.line_end(self.cursor);
        if end >= self.buffer.len() {
            return self.recall_newer();
        }
        let start = self.line_start(self.cursor);
        let column = self.column_width(start, self.cursor);
        let next_start = end + 1;
        let next_end = self.line_end(next_start);
        self.cursor = self.byte_at_column(next_start, next_end, column);
        true
    }

    pub fn take_submission(&mut self) -> Option<String> {
        let trimmed = self.buffer.trim().to_owned();
        if trimmed.is_empty() {
            return None;
        }
        if self.history.last() != Some(&trimmed) {
            self.history.push(trimmed.clone());
        }
        self.buffer.clear();
        self.cursor = 0;
        self.clear_history_browsing();
        Some(trimmed)
    }
}

impl Default for ChatComposer {
    fn default() -> Self {
        Self::new()
    }
}

struct VisualLine {
    text: String,
    start: usize,
    len: usize,
}

impl ChatComposer {
    fn wrapped_lines(&self, width: usize) -> Vec<VisualLine> {
        let width = width.max(1);
        let mut lines = Vec::new();
        let mut line_start = 0_usize;
        for logical in self.buffer.split('\n') {
            let mut text = String::new();
            let mut text_start = line_start;
            let mut used = 0_usize;
            let mut any = false;
            for (offset, ch) in logical.char_indices() {
                let ch_width = UnicodeWidthChar::width(ch).unwrap_or(0);
                if any && used + ch_width > width {
                    lines.push(VisualLine {
                        text: std::mem::take(&mut text),
                        start: text_start,
                        len: line_start + offset - text_start,
                    });
                    text_start = line_start + offset;
                    used = 0;
                }
                text.push(ch);
                used += ch_width;
                any = true;
            }
            lines.push(VisualLine {
                text,
                start: text_start,
                len: line_start + logical.len() - text_start,
            });
            line_start += logical.len() + 1;
        }
        lines
    }

    pub fn viewport(&self, width: usize, max_rows: usize) -> ComposerViewport {
        let max_rows = max_rows.max(1);
        let wrapped = self.wrapped_lines(width);
        let total_lines = wrapped.len();
        let mut cursor_global = total_lines - 1;
        let mut cursor_col = 0_usize;
        for (index, line) in wrapped.iter().enumerate() {
            if line.start <= self.cursor && self.cursor <= line.start + line.len {
                cursor_global = index;
                let upto = (self.cursor - line.start).min(line.len);
                cursor_col = UnicodeWidthStr::width(&line.text[..upto]);
            }
        }
        let scroll_row = cursor_global.saturating_sub(max_rows - 1);
        let end = (scroll_row + max_rows).min(total_lines);
        let lines = wrapped[scroll_row..end]
            .iter()
            .map(|line| line.text.clone())
            .collect();
        ComposerViewport {
            lines,
            cursor_row: cursor_global - scroll_row,
            cursor_col,
            total_lines,
            scroll_row,
        }
    }

    pub fn slash_suggestions(&self) -> Vec<&'static SlashCommandSpec> {
        let text = self.buffer.as_str();
        if !text.starts_with('/') || text.contains('\n') {
            return Vec::new();
        }
        let Some(token) = text.split_whitespace().next() else {
            return Vec::new();
        };
        if text.len() > token.len() {
            return Vec::new();
        }
        let needle = token.to_ascii_lowercase();
        SLASH_COMMANDS
            .iter()
            .filter(|spec| spec.name.to_ascii_lowercase().starts_with(&needle))
            .collect()
    }

    pub fn complete_slash(&mut self) -> bool {
        let Some(top) = self.slash_suggestions().first().copied() else {
            return false;
        };
        let token_len = self
            .buffer
            .split_whitespace()
            .next()
            .map(str::len)
            .unwrap_or(0);
        if self.cursor > token_len {
            return false;
        }
        let zero_arg = matches!(
            top.name,
            "/clear"
                | "/new"
                | "/save"
                | "/sessions"
                | "/prompts"
                | "/detect"
                | "/overview"
                | "/models"
                | "/jobs"
                | "/help"
        );
        let replacement = if zero_arg {
            top.name.to_owned()
        } else {
            format!("{} ", top.name)
        };
        self.buffer.replace_range(0..token_len, &replacement);
        self.cursor = self.buffer.len();
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unicode_cursor_movement_and_deletion() {
        let mut composer = ChatComposer::new();
        composer.set_text("héllo");
        assert_eq!(composer.cursor_byte(), "héllo".len());
        assert!(composer.move_left());
        assert_eq!(composer.cursor_byte(), "héll".len());
        assert!(composer.delete_forward());
        assert_eq!(composer.text(), "héll");
        assert!(composer.backspace());
        assert_eq!(composer.text(), "hél");
        composer.move_home();
        assert_eq!(composer.cursor_byte(), 0);
        assert!(!composer.move_left());
        assert!(composer.move_right());
        assert_eq!(composer.cursor_byte(), "h".len());
    }

    #[test]
    fn wide_char_cursor_and_backspace() {
        let mut composer = ChatComposer::new();
        composer.set_text("a世b");
        assert!(composer.backspace());
        assert_eq!(composer.text(), "a世");
        assert!(composer.backspace());
        assert_eq!(composer.text(), "a");
        assert_eq!(composer.cursor_byte(), 1);
        composer.insert_char('世');
        assert_eq!(composer.text(), "a世");
        assert_eq!(composer.cursor_byte(), 1 + "世".len());
        assert!(composer.move_left());
        assert_eq!(composer.cursor_byte(), 1);
    }

    #[test]
    fn insert_str_normalizes_crlf_and_cr() {
        let mut composer = ChatComposer::new();
        composer.insert_str("a\r\nb\rc\n");
        assert_eq!(composer.text(), "a\nb\nc\n");
        composer.insert_newline();
        assert_eq!(composer.text(), "a\nb\nc\n\n");
        composer.insert_char('x');
        assert_eq!(composer.text(), "a\nb\nc\n\nx");
    }

    #[test]
    fn word_navigation_and_delete_word_back() {
        let mut composer = ChatComposer::new();
        composer.set_text("hello brave world");
        composer.move_word_left();
        assert_eq!(composer.cursor_byte(), "hello brave ".len());
        composer.move_word_left();
        assert_eq!(composer.cursor_byte(), "hello ".len());
        composer.move_word_right();
        assert_eq!(composer.cursor_byte(), "hello brave".len());
        composer.move_word_right();
        assert_eq!(composer.cursor_byte(), "hello brave world".len());
        assert!(composer.delete_word_back());
        assert_eq!(composer.text(), "hello brave ");
        assert!(composer.delete_word_back());
        assert_eq!(composer.text(), "hello ");
        assert!(composer.delete_word_back());
        assert_eq!(composer.text(), "");
        assert!(!composer.delete_word_back());
    }

    #[test]
    fn kill_to_start_and_kill_to_end() {
        let mut composer = ChatComposer::new();
        composer.set_text("first line\nsecond line");
        composer.move_home();
        assert_eq!(&composer.text()[composer.cursor_byte()..], "second line");
        assert!(composer.kill_to_end());
        assert_eq!(composer.text(), "first line\n");
        assert!(!composer.kill_to_end());
        composer.set_text("abc\ndef");
        composer.move_home();
        assert!(composer.kill_to_start());
        assert_eq!(composer.text(), "def");
        assert_eq!(composer.cursor_byte(), 0);
        assert!(!composer.kill_to_start());
        composer.set_text("hello world");
        for _ in 0..5 {
            composer.move_left();
        }
        assert!(composer.kill_to_start());
        assert_eq!(composer.text(), "world");
        assert!(composer.kill_to_end());
        assert_eq!(composer.text(), "");
    }

    #[test]
    fn home_and_end_stay_on_current_line() {
        let mut composer = ChatComposer::new();
        composer.set_text("abc\ndef\nghi");
        composer.move_home();
        assert_eq!(composer.cursor_byte(), "abc\ndef\n".len());
        composer.move_end();
        assert_eq!(composer.cursor_byte(), "abc\ndef\nghi".len());
        composer.move_up();
        composer.move_home();
        assert_eq!(&composer.text()[composer.cursor_byte()..], "def\nghi");
    }

    #[test]
    fn up_down_move_between_lines_preserving_column() {
        let mut composer = ChatComposer::new();
        composer.set_text("abcd\nxy\nwxyz");
        assert!(composer.move_up());
        assert_eq!(&composer.text()[composer.cursor_byte()..], "\nwxyz");
        assert!(composer.move_up());
        assert_eq!(&composer.text()[composer.cursor_byte()..], "cd\nxy\nwxyz");
        assert!(composer.move_down());
        assert_eq!(&composer.text()[composer.cursor_byte()..], "\nwxyz");
        assert!(composer.move_down());
        assert_eq!(&composer.text()[composer.cursor_byte()..], "yz");
        assert!(!composer.move_down());
    }

    #[test]
    fn history_recall_preserves_draft() {
        let mut composer = ChatComposer::new();
        composer.set_text("first");
        assert_eq!(composer.take_submission(), Some("first".to_owned()));
        assert!(composer.is_empty());
        composer.set_text("second");
        assert_eq!(composer.take_submission(), Some("second".to_owned()));
        composer.set_text("wip draft");
        assert!(composer.move_up());
        assert_eq!(composer.text(), "second");
        assert!(composer.move_up());
        assert_eq!(composer.text(), "first");
        assert!(!composer.move_up());
        assert_eq!(composer.text(), "first");
        assert!(composer.move_down());
        assert_eq!(composer.text(), "second");
        assert!(composer.move_down());
        assert_eq!(composer.text(), "wip draft");
        assert!(!composer.move_down());
    }

    #[test]
    fn history_deduplicates_and_submission_trims() {
        let mut composer = ChatComposer::new();
        composer.set_text("  same  ");
        assert_eq!(composer.take_submission(), Some("same".to_owned()));
        composer.set_text("same");
        assert_eq!(composer.take_submission(), Some("same".to_owned()));
        assert!(composer.move_up());
        assert_eq!(composer.text(), "same");
        assert!(!composer.move_up());
        composer.clear();
        assert_eq!(composer.take_submission(), None);
        composer.set_text("   ");
        assert_eq!(composer.take_submission(), None);
    }

    #[test]
    fn viewport_wraps_and_tracks_cursor() {
        let mut composer = ChatComposer::new();
        composer.set_text("abcdef");
        let view = composer.viewport(3, 10);
        assert_eq!(view.lines, ["abc", "def"]);
        assert_eq!(view.total_lines, 2);
        assert_eq!(view.scroll_row, 0);
        assert_eq!(view.cursor_row, 1);
        assert_eq!(view.cursor_col, 3);
        composer.move_home();
        let view = composer.viewport(3, 10);
        assert_eq!(view.cursor_row, 0);
        assert_eq!(view.cursor_col, 0);
    }

    #[test]
    fn viewport_scrolls_to_keep_cursor_visible() {
        let mut composer = ChatComposer::new();
        composer.set_text("one\ntwo\nthree\nfour\nfive");
        let view = composer.viewport(80, 2);
        assert_eq!(view.total_lines, 5);
        assert_eq!(view.lines.len(), 2);
        assert_eq!(view.lines, ["four", "five"]);
        assert_eq!(view.scroll_row, 3);
        assert_eq!(view.cursor_row, 1);
        assert_eq!(view.cursor_col, 4);
    }

    #[test]
    fn viewport_handles_wide_chars_and_zero_sizes() {
        let mut composer = ChatComposer::new();
        composer.set_text("a世b");
        let view = composer.viewport(2, 10);
        assert_eq!(view.lines, ["a", "世", "b"]);
        assert_eq!(view.cursor_row, 2);
        assert_eq!(view.cursor_col, 1);
        let view = composer.viewport(0, 0);
        assert!(view.lines.len() <= 1);
        assert!(view.cursor_row < view.lines.len());
        let empty = ChatComposer::new();
        let view = empty.viewport(0, 0);
        assert_eq!(view.lines, [""]);
        assert_eq!(view.cursor_row, 0);
        assert_eq!(view.cursor_col, 0);
        assert_eq!(view.total_lines, 1);
    }

    #[test]
    fn parse_slash_command_covers_all_commands() {
        assert_eq!(
            parse_slash_command("/model"),
            Some(ParsedSlashCommand::Model(None))
        );
        assert_eq!(
            parse_slash_command("/model qwen"),
            Some(ParsedSlashCommand::Model(Some("qwen".to_owned())))
        );
        assert_eq!(
            parse_slash_command("/think"),
            Some(ParsedSlashCommand::Think(None))
        );
        assert_eq!(
            parse_slash_command("/think on"),
            Some(ParsedSlashCommand::Think(Some(true)))
        );
        assert_eq!(
            parse_slash_command("/think off"),
            Some(ParsedSlashCommand::Think(Some(false)))
        );
        assert_eq!(
            parse_slash_command("/think toggle"),
            Some(ParsedSlashCommand::Think(None))
        );
        assert_eq!(parse_slash_command("/think banana"), None);
        assert_eq!(
            parse_slash_command("/temp"),
            Some(ParsedSlashCommand::Temp(None))
        );
        assert_eq!(
            parse_slash_command("/temp 0.5"),
            Some(ParsedSlashCommand::Temp(Some(0.5)))
        );
        assert_eq!(parse_slash_command("/temp abc"), None);
        assert_eq!(parse_slash_command("/temp 99"), None);
        assert_eq!(
            parse_slash_command("/max"),
            Some(ParsedSlashCommand::MaxTokens(None))
        );
        assert_eq!(
            parse_slash_command("/max 512"),
            Some(ParsedSlashCommand::MaxTokens(Some(512)))
        );
        assert_eq!(parse_slash_command("/max 0"), None);
        assert_eq!(
            parse_slash_command("/sys be brief"),
            Some(ParsedSlashCommand::SystemPrompt(Some(
                "be brief".to_owned()
            )))
        );
        assert_eq!(
            parse_slash_command("/sys"),
            Some(ParsedSlashCommand::SystemPrompt(None))
        );
        assert_eq!(
            parse_slash_command("/clear"),
            Some(ParsedSlashCommand::Clear)
        );
        assert_eq!(parse_slash_command("/new"), Some(ParsedSlashCommand::Clear));
        assert_eq!(parse_slash_command("/save"), Some(ParsedSlashCommand::Save));
        assert_eq!(
            parse_slash_command("/sessions"),
            Some(ParsedSlashCommand::Sessions)
        );
        assert_eq!(
            parse_slash_command("/prompts"),
            Some(ParsedSlashCommand::Prompts)
        );
        assert_eq!(
            parse_slash_command("/connect http://localhost:9"),
            Some(ParsedSlashCommand::Connect(Some(
                "http://localhost:9".to_owned()
            )))
        );
        assert_eq!(
            parse_slash_command("/detect"),
            Some(ParsedSlashCommand::Detect)
        );
        assert_eq!(
            parse_slash_command("/overview"),
            Some(ParsedSlashCommand::Overview)
        );
        assert_eq!(
            parse_slash_command("/models"),
            Some(ParsedSlashCommand::Models)
        );
        assert_eq!(parse_slash_command("/jobs"), Some(ParsedSlashCommand::Jobs));
        assert_eq!(parse_slash_command("/help"), Some(ParsedSlashCommand::Help));
        assert_eq!(parse_slash_command("hello"), None);
        assert_eq!(parse_slash_command("/unknown"), None);
        assert_eq!(parse_slash_command(""), None);
    }

    #[test]
    fn slash_suggestions_and_completion() {
        let mut composer = ChatComposer::new();
        composer.set_text("/mo");
        let names: Vec<&str> = composer
            .slash_suggestions()
            .iter()
            .map(|spec| spec.name)
            .collect();
        assert_eq!(names, ["/model", "/models"]);
        assert!(composer.complete_slash());
        assert_eq!(composer.text(), "/model ");
        assert_eq!(composer.cursor_byte(), composer.text().len());
        assert!(composer.slash_suggestions().is_empty());

        composer.set_text("/cl");
        assert!(composer.complete_slash());
        assert_eq!(composer.text(), "/clear");

        composer.set_text("/model qwen");
        assert!(composer.slash_suggestions().is_empty());
        assert!(!composer.complete_slash());

        composer.set_text("plain");
        assert!(composer.slash_suggestions().is_empty());
        assert!(!composer.complete_slash());

        composer.set_text("/he\nllo");
        assert!(composer.slash_suggestions().is_empty());
    }

    #[test]
    fn slash_command_table_is_complete() {
        let names: Vec<&str> = SLASH_COMMANDS.iter().map(|spec| spec.name).collect();
        assert_eq!(
            names,
            [
                "/model",
                "/think",
                "/temp",
                "/max",
                "/sys",
                "/clear",
                "/new",
                "/save",
                "/sessions",
                "/prompts",
                "/connect",
                "/detect",
                "/overview",
                "/models",
                "/jobs",
                "/help",
            ]
        );
        for spec in SLASH_COMMANDS {
            assert!(spec.usage.starts_with(spec.name), "{}", spec.name);
            assert!(!spec.summary.is_empty(), "{}", spec.name);
        }
    }
}
