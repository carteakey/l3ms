//! Interactive fuzzy chat model picker modal: search query, ranked model
//! list, and key hints, drawn over the chat view. State lives here; `app.rs`
//! owns keys and model loading.

use ratatui::{
    layout::{Constraint, Direction, Layout, Rect},
    text::{Line, Span},
    widgets::{Clear, Paragraph},
    Frame,
};
use unicode_width::{UnicodeWidthChar, UnicodeWidthStr};

use crate::theme;
use crate::ui::{brand, glyphs, widgets};

#[derive(Debug, Clone, PartialEq)]
pub struct ChatModelOption {
    pub id: String,
    pub state: String,
    pub title: Option<String>,
    pub tok_s: Option<f64>,
    pub is_current: bool,
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct ChatModelPickerState {
    pub open: bool,
    pub query: String,
    pub selected: usize,
    pub return_to_composer: bool,
}

impl ChatModelPickerState {
    pub fn open_with(&mut self, initial_query: &str, return_to_composer: bool) {
        self.open = true;
        self.query = initial_query.to_owned();
        self.selected = 0;
        self.return_to_composer = return_to_composer;
    }

    pub fn close(&mut self) {
        self.open = false;
        self.query.clear();
        self.selected = 0;
        self.return_to_composer = false;
    }

    pub fn push_char(&mut self, ch: char) {
        self.query.push(ch);
        self.selected = 0;
    }

    pub fn pop_char(&mut self) {
        self.query.pop();
        self.selected = 0;
    }

    pub fn clear_query(&mut self) {
        self.query.clear();
        self.selected = 0;
    }

    pub fn move_selection(&mut self, delta: isize, count: usize) {
        if count == 0 {
            self.selected = 0;
            return;
        }
        let count = count as isize;
        self.selected = (self.selected as isize + delta).rem_euclid(count) as usize;
    }

    pub fn clamp(&mut self, count: usize) {
        self.selected = self.selected.min(count.saturating_sub(1));
    }

    pub fn filtered<'a>(&self, options: &'a [ChatModelOption]) -> Vec<&'a ChatModelOption> {
        let query = self.query.trim().to_lowercase();
        let mut ranked: Vec<(u8, u8, u8, usize, &'a ChatModelOption)> = Vec::new();
        for (index, option) in options.iter().enumerate() {
            let tier = if query.is_empty() {
                0
            } else {
                match match_tier(option, &query) {
                    Some(tier) => tier,
                    None => continue,
                }
            };
            let loaded_rank = if option.state == "loaded" { 0 } else { 1 };
            let current_rank = if option.is_current { 0 } else { 1 };
            ranked.push((tier, loaded_rank, current_rank, index, option));
        }
        ranked.sort_by_key(|&(tier, loaded, current, index, _)| (tier, loaded, current, index));
        ranked.into_iter().map(|entry| entry.4).collect()
    }

    pub fn selected_model_id(&self, options: &[ChatModelOption]) -> Option<String> {
        let filtered = self.filtered(options);
        if filtered.is_empty() {
            return None;
        }
        let index = self.selected.min(filtered.len() - 1);
        filtered.get(index).map(|option| option.id.clone())
    }
}

/// Best match tier for `query` (already lower-cased) against the option id
/// and title: 0 exact, 1 prefix, 2 substring, 3 ordered subsequence.
fn match_tier(option: &ChatModelOption, query: &str) -> Option<u8> {
    let mut best: Option<u8> = None;
    let mut consider = |target: &str| {
        let tier = if target == query {
            0
        } else if target.starts_with(query) {
            1
        } else if target.contains(query) {
            2
        } else if is_subsequence(query, target) {
            3
        } else {
            return;
        };
        best = Some(best.map_or(tier, |current: u8| current.min(tier)));
    };
    consider(&option.id.to_lowercase());
    if let Some(title) = &option.title {
        consider(&title.to_lowercase());
    }
    best
}

fn is_subsequence(needle: &str, haystack: &str) -> bool {
    let mut chars = haystack.chars();
    needle
        .chars()
        .all(|wanted| chars.by_ref().any(|c| c == wanted))
}

fn state_label(state: &str) -> &'static str {
    match state {
        "loaded" => "loaded",
        "loading" => "loading",
        _ => "loads on send",
    }
}

/// Tail-slice `text` so its display width fits `budget` cells.
fn tail_window(text: &str, budget: usize) -> (&str, usize) {
    if budget == 0 {
        return ("", 0);
    }
    if text.width() <= budget {
        return (text, text.width());
    }
    let mut width = 0usize;
    let mut start = text.len();
    for (index, ch) in text.char_indices().rev() {
        let ch_width = ch.width().unwrap_or(0);
        if width + ch_width > budget {
            break;
        }
        width += ch_width;
        start = index;
    }
    (&text[start..], width)
}

pub fn draw(
    frame: &mut Frame,
    full_area: Rect,
    state: &ChatModelPickerState,
    options: &[ChatModelOption],
    tick: u64,
    loading: bool,
) {
    if full_area.width == 0 || full_area.height == 0 {
        return;
    }
    let width_percentage = (full_area.width as usize * 74) / 100;
    let width = width_percentage
        .max(full_area.width.min(44) as usize)
        .min(full_area.width as usize) as u16;
    let height_percentage = (full_area.height as usize * 70) / 100;
    let height = height_percentage
        .max(full_area.height.min(14) as usize)
        .min(full_area.height as usize) as u16;
    let area = Rect::new(
        full_area.x + (full_area.width - width) / 2,
        full_area.y + (full_area.height - height) / 2,
        width,
        height,
    );
    frame.render_widget(Clear, area);
    let title = if loading {
        format!(
            "Switch chat model{}{} refreshing{}",
            glyphs::sep(),
            brand::spinner(tick),
            glyphs::ellipsis(),
        )
    } else {
        "Switch chat model".to_owned()
    };
    let block = widgets::modal_block(title);
    let inner = widgets::padded(block.inner(area));
    frame.render_widget(block, area);
    if inner.height < 4 || inner.width < 16 {
        return;
    }
    let [search_row, list_area, foot] = Layout::default()
        .direction(Direction::Vertical)
        .constraints([
            Constraint::Length(1),
            Constraint::Min(1),
            Constraint::Length(1),
        ])
        .areas(inner);

    let filtered = state.filtered(options);
    let count_label = format!("{}/{}", filtered.len(), options.len());
    let row_width = search_row.width as usize;
    let show_count = row_width > 2 + count_label.width();
    let query_budget = if show_count {
        row_width.saturating_sub(2 + count_label.width() + 1)
    } else {
        row_width.saturating_sub(2)
    };
    let (shown_query, shown_width) = tail_window(&state.query, query_budget);
    let mut search_spans = vec![
        Span::styled(glyphs::prompt_prefix(), theme::title()),
        Span::styled(shown_query.to_owned(), theme::text()),
    ];
    if show_count {
        let gap = row_width.saturating_sub(2 + shown_width + count_label.width());
        search_spans.push(Span::raw(" ".repeat(gap)));
        search_spans.push(Span::styled(count_label, theme::dim()));
    }
    frame.render_widget(Paragraph::new(Line::from(search_spans)), search_row);

    if filtered.is_empty() {
        let message = if options.is_empty() {
            format!("No chat models available{}Ctrl+R to refresh", glyphs::sep())
        } else {
            format!("No models match \"{}\"", state.query)
        };
        frame.render_widget(
            Paragraph::new(Line::from(Span::styled(message, theme::dim()))),
            list_area,
        );
    } else if list_area.height > 0 {
        let body = list_area.height as usize;
        let selected = state.selected.min(filtered.len() - 1);
        let offset = (selected + 1).saturating_sub(body);
        let lines: Vec<Line<'static>> = filtered
            .iter()
            .skip(offset)
            .take(body)
            .enumerate()
            .map(|(relative, option)| {
                row_line(
                    option,
                    list_area.width as usize,
                    offset + relative == selected,
                )
            })
            .collect();
        frame.render_widget(Paragraph::new(lines), list_area);
    }

    frame.render_widget(
        Paragraph::new(widgets::key_hints(&[
            ("Enter", "select"),
            (glyphs::arrow_up_down(), "move"),
            ("Ctrl+L", "load"),
            ("Ctrl+R", "refresh"),
            ("Esc", "cancel"),
        ])),
        foot,
    );

    let cursor_x = search_row
        .x
        .saturating_add(2 + shown_width as u16)
        .min(search_row.right().saturating_sub(1));
    frame.set_cursor_position((cursor_x, search_row.y));
}

fn row_line(option: &ChatModelOption, width: usize, is_selected: bool) -> Line<'static> {
    let (dot, dot_style) = match option.state.as_str() {
        "loaded" => (glyphs::dot_ok(), theme::title()),
        "loading" => (glyphs::dot_warn(), theme::warning()),
        _ => (glyphs::dot_empty(), theme::dim()),
    };
    let marker = if is_selected {
        glyphs::play_marker()
    } else {
        "  "
    };
    let badge_text = if option.is_current {
        format!(" {}", glyphs::check())
    } else {
        String::new()
    };
    let main_style = if is_selected {
        theme::selected()
    } else {
        theme::text()
    };
    let detail_style = if is_selected {
        theme::selected()
    } else {
        theme::dim()
    };
    let badge_style = if is_selected {
        theme::selected()
    } else {
        theme::badge()
    };

    let label = state_label(&option.state);
    let mut detail = match option.tok_s {
        Some(rate) => format!("{rate:.0} t/s{}{label}", glyphs::sep()),
        None => label.to_owned(),
    };
    if width >= 72 {
        if let Some(title) = &option.title {
            if !title.is_empty() {
                detail = format!("{detail}{}{title}", glyphs::sep());
            }
        }
    }

    let prefix_width = 4usize;
    let detail_width = detail.width();
    let mut show_detail = width >= 40;
    let mut available = width.saturating_sub(
        prefix_width + badge_text.width() + if show_detail { detail_width + 2 } else { 0 },
    );
    if show_detail && available < 8 {
        show_detail = false;
        available = width.saturating_sub(prefix_width + badge_text.width());
    }
    let id_shown = widgets::clip(&option.id, available);
    let used_left = prefix_width + id_shown.width() + badge_text.width();

    let mut spans = vec![
        Span::styled(marker.to_owned(), main_style),
        Span::styled(dot.to_owned(), dot_style),
        Span::raw(" "),
        Span::styled(id_shown, main_style),
    ];
    if option.is_current {
        spans.push(Span::styled(badge_text.to_owned(), badge_style));
    }
    if show_detail {
        let gap = width.saturating_sub(used_left + detail_width);
        if gap >= 1 {
            spans.push(Span::raw(" ".repeat(gap)));
            spans.push(Span::styled(
                widgets::clip(&detail, detail_width),
                detail_style,
            ));
        }
    }
    if is_selected {
        let used: usize = spans.iter().map(|span| span.width()).sum();
        if used < width {
            spans.push(Span::styled(" ".repeat(width - used), theme::selected()));
        }
    }
    Line::from(spans)
}

#[cfg(test)]
mod tests {
    use super::*;
    use ratatui::{backend::TestBackend, Terminal};

    fn option(
        id: &str,
        state: &str,
        title: Option<&str>,
        tok_s: Option<f64>,
        is_current: bool,
    ) -> ChatModelOption {
        ChatModelOption {
            id: id.to_owned(),
            state: state.to_owned(),
            title: title.map(str::to_owned),
            tok_s,
            is_current,
        }
    }

    fn sample_options() -> Vec<ChatModelOption> {
        vec![
            option(
                "qwen38-flash-next-plat",
                "loaded",
                Some("Qwen Flash Next"),
                Some(76.4),
                true,
            ),
            option(
                "gemma-4-26b-qat-mtp",
                "loading",
                Some("Gemma vision"),
                None,
                false,
            ),
            option("inkling-2-mini-128k", "unloaded", None, None, false),
        ]
    }

    fn ids(filtered: &[&ChatModelOption]) -> Vec<String> {
        filtered.iter().map(|option| option.id.clone()).collect()
    }

    fn render(
        width: u16,
        height: u16,
        state: &ChatModelPickerState,
        options: &[ChatModelOption],
        tick: u64,
        loading: bool,
    ) -> String {
        let mut terminal = Terminal::new(TestBackend::new(width, height)).unwrap();
        terminal
            .draw(|frame| draw(frame, frame.area(), state, options, tick, loading))
            .unwrap();
        crate::ui::golden::buffer_text(terminal.backend().buffer())
    }

    #[test]
    fn open_close_and_editing_update_state() {
        let mut state = ChatModelPickerState::default();
        assert!(!state.open);
        state.open_with("qw", true);
        assert!(state.open);
        assert_eq!(state.query, "qw");
        assert_eq!(state.selected, 0);
        assert!(state.return_to_composer);
        state.selected = 3;
        state.push_char('e');
        assert_eq!(state.query, "qwe");
        assert_eq!(state.selected, 0);
        state.selected = 2;
        state.pop_char();
        assert_eq!(state.query, "qw");
        assert_eq!(state.selected, 0);
        state.push_char('x');
        state.clear_query();
        assert_eq!(state.query, "");
        state.open_with("abc", false);
        state.close();
        assert!(!state.open);
        assert_eq!(state.query, "");
        assert_eq!(state.selected, 0);
        assert!(!state.return_to_composer);
    }

    #[test]
    fn empty_query_ranks_loaded_then_current_then_original() {
        let options = vec![
            option("alpha", "unloaded", None, None, false),
            option("beta", "unloaded", None, None, true),
            option("gamma", "loaded", None, None, false),
            option("delta", "loaded", None, None, true),
        ];
        let state = ChatModelPickerState::default();
        assert_eq!(
            ids(&state.filtered(&options)),
            vec!["delta", "gamma", "beta", "alpha"]
        );
        let mut state = ChatModelPickerState::default();
        state.open_with("   ", false);
        assert_eq!(
            ids(&state.filtered(&options)),
            vec!["delta", "gamma", "beta", "alpha"]
        );
    }

    #[test]
    fn substring_matching_is_case_insensitive_and_uses_title() {
        let options = sample_options();
        let mut state = ChatModelPickerState::default();
        state.open_with("QWEN", false);
        let matched = ids(&state.filtered(&options));
        assert_eq!(matched.len(), 1);
        assert_eq!(matched[0], "qwen38-flash-next-plat");

        let mut state = ChatModelPickerState::default();
        state.open_with("vision", false);
        assert_eq!(ids(&state.filtered(&options)), vec!["gemma-4-26b-qat-mtp"]);

        let mut state = ChatModelPickerState::default();
        state.open_with("FLASH", false);
        assert_eq!(
            ids(&state.filtered(&options)),
            vec!["qwen38-flash-next-plat"]
        );
    }

    #[test]
    fn fuzzy_match_ranks_below_exact_prefix_and_substring() {
        let options = vec![
            option("qwen-flash", "loaded", None, None, true),
            option("aqwfzz", "unloaded", None, None, false),
            option("qwf-pro", "unloaded", None, None, false),
            option("qwf", "unloaded", None, None, false),
            option("gemma", "loaded", None, None, false),
        ];
        let mut state = ChatModelPickerState::default();
        state.open_with("qwf", false);
        assert_eq!(
            ids(&state.filtered(&options)),
            vec!["qwf", "qwf-pro", "aqwfzz", "qwen-flash"]
        );
    }

    #[test]
    fn move_selection_wraps_and_clamp_bounds_selection() {
        let mut state = ChatModelPickerState::default();
        state.move_selection(-1, 3);
        assert_eq!(state.selected, 2);
        state.move_selection(1, 3);
        assert_eq!(state.selected, 0);
        state.move_selection(5, 3);
        assert_eq!(state.selected, 2);
        state.move_selection(-4, 3);
        assert_eq!(state.selected, 1);
        state.move_selection(1, 0);
        assert_eq!(state.selected, 0);
        state.selected = 10;
        state.clamp(3);
        assert_eq!(state.selected, 2);
        state.selected = 10;
        state.clamp(0);
        assert_eq!(state.selected, 0);
    }

    #[test]
    fn selected_model_id_clamps_and_handles_no_match() {
        let options = sample_options();
        let mut state = ChatModelPickerState::default();
        state.open_with("", false);
        state.selected = 99;
        assert_eq!(
            state.selected_model_id(&options),
            Some("inkling-2-mini-128k".to_owned())
        );
        state.open_with("qwen", false);
        state.selected = 99;
        assert_eq!(
            state.selected_model_id(&options),
            Some("qwen38-flash-next-plat".to_owned())
        );
        state.open_with("zzz", false);
        assert_eq!(state.selected_model_id(&options), None);
        assert_eq!(state.selected_model_id(&[]), None);
    }

    #[test]
    fn wide_render_shows_dots_badge_query_details_and_hints() {
        let options = sample_options();
        let mut state = ChatModelPickerState::default();
        state.open_with("", false);
        let text = render(120, 30, &state, &options, 0, false);
        assert!(text.contains("Switch chat model"), "{text}");
        assert!(text.contains("3/3"), "{text}");
        assert!(text.contains("●"), "{text}");
        assert!(text.contains("◐"), "{text}");
        assert!(text.contains("○"), "{text}");
        assert!(text.contains("qwen38-flash-next-plat"), "{text}");
        assert!(text.contains("✓"), "{text}");
        assert!(text.contains("76 t/s · loaded"), "{text}");
        assert!(text.contains("loading"), "{text}");
        assert!(text.contains("loads on send"), "{text}");
        assert!(text.contains("Enter"), "{text}");
        assert!(text.contains("select"), "{text}");
        assert!(text.contains("Ctrl+R"), "{text}");

        let mut state = ChatModelPickerState::default();
        state.open_with("qwen", false);
        let text = render(120, 30, &state, &options, 0, false);
        assert!(text.contains("› qwen"), "{text}");
        assert!(text.contains("1/3"), "{text}");
    }

    #[test]
    fn narrow_render_shows_spinner_and_empty_states() {
        let options = sample_options();
        let mut state = ChatModelPickerState::default();
        state.open_with("zzz", false);
        let text = render(40, 12, &state, &options, 1, true);
        assert!(text.contains("⠙ refreshing…"), "{text}");
        assert!(text.contains("No models match \"zzz\""), "{text}");

        let mut state = ChatModelPickerState::default();
        state.open_with("", false);
        let text = render(40, 12, &state, &options, 0, false);
        assert!(text.contains("›"), "{text}");
        assert!(text.contains("qwen38"), "{text}");

        let text = render(40, 12, &state, &[], 0, false);
        assert!(text.contains("No chat models available"), "{text}");
    }

    #[test]
    fn tiny_render_does_not_panic() {
        let options = sample_options();
        let mut state = ChatModelPickerState::default();
        state.open_with("qwen", false);
        let text = render(16, 6, &state, &options, 0, false);
        assert_eq!(text.lines().count(), 6);
        let text = render(16, 6, &state, &[], 2, true);
        assert_eq!(text.lines().count(), 6);
    }

    #[test]
    fn scrolling_keeps_selection_visible() {
        let options: Vec<ChatModelOption> = (0..30)
            .map(|index| option(&format!("model-{index:02}"), "unloaded", None, None, false))
            .collect();
        let mut state = ChatModelPickerState::default();
        state.open_with("", false);
        let text = render(120, 30, &state, &options, 0, false);
        assert!(text.contains("model-00"), "{text}");
        state.selected = 29;
        let text = render(120, 30, &state, &options, 0, false);
        assert!(text.contains("model-29"), "{text}");
        assert!(!text.contains("model-00"), "{text}");
    }
}
