//! Construct theme: a black terminal lit by green phosphor, with digital rain
//! filling empty space. One accent per lane still holds (language = phosphor,
//! media = mineral cyan, decisions = amber). See `docs/tui-design-language.md`.
//! Accents mark location, never runtime state; state always carries a text
//! label as well. Rain is decoration only and never carries information.
//!
//! On 16-color terminals such as the Linux text console (`TERM=linux`) or when
//! `NO_COLOR` is set, every token falls back cleanly inside this module so
//! views never choose raw colours of their own.

use std::cell::Cell;
use std::sync::atomic::{AtomicU8, Ordering};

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

/// Terminal colour capability tier.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[repr(u8)]
pub enum ColorMode {
    TrueColor = 0,
    Ansi16 = 1,
    NoColor = 2,
}

impl ColorMode {
    fn from_u8(v: u8) -> Self {
        match v {
            1 => Self::Ansi16,
            2 => Self::NoColor,
            _ => Self::TrueColor,
        }
    }
}

static GLOBAL_COLOR_MODE: AtomicU8 = AtomicU8::new(ColorMode::TrueColor as u8);

thread_local! {
    static THREAD_COLOR_MODE: Cell<Option<ColorMode>> = const { Cell::new(None) };
}

pub fn set_color_mode(mode: ColorMode) {
    GLOBAL_COLOR_MODE.store(mode as u8, Ordering::Relaxed);
}

pub fn color_mode() -> ColorMode {
    THREAD_COLOR_MODE
        .with(Cell::get)
        .unwrap_or_else(|| ColorMode::from_u8(GLOBAL_COLOR_MODE.load(Ordering::Relaxed)))
}

/// Run `f` on the current thread with `mode` active (safe for parallel tests).
pub fn with_color_mode<T>(mode: ColorMode, f: impl FnOnce() -> T) -> T {
    struct Guard(Option<ColorMode>);
    impl Drop for Guard {
        fn drop(&mut self) {
            THREAD_COLOR_MODE.with(|slot| slot.set(self.0));
        }
    }
    let prev = THREAD_COLOR_MODE.with(|slot| slot.replace(Some(mode)));
    let _guard = Guard(prev);
    f()
}

struct Palette {
    bg: Color,
    text: Color,
    dim: Color,
    phosphor: Color,
    cyan: Color,
    amber: Color,
    red: Color,
    selection_bg: Color,
    selection_fg: Color,
    rain: [Color; 5],
}

const TRUECOLOR: Palette = Palette {
    bg: BG,
    text: TEXT,
    dim: DIM,
    phosphor: PHOSPHOR,
    cyan: CYAN,
    amber: AMBER,
    red: RED,
    selection_bg: SELECTION_BG,
    selection_fg: SELECTION_FG,
    rain: RAIN,
};

const ANSI16: Palette = Palette {
    bg: Color::Black,
    text: Color::White,
    dim: Color::DarkGray,
    phosphor: Color::LightGreen,
    cyan: Color::Cyan,
    amber: Color::Yellow,
    red: Color::LightRed,
    selection_bg: Color::Green,
    selection_fg: Color::Black,
    rain: [
        Color::White,
        Color::LightGreen,
        Color::Green,
        Color::Green,
        Color::DarkGray,
    ],
};

fn palette() -> &'static Palette {
    match color_mode() {
        ColorMode::Ansi16 => &ANSI16,
        ColorMode::TrueColor | ColorMode::NoColor => &TRUECOLOR,
    }
}

fn no_color() -> bool {
    color_mode() == ColorMode::NoColor
}

/// Fills the frame so the palette does not depend on the terminal theme.
pub fn surface() -> Style {
    if no_color() {
        return Style::default();
    }
    let p = palette();
    Style::default().fg(p.text).bg(p.bg)
}

/// Default body text.
pub fn text() -> Style {
    if no_color() {
        return Style::default();
    }
    Style::default().fg(palette().text)
}

/// Secondary text.
pub fn dim() -> Style {
    if no_color() {
        return Style::default().add_modifier(Modifier::DIM);
    }
    Style::default().fg(palette().dim)
}

/// Titles and emphasized labels.
pub fn title() -> Style {
    if no_color() {
        return Style::default().add_modifier(Modifier::BOLD);
    }
    Style::default()
        .fg(palette().phosphor)
        .add_modifier(Modifier::BOLD)
}

/// Unfocused block borders.
pub fn border() -> Style {
    dim()
}

/// Focused block borders.
pub fn border_focused() -> Style {
    if no_color() {
        return Style::default().add_modifier(Modifier::BOLD);
    }
    Style::default().fg(palette().phosphor)
}

/// Selected row.
pub fn selected() -> Style {
    if no_color() {
        return Style::default().add_modifier(Modifier::REVERSED | Modifier::BOLD);
    }
    let p = palette();
    Style::default()
        .bg(p.selection_bg)
        .fg(p.selection_fg)
        .add_modifier(Modifier::BOLD)
}

/// Inverted badge: brand mark, footer bar, focused input fields.
pub fn badge() -> Style {
    if no_color() {
        return Style::default().add_modifier(Modifier::REVERSED | Modifier::BOLD);
    }
    let p = palette();
    Style::default()
        .fg(p.bg)
        .bg(p.phosphor)
        .add_modifier(Modifier::BOLD)
}

/// One cell of digital rain: `0` is the falling head, higher is fainter.
pub fn rain(intensity: usize) -> Style {
    if no_color() {
        return if intensity == 0 {
            Style::default().add_modifier(Modifier::BOLD)
        } else {
            Style::default().add_modifier(Modifier::DIM)
        };
    }
    let p = palette();
    let style = Style::default().fg(p.rain[intensity.min(p.rain.len() - 1)]);
    if intensity == 0 {
        style.add_modifier(Modifier::BOLD)
    } else {
        style
    }
}

/// A confirmation waiting for its second key press: an amber badge.
pub fn armed() -> Style {
    if no_color() {
        return Style::default().add_modifier(Modifier::REVERSED | Modifier::BOLD);
    }
    let p = palette();
    Style::default()
        .fg(p.bg)
        .bg(p.amber)
        .add_modifier(Modifier::BOLD)
}

/// Warnings.
pub fn warning() -> Style {
    if no_color() {
        return Style::default().add_modifier(Modifier::BOLD);
    }
    Style::default().fg(palette().amber)
}

/// Errors.
pub fn error() -> Style {
    if no_color() {
        return Style::default().add_modifier(Modifier::BOLD | Modifier::UNDERLINED);
    }
    Style::default().fg(palette().red)
}

/// Accent values.
pub fn accent() -> Style {
    warning()
}

/// Lane signature for the language lane.
pub fn lane_language() -> Style {
    if no_color() {
        return Style::default();
    }
    Style::default().fg(palette().phosphor)
}

/// Lane signature for the media lane.
pub fn lane_media() -> Style {
    if no_color() {
        return Style::default();
    }
    Style::default().fg(palette().cyan)
}

/// Lane signature for the decisions lane.
pub fn lane_decisions() -> Style {
    if no_color() {
        return Style::default();
    }
    Style::default().fg(palette().amber)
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
        if no_color() {
            return match self {
                Self::Ok => Style::default(),
                Self::Warn => Style::default().add_modifier(Modifier::BOLD),
                Self::Critical => {
                    Style::default().add_modifier(Modifier::BOLD | Modifier::UNDERLINED)
                }
            };
        }
        let p = palette();
        Style::default().fg(match self {
            Self::Ok => p.phosphor,
            Self::Warn => p.amber,
            Self::Critical => p.red,
        })
    }
}

/// A finished, healthy state such as `Done`.
pub fn good() -> Style {
    if no_color() {
        return Style::default().add_modifier(Modifier::BOLD);
    }
    Style::default().fg(palette().phosphor)
}

/// Reasoning text: secondary colour, italic so it reads as an aside.
pub fn thinking() -> Style {
    dim().add_modifier(Modifier::ITALIC)
}

/// Inline code in chat content.
pub fn code_inline() -> Style {
    if no_color() {
        return Style::default().add_modifier(Modifier::BOLD);
    }
    Style::default().fg(palette().cyan)
}

/// Code fence chrome: the corner tags and gutter bar.
pub fn code_fence() -> Style {
    dim()
}

/// The selected model, shown as a highlighted pill in the chat settings bar.
pub fn model_pill() -> Style {
    if no_color() {
        return Style::default().add_modifier(Modifier::REVERSED | Modifier::BOLD);
    }
    let p = palette();
    let fg = match color_mode() {
        ColorMode::Ansi16 => p.selection_fg,
        _ => p.phosphor,
    };
    Style::default()
        .bg(p.selection_bg)
        .fg(fg)
        .add_modifier(Modifier::BOLD)
}

/// Composer mode pill while composing a message.
pub fn mode_compose() -> Style {
    badge()
}

/// Composer mode pill while navigating (no text entry).
pub fn mode_nav() -> Style {
    armed()
}

/// Chat speaker labels.
pub fn speaker_user() -> Style {
    warning().add_modifier(Modifier::BOLD)
}

pub fn speaker_assistant() -> Style {
    title()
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
        assert!(
            contrast(DIM, BG) >= 4.5,
            "thinking/code_fence contrast too low"
        );
        assert!(contrast(CYAN, BG) >= 4.5, "code_inline contrast too low");
        assert!(contrast(PHOSPHOR, SELECTION_BG) >= 4.5);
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

    #[test]
    fn ansi16_and_nocolor_modes_emit_no_rgb_colors() {
        with_color_mode(ColorMode::Ansi16, || {
            for style in [
                surface(),
                text(),
                dim(),
                title(),
                selected(),
                badge(),
                armed(),
                warning(),
                error(),
                rain(0),
                rain(4),
                Level::Ok.fill(),
                Level::Warn.fill(),
                Level::Critical.fill(),
            ] {
                assert!(!matches!(style.fg, Some(Color::Rgb(..))), "{style:?}");
                assert!(!matches!(style.bg, Some(Color::Rgb(..))), "{style:?}");
            }
        });
        with_color_mode(ColorMode::NoColor, || {
            assert_eq!(surface().fg, None);
            assert_eq!(surface().bg, None);
            assert_eq!(title().fg, None);
            assert!(selected().add_modifier.contains(Modifier::REVERSED));
        });
    }
}
