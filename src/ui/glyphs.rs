//! Terminal capability detection and Unicode / pure-ASCII glyph tables.
//!
//! Modern terminals render the full Construct Unicode kit (rounded borders,
//! eighth-block sparklines, braille spinners, katakana rain). Limited consoles
//! such as the Linux virtual terminal (`TERM=linux` in headless mode), `vt*`,
//! or explicit `--ascii` / `L3MS_ASCII=1` / `L3MS_GLYPHS=ascii` switch to
//! 7-bit printable ASCII so nothing turns into tofu boxes or garbled glyphs.

use std::cell::Cell;
use std::sync::atomic::{AtomicBool, Ordering};

use ratatui::symbols::border;

use crate::theme::{self, ColorMode};

static GLOBAL_ASCII: AtomicBool = AtomicBool::new(false);

thread_local! {
    static THREAD_ASCII: Cell<Option<bool>> = const { Cell::new(None) };
}

/// Detected terminal rendering capabilities.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct TerminalCaps {
    pub ascii: bool,
    pub color: ColorMode,
}

/// Pure 7-bit ASCII box borders for tiles and modals.
pub const ASCII_BORDER: border::Set = border::Set {
    top_left: "+",
    top_right: "+",
    bottom_left: "+",
    bottom_right: "+",
    vertical_left: "|",
    vertical_right: "|",
    horizontal_top: "-",
    horizontal_bottom: "-",
};

/// Detect glyph and color capabilities from terminal environment variables.
pub fn detect_caps(
    term: Option<&str>,
    colorterm: Option<&str>,
    no_color: bool,
    force_ascii: bool,
    env_ascii: Option<&str>,
    env_glyphs: Option<&str>,
    env_color: Option<&str>,
) -> TerminalCaps {
    let term_lower = term.unwrap_or_default().trim().to_ascii_lowercase();
    let colorterm_lower = colorterm.unwrap_or_default().trim().to_ascii_lowercase();
    let is_limited_term = matches!(term_lower.as_str(), "linux" | "dumb" | "cons25" | "ansi")
        || term_lower.starts_with("vt");

    let glyphs_override = env_glyphs
        .map(|v| v.trim().to_ascii_lowercase())
        .filter(|v| !v.is_empty());
    let ascii_env = env_ascii.is_some_and(|v| {
        matches!(
            v.trim().to_ascii_lowercase().as_str(),
            "1" | "true" | "yes" | "on"
        )
    });

    let ascii = if force_ascii || ascii_env {
        true
    } else if let Some(ref mode) = glyphs_override {
        match mode.as_str() {
            "ascii" | "plain" | "legacy" | "console" => true,
            "unicode" | "utf8" | "utf-8" | "rich" => false,
            _ => is_limited_term,
        }
    } else {
        is_limited_term
    };

    let color_override = env_color
        .map(|v| v.trim().to_ascii_lowercase())
        .filter(|v| !v.is_empty());
    let ansi_colorterm = matches!(colorterm_lower.as_str(), "16" | "ansi" | "ansi16");
    let truecolor_colorterm = matches!(colorterm_lower.as_str(), "truecolor" | "24bit");
    let color = if no_color {
        ColorMode::NoColor
    } else if let Some(ref mode) = color_override {
        match mode.as_str() {
            "none" | "off" | "mono" | "nocolor" => ColorMode::NoColor,
            "16" | "ansi" | "ansi16" | "basic" => ColorMode::Ansi16,
            "truecolor" | "24bit" | "rgb" => ColorMode::TrueColor,
            _ if is_limited_term => ColorMode::Ansi16,
            _ => ColorMode::TrueColor,
        }
    } else if !is_limited_term
        && term_lower != "xterm"
        && !ansi_colorterm
        && (truecolor_colorterm || !term_lower.is_empty())
    {
        // Do not drop a modern SSH session to 16 colours merely because the
        // terminal did not forward COLORTERM. Limited VTs and explicit
        // L3MS_COLOR=ansi16 still take the conservative path below.
        ColorMode::TrueColor
    } else {
        ColorMode::Ansi16
    };

    TerminalCaps { ascii, color }
}

/// Read the live process environment and configure global ASCII + color modes.
pub fn init_from_env(force_ascii: bool) -> TerminalCaps {
    let term = std::env::var("TERM").ok();
    let colorterm = std::env::var("COLORTERM").ok();
    let no_color = std::env::var_os("NO_COLOR").is_some();
    let env_ascii = std::env::var("L3MS_ASCII").ok();
    let env_glyphs = std::env::var("L3MS_GLYPHS").ok();
    let env_color = std::env::var("L3MS_COLOR").ok();

    let caps = detect_caps(
        term.as_deref(),
        colorterm.as_deref(),
        no_color,
        force_ascii,
        env_ascii.as_deref(),
        env_glyphs.as_deref(),
        env_color.as_deref(),
    );
    GLOBAL_ASCII.store(caps.ascii, Ordering::Relaxed);
    theme::set_color_mode(caps.color);
    caps
}

/// Whether the current render pass uses pure 7-bit ASCII glyphs.
pub fn is_ascii() -> bool {
    THREAD_ASCII
        .with(Cell::get)
        .unwrap_or_else(|| GLOBAL_ASCII.load(Ordering::Relaxed))
}

/// Run `f` on the current thread with ASCII mode forced on or off.
/// Safe for parallel tests without mutating global state.
pub fn with_ascii_mode<T>(ascii: bool, f: impl FnOnce() -> T) -> T {
    struct Guard(Option<bool>);
    impl Drop for Guard {
        fn drop(&mut self) {
            THREAD_ASCII.with(|slot| slot.set(self.0));
        }
    }
    let prev = THREAD_ASCII.with(|slot| slot.replace(Some(ascii)));
    let _guard = Guard(prev);
    f()
}

pub fn border_set() -> border::Set {
    if is_ascii() {
        ASCII_BORDER
    } else {
        border::ROUNDED
    }
}

pub fn rule_str() -> &'static str {
    if is_ascii() {
        "-"
    } else {
        "─"
    }
}

pub fn meter_filled() -> &'static str {
    if is_ascii() {
        "="
    } else {
        "━"
    }
}

pub fn meter_empty() -> &'static str {
    if is_ascii() {
        "-"
    } else {
        "─"
    }
}

pub fn bar_filled() -> &'static str {
    if is_ascii() {
        "#"
    } else {
        "█"
    }
}

pub fn bar_empty() -> &'static str {
    if is_ascii() {
        "."
    } else {
        "░"
    }
}

/// Lower-half block capping a history-graph column; ASCII mode falls back to `-`.
pub fn graph_half() -> &'static str {
    if is_ascii() {
        "-"
    } else {
        "▄"
    }
}

pub fn spark_chars() -> [char; 8] {
    if is_ascii() {
        ['.', '_', '-', '=', '+', '*', '#', '@']
    } else {
        ['▁', '▂', '▃', '▄', '▅', '▆', '▇', '█']
    }
}

pub fn dot_ok() -> &'static str {
    if is_ascii() {
        "*"
    } else {
        "●"
    }
}

pub fn dot_warn() -> &'static str {
    if is_ascii() {
        "!"
    } else {
        "◐"
    }
}

pub fn dot_crit() -> &'static str {
    if is_ascii() {
        "x"
    } else {
        "✕"
    }
}

pub fn dot_empty() -> &'static str {
    if is_ascii() {
        "o"
    } else {
        "○"
    }
}

pub fn dot_dim() -> &'static str {
    if is_ascii() {
        "-"
    } else {
        "·"
    }
}

pub fn check() -> &'static str {
    if is_ascii() {
        "+"
    } else {
        "✓"
    }
}

pub fn cross() -> &'static str {
    if is_ascii() {
        "x"
    } else {
        "✗"
    }
}

pub fn sep() -> &'static str {
    if is_ascii() {
        " | "
    } else {
        " · "
    }
}

pub fn dash() -> &'static str {
    if is_ascii() {
        "-"
    } else {
        "–"
    }
}

pub fn em_dash() -> &'static str {
    if is_ascii() {
        "-"
    } else {
        "—"
    }
}

pub fn ellipsis() -> &'static str {
    if is_ascii() {
        "..."
    } else {
        "…"
    }
}

pub fn deg_c() -> &'static str {
    if is_ascii() {
        "C"
    } else {
        "°C"
    }
}

pub fn times() -> &'static str {
    if is_ascii() {
        "x"
    } else {
        "×"
    }
}

pub fn crumb() -> &'static str {
    if is_ascii() {
        " > "
    } else {
        " › "
    }
}

pub fn prompt_prefix() -> &'static str {
    if is_ascii() {
        "> "
    } else {
        "› "
    }
}

pub fn pipe() -> &'static str {
    if is_ascii() {
        " |"
    } else {
        " │"
    }
}

pub fn fold_closed() -> &'static str {
    if is_ascii() {
        ">"
    } else {
        "▸"
    }
}

pub fn fold_open() -> &'static str {
    if is_ascii() {
        "v"
    } else {
        "▾"
    }
}

pub fn cursor_bar() -> &'static str {
    if is_ascii() {
        "_"
    } else {
        "▏"
    }
}

pub fn arrow_up() -> &'static str {
    if is_ascii() {
        "^"
    } else {
        "↑"
    }
}

pub fn arrow_up_down() -> &'static str {
    if is_ascii() {
        "up/dn"
    } else {
        "↑/↓"
    }
}

pub fn play_marker() -> &'static str {
    if is_ascii() {
        "> "
    } else {
        "▶ "
    }
}

pub fn bullet() -> &'static str {
    if is_ascii() {
        "- "
    } else {
        "• "
    }
}

pub fn fence_top() -> &'static str {
    if is_ascii() {
        "+"
    } else {
        "┌"
    }
}

pub fn fence_mid() -> &'static str {
    if is_ascii() {
        "| "
    } else {
        "│ "
    }
}

pub fn fence_bot() -> &'static str {
    if is_ascii() {
        "+"
    } else {
        "└"
    }
}

/// Replace one non-ASCII buffer cell with one printable ASCII cell.
///
/// This is deliberately a cell-boundary operation, not a string-wide
/// transliteration: expanding a glyph to several characters would shift every
/// later cell in the frame. Unknown scripts become `?`, while the Construct
/// punctuation and block glyphs get useful ASCII equivalents.
fn ascii_cell(symbol: &str) -> String {
    if symbol.is_ascii() {
        return symbol.to_owned();
    }
    let Some(character) = symbol.chars().next() else {
        return "?".to_owned();
    };
    let mapped = match character {
        '─' | '━' | '‐' | '‑' | '‒' | '–' | '—' | '−' => '-',
        '│' | '┃' | '¦' => '|',
        '╭' | '╮' | '╰' | '╯' | '┌' | '┐' | '└' | '┘' | '├' | '┤' | '┬' | '┴' | '┼' | '╻' | '╸'
        | '╹' | '┏' | '┓' | '┗' | '┛' | '┳' | '┫' => '+',
        '█' | '▓' | '▒' | '▄' | '▅' | '▆' | '▇' => '#',
        '░' | '▁' | '▂' | '▃' => '.',
        '▉' | '▊' | '▋' | '▌' | '▍' | '▎' | '▏' => '=',
        '●' | '◉' | '•' => '*',
        '○' | '◌' => 'o',
        '◐' | '◑' => '!',
        '✕' | '✗' | '×' => 'x',
        '✓' | '✔' => '+',
        '…' | '·' | '‧' => '.',
        '↑' => '^',
        '↓' | '⇩' => 'v',
        '←' => '<',
        '→' | '›' | '»' | '▸' | '▶' | '▷' => '>',
        '⟳' => 'R',
        '⚙' => 'g',
        '°' => ' ',
        '“' | '”' => '"',
        '‘' | '’' => '"',
        _ if character.is_ascii() => character,
        _ => '?',
    };
    mapped.to_string()
}

fn sanitize_buffer(buffer: &mut ratatui::buffer::Buffer) {
    for cell in &mut buffer.content {
        if !cell.symbol().is_ascii() {
            let replacement = ascii_cell(cell.symbol());
            cell.set_symbol(&replacement);
        }
    }
}

/// Enforce the ASCII contract for the complete frame, including status text,
/// help modals, user content, and widgets that predate the glyph table.
pub fn sanitize_frame(frame: &mut ratatui::Frame) {
    if is_ascii() {
        sanitize_buffer(frame.buffer_mut());
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn linux_vt_and_vt100_auto_enable_ascii_and_ansi16() {
        let vt = detect_caps(Some("linux"), None, false, false, None, None, None);
        assert!(vt.ascii);
        assert_eq!(vt.color, ColorMode::Ansi16);

        let vt100 = detect_caps(Some("vt220"), None, false, false, None, None, None);
        assert!(vt100.ascii);
        assert_eq!(vt100.color, ColorMode::Ansi16);
    }

    #[test]
    fn modern_ssh_terminal_stays_unicode_and_truecolor() {
        let xterm = detect_caps(
            Some("xterm-256color"),
            Some("truecolor"),
            false,
            false,
            None,
            None,
            None,
        );
        assert!(!xterm.ascii);
        assert_eq!(xterm.color, ColorMode::TrueColor);
    }

    #[test]
    fn cli_flag_and_env_overrides_win() {
        let forced = detect_caps(
            Some("xterm-256color"),
            Some("truecolor"),
            false,
            true,
            None,
            None,
            None,
        );
        assert!(forced.ascii);
        assert_eq!(forced.color, ColorMode::TrueColor);

        let unicode_on_vt = detect_caps(
            Some("linux"),
            None,
            false,
            false,
            None,
            Some("unicode"),
            Some("truecolor"),
        );
        assert!(!unicode_on_vt.ascii);
        assert_eq!(unicode_on_vt.color, ColorMode::TrueColor);

        let no_color = detect_caps(
            Some("xterm-256color"),
            Some("truecolor"),
            true,
            false,
            None,
            None,
            None,
        );
        assert_eq!(no_color.color, ColorMode::NoColor);
    }

    #[test]
    fn thread_local_ascii_override_does_not_leak() {
        assert!(!is_ascii());
        with_ascii_mode(true, || {
            assert!(is_ascii());
            assert_eq!(dot_ok(), "*");
            assert_eq!(sep(), " | ");
        });
        assert!(!is_ascii());
        assert_eq!(dot_ok(), "●");
    }

    #[test]
    fn unknown_terminal_defaults_to_conservative_colour() {
        let caps = detect_caps(None, None, false, false, None, None, None);
        assert_eq!(caps.color, ColorMode::Ansi16);
        let modern_ssh = detect_caps(Some("xterm-256color"), None, false, false, None, None, None);
        assert_eq!(modern_ssh.color, ColorMode::TrueColor);
    }

    #[test]
    fn frame_sanitizer_covers_raw_unicode_without_adding_cells() {
        use ratatui::{buffer::Buffer, layout::Rect, style::Style};

        let mut buffer = Buffer::empty(Rect::new(0, 0, 12, 1));
        buffer.set_string(0, 0, "● · … ╭─╮", Style::default());
        let before = buffer.content.len();
        with_ascii_mode(true, || sanitize_buffer(&mut buffer));
        assert_eq!(buffer.content.len(), before);
        assert!(buffer.content.iter().all(|cell| cell.symbol().is_ascii()));
        assert_eq!(ascii_cell("…"), ".");
        assert_eq!(ascii_cell("╭"), "+");
        assert_eq!(ascii_cell("ｱ"), "?");
        assert_eq!(ascii_cell("plain"), "plain");
    }
}
