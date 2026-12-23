//! The workbench shell: a toolbar row, a sidebar with model and job sections,
//! one pane for the current view, a message line and a status bar.
//!
//! These modules only lay out and draw plain data; `app.rs` owns state and
//! keys. Views are built from `widgets`, `glyphs`, and `theme`; the rules are
//! in `docs/tui-design-language.md`, guarded by the goldens and lint in
//! `golden`.

pub mod brand;
pub mod chat;
pub mod chat_picker;
pub mod config_editor;
pub mod glyphs;
pub mod jobs;
pub mod model_view;
pub mod overview;
pub mod shell;
pub mod sidebar;
pub mod statusbar;
pub mod toolbar;
pub mod usage;
pub mod widgets;

#[cfg(test)]
pub(crate) mod golden;
