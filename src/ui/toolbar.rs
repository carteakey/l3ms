//! Toolbar: the workbench utilities as a row of buttons.
//!
//! A button is a `commands.rs` entry plus a glyph; its key and enabled state
//! come from the registry, so the toolbar, palette and help never disagree.
//! Disabled entries (utilities not built yet) render dim.

use ratatui::text::{Line, Span};

use crate::commands::{command, CommandId};
use crate::theme;
use crate::ui::glyphs;

pub struct Button {
    pub id: CommandId,
    pub glyph: &'static str,
    /// The sidebar key that triggers the button.
    pub key: char,
}

pub const BUTTONS: &[Button] = &[
    Button {
        id: CommandId::ReloadRouter,
        glyph: "⟳",
        key: 'R',
    },
    Button {
        id: CommandId::OpenBench,
        glyph: "▷",
        key: 'b',
    },
    Button {
        id: CommandId::Tune,
        glyph: "⚙",
        key: 't',
    },
    Button {
        id: CommandId::OpenDownload,
        glyph: "⇩",
        key: 'd',
    },
];

/// The command bound to a toolbar key, if the key is a button's key.
pub fn command_for_key(key: char) -> Option<CommandId> {
    BUTTONS
        .iter()
        .find(|button| button.key == key)
        .map(|button| button.id)
}

/// Brand mark, the numbered views (the active one highlighted), the open
/// utility screen if any (`› Bench`), then the utility buttons, clipped to
/// `width`. Buttons drop their labels, then drop out, before any view tab
/// does; tabs then shorten to their numbers, except the active one.
pub fn toolbar_line(
    views: &[&str],
    active: Option<usize>,
    utility: Option<&str>,
    width: u16,
) -> Line<'static> {
    let width = width as usize;
    let tabs = |names: bool| -> Vec<Span<'static>> {
        let mut spans: Vec<Span<'static>> = views
            .iter()
            .enumerate()
            .map(|(index, name)| {
                let key = index + 1;
                let current = active == Some(index);
                let text = if names || current {
                    format!(" {key} {name} ")
                } else {
                    format!(" {key} ")
                };
                if current {
                    Span::styled(text, theme::selected())
                } else {
                    Span::styled(text, theme::dim())
                }
            })
            .collect();
        if let Some(utility) = utility {
            spans.push(Span::styled(glyphs::crumb(), theme::dim()));
            spans.push(Span::styled(format!(" {utility} "), theme::selected()));
        }
        spans
    };
    let buttons = |labels: bool| -> Vec<Span<'static>> {
        let mut row = vec![Span::styled(glyphs::pipe(), theme::dim())];
        let ascii = glyphs::is_ascii();
        row.extend(BUTTONS.iter().filter_map(|button| {
            let spec = command(button.id)?;
            let text = if ascii {
                if labels {
                    format!(" [{}] {} ", button.key, spec.label.to_lowercase())
                } else {
                    format!(" [{}] ", button.key)
                }
            } else if labels {
                format!(
                    " {} {} {} ",
                    button.glyph,
                    spec.label.to_lowercase(),
                    button.key
                )
            } else {
                format!(" {}{} ", button.glyph, button.key)
            };
            let style = if spec.is_visible() {
                theme::text()
            } else {
                theme::dim()
            };
            Some(Span::styled(text, style))
        }));
        row
    };
    let fits = |spans: &[Span]| spans.iter().map(|span| span.width()).sum::<usize>() <= width;
    let brand = Span::styled(" L3MS ", theme::badge());
    let mut fallback = None;
    for (names, labels) in [
        (true, Some(true)),
        (true, Some(false)),
        (true, None),
        (false, Some(false)),
        (false, None),
    ] {
        let mut spans = vec![brand.clone(), Span::raw(" ")];
        spans.extend(tabs(names));
        if let Some(labels) = labels {
            spans.extend(buttons(labels));
        }
        if fits(&spans) {
            return Line::from(spans);
        }
        fallback = Some(spans);
    }
    Line::from(fallback.unwrap_or_default())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_button_is_a_registered_command_with_a_unique_key() {
        let mut keys = std::collections::HashSet::new();
        for button in BUTTONS {
            assert!(command(button.id).is_some(), "{}", button.id);
            assert!(keys.insert(button.key), "duplicate key {}", button.key);
        }
        assert_eq!(command_for_key('b'), Some(CommandId::OpenBench));
        assert_eq!(command_for_key('x'), None);
    }

    #[test]
    fn toolbar_fits_and_shortens_labels_before_dropping_buttons() {
        let text = |line: Line| -> String {
            line.spans
                .iter()
                .map(|span| span.content.as_ref())
                .collect()
        };
        let views = ["Overview", "Models", "Chat", "Jobs"];
        let wide = toolbar_line(&views, Some(0), None, 120);
        assert!(wide.width() <= 120);
        assert!(text(wide.clone()).contains(" 1 Overview  2 Models  3 Chat  4 Jobs "));
        assert!(text(wide).contains("reload router R"));
        let middle = toolbar_line(&views, Some(1), None, 70);
        assert!(middle.width() <= 70);
        assert!(text(middle.clone()).contains(" 2 Models "));
        assert!(text(middle).contains("⟳R"));
        // Narrow strips shorten to numbers but keep the active view's name.
        let narrow = toolbar_line(&views, Some(1), None, 30);
        assert!(
            text(narrow.clone()).contains(" 1  2 Models  3 "),
            "{}",
            text(narrow)
        );
        // A utility screen shows as a crumb after the views.
        let utility = toolbar_line(&views, None, Some("Bench"), 120);
        assert!(text(utility).contains(" 4 Jobs  ›  Bench "));
    }
}
