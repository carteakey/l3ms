//! L3MS brand mark, ASCII art wordmark, and deterministic frame animations.
//!
//! All colours come from `theme`. At `tick = 0` every helper renders cleanly
//! and deterministically for golden snapshots.

use ratatui::text::{Line, Span};

use crate::theme;
use crate::ui::glyphs;

/// Compact 3-row box-drawing wordmark (`13` cells wide).
pub const LOGO: [&str; 3] = ["╻   ┏━┓┏┳┓┏━┓", "┃    ━┫┃┃┃┗━┓", "┗━╸ ┗━┛╹ ╹┗━┛"];
/// Pure 7-bit ASCII wordmark (`13` cells wide) for Linux VT / `--ascii`.
pub const LOGO_ASCII: [&str; 3] = ["|  __ |\\/| __", "|  _| |  |(_ ", "|_ __||  |__)"];

const SPINNER_FRAMES: [&str; 10] = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"];
const SPINNER_ASCII: [&str; 4] = ["|", "/", "-", "\\"];
const PULSE_FRAMES: [&str; 4] = ["●", "◉", "○", "◉"];
const PULSE_ASCII: [&str; 4] = ["*", "o", ".", "o"];
const ACTIVE_WAVE: [char; 8] = ['▁', '▂', '▃', '▄', '▅', '▆', '▇', '█'];
const ACTIVE_WAVE_ASCII: [char; 8] = ['.', '_', '-', '=', '+', '*', '#', '@'];
const IDLE_WAVE: [char; 8] = ['▁', '▂', '▃', '▂', '▁', '─', '─', '─'];
const IDLE_WAVE_ASCII: [char; 8] = ['.', '_', '-', '_', '.', '-', '-', '-'];

pub fn logo_rows() -> &'static [&'static str; 3] {
    if glyphs::is_ascii() {
        &LOGO_ASCII
    } else {
        &LOGO
    }
}

/// Smooth 10-frame braille spinner (or 4-frame ASCII spinner) for busy states.
pub fn spinner(tick: u64) -> &'static str {
    if glyphs::is_ascii() {
        SPINNER_ASCII[(tick as usize) % SPINNER_ASCII.len()]
    } else {
        SPINNER_FRAMES[(tick as usize) % SPINNER_FRAMES.len()]
    }
}

/// Subtle 4-frame pulse indicator.
pub fn pulse_dot(tick: u64) -> &'static str {
    if glyphs::is_ascii() {
        PULSE_ASCII[(tick as usize) % PULSE_ASCII.len()]
    } else {
        PULSE_FRAMES[(tick as usize) % PULSE_FRAMES.len()]
    }
}

/// Traveling signal waveform `width` terminal cells wide.
pub fn signal_wave(tick: u64, active: bool, offline: bool, width: usize) -> String {
    if width == 0 {
        return String::new();
    }
    if offline {
        return glyphs::rule_str().repeat(width);
    }
    let active_wave = if glyphs::is_ascii() {
        &ACTIVE_WAVE_ASCII
    } else {
        &ACTIVE_WAVE
    };
    let idle_wave = if glyphs::is_ascii() {
        &IDLE_WAVE_ASCII
    } else {
        &IDLE_WAVE
    };
    if active {
        (0..width)
            .map(|i| {
                let phase = ((i + tick as usize) % 14) as isize;
                let idx = if phase < 7 { phase } else { 14 - phase };
                active_wave[(idx as usize).min(active_wave.len() - 1)]
            })
            .collect()
    } else {
        let slow = (tick / 2) as usize;
        (0..width)
            .map(|i| idle_wave[(i + slow) % idle_wave.len()])
            .collect()
    }
}

/// 3-line L3MS wordmark with a live status wave beside it.
pub fn logo_lines(tick: u64, active: bool, offline: bool, caption: &str) -> Vec<Line<'static>> {
    let wave = signal_wave(tick, active, offline, 14);
    let wave_style = if offline {
        theme::error()
    } else if active {
        theme::title()
    } else {
        theme::dim()
    };
    let logo = logo_rows();
    vec![
        Line::from(vec![
            Span::styled(logo[0], theme::title()),
            Span::raw("  "),
            Span::styled(wave, wave_style),
        ]),
        Line::from(vec![
            Span::styled(logo[1], theme::title()),
            Span::raw("  "),
            Span::styled("local inference workbench", theme::text()),
        ]),
        Line::from(vec![
            Span::styled(logo[2], theme::title()),
            Span::raw("  "),
            Span::styled(caption.to_owned(), theme::dim()),
        ]),
    ]
}

/// The wordmark with a bright scanline sweeping across it now and then.
pub fn logo_shimmer(tick: u64) -> Vec<Line<'static>> {
    // One column per tick across the 13-cell mark, then a pause.
    let sweep = (tick % 48) as usize;
    logo_rows()
        .iter()
        .map(|row| {
            Line::from(
                row.chars()
                    .enumerate()
                    .map(|(x, glyph)| {
                        let style = match sweep.checked_sub(x) {
                            Some(0) => theme::rain(0),
                            Some(1) => theme::rain(1),
                            _ => theme::title(),
                        };
                        Span::styled(glyph.to_string(), style)
                    })
                    .collect::<Vec<_>>(),
            )
        })
        .collect()
}

/// Rain glyphs: half-width katakana, digits and a few symbols, each one
/// terminal cell wide.
const RAIN_GLYPHS: &[char] = &[
    'ｱ', 'ｲ', 'ｳ', 'ｴ', 'ｵ', 'ｶ', 'ｷ', 'ｸ', 'ｹ', 'ｺ', 'ｻ', 'ｼ', 'ｽ', 'ｾ', 'ｿ', 'ﾀ', 'ﾁ', 'ﾂ', 'ﾃ',
    'ﾄ', 'ﾅ', 'ﾆ', 'ﾇ', 'ﾈ', 'ﾊ', 'ﾋ', 'ﾌ', 'ﾍ', 'ﾎ', 'ﾏ', 'ﾐ', 'ﾑ', 'ﾒ', 'ﾓ', 'ﾔ', 'ﾕ', 'ﾖ', 'ﾗ',
    'ﾘ', 'ﾙ', 'ﾚ', 'ﾛ', 'ﾜ', 'ﾝ', '0', '1', '2', '3', '4', '5', '7', '8', '9', ':', '=', '*', '+',
    '<', '>', '¦', '|', '"',
];
/// Plain ASCII fallback for fonts that draw half-width katakana badly
/// (`L3MS_RAIN=ascii`).
const RAIN_ASCII: &[char] = &[
    '0', '1', '2', '3', '4', '5', '7', '8', '9', ':', '=', '*', '+', '<', '>', '|', '#', '$', '%',
    'Z', 'X', 'V', 'T', 'L', 'K', 'J', 'H',
];

/// How rain is drawn, from `L3MS_RAIN`: `off`, `ascii`, or katakana (default).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RainMode {
    Off,
    Ascii,
    Katakana,
}

pub fn rain_mode() -> RainMode {
    static ENV_MODE: std::sync::OnceLock<Option<RainMode>> = std::sync::OnceLock::new();
    let explicit = *ENV_MODE.get_or_init(|| match std::env::var("L3MS_RAIN").as_deref() {
        Ok("off" | "0" | "none") => Some(RainMode::Off),
        Ok("ascii") => Some(RainMode::Ascii),
        Ok("katakana") => Some(RainMode::Katakana),
        _ => None,
    });
    if glyphs::is_ascii() {
        match explicit {
            Some(RainMode::Off) | None => RainMode::Off,
            Some(RainMode::Ascii | RainMode::Katakana) => RainMode::Ascii,
        }
    } else {
        explicit.unwrap_or(RainMode::Katakana)
    }
}

fn mix(mut value: u64) -> u64 {
    // splitmix64 finaliser: cheap, well spread, deterministic.
    value = value.wrapping_add(0x9E37_79B9_7F4A_7C15);
    value = (value ^ (value >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    value = (value ^ (value >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    value ^ (value >> 31)
}

/// How much rain a field gets.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Rain {
    /// About two columns in five, bright heads: headers and truly empty panes.
    Full,
    /// About one column in seven, mostly faded, one head in three lit: space
    /// next to data, where it must not pull the eye.
    Faint,
}

/// One rain cell at column `x`, row `y` of a field `height` rows tall:
/// the glyph and its intensity (`0` = head, higher = fainter), or `None`
/// when the cell is dark. Depends only on its arguments, so a render at a
/// given tick is reproducible and goldens stay stable.
pub fn rain_cell(
    x: u16,
    y: u16,
    height: u16,
    tick: u64,
    seed: u64,
    rain: Rain,
) -> Option<(char, usize)> {
    let column = mix(seed ^ (u64::from(x) << 17));
    let streaming = match rain {
        Rain::Full => column % 5 < 2,
        Rain::Faint => column.is_multiple_of(7),
    };
    if !streaming {
        return None;
    }
    let length = 4 + (column >> 8) % 9;
    let gap = 2 + (column >> 16) % u64::from(height.max(4));
    let period = u64::from(height) + length + gap;
    // Streams fall at one of three speeds: a row every 1, 2 or 3 ticks.
    let pace = 1 + (column >> 24) % 3;
    let head = (tick / pace + (column >> 32)) % period;
    let distance = head.checked_sub(u64::from(y))?;
    if distance >= length {
        return None;
    }
    let intensity = match distance {
        0 => 0,
        1..=2 => 1,
        d if d < length / 2 + 2 => 2,
        d if d + 2 < length => 3,
        _ => 4,
    };
    let intensity = match rain {
        Rain::Full => intensity,
        // Faint streams sit two steps darker; a third keep a lit head.
        Rain::Faint if intensity == 0 && (column >> 48).is_multiple_of(3) => 0,
        Rain::Faint => (intensity + 2).min(4),
    };
    let glyphs = if rain_mode() == RainMode::Ascii {
        RAIN_ASCII
    } else {
        RAIN_GLYPHS
    };
    // Each glyph flickers on its own slow clock.
    let flicker = tick / (3 + (column >> 40) % 5);
    let pick = mix(column ^ (u64::from(y) << 20) ^ flicker) as usize % glyphs.len();
    Some((glyphs[pick], intensity))
}

/// A `width` × `height` field of digital rain as styled lines.
pub fn rain_lines(width: u16, height: u16, tick: u64, seed: u64, rain: Rain) -> Vec<Line<'static>> {
    if rain_mode() == RainMode::Off {
        return Vec::new();
    }
    (0..height)
        .map(|y| {
            let mut spans: Vec<Span<'static>> = Vec::new();
            let mut blank = 0usize;
            for x in 0..width {
                match rain_cell(x, y, height, tick, seed, rain) {
                    Some((glyph, intensity)) => {
                        if blank > 0 {
                            spans.push(Span::raw(" ".repeat(blank)));
                            blank = 0;
                        }
                        spans.push(Span::styled(glyph.to_string(), theme::rain(intensity)));
                    }
                    None => blank += 1,
                }
            }
            Line::from(spans)
        })
        .collect()
}

/// Decode effect: `text` resolves left to right over `age` ticks since it
/// changed, unresolved characters cycling through rain glyphs. Spaces stay
/// spaces so the shape reads at once. `age = u64::MAX` is fully resolved.
pub fn decode(text: &str, age: u64, tick: u64) -> String {
    const PER_TICK: u64 = 4;
    let resolved = age.saturating_mul(PER_TICK);
    let glyphs = if rain_mode() == RainMode::Katakana {
        RAIN_GLYPHS
    } else {
        RAIN_ASCII
    };
    text.chars()
        .enumerate()
        .map(|(index, character)| {
            if index as u64 <= resolved || character == ' ' || !character.is_ascii_graphic() {
                character
            } else {
                glyphs[mix(index as u64 ^ (tick << 12)) as usize % glyphs.len()]
            }
        })
        .collect()
}

/// Bouncing scanner bar `width` cells wide: a bright head sweeping back and
/// forth over a dim track. At `tick = 0` the head sits at the left edge.
pub fn loading_sweep(tick: u64, width: usize) -> Vec<Span<'static>> {
    if width == 0 {
        return Vec::new();
    }
    let ascii = glyphs::is_ascii();
    if width == 1 {
        return vec![Span::styled(if ascii { "#" } else { "█" }, theme::title())];
    }
    let period = 2 * (width - 1);
    let raw = (tick as usize) % period;
    let head = if raw < width { raw } else { period - raw };
    (0..width)
        .map(|i| {
            let distance = i.abs_diff(head);
            let (glyph, style) = match (ascii, distance) {
                (true, 0) => ("#", theme::title()),
                (true, 1) => ("=", theme::title()),
                (true, 2) => ("-", theme::dim()),
                (true, _) => (".", theme::dim()),
                (false, 0) => ("█", theme::title()),
                (false, 1) => ("▓", theme::title()),
                (false, 2) => ("▒", theme::dim()),
                (false, _) => ("░", theme::dim()),
            };
            Span::styled(glyph, style)
        })
        .collect()
}

/// Animated reasoning pulse: a diamond wave travelling across `width` cells,
/// the peak lit with the title style, the rest dim.
pub fn thinking_wave(tick: u64, width: usize) -> Vec<Span<'static>> {
    const FRAMES: [&str; 4] = ["◇", "◈", "◆", "◈"];
    const FRAMES_ASCII: [&str; 4] = [".", "o", "O", "o"];
    let frames = if glyphs::is_ascii() {
        &FRAMES_ASCII
    } else {
        &FRAMES
    };
    (0..width)
        .map(|i| {
            let index = (i + tick as usize) % frames.len();
            let style = if index == 2 {
                theme::title()
            } else {
                theme::dim()
            };
            Span::styled(frames[index], style)
        })
        .collect()
}

/// Breathing block cursor appended to streaming output. `tick = 0` is the
/// clean half-block so golden renders stay stable; later frames breathe
/// through the full block shapes.
pub fn stream_cursor(tick: u64) -> &'static str {
    if glyphs::is_ascii() {
        return if tick.is_multiple_of(2) { "|" } else { "#" };
    }
    const FRAMES: [&str; 6] = ["█", "▉", "▊", "▋", "▊", "▉"];
    if tick == 0 {
        return "▍";
    }
    FRAMES[((tick - 1) as usize) % FRAMES.len()]
}

#[cfg(test)]
mod tests {
    use super::*;
    use unicode_width::UnicodeWidthStr;

    #[test]
    fn logo_rows_have_uniform_display_width() {
        let widths: Vec<usize> = LOGO.iter().map(|row| row.width()).collect();
        assert_eq!(widths, vec![13, 13, 13]);
    }

    #[test]
    fn spinner_and_wave_cycle_and_fit_exact_width() {
        assert_ne!(spinner(0), spinner(1));
        assert_eq!(spinner(0), spinner(10));
        assert_eq!(pulse_dot(0), "●");
        assert_eq!(pulse_dot(2), "○");
        for active in [false, true] {
            for width in [0, 8, 16] {
                let w = signal_wave(3, active, false, width);
                assert_eq!(w.chars().count(), width);
            }
        }
        assert_eq!(signal_wave(5, false, true, 6), "──────");
    }

    #[test]
    fn rain_is_deterministic_one_cell_wide_and_sparse() {
        let a = rain_lines(40, 12, 7, 3, Rain::Full);
        let b = rain_lines(40, 12, 7, 3, Rain::Full);
        assert_eq!(a, b);
        let mut lit = 0;
        for line in &a {
            assert!(line.width() <= 40);
            lit += line
                .spans
                .iter()
                .filter(|span| !span.content.trim().is_empty())
                .count();
        }
        assert!(lit > 0 && lit < 40 * 12 / 2, "{lit}");
        let lit = |rain| {
            (0..60u16)
                .flat_map(|x| (0..20u16).map(move |y| (x, y)))
                .filter(|&(x, y)| rain_cell(x, y, 20, 7, 3, rain).is_some())
                .count()
        };
        assert!(lit(Rain::Faint) * 2 < lit(Rain::Full));
        for glyph in RAIN_GLYPHS.iter().chain(RAIN_ASCII) {
            assert_eq!(glyph.to_string().width(), 1, "{glyph}");
        }
    }

    #[test]
    fn construct_animations_fit_width_and_stay_clean_at_tick_zero() {
        assert!(loading_sweep(0, 0).is_empty());
        assert!(thinking_wave(0, 0).is_empty());
        for width in [1usize, 2, 18, 20] {
            let sweep: String = loading_sweep(3, width)
                .iter()
                .map(|s| s.content.as_ref())
                .collect();
            assert_eq!(sweep.chars().count(), width);
            let wave: String = thinking_wave(3, width)
                .iter()
                .map(|s| s.content.as_ref())
                .collect();
            assert_eq!(wave.chars().count(), width);
        }
        // At tick 0 the sweep head is at the left edge and the wave peaks early.
        let sweep0: String = loading_sweep(0, 6)
            .iter()
            .map(|s| s.content.as_ref())
            .collect();
        assert_eq!(sweep0, "█▓▒░░░");
        let wave0: String = thinking_wave(0, 5)
            .iter()
            .map(|s| s.content.as_ref())
            .collect();
        assert_eq!(wave0, "◇◈◆◈◇");
        // The sweep bounces: heads at tick 0 and tick 2*width-2 coincide.
        let a: String = loading_sweep(0, 5)
            .iter()
            .map(|s| s.content.as_ref())
            .collect();
        let b: String = loading_sweep(8, 5)
            .iter()
            .map(|s| s.content.as_ref())
            .collect();
        assert_eq!(a, b);
        assert_eq!(stream_cursor(0), "▍");
        assert_eq!(stream_cursor(1), "█");
        assert_ne!(stream_cursor(1), stream_cursor(2));
        assert_eq!(stream_cursor(7), stream_cursor(1));
    }

    #[test]
    fn decode_resolves_left_to_right_and_keeps_length() {
        let text = "qwen38 · loading";
        assert_eq!(decode(text, u64::MAX, 5), text);
        let early = decode(text, 1, 5);
        assert_eq!(early.chars().count(), text.chars().count());
        assert!(early.starts_with("qwen3"));
        assert_ne!(early, text);
        assert_eq!(early.chars().nth(6), Some(' '));
    }
}
