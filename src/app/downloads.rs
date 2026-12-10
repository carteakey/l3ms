//! Download view and download-config method cluster, split from app.rs.

use super::*;

impl App {
    pub(crate) fn handle_download_key(&mut self, key: KeyEvent) -> Result<()> {
        if key.code == KeyCode::Esc && self.cancel_download_preflight() {
            return Ok(());
        }
        if key.code == KeyCode::Esc {
            self.toggle_focus();
            return Ok(());
        }
        match key.code {
            KeyCode::Up | KeyCode::Char('k') => self.select_download_previous(),
            KeyCode::Down | KeyCode::Char('j') => self.select_download_next(),
            KeyCode::PageUp | KeyCode::Char('[') => self.previous_download_page(),
            KeyCode::PageDown | KeyCode::Char(']') => self.next_download_page(),
            KeyCode::Tab => {
                self.download.focus_next();
                self.describe_download_focus();
            }
            KeyCode::BackTab => {
                self.download.focus_previous();
                self.describe_download_focus();
            }
            KeyCode::Enter => self.focus_download_editor(),
            KeyCode::Char(' ') => self.toggle_download_enabled(),
            KeyCode::Char('v') => self.validate_download_config(),
            KeyCode::Char('w') => self.save_download_config(),
            KeyCode::Char('d') => self.download_selected(),
            KeyCode::Char('e') => self.download_enabled(),
            _ => {}
        }
        Ok(())
    }

    pub(crate) fn handle_download_input_key(&mut self, key: KeyEvent) {
        if key.code == KeyCode::Esc && self.cancel_download_preflight() {
            return;
        }
        match key.code {
            KeyCode::Esc => {
                self.focus_download_table();
                return;
            }
            KeyCode::Tab => {
                self.download.focus_next();
                self.describe_download_focus();
                return;
            }
            KeyCode::BackTab => {
                self.download.focus_previous();
                self.describe_download_focus();
                return;
            }
            _ => {}
        }

        match self.download.focus() {
            DownloadFocus::Table => {}
            DownloadFocus::ConfigPath => {
                if key.code == KeyCode::Enter {
                    self.reload_download_config();
                } else if let Some(buffer) = self.download.focused_buffer_mut() {
                    edit_single_line_buffer(buffer, key);
                }
            }
            DownloadFocus::Versions => match key.code {
                KeyCode::Up | KeyCode::Left | KeyCode::Char('k') => {
                    self.download.select_previous_version();
                    self.describe_download_focus();
                }
                KeyCode::Down | KeyCode::Right | KeyCode::Char('j') => {
                    self.download.select_next_version();
                    self.describe_download_focus();
                }
                KeyCode::Enter => self.restore_download_config(),
                _ => {}
            },
            DownloadFocus::SlowPreset => match key.code {
                KeyCode::Char(' ') | KeyCode::Enter => {
                    let enabled = self.download.toggle_slow();
                    self.status = format!(
                        "Slow download preset {}",
                        if enabled { "enabled" } else { "disabled" }
                    );
                }
                _ => {}
            },
            DownloadFocus::Model(field) if field.is_boolean() => match key.code {
                KeyCode::Char(' ') | KeyCode::Enter => {
                    if !self.download_config_is_usable() {
                        return;
                    }
                    match self.download.draft_mut().toggle_boolean(field) {
                        Ok(value) => {
                            self.status = format!(
                                "{} {} in the model draft",
                                field.label(),
                                if value { "enabled" } else { "disabled" }
                            )
                        }
                        Err(error) => self.record_download_message(format!("{error:#}")),
                    }
                }
                _ => {}
            },
            DownloadFocus::BaseModelsDir | DownloadFocus::Model(_) => {
                if !self.download_config_is_usable() {
                    return;
                }
                if key.code == KeyCode::Enter {
                    self.download.focus_next();
                    self.describe_download_focus();
                } else if let Some(buffer) = self.download.focused_buffer_mut() {
                    edit_single_line_buffer(buffer, key);
                }
            }
            DownloadFocus::GlobalWorkers | DownloadFocus::SaveNote => {
                if key.code == KeyCode::Enter {
                    self.download.focus_next();
                    self.describe_download_focus();
                } else if let Some(buffer) = self.download.focused_buffer_mut() {
                    edit_single_line_buffer(buffer, key);
                }
            }
        }
    }

    pub(crate) fn sync_download_table_state(&mut self) {
        let Some(index) = self.download.selected_index() else {
            self.download_page = 0;
            self.download_state.select(None);
            return;
        };
        self.download_page =
            (index / DOWNLOAD_PAGE_SIZE).min(self.download_page_count().saturating_sub(1));
        self.download_state.select(Some(
            index.saturating_sub(self.download_page * DOWNLOAD_PAGE_SIZE),
        ));
    }

    pub(crate) fn select_download_previous(&mut self) {
        self.download.select_previous();
        self.sync_download_table_state();
        self.describe_download_selection();
    }

    pub(crate) fn select_download_next(&mut self) {
        self.download.select_next();
        self.sync_download_table_state();
        self.describe_download_selection();
    }

    pub(crate) fn download_page_count(&self) -> usize {
        self.download
            .models()
            .len()
            .div_ceil(DOWNLOAD_PAGE_SIZE)
            .max(1)
    }

    pub(crate) fn previous_download_page(&mut self) {
        self.download_page = self.download_page.saturating_sub(1);
        let index = self.download_page * DOWNLOAD_PAGE_SIZE;
        self.download.select(index);
        self.sync_download_table_state();
    }

    pub(crate) fn next_download_page(&mut self) {
        self.download_page =
            (self.download_page + 1).min(self.download_page_count().saturating_sub(1));
        let index = self.download_page * DOWNLOAD_PAGE_SIZE;
        self.download.select(index);
        self.sync_download_table_state();
    }

    pub(crate) fn describe_download_selection(&mut self) {
        self.status = self.download.selected_model().map_or_else(
            || "No download model selected".into(),
            |model| format!("Selected download model {}", value_or_dash(&model.repo_id)),
        );
    }

    pub(crate) fn focus_download_table(&mut self) {
        self.download.set_focus(DownloadFocus::Table);
        self.sync_download_table_state();
        self.status = "Download model table focused".into();
    }

    pub(crate) fn focus_download_editor(&mut self) {
        if !self.download_config_is_usable() {
            return;
        }
        if self.download.selected_model().is_none() {
            self.status = "No download model selected".into();
            return;
        }
        self.download
            .set_focus(DownloadFocus::Model(ModelField::RepoId));
        self.status = "Download model editor focused · Tab moves through fields".into();
    }

    pub(crate) fn describe_download_focus(&mut self) {
        let label = match self.download.focus() {
            DownloadFocus::Table => "model table".to_owned(),
            DownloadFocus::ConfigPath => "config path".to_owned(),
            DownloadFocus::Versions => "config snapshots".to_owned(),
            DownloadFocus::BaseModelsDir => "base models directory".to_owned(),
            DownloadFocus::SlowPreset => "slow preset".to_owned(),
            DownloadFocus::GlobalWorkers => "global worker override".to_owned(),
            DownloadFocus::SaveNote => "save note".to_owned(),
            DownloadFocus::Model(field) => format!("model {}", field.label()),
        };
        self.status = format!("Download focus: {label} · Tab/Shift+Tab move · Esc table");
    }

    pub(crate) fn add_download_model(&mut self) {
        if !self.download_config_is_usable() {
            return;
        }
        let index = self.download.add_model();
        self.sync_download_table_state();
        self.status = format!("Added download model row {} · enter repo_id", index + 1);
    }

    pub(crate) fn apply_download_edit(&mut self) {
        if !self.download_config_is_usable() {
            return;
        }
        match self.download.apply_selected() {
            Ok(index) => {
                self.sync_download_table_state();
                self.status = format!("Applied editor changes to model row {}", index + 1);
            }
            Err(error) => {
                self.status = "Could not apply download model edit".into();
                self.record_download_message(format!("Apply failed: {error:#}"));
            }
        }
    }

    pub(crate) fn delete_download_model(&mut self) {
        if !self.download_config_is_usable() {
            return;
        }
        match self.download.delete_selected() {
            Some(model) => {
                self.sync_download_table_state();
                self.status = format!("Deleted download model {}", value_or_dash(&model.repo_id));
            }
            None => self.status = "No download model selected".into(),
        }
    }

    pub(crate) fn toggle_download_enabled(&mut self) {
        if !self.download_config_is_usable() {
            return;
        }
        match self.download.toggle_selected_enabled() {
            Ok(enabled) => {
                let repo_id = self
                    .download
                    .selected_model()
                    .map(|model| value_or_dash(&model.repo_id).to_owned())
                    .unwrap_or_else(|| "model".into());
                self.status = format!("{} {repo_id}", if enabled { "Enabled" } else { "Disabled" });
            }
            Err(error) => {
                self.status = "Could not toggle download model".into();
                self.record_download_message(format!("{error:#}"));
            }
        }
    }

    pub(crate) fn validate_download_config(&mut self) {
        if !self.download_config_is_usable() {
            return;
        }
        match self.download.validate() {
            Ok(errors) if errors.is_empty() => {
                self.sync_download_table_state();
                self.refresh_download_disk_space();
                self.status = "Download config validation passed".into();
            }
            Ok(errors) => {
                self.sync_download_table_state();
                self.status = format!("Download config has {} validation error(s)", errors.len());
                for error in errors {
                    self.record_download_message(format!("Validation: {error}"));
                }
            }
            Err(error) => {
                self.status = "Download config validation failed".into();
                self.record_download_message(format!("Validation: {error:#}"));
            }
        }
    }

    pub(crate) fn save_download_config(&mut self) {
        if !self.download_config_is_usable() {
            return;
        }
        match self.download.save() {
            Ok(()) => {
                self.download_reload_armed = false;
                self.download_restore_armed = false;
                self.sync_download_table_state();
                self.refresh_download_disk_space();
                self.status = format!(
                    "Saved download config with snapshot: {}",
                    self.download.editor().config_path().display()
                );
                if let Some(warning) = self.download.take_history_warning() {
                    self.status = "Saved download config; snapshot history is unavailable".into();
                    self.record_download_message(warning);
                }
            }
            Err(error) => {
                self.status = "Could not save download config".into();
                self.record_download_message(format!("Save failed: {error:#}"));
            }
        }
    }

    pub(crate) fn reload_download_config(&mut self) {
        if self.download.is_dirty() && !self.download_reload_armed {
            self.download_reload_armed = true;
            self.download_restore_armed = false;
            self.status =
                "Unsaved Download edits: trigger reload again to discard them, or press any other key"
                    .into();
            return;
        }
        self.download_reload_armed = false;
        self.download_restore_armed = false;
        let was_blocked = self.download_load_error.is_some();
        match self.download.reload_path_in(&self.root) {
            Ok(()) => {
                self.download_load_error = None;
                self.sync_download_table_state();
                self.refresh_download_disk_space();
                self.status = format!(
                    "Loaded download config: {}",
                    self.download.editor().config_path().display()
                );
                if let Some(warning) = self.download.take_history_warning() {
                    self.status = "Loaded download config; snapshot history is unavailable".into();
                    self.record_download_message(warning);
                }
            }
            Err(error) => {
                let message = format!("Load failed: {error:#}");
                if was_blocked {
                    self.download_load_error = Some(message.clone());
                }
                self.status = "Could not load download config; current state retained".into();
                self.record_download_message(message);
            }
        }
    }

    pub(crate) fn restore_download_config(&mut self) {
        if self.download.versions().is_empty() {
            if let Err(error) = self.download.refresh_versions() {
                self.status = "Could not list download config snapshots".into();
                self.record_download_message(format!("Snapshot list failed: {error:#}"));
                return;
            }
        }
        if self.download.versions().is_empty() {
            self.status = "No download config snapshots available".into();
            return;
        }
        if self.download.selected_version().is_none() {
            self.download.select_version(0);
            self.download.set_focus(DownloadFocus::Versions);
            self.download_restore_armed = false;
            self.status = "Choose a download config snapshot and press Enter to restore".into();
            return;
        }
        if self.download.is_dirty() && !self.download_restore_armed {
            self.download_restore_armed = true;
            self.download_reload_armed = false;
            self.status =
                "Unsaved Download edits: trigger restore again to discard them, or press any other key"
                    .into();
            return;
        }
        self.download_restore_armed = false;
        self.download_reload_armed = false;
        match self.download.restore_selected_version() {
            Ok(version) => {
                self.download_load_error = None;
                self.sync_download_table_state();
                self.refresh_download_disk_space();
                self.status = format!("Restored download config snapshot {version}");
                if let Some(warning) = self.download.take_history_warning() {
                    self.status =
                        format!("Restored snapshot {version}; snapshot history is unavailable");
                    self.record_download_message(warning);
                }
            }
            Err(error) => {
                self.status = "Could not restore download config snapshot".into();
                self.record_download_message(format!("Restore failed: {error:#}"));
            }
        }
    }

    pub(crate) fn download_config_is_usable(&mut self) -> bool {
        let Some(error) = self.download_load_error.as_deref() else {
            return true;
        };
        self.status =
            "Download config is blocked; edit its path and use Alt+O, or restore a snapshot".into();
        if self.download_log.back().map(String::as_str) != Some(error) {
            self.push_download_log(error.to_owned());
        }
        false
    }

    pub(crate) fn clear_download_log(&mut self) {
        self.download_log.clear();
        self.status = "Download activity log cleared".into();
    }

    pub(crate) fn refresh_download_disk_space(&mut self) {
        let raw = self.download.base_models_dir_buffer().content().trim();
        self.download_disk_request_id = next_request_id(self.download_disk_request_id);
        if raw.is_empty() {
            self.download_disk_space = "Disk: —".into();
            return;
        }
        let path = PathBuf::from(raw);
        let path = if path.is_absolute() {
            path
        } else {
            self.root.join(path)
        };
        let request_id = self.download_disk_request_id;
        self.download_disk_space = format!("Disk: checking… [{}]", path.display());
        let sender = self.sender.clone();
        thread::spawn(move || {
            let result = probe_disk_space(&path, DOWNLOAD_DISK_TIMEOUT)
                .map_err(|error| format!("{error:#}"));
            let _ = sender.send(BackgroundEvent::DownloadDiskSpace {
                request_id,
                target: path,
                result,
            });
        });
    }

    pub(crate) fn download_launch_is_busy(&mut self) -> bool {
        if self.download_preflight_pending.is_some() {
            self.status = "A download preflight is already running; Esc cancels it".into();
            return true;
        }
        if self.running_process.is_some() {
            self.status = "A process is already running; stop it first".into();
            return true;
        }
        false
    }

    pub(crate) fn begin_download_preflight(
        &mut self,
        name: String,
        parts: Vec<OsString>,
        target: PathBuf,
    ) {
        if self.download_launch_is_busy() {
            return;
        }
        if parts.is_empty() {
            self.status = "Could not build download command".into();
            self.push_download_log("Download command is empty");
            return;
        }

        self.download_preflight_request_id = next_request_id(self.download_preflight_request_id);
        let request_id = self.download_preflight_request_id;
        let mut estimate_parts = parts.clone();
        estimate_parts.push("--estimate-json".into());
        let cancellation = Arc::new(AtomicBool::new(false));
        let worker_cancellation = Arc::clone(&cancellation);
        let worker_target = target.clone();
        let sender = self.sender.clone();
        let worker = thread::spawn(move || {
            let result = run_download_preflight_cancellable(
                estimate_parts,
                &worker_target,
                DOWNLOAD_ESTIMATE_TIMEOUT,
                DOWNLOAD_DISK_TIMEOUT,
                &worker_cancellation,
            )
            .map_err(|error| format!("{error:#}"));
            let _ = sender.send(BackgroundEvent::DownloadPreflight { request_id, result });
        });

        self.status = format!("Checking remote sizes for {name}… · Esc cancels");
        self.push_download_log(format!(
            "Checking remote sizes and disk space for {name} [{}]",
            target.display()
        ));
        self.download_preflight_pending = Some(PendingDownloadPreflight {
            request_id,
            name,
            parts,
            target,
            cancellation,
            worker: Some(worker),
        });
    }

    pub(crate) fn cancel_download_preflight(&mut self) -> bool {
        let Some(pending) = self.download_preflight_pending.as_ref() else {
            return false;
        };
        if !pending.cancellation.swap(true, Ordering::AcqRel) {
            self.status = format!("Cancelling download preflight for {}…", pending.name);
        }
        true
    }

    pub(crate) fn record_download_preflight(
        &mut self,
        target: &Path,
        preflight: &DownloadPreflight,
    ) {
        self.download_disk_request_id = next_request_id(self.download_disk_request_id);
        self.download_disk_space = preflight.disk_space.map_or_else(
            || format!("Disk: unavailable [{}]", target.display()),
            |disk_space| format_disk_space(target, disk_space),
        );
        let totals = &preflight.estimate.totals;
        self.download_estimate_total = (totals.download_bytes > 0).then_some(totals.download_bytes);
        self.download_progress = None;
        self.push_download_log(format!(
            "Estimate: {} to download / {} matched · {} file(s) · {} cached · {} model(s)",
            format_bytes(totals.download_bytes),
            format_bytes(totals.total_bytes),
            totals.matched_files,
            format_bytes(totals.cached_bytes),
            totals.models,
        ));
        if let Some(warning) = &preflight.warning {
            self.push_download_log(format!("Preflight warning: {warning}"));
        }
    }

    pub(crate) fn update_download_progress(&mut self, line: &str) {
        let Some(mut progress) = parse_download_progress_line(line) else {
            return;
        };
        if let Some(total) = self.download_estimate_total.filter(|total| *total > 0) {
            progress.total_bytes = total;
            if progress.downloaded_bytes <= 100 {
                progress.downloaded_bytes = total.saturating_mul(progress.downloaded_bytes) / 100;
            }
        }
        self.download_progress = Some(progress);
    }

    pub(crate) fn download_eta_label(&self) -> Option<String> {
        let progress = self.download_progress?;
        let total = self
            .download_estimate_total
            .filter(|total| *total > 0)
            .unwrap_or(progress.total_bytes);
        let downloaded = progress.downloaded_bytes.min(total);
        let remaining = total.saturating_sub(downloaded);
        if remaining == 0 {
            return Some("ETA done".into());
        }
        let speed = progress
            .speed_bytes_per_second
            .filter(|speed| *speed > 0.0)
            .or_else(|| {
                self.download_started_at.and_then(|started| {
                    let seconds = started.elapsed().as_secs_f64();
                    (seconds > 0.0).then(|| downloaded as f64 / seconds)
                })
            })?;
        let seconds = remaining as f64 / speed;
        if !seconds.is_finite() || seconds < 0.0 {
            return None;
        }
        Some(format!(
            "ETA {}",
            format_duration(Duration::from_secs_f64(seconds))
        ))
    }
}
