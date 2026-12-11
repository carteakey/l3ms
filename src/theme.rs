//! Construct theme: a black terminal lit by green phosphor, with digital rain
//! filling empty space. One accent per lane still holds (language = phosphor,
//! media = mineral cyan, decisions = amber). See `docs/tui-design-language.md`.
//! Accents mark location, never runtime state; state always carries a text
//! label as well. Rain is decoration only and never carries information.

use ratatui::style::{Color, Modifier, Style};

/// Base surface.
pub const BG: Color = Color::Rgb(0x02, 0x0A, 0x04);
/// Primary text: pale phosphor.
pub const TEXT: Color = Color::Rgb(0xC6, 0xF7, 0xD0);
/// Secondary text and unfocused borders; stays at 4.5:1 on `BG`.
pub const DIM: Color = Color::Rgb(0x3E, 0x8E, 0x4E);
/// Construct green: focus, selection and the language lane.
pub const PHOSPHOR: Color = Color::Rgb(0x00, 0xFF, 0x41);
/// Mineral cyan: the media lane.
pub const CYAN: Color = Color::Rgb(0x58, 0xC4, 0xD0);
/// Amber: the decisions lane, warnings and status values.
pub const AMBER: Color = Color::Rgb(0xE8, 0xB0, 0x48);
/// Errors and destructive state.
pub const RED: Color = Color::Rgb(0xF0, 0x70, 0x64);
/// Selected-row background.
pub const SELECTION_BG: Color = Color::Rgb(0x0B, 0x3D, 0x1A);
/// Selected-row text.
pub const SELECTION_FG: Color = Color::Rgb(0xE8, 0xFF, 0xEE);
/// Digital rain, from the bright falling head down to the faded tail. Pure
/// decoration, so it is exempt from the contrast rule.
pub const RAIN: [Color; 5] = [
    Color::Rgb(0xD8, 0xFF, 0xE2),
    Color::Rgb(0x00, 0xFF, 0x41),
    Color::Rgb(0x0F, 0xB8, 0x3C),
    Color::Rgb(0x0A, 0x6E, 0x28),
    Color::Rgb(0x06, 0x3A, 0x16),
];

/// Fills the frame so the palette does not depend on the terminal theme.
pub fn surface() -> Style {
    Style::default().fg(TEXT).bg(BG)
}

/// Default body text.
pub fn text() -> Style {
    Style::default().fg(TEXT)
}

/// Secondary text.
pub fn dim() -> Style {
    Style::default().fg(DIM)
}

/// Titles and emphasized labels.
pub fn title() -> Style {
    Style::default().fg(PHOSPHOR).add_modifier(Modifier::BOLD)
}

/// Unfocused block borders.
pub fn border() -> Style {
    Style::default().fg(DIM)
}

/// Focused block borders.
pub fn border_focused() -> Style {
    Style::default().fg(PHOSPHOR)
}

/// Selected row.
pub fn selected() -> Style {
    Style::default()
        .bg(SELECTION_BG)
        .fg(SELECTION_FG)
        .add_modifier(Modifier::BOLD)
}

/// Inverted badge: brand mark, footer bar, focused input fields.
pub fn badge() -> Style {
    Style::default()
        .fg(BG)
        .bg(PHOSPHOR)
        .add_modifier(Modifier::BOLD)
}

/// One cell of digital rain: `0` is the falling head, higher is fainter.
pub fn rain(intensity: usize) -> Style {
    let style = Style::default().fg(RAIN[intensity.min(RAIN.len() - 1)]);
    if intensity == 0 {
        style.add_modifier(Modifier::BOLD)
    } else {
        style
    }
}

/// A confirmation waiting for its second key press: an amber badge.
pub fn armed() -> Style {
    Style::default()
        .fg(BG)
        .bg(AMBER)
        .add_modifier(Modifier::BOLD)
}

/// Warnings.
pub fn warning() -> Style {
    Style::default().fg(AMBER)
}

/// Errors.
pub fn error() -> Style {
    Style::default().fg(RED)
}

/// Accent values.
pub fn accent() -> Style {
    Style::default().fg(AMBER)
}

/// Lane signature for the language lane.
pub fn lane_language() -> Style {
    Style::default().fg(PHOSPHOR)
}

/// Lane signature for the media lane.
pub fn lane_media() -> Style {
    Style::default().fg(CYAN)
}

/// Lane signature for the decisions lane.
pub fn lane_decisions() -> Style {
    Style::default().fg(AMBER)
}

/// Severity of a reading. Views pick a level; the theme owns its colours.
/// Every level is also shown as text, never by colour alone.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Level {
    Ok,
    Warn,
    Critical,
}

impl Level {
    /// Text style for a value at this level.
    pub fn style(self) -> Style {
        match self {
            Self::Ok => text(),
            Self::Warn => warning(),
            Self::Critical => error(),
        }
    }

    /// Fill style for meters, bars and sparklines at this level.
    pub fn fill(self) -> Style {
        Style::default().fg(match self {
            Self::Ok => PHOSPHOR,
            Self::Warn => AMBER,
            Self::Critical => RED,
        })
    }
}

/// A finished, healthy state such as `Done`.
pub fn good() -> Style {
    Style::default().fg(PHOSPHOR)
}

/// Reasoning text: secondary colour, italic so it reads as an aside.
pub fn thinking() -> Style {
    Style::default().fg(DIM).add_modifier(Modifier::ITALIC)
}

/// Inline code in chat content.
pub fn code_inline() -> Style {
    Style::default().fg(CYAN)
}

/// Code fence chrome: the corner tags and gutter bar.
pub fn code_fence() -> Style {
    Style::default().fg(DIM)
}

/// The selected model, shown as a highlighted pill in the chat settings bar.
pub fn model_pill() -> Style {
    Style::default()
        .bg(SELECTION_BG)
        .fg(PHOSPHOR)
        .add_modifier(Modifier::BOLD)
}

/// Composer mode pill while composing a message.
pub fn mode_compose() -> Style {
    badge()
}

/// Composer mode pill while navigating (no text entry).
pub fn mode_nav() -> Style {
    Style::default()
        .fg(BG)
        .bg(AMBER)
        .add_modifier(Modifier::BOLD)
}

/// Chat speaker labels.
pub fn speaker_user() -> Style {
    Style::default().fg(AMBER).add_modifier(Modifier::BOLD)
}

pub fn speaker_assistant() -> Style {
    Style::default().fg(PHOSPHOR).add_modifier(Modifier::BOLD)
}

/// Bordered block with themed surface, border and title.
pub fn block<'a>() -> ratatui::widgets::Block<'a> {
    ratatui::widgets::Block::default()
        .style(surface())
        .border_style(border())
        .title_style(title())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn channel(value: u8) -> f64 {
        let v = f64::from(value) / 255.0;
        if v <= 0.03928 {
            v / 12.92
        } else {
            ((v + 0.055) / 1.055).powf(2.4)
        }
    }

    fn luminance(color: Color) -> f64 {
        let Color::Rgb(r, g, b) = color else {
            panic!("theme colors are RGB")
        };
        0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
    }

    fn contrast(a: Color, b: Color) -> f64 {
        let (hi, lo) = (
            luminance(a).max(luminance(b)),
            luminance(a).min(luminance(b)),
        );
        (hi + 0.05) / (lo + 0.05)
    }

    #[test]
    fn text_and_accents_meet_four_point_five_to_one_on_the_surface() {
        for (name, color) in [
            ("text", TEXT),
            ("dim", DIM),
            ("phosphor", PHOSPHOR),
            ("cyan", CYAN),
            ("amber", AMBER),
            ("red", RED),
        ] {
            assert!(contrast(color, BG) >= 4.5, "{name} contrast too low");
        }
    }

    #[test]
    fn chat_semantic_styles_meet_contrast() {
        // thinking() and code_fence() are DIM on BG; code_inline() is CYAN on BG.
        assert!(
            contrast(DIM, BG) >= 4.5,
            "thinking/code_fence contrast too low"
        );
        assert!(contrast(CYAN, BG) >= 4.5, "code_inline contrast too low");
        // model_pill(): PHOSPHOR on SELECTION_BG.
        assert!(contrast(PHOSPHOR, SELECTION_BG) >= 4.5);
        // mode_compose(): BG on PHOSPHOR. mode_nav(): BG on AMBER.
        assert!(contrast(BG, PHOSPHOR) >= 4.5);
        assert!(contrast(BG, AMBER) >= 4.5);
        assert_eq!(thinking().fg, Some(DIM));
        assert_eq!(code_inline().fg, Some(CYAN));
        assert_eq!(code_fence().fg, Some(DIM));
        assert_eq!(model_pill().fg, Some(PHOSPHOR));
        assert_eq!(model_pill().bg, Some(SELECTION_BG));
        assert_eq!(mode_compose().fg, Some(BG));
        assert_eq!(mode_compose().bg, Some(PHOSPHOR));
        assert_eq!(mode_nav().fg, Some(BG));
        assert_eq!(mode_nav().bg, Some(AMBER));
    }

    #[test]
    fn selection_and_badge_text_are_readable() {
        assert!(contrast(SELECTION_FG, SELECTION_BG) >= 4.5);
        assert!(contrast(BG, PHOSPHOR) >= 4.5);
        assert!(contrast(PHOSPHOR, SELECTION_BG) >= 4.5);
        assert!(contrast(BG, AMBER) >= 4.5);
    }
}
