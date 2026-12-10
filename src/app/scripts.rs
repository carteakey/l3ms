//! Script editor and script-version method cluster, split from app.rs.

use super::*;

impl App {
    pub(crate) fn script_editor(&self, target: ScriptEditorTarget) -> &ScriptEditorState {
        match target {
            ScriptEditorTarget::Bench => &self.bench_editor,
            ScriptEditorTarget::Maintenance => &self.maintenance_editor,
        }
    }

    pub(crate) fn script_editor_mut(
        &mut self,
        target: ScriptEditorTarget,
    ) -> &mut ScriptEditorState {
        match target {
            ScriptEditorTarget::Bench => &mut self.bench_editor,
            ScriptEditorTarget::Maintenance => &mut self.maintenance_editor,
        }
    }

    pub(crate) fn script_editor_view(&self, target: ScriptEditorTarget) -> EditorViewport {
        match target {
            ScriptEditorTarget::Bench => self.bench_editor_view,
            ScriptEditorTarget::Maintenance => self.maintenance_editor_view,
        }
    }

    pub(crate) fn script_editor_view_mut(
        &mut self,
        target: ScriptEditorTarget,
    ) -> &mut EditorViewport {
        match target {
            ScriptEditorTarget::Bench => &mut self.bench_editor_view,
            ScriptEditorTarget::Maintenance => &mut self.maintenance_editor_view,
        }
    }

    pub(crate) fn store_active_script_view(&mut self) {
        let Some(target) = self.script_input_target else {
            return;
        };
        let cursor_byte = self.script_buffer.cursor_byte();
        self.script_editor_view_mut(target).cursor_byte = cursor_byte;
    }

    pub(crate) fn visible_bench_scripts(&self) -> Vec<&PathBuf> {
        filter_bench_scripts(&self.bench_scripts, &self.root, &self.bench_filter)
    }

    pub(crate) fn restore_bench_selection(&mut self, preferred: Option<&Path>) {
        let visible = self.visible_bench_scripts();
        let selected = preferred
            .and_then(|path| {
                visible
                    .iter()
                    .position(|candidate| candidate.as_path() == path)
            })
            .or_else(|| (!visible.is_empty()).then_some(0));
        self.bench_state.select(selected);
    }

    pub(crate) fn set_bench_filter(&mut self, filter: String) {
        let selected = self.selected_script_path(ScriptEditorTarget::Bench);
        let visible = filter_bench_scripts(&self.bench_scripts, &self.root, &filter);
        let dirty_path = self.bench_editor.selected_path();
        if self.bench_editor.is_dirty()
            && dirty_path
                .is_some_and(|path| !visible.iter().any(|candidate| candidate.as_path() == path))
        {
            self.status = "Save or reload the edited bench script before filtering it out".into();
            return;
        }
        self.bench_filter = filter;
        self.restore_bench_selection(selected.as_deref());
        self.sync_script_editor_selection(ScriptEditorTarget::Bench);
    }

    pub(crate) fn selected_script_path(&self, target: ScriptEditorTarget) -> Option<PathBuf> {
        match target {
            ScriptEditorTarget::Bench => self.bench_state.selected().and_then(|index| {
                self.visible_bench_scripts()
                    .into_iter()
                    .nth(index)
                    .map(|path| path.as_path().to_path_buf())
            }),
            ScriptEditorTarget::Maintenance => self
                .maintenance_state
                .selected()
                .and_then(|index| self.maintenance_scripts.get(index))
                .cloned(),
        }
    }

    pub(crate) fn sync_script_editor_selection(&mut self, target: ScriptEditorTarget) -> bool {
        let Some(path) = self.selected_script_path(target) else {
            if !self.script_editor(target).is_dirty() {
                self.script_editor_mut(target).clear_selection();
            }
            return false;
        };
        if self.script_editor(target).selected_path() == Some(path.as_path()) {
            return true;
        }
        if self.script_editor(target).is_dirty() {
            self.status = format!(
                "{} editor has unsaved changes; save or reload before changing scripts",
                target.label()
            );
            return false;
        }
        match self.script_editor_mut(target).select(&path) {
            Ok(()) => {
                *self.script_editor_view_mut(target) = EditorViewport::default();
                true
            }
            Err(error) => {
                self.status = format!("Could not load {} script", target.label());
                self.push_log(format!("{error:#}"));
                false
            }
        }
    }

    pub(crate) fn move_script_selection(&mut self, target: ScriptEditorTarget, previous: bool) {
        if self.script_editor(target).is_dirty() {
            self.status = format!(
                "{} editor has unsaved changes; save or reload before changing scripts",
                target.label()
            );
            return;
        }
        let current = match target {
            ScriptEditorTarget::Bench => self.bench_state.selected(),
            ScriptEditorTarget::Maintenance => self.maintenance_state.selected(),
        };
        let scripts = match target {
            ScriptEditorTarget::Bench => {
                self.visible_bench_scripts().into_iter().cloned().collect()
            }
            ScriptEditorTarget::Maintenance => self.maintenance_scripts.clone(),
        };
        if scripts.is_empty() {
            return;
        }
        let next = if previous {
            match current {
                Some(0) | None => scripts.len() - 1,
                Some(index) => index - 1,
            }
        } else {
            current.map_or(0, |index| (index + 1) % scripts.len())
        };
        let path = scripts[next].clone();
        if let Err(error) = self.script_editor_mut(target).select(&path) {
            self.status = format!("Could not load {} script", target.label());
            self.push_log(format!("{error:#}"));
            return;
        }
        match target {
            ScriptEditorTarget::Bench => self.bench_state.select(Some(next)),
            ScriptEditorTarget::Maintenance => self.maintenance_state.select(Some(next)),
        }
        *self.script_editor_view_mut(target) = EditorViewport::default();
        self.script_reload_armed = None;
    }

    pub(crate) fn focus_script_editor(&mut self, target: ScriptEditorTarget) {
        if !self.sync_script_editor_selection(target) {
            self.status = format!("No {} script selected", target.label().to_ascii_lowercase());
            return;
        }
        let content = self.script_editor(target).content().to_owned();
        self.script_buffer.set_content(content);
        let viewport = self.script_editor_view(target);
        if !self.script_buffer.set_cursor_byte(viewport.cursor_byte) {
            let end = self.script_buffer.content().len();
            self.script_buffer.set_cursor_byte(end);
        }
        self.script_input_target = Some(target);
        self.script_reload_armed = None;
        self.input_mode = InputMode::Normal;
        self.status = format!("Editing {} script", target.label().to_ascii_lowercase());
    }

    pub(crate) fn leave_script_editor(&mut self) {
        let Some(target) = self.script_input_target else {
            return;
        };
        self.sync_script_buffer(target);
        self.store_active_script_view();
        self.script_input_target = None;
        self.script_reload_armed = None;
        self.status = if self.script_editor(target).is_dirty() {
            format!("{} editor retains unsaved changes", target.label())
        } else {
            format!(
                "{} editor focus returned to the script list",
                target.label()
            )
        };
    }

    pub(crate) fn sync_script_buffer(&mut self, target: ScriptEditorTarget) -> bool {
        let content = self.script_buffer.content().to_owned();
        match self.script_editor_mut(target).set_content(content) {
            Ok(()) => true,
            Err(error) => {
                self.status = format!("Could not update {} editor", target.label());
                self.push_log(format!("{error:#}"));
                false
            }
        }
    }

    pub(crate) fn handle_script_input_key(&mut self, key: KeyEvent) {
        let Some(target) = self.script_input_target else {
            return;
        };
        let would_mutate = matches!(
            key.code,
            KeyCode::Enter | KeyCode::Tab | KeyCode::Backspace | KeyCode::Delete
        ) || matches!(key.code, KeyCode::Char(_))
            && !key
                .modifiers
                .intersects(KeyModifiers::CONTROL | KeyModifiers::ALT);
        if would_mutate && !self.script_editor(target).content_synchronized() {
            self.status = format!(
                "{} editor is out of sync; press Alt+O to reload before editing",
                target.label()
            );
            return;
        }
        let mut changed = false;
        match key.code {
            KeyCode::Esc => {
                self.leave_script_editor();
                return;
            }
            KeyCode::Enter => {
                self.script_buffer.insert_newline();
                changed = true;
            }
            KeyCode::Tab => {
                for _ in 0..4 {
                    self.script_buffer.insert_char(' ');
                }
                changed = true;
            }
            KeyCode::Backspace => changed = self.script_buffer.backspace(),
            KeyCode::Delete => changed = self.script_buffer.delete_forward(),
            KeyCode::Left => {
                self.script_buffer.move_left();
            }
            KeyCode::Right => {
                self.script_buffer.move_right();
            }
            KeyCode::Up => {
                self.script_buffer.move_up();
            }
            KeyCode::Down => {
                self.script_buffer.move_down();
            }
            KeyCode::Home => {
                self.script_buffer.move_home();
            }
            KeyCode::End => {
                self.script_buffer.move_end();
            }
            KeyCode::PageUp => {
                self.script_buffer.move_page_up(10);
            }
            KeyCode::PageDown => {
                self.script_buffer.move_page_down(10);
            }
            KeyCode::Char(character)
                if !key
                    .modifiers
                    .intersects(KeyModifiers::CONTROL | KeyModifiers::ALT) =>
            {
                self.script_buffer.insert_char(character);
                changed = true;
            }
            _ => {}
        }
        if changed {
            self.script_reload_armed = None;
            self.sync_script_buffer(target);
        }
        self.store_active_script_view();
    }

    pub(crate) fn save_script_editor(&mut self, target: ScriptEditorTarget) {
        if !self.sync_script_editor_selection(target) {
            return;
        }
        if self.script_input_target == Some(target) && !self.sync_script_buffer(target) {
            return;
        }
        let saved_path = self
            .script_editor(target)
            .selected_path()
            .map(PathBuf::from);
        match self.script_editor_mut(target).save("manual-save") {
            Ok(outcome) => {
                self.script_reload_armed = None;
                let versions = self.script_editor(target).versions().len();
                if let Some(warning) = outcome.warning_message() {
                    self.status = format!(
                        "Saved {} script; snapshot refresh needs attention",
                        target.label().to_ascii_lowercase()
                    );
                    self.push_log(warning.to_owned());
                } else {
                    self.status = format!(
                        "Saved {} script with snapshot · {versions} version(s)",
                        target.label().to_ascii_lowercase()
                    );
                }
                if let Some(path) = saved_path {
                    match lint_shell_script(&path) {
                        Ok(report) if report.available && !report.diagnostics.is_empty() => {
                            self.push_log(format!("{}: {}", path.display(), report.summary()));
                            for diagnostic in report.diagnostics.iter().take(8) {
                                self.push_log(format!(
                                    "  {}:{}:{} SC{} {:?}: {}",
                                    path.display(),
                                    diagnostic.line,
                                    diagnostic.column,
                                    diagnostic.code,
                                    diagnostic.level,
                                    diagnostic.message
                                ));
                            }
                        }
                        Ok(_) => {}
                        Err(error) => self.push_log(format!(
                            "shellcheck could not inspect {}: {error:#}",
                            path.display()
                        )),
                    }
                }
            }
            Err(error) => {
                self.status = format!("Could not save {} script", target.label());
                self.push_log(format!("{error:#}"));
            }
        }
    }

    pub(crate) fn reload_script_editor(&mut self, target: ScriptEditorTarget) {
        if !self.sync_script_editor_selection(target) {
            return;
        }
        if self.script_editor(target).is_dirty()
            && self.script_editor(target).content_synchronized()
            && self.script_reload_armed != Some(target)
        {
            self.script_reload_armed = Some(target);
            self.status = format!(
                "{} editor has unsaved changes; press Alt+O again to discard and reload",
                target.label()
            );
            return;
        }
        match self.script_editor_mut(target).reload() {
            Ok(()) => {
                self.script_reload_armed = None;
                *self.script_editor_view_mut(target) = EditorViewport::default();
                if self.script_input_target == Some(target) {
                    let content = self.script_editor(target).content().to_owned();
                    self.script_buffer.set_content(content);
                }
                self.status = format!(
                    "Reloaded {} script from disk",
                    target.label().to_ascii_lowercase()
                );
            }
            Err(error) => {
                self.status = format!("Could not reload {} script", target.label());
                self.push_log(format!("{error:#}"));
            }
        }
    }

    pub(crate) fn open_script_versions(&mut self, target: ScriptEditorTarget) {
        if !self.sync_script_editor_selection(target) {
            return;
        }
        if self.script_editor(target).is_dirty() {
            self.status = format!(
                "Save {} changes or press Alt+O twice to discard before restoring a version",
                target.label().to_ascii_lowercase()
            );
            return;
        }
        if let Err(error) = self.script_editor_mut(target).refresh_versions() {
            self.status = format!("Could not list {} script versions", target.label());
            self.push_log(format!("{error:#}"));
            return;
        }
        let count = self.script_editor(target).versions().len();
        if count == 0 {
            self.status = format!(
                "No snapshots exist for this {} script",
                target.label().to_ascii_lowercase()
            );
            return;
        }
        self.script_versions_target = Some(target);
        self.script_version_state.select(Some(0));
        self.status = format!(
            "Select one of {count} {} script snapshot(s)",
            target.label().to_ascii_lowercase()
        );
    }

    pub(crate) fn handle_script_versions_key(&mut self, key: KeyEvent) {
        let Some(target) = self.script_versions_target else {
            return;
        };
        let count = self.script_editor(target).versions().len();
        match key.code {
            KeyCode::Esc => self.script_versions_target = None,
            KeyCode::Up | KeyCode::Char('k') => {
                select_previous_list(&mut self.script_version_state, count)
            }
            KeyCode::Down | KeyCode::Char('j') => {
                select_next_list(&mut self.script_version_state, count)
            }
            KeyCode::Enter => self.restore_selected_script_version(target),
            KeyCode::Char('v') if key.modifiers.contains(KeyModifiers::ALT) => {
                self.script_versions_target = None
            }
            _ => {}
        }
    }

    pub(crate) fn restore_selected_script_version(&mut self, target: ScriptEditorTarget) {
        let Some(index) = self.script_version_state.selected() else {
            return;
        };
        let Some(version) = self.script_editor(target).versions().get(index).cloned() else {
            return;
        };
        match self.script_editor_mut(target).restore(&version) {
            Ok(outcome) => {
                *self.script_editor_view_mut(target) = EditorViewport::default();
                if outcome.content_synchronized() && self.script_input_target == Some(target) {
                    let content = self.script_editor(target).content().to_owned();
                    self.script_buffer.set_content(content);
                }
                self.script_versions_target = None;
                self.script_reload_armed = None;
                if let Some(warning) = outcome.warning_message() {
                    self.status = format!(
                        "Restored {} script from {version}; refresh needs attention",
                        target.label().to_ascii_lowercase()
                    );
                    self.push_log(warning.to_owned());
                } else {
                    self.status = format!(
                        "Restored {} script from {version}",
                        target.label().to_ascii_lowercase()
                    );
                }
            }
            Err(error) => {
                self.status = format!("Could not restore {} script", target.label());
                self.push_log(format!("{error:#}"));
            }
        }
    }
}
