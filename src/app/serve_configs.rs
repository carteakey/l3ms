//! Deleted-config and serve-editor method cluster, split from app.rs.

use super::*;

impl App {
    pub(crate) fn delete_selected_model_config(&mut self) {
        let Some(profile) = self.selected_stack_profile() else {
            self.status = "Select a model to delete".into();
            return;
        };
        let id = profile.key.profile_id.as_str().to_owned();
        if profile.key.lane != Lane::Language
            || self.is_engine_entry(&id)
            || !self.yaml_entries.contains_key(&id)
        {
            self.status = "Config delete covers language models in llama-swap.yaml".into();
            return;
        }
        if self.loaded_model_id.as_deref() == Some(id.as_str()) {
            self.status = format!("Unload {id} before deleting its config");
            return;
        }
        let yaml_path = self.root.join("llama-swap.yaml");
        let yaml = match fs::read_to_string(&yaml_path) {
            Ok(text) => text,
            Err(error) => {
                self.status = format!("Could not read llama-swap.yaml: {error}");
                return;
            }
        };
        let refs = crate::swap_yaml::entry_references(&yaml, &id);
        if !refs.is_empty() {
            self.status = format!("Cannot delete {id}: referenced in {}", refs.join(", "));
            return;
        }
        if self.delete_armed.as_deref() != Some(id.as_str()) {
            self.delete_armed = Some(id.clone());
            self.status = format!(
                "Delete {id} from llama-swap.yaml? Press D again to confirm (recoverable with u)"
            );
            return;
        }
        self.delete_armed = None;

        // Read the trash first: starting from an empty list on a load error
        // would overwrite every earlier entry on save.
        let mut trash = match crate::swap_yaml::load_deleted_configs(&self.root) {
            Ok(items) => items,
            Err(error) => {
                self.status = format!(
                    "Delete aborted: trash unreadable ({error:#}); fix or move .local/deleted-configs.json"
                );
                return;
            }
        };
        let (updated, yaml_block) = match crate::swap_yaml::remove_entry(&yaml, &id) {
            Ok(pair) => pair,
            Err(error) => {
                self.status = format!("Delete failed: {error:#}");
                return;
            }
        };
        let seconds = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs();
        trash.insert(
            0,
            crate::swap_yaml::DeletedConfig {
                id: id.clone(),
                deleted_at: crate::swap_yaml::format_utc_timestamp(seconds),
                yaml_block,
            },
        );
        let root = self.root.clone();
        match crate::serve_editor::commit_config_transaction(
            &root,
            &yaml_path,
            &yaml,
            &updated,
            || crate::swap_yaml::save_deleted_configs(&root, &trash),
        ) {
            Ok(tx) if tx.committed() => {}
            Ok(tx) => {
                self.report_config_transaction_failure("Delete", &tx);
                return;
            }
            Err(crate::serve_editor::ConfigTransactionError::Backup(error)) => {
                self.status = format!("Backup failed: {error:#}");
                return;
            }
            Err(crate::serve_editor::ConfigTransactionError::Write { backup, error }) => {
                let message = format!("Write failed: {error:#} (backup at {})", backup.display());
                self.push_log(message.clone());
                self.status = message;
                return;
            }
        }
        self.refresh_stack_catalog();
        self.refresh_bench_rates();
        self.ensure_visible_model_selection();
        self.status = format!("Deleted {id} to trash (u to undelete · R to reload router)");
    }

    fn report_config_transaction_failure(
        &mut self,
        action: &str,
        tx: &crate::serve_editor::ConfigTransactionOutcome,
    ) {
        if !tx.passed {
            for line in &tx.check {
                self.push_log(format!("config-check: {line}"));
            }
        }
        let reason = if !tx.passed {
            format!("{action} rejected by config check")
        } else if let Some(after_error) = &tx.after_check_error {
            format!("{action} aborted ({after_error})")
        } else {
            format!("{action} did not commit")
        };
        match &tx.rollback {
            Some(crate::serve_editor::RollbackStatus::Restored) => {
                self.status = format!("{reason}; restored llama-swap.yaml");
            }
            Some(crate::serve_editor::RollbackStatus::Failed { error }) => {
                let message = format!(
                    "{reason} and rollback failed ({error}); llama-swap.yaml was NOT restored — backup at {}",
                    tx.backup.display()
                );
                self.push_log(message.clone());
                self.status = message;
            }
            None => {
                let message = format!(
                    "{reason}; llama-swap.yaml was NOT restored — backup at {}",
                    tx.backup.display()
                );
                self.push_log(message.clone());
                self.status = message;
            }
        }
    }

    pub(crate) fn open_deleted_configs_modal(&mut self) {
        match crate::swap_yaml::load_deleted_configs(&self.root) {
            Ok(items) => {
                self.deleted_configs = items;
                clamp_table_selection(&mut self.deleted_configs_state, self.deleted_configs.len());
                self.show_deleted_configs = true;
            }
            Err(error) => {
                self.status = format!("Could not read deleted configs: {error:#}");
            }
        }
    }

    pub(crate) fn handle_deleted_configs_key(&mut self, key: KeyEvent) {
        let purge_key = matches!(key.code, KeyCode::Char('D') | KeyCode::Delete);
        if !purge_key && self.purge_armed.take().is_some() {
            self.status = "Purge cancelled".into();
        }
        match key.code {
            KeyCode::Esc | KeyCode::Char('u') => self.show_deleted_configs = false,
            KeyCode::Up | KeyCode::Char('k') => {
                select_previous_table(&mut self.deleted_configs_state, self.deleted_configs.len())
            }
            KeyCode::Down | KeyCode::Char('j') => {
                select_next_table(&mut self.deleted_configs_state, self.deleted_configs.len())
            }
            KeyCode::Enter => self.restore_selected_deleted_config(),
            KeyCode::Char('D') | KeyCode::Delete => {
                let selected = self
                    .deleted_configs_state
                    .selected()
                    .and_then(|i| self.deleted_configs.get(i))
                    .map(|item| item.id.clone());
                let Some(id) = selected else { return };
                if self.purge_armed.as_deref() == Some(id.as_str()) {
                    self.purge_armed = None;
                    self.purge_selected_deleted_config();
                } else {
                    self.status =
                        format!("Purge {id} from trash for good? Press D again to confirm");
                    self.purge_armed = Some(id);
                }
            }
            _ => {}
        }
    }

    pub(crate) fn restore_selected_deleted_config(&mut self) {
        let Some(index) = self.deleted_configs_state.selected() else {
            return;
        };
        let Some(item) = self.deleted_configs.get(index).cloned() else {
            return;
        };
        let yaml_path = self.root.join("llama-swap.yaml");
        let yaml = match fs::read_to_string(&yaml_path) {
            Ok(text) => text,
            Err(error) => {
                self.status = format!("Could not read llama-swap.yaml: {error}");
                return;
            }
        };
        let updated = match crate::swap_yaml::insert_entry(&yaml, &item.id, &item.yaml_block) {
            Ok(text) => text,
            Err(error) => {
                self.status = format!("Undelete failed: {error:#}");
                return;
            }
        };
        let mut remaining = self.deleted_configs.clone();
        remaining.remove(index);
        let root = self.root.clone();
        match crate::serve_editor::commit_config_transaction(
            &root,
            &yaml_path,
            &yaml,
            &updated,
            || crate::swap_yaml::save_deleted_configs(&root, &remaining),
        ) {
            Ok(tx) if tx.committed() => {}
            Ok(tx) => {
                self.report_config_transaction_failure("Undelete", &tx);
                return;
            }
            Err(crate::serve_editor::ConfigTransactionError::Backup(error)) => {
                self.status = format!("Backup failed: {error:#}");
                return;
            }
            Err(crate::serve_editor::ConfigTransactionError::Write { backup, error }) => {
                let message = format!("Write failed: {error:#} (backup at {})", backup.display());
                self.push_log(message.clone());
                self.status = message;
                return;
            }
        }
        self.deleted_configs = remaining;
        clamp_table_selection(&mut self.deleted_configs_state, self.deleted_configs.len());
        if self.deleted_configs.is_empty() {
            self.show_deleted_configs = false;
        }
        self.refresh_stack_catalog();
        self.refresh_bench_rates();
        if let Some(catalog) = self.stack_catalog.as_ref() {
            if let Some(pos) = catalog.list().iter().position(|profile| {
                profile.key.lane == Lane::Language && profile.key.profile_id.as_str() == item.id
            }) {
                self.stack_catalog_state.select(Some(pos));
            }
        }
        self.status = format!("Restored {} (press R to reload router)", item.id);
    }

    pub(crate) fn purge_selected_deleted_config(&mut self) {
        let Some(index) = self.deleted_configs_state.selected() else {
            return;
        };
        if index >= self.deleted_configs.len() {
            return;
        }
        let mut remaining = self.deleted_configs.clone();
        let removed = remaining.remove(index);
        if let Err(error) = crate::swap_yaml::save_deleted_configs(&self.root, &remaining) {
            self.status = format!("Could not update trash: {error:#}");
            return;
        }
        self.deleted_configs = remaining;
        clamp_table_selection(&mut self.deleted_configs_state, self.deleted_configs.len());
        self.status = format!("Purged {} from trash", removed.id);
    }

    /// Open the serve-config editor on the selected Models row: the
    /// entry's llama.cpp flags, or its Strata JSON when it reads one.
    pub(crate) fn open_serve_editor(&mut self) {
        let Some(profile) = self.selected_stack_profile() else {
            self.status = "Select a model to edit".into();
            return;
        };
        let id = profile.key.profile_id.as_str().to_owned();
        if profile.key.lane != Lane::Language || self.is_engine_entry(&id) {
            self.status = "The config editor covers language models served by llama-swap".into();
            return;
        }
        let Some(entry) = self.yaml_entries.get(&id) else {
            self.status = format!("{id} has no llama-swap.yaml entry");
            return;
        };
        let config = self
            .serve_files
            .get(&id)
            .and_then(|file| file.config.as_deref())
            .map(PathBuf::from);
        let binary = self.server_binary(&entry.cmd);
        match crate::serve_editor::ServeEditor::open(
            &self.root,
            &id,
            config.as_deref(),
            binary.as_deref(),
        ) {
            Ok(editor) => {
                self.serve_apply = None;
                self.serve_editor = Some(editor);
            }
            Err(error) => self.status = format!("Config editor: {error:#}"),
        }
    }

    /// The server binary a `cmd` runs, with its `${…_server}` macro and
    /// `${env.L3MS_ROOT}` expanded.
    pub(crate) fn server_binary(&self, cmd: &str) -> Option<String> {
        let token = cmd
            .split_whitespace()
            .find(|token| token.ends_with("_server}") || token.ends_with("llama-server"))?;
        let value = token
            .strip_prefix("${")
            .and_then(|rest| rest.strip_suffix('}'))
            .and_then(|name| self.yaml_macros.get(name))
            .cloned()
            .unwrap_or_else(|| token.to_owned());
        Some(value.replace("${env.L3MS_ROOT}", &self.root.display().to_string()))
    }

    pub(crate) fn handle_serve_editor_key(&mut self, key: KeyEvent) {
        use crate::serve_editor::{Choice, Mode};
        let root = self.root.clone();
        let applying = self
            .serve_apply
            .as_deref()
            .is_some_and(|line| line.ends_with('…'));
        let Some(editor) = self.serve_editor.as_mut() else {
            return;
        };
        let mut close = false;
        let mut apply = false;
        let mut rollback_failure_status: Option<String> = None;
        let mut rollback_failure_logs: Vec<String> = Vec::new();
        match editor.mode.clone() {
            Mode::Browse => match key.code {
                KeyCode::Up | KeyCode::Char('k') => editor.move_selection(-1),
                KeyCode::Down | KeyCode::Char('j') => editor.move_selection(1),
                KeyCode::PageUp => editor.move_selection(-10),
                KeyCode::PageDown => editor.move_selection(10),
                KeyCode::Home | KeyCode::Char('g') => editor.move_selection(isize::MIN / 2),
                KeyCode::End | KeyCode::Char('G') => editor.move_selection(isize::MAX / 2),
                KeyCode::Enter | KeyCode::Char(' ') => editor.activate(),
                KeyCode::Char('i') => editor.start_typing(),
                KeyCode::Char('x') | KeyCode::Delete => editor.apply(None),
                KeyCode::Char('u') => editor.undo_field(),
                KeyCode::Char('s') => editor.review(),
                KeyCode::Esc | KeyCode::Char('q') => close = editor.escape(),
                _ => {}
            },
            Mode::Pick { choices, at } => match key.code {
                KeyCode::Up | KeyCode::Char('k') => {
                    editor.mode = Mode::Pick {
                        at: at.saturating_sub(1),
                        choices,
                    };
                }
                KeyCode::Down | KeyCode::Char('j') => {
                    editor.mode = Mode::Pick {
                        at: (at + 1).min(choices.len().saturating_sub(1)),
                        choices,
                    };
                }
                KeyCode::Enter => {
                    editor.mode = Mode::Browse;
                    match &choices[at] {
                        Choice::Value(value) => editor.apply(Some(value)),
                        Choice::Default => editor.apply(None),
                        Choice::Custom => editor.start_typing(),
                    }
                }
                KeyCode::Esc => editor.mode = Mode::Browse,
                _ => {}
            },
            Mode::Type { mut buffer, fresh } => match key.code {
                KeyCode::Enter => {
                    editor.mode = Mode::Browse;
                    let value = buffer.trim().to_owned();
                    editor.apply((!value.is_empty()).then_some(value.as_str()));
                }
                KeyCode::Esc => editor.mode = Mode::Browse,
                KeyCode::Backspace => {
                    buffer.pop();
                    editor.mode = Mode::Type {
                        buffer,
                        fresh: false,
                    };
                }
                KeyCode::Char(character) if !key.modifiers.contains(KeyModifiers::CONTROL) => {
                    if fresh {
                        buffer.clear();
                    }
                    buffer.push(character);
                    editor.mode = Mode::Type {
                        buffer,
                        fresh: false,
                    };
                }
                _ => {}
            },
            Mode::Review { .. } => match key.code {
                KeyCode::Enter | KeyCode::Char('y') => {
                    if let Err(error) = editor.save(&root) {
                        if let Mode::Saved(outcome) = &editor.mode {
                            if outcome.rollback_error.is_some() {
                                for line in &outcome.check {
                                    rollback_failure_logs.push(format!("config-check: {line}"));
                                }
                                let detail = format!("{error:#}");
                                rollback_failure_logs.push(detail.clone());
                                rollback_failure_status = Some(detail);
                            }
                        } else {
                            editor.mode = Mode::Browse;
                            editor.message = Some(format!("Not saved: {error:#}"));
                        }
                    }
                }
                KeyCode::Esc | KeyCode::Char('n') => editor.mode = Mode::Browse,
                _ => {}
            },
            Mode::Saved(outcome) => match key.code {
                KeyCode::Char('a')
                    if outcome.passed && !outcome.restored && !outcome.reverted && !applying =>
                {
                    apply = true;
                }
                KeyCode::Char('u') if !outcome.restored && !outcome.reverted && !applying => {
                    if let Err(error) = editor.revert(&root) {
                        editor.message = Some(format!("Revert failed: {error:#}"));
                    }
                }
                KeyCode::Char('e') => editor.mode = Mode::Browse,
                KeyCode::Esc | KeyCode::Char('q') => close = true,
                _ => {}
            },
        }
        let saved = matches!(editor.mode, Mode::Saved(_));
        let id = editor.id.clone();
        if close {
            self.serve_editor = None;
            if !applying {
                self.serve_apply = None;
            }
        }
        for line in rollback_failure_logs {
            self.push_log(line);
        }
        if let Some(status) = rollback_failure_status {
            self.status = status;
        }
        if saved || close {
            // The Models table reads sizes, context and configs from disk.
            self.refresh_bench_rates();
        }
        if apply {
            self.apply_serve_config(id);
        }
    }

    /// Restart llama-swap so the saved settings take effect, then load the
    /// model with a 64-token smoke request. Both go through `l3ms-ctl.sh`,
    /// which reads the API key itself (AGENTS.md); `restart` rather than
    /// SIGHUP because `:8089` is shared.
    pub(crate) fn apply_serve_config(&mut self, id: String) {
        let script = self.root.join("maintenance/l3ms-ctl.sh");
        let sender = self.sender.clone();
        let first = format!("Restarting llama-swap for {id}…");
        self.serve_apply = Some(first.clone());
        self.status = first;
        thread::spawn(move || {
            let send = |line: String, done: bool| {
                let _ = sender.send(BackgroundEvent::ServeApply { line, done });
            };
            let run = |args: &[&str]| {
                Command::new(&script)
                    .args(args)
                    .output()
                    .map_err(|error| format!("{error}"))
                    .and_then(|output| {
                        let text = String::from_utf8_lossy(&output.stdout).trim().to_owned();
                        if output.status.success() {
                            Ok(text)
                        } else {
                            let err = String::from_utf8_lossy(&output.stderr).trim().to_owned();
                            Err(if err.is_empty() { text } else { err })
                        }
                    })
            };
            if let Err(error) = run(&["restart"]) {
                send(format!("Restart failed: {error}"), true);
                return;
            }
            send(
                format!("llama-swap restarted · loading {id} for a smoke test…"),
                false,
            );
            match run(&["smoke", &id]) {
                Ok(reply) => send(
                    format!(
                        "Applied · {id} answered the smoke test: {}",
                        widgets::clip(&reply, 120)
                    ),
                    true,
                ),
                Err(error) => send(
                    format!(
                        "Smoke test of {id} failed: {} · u reverts",
                        widgets::clip(&error, 160)
                    ),
                    true,
                ),
            }
        });
    }
}
