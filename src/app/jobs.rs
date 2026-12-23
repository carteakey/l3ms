//! Jobs: starting, stopping, retrying and drawing them, split from app.rs.

use super::*;

impl App {
    pub(crate) fn launch_selected_ops_job(&mut self) {
        self.jobs_ops_confirm = None;
        let Some(spec) = crate::ops_jobs::OPS_JOBS.get(self.jobs_ops_selected) else {
            return;
        };
        match crate::ops_jobs::build_argv(&self.root, spec) {
            Ok(argv) => {
                self.jobs_ops_open = false;
                self.jobs_inspect_log = None;
                self.jobs_errors_only = false;
                self.start_process_from_parts(spec.id.to_owned(), "ops", argv);
            }
            Err(error) => {
                self.jobs_ops_open = false;
                let msg = format!("Ops job {}: {error:#}", spec.id);
                self.status = msg.clone();
                self.error_log
                    .record(crate::error_log::LogLevel::Error, "ops", msg.clone(), None);
                self.push_log(msg);
            }
        }
    }

    pub(crate) fn handle_jobs_key(&mut self, key: KeyEvent) {
        if self.jobs_ops_open {
            let count = crate::ops_jobs::OPS_JOBS.len();
            match key.code {
                KeyCode::Esc | KeyCode::Char('q') => {
                    self.jobs_ops_open = false;
                    self.jobs_ops_confirm = None;
                }
                KeyCode::Up | KeyCode::Char('k') => {
                    self.jobs_ops_selected = self.jobs_ops_selected.saturating_sub(1);
                    self.jobs_ops_confirm = None;
                }
                KeyCode::Down | KeyCode::Char('j') => {
                    if self.jobs_ops_selected + 1 < count {
                        self.jobs_ops_selected += 1;
                    }
                    self.jobs_ops_confirm = None;
                }
                KeyCode::Enter => {
                    let Some(spec) = crate::ops_jobs::OPS_JOBS.get(self.jobs_ops_selected) else {
                        return;
                    };
                    if spec.risk == crate::ops_jobs::OpsRisk::Mutating
                        && self.jobs_ops_confirm != Some(self.jobs_ops_selected)
                    {
                        self.jobs_ops_confirm = Some(self.jobs_ops_selected);
                        self.status = format!("Confirm {}: press Enter again", spec.label);
                    } else {
                        self.launch_selected_ops_job();
                    }
                }
                _ => {}
            }
            return;
        }
        match key.code {
            KeyCode::Up | KeyCode::Char('k') => {
                select_previous_table(&mut self.jobs_state, self.job_history.records().len())
            }
            KeyCode::Down | KeyCode::Char('j') => {
                select_next_table(&mut self.jobs_state, self.job_history.records().len())
            }
            KeyCode::Char('n') | KeyCode::Char('o') => {
                self.jobs_ops_open = true;
                self.jobs_ops_confirm = None;
            }
            KeyCode::Enter | KeyCode::Char('l') => {
                if self.jobs_inspect_log.is_some() {
                    self.jobs_inspect_log = None;
                } else if let Some(selected) = self.jobs_state.selected() {
                    if let Some(job) = self.job_history.records().get(selected) {
                        self.jobs_inspect_log = Some((job.id, job.name.clone()));
                        self.jobs_errors_only = false;
                    }
                }
            }
            KeyCode::Char('e') => {
                self.jobs_inspect_log = None;
                self.jobs_errors_only = !self.jobs_errors_only;
                self.error_log.mark_seen();
                self.status = if self.jobs_errors_only {
                    format!(
                        "Showing captured errors ({})",
                        self.error_log.log_path().display()
                    )
                } else {
                    "Showing all activity".into()
                };
            }
            KeyCode::Char('s') => self.stop_active_job(),
            KeyCode::Char('r') => self.retry_selected_job(),
            KeyCode::Char('C') => self.clear_activity_log("Activity"),
            KeyCode::Char('c') | KeyCode::Delete => {
                if self.can_clear_job_history() {
                    self.clear_job_history();
                } else {
                    self.status = "Cannot clear job history while an operation is running".into();
                }
            }
            KeyCode::Char(character) => {
                if let Some(command) = toolbar::command_for_key(character) {
                    if let Err(error) = self.execute_command(command) {
                        self.status = format!("Jobs: {error:#}");
                    }
                }
            }
            _ => {}
        }
    }

    pub(crate) fn start_process_from_parts(
        &mut self,
        name: String,
        kind: &str,
        parts: Vec<OsString>,
    ) {
        // Read-only checks run beside the main job, one at a time.
        let is_check =
            kind == "ops" && crate::ops_jobs::index_with_risk(&name, OpsRisk::ReadOnly).is_some();
        if is_check && self.running_check.is_some() {
            self.status = "Another check is still running".into();
            return;
        }
        if !is_check && self.download_preflight_pending.is_some() {
            self.status = "A download preflight is running; Esc cancels it".into();
            return;
        }
        if !is_check && self.running_process.is_some() {
            self.status = "A process is already running; stop it first".into();
            return;
        }
        let Some((program, arguments)) = parts.split_first() else {
            return;
        };
        let command_text: Vec<String> = parts
            .iter()
            .map(|part| part.to_string_lossy().into_owned())
            .collect();
        let mut command = Command::new(program);
        command
            .args(arguments)
            .current_dir(&self.root)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        #[cfg(unix)]
        command.process_group(0);

        let spawned = {
            #[cfg(test)]
            let _fixture_guard = crate::control::process::executable_fixture_guard();
            command.spawn()
        };
        let mut child = match spawned {
            Ok(child) => child,
            Err(error) => {
                self.status = format!("Could not start {name}");
                self.error_log.record(
                    crate::error_log::LogLevel::Error,
                    "job",
                    format!("Could not start {name}: {error}"),
                    None,
                );
                if kind == "download" {
                    self.record_download_message(format!("{error:#}"));
                } else {
                    self.push_log(format!("{error:#}"));
                }
                return;
            }
        };

        let script_path = if matches!(kind, "bench" | "maintenance") {
            command_text.get(1).cloned().unwrap_or_default()
        } else {
            String::new()
        };
        let job_id = self.job_history.begin(
            name.clone(),
            kind.into(),
            command_text.clone(),
            kind.into(),
            script_path,
        );
        let process_group = child.id();
        let stdout = child.stdout.take();
        let stderr = child.stderr.take();
        let child = Arc::new(Mutex::new(Some(child)));
        let running = RunningProcess {
            job_id,
            process_group,
            child: Arc::clone(&child),
            stopping: false,
        };
        if is_check {
            self.running_check = Some(running);
        } else {
            self.running_process = Some(running);
        }
        if kind == "download" {
            self.download_started_at = Some(Instant::now());
            self.download_progress = None;
        }
        self.jobs_state.select(Some(0));
        self.persist_jobs("process start");
        self.status = format!("Running {name}");
        let command_line = format!("$ {}", command_text.join(" "));
        if kind == "download" {
            self.record_download_message(command_line);
        } else {
            self.push_log(command_line);
        }

        if let Some(stdout) = stdout {
            stream_reader(stdout, job_id, self.sender.clone());
        }
        if let Some(stderr) = stderr {
            stream_reader(stderr, job_id, self.sender.clone());
        }
        let sender = self.sender.clone();
        thread::spawn(move || loop {
            let result = {
                let mut guard = match child.lock() {
                    Ok(guard) => guard,
                    Err(_) => return,
                };
                match guard.as_mut() {
                    Some(process) => process.try_wait(),
                    None => return,
                }
            };
            match result {
                Ok(Some(status)) => {
                    if let Ok(mut guard) = child.lock() {
                        *guard = None;
                    }
                    let _ = sender.send(BackgroundEvent::ProcessFinished {
                        job_id,
                        exit_code: status.code().unwrap_or(1),
                    });
                    return;
                }
                Ok(None) => thread::sleep(Duration::from_millis(100)),
                Err(error) => {
                    #[cfg(unix)]
                    {
                        let _ = signal_process_group(process_group, "TERM");
                        thread::sleep(Duration::from_millis(250));
                        let _ = signal_process_group(process_group, "KILL");
                    }
                    if let Ok(mut guard) = child.lock() {
                        if let Some(mut process) = guard.take() {
                            let _ = process.kill();
                            let _ = process.wait();
                        }
                    }
                    let _ = sender.send(BackgroundEvent::ProcessLine {
                        job_id,
                        line: format!("process monitor failed: {error}"),
                    });
                    let _ = sender.send(BackgroundEvent::ProcessFinished {
                        job_id,
                        exit_code: 1,
                    });
                    return;
                }
            }
        });
    }

    pub(crate) fn stop_running_process(&mut self) {
        let Some(running) = self
            .running_process
            .as_mut()
            .or(self.running_check.as_mut())
        else {
            self.status = "No process is running".into();
            return;
        };
        if running.stopping {
            self.status = format!("Already stopping; forced after {} s", STOP_GRACE.as_secs());
            return;
        }
        #[cfg(unix)]
        let result = signal_process_group(running.process_group, "TERM").or_else(|group_error| {
            running
                .child
                .lock()
                .map_err(|_| "process lock is poisoned".to_owned())
                .and_then(|mut child| match child.as_mut() {
                    Some(child) => child
                        .kill()
                        .map_err(|error| format!("{group_error}; fallback kill failed: {error}")),
                    None => Ok(()),
                })
        });
        #[cfg(not(unix))]
        let result = running
            .child
            .lock()
            .map_err(|_| "process lock is poisoned".to_owned())
            .and_then(|mut child| match child.as_mut() {
                Some(child) => child.kill().map_err(|error| error.to_string()),
                None => Ok(()),
            });

        #[cfg(unix)]
        if result.is_ok() {
            let process_group = running.process_group;
            let child = Arc::clone(&running.child);
            thread::spawn(move || {
                thread::sleep(STOP_GRACE);
                let still_running = child
                    .lock()
                    .ok()
                    .and_then(|mut child| child.as_mut().and_then(|child| child.try_wait().ok()))
                    .is_some_and(|status| status.is_none());
                if still_running {
                    let _ = signal_process_group(process_group, "KILL");
                }
            });
        }
        self.status = match result {
            Ok(()) => {
                running.stopping = true;
                "Stop requested".into()
            }
            Err(error) => format!("Stop failed: {error}"),
        };
    }

    pub(crate) fn retry_selected_job(&mut self) {
        let Some(index) = self.jobs_state.selected() else {
            return;
        };
        let Some(job) = self.job_history.get(index).cloned() else {
            return;
        };
        if job.is_running() {
            self.status = "The selected job is still running".into();
            return;
        }
        if job.command.is_empty() {
            self.status = "The selected historical job cannot be retried safely".into();
            return;
        }
        if matches!(job.kind.as_str(), "model-load" | "model-unload") {
            let Some(model_id) = job.command.get(2).cloned() else {
                self.status = "Model job has no model identifier".into();
                return;
            };
            self.begin_model_action(model_id, job.kind == "model-load");
            return;
        }
        // A retry of a job that changes something asks again, like the first run.
        if job.kind == "ops" {
            if let Some(index) = crate::ops_jobs::index_with_risk(&job.name, OpsRisk::Mutating) {
                self.jobs_ops_open = true;
                self.jobs_ops_selected = index;
                self.jobs_ops_confirm = Some(index);
                self.status = format!(
                    "Confirm {}: press Enter to run it again",
                    crate::ops_jobs::OPS_JOBS[index].label
                );
                return;
            }
        }
        self.start_process_from_parts(
            format!("{} (retry)", job.name),
            &job.kind,
            job.command.into_iter().map(OsString::from).collect(),
        );
    }

    pub(crate) fn stop_active_job(&mut self) {
        if self.running_process.is_some() || self.running_check.is_some() {
            self.stop_running_process();
        } else if self.download_preflight_pending.is_some() {
            self.cancel_download_preflight();
        } else if self.model_action_pending {
            self.status = "The current llama-swap request cannot be cancelled safely".into();
        } else {
            self.status = "No active job to stop (U in the sidebar unloads the model)".into();
        }
    }

    pub(crate) fn can_clear_job_history(&self) -> bool {
        self.running_process.is_none()
            && self.running_check.is_none()
            && !self.model_action_pending
            && !self
                .job_history
                .records()
                .iter()
                .any(|job| job.is_running())
    }

    pub(crate) fn clear_job_history(&mut self) {
        self.job_history.clear_for_recovery();
        self.jobs_state.select(None);
        self.status = "Job history cleared".into();
        self.persist_jobs("clear");
    }

    pub(crate) fn persist_jobs(&mut self, context: &str) {
        if let Err(error) = self.job_history.persist_in(&self.data_root) {
            self.push_log(format!("Job history {context} save failed: {error:#}"));
        }
    }

    pub(crate) fn finish_job(&mut self, job_id: u64, exit_code: i32) {
        let summary = self.job_history.finish(job_id, exit_code).map(|job| {
            (
                job.name.clone(),
                job.elapsed_label.clone(),
                job.exit_label.clone(),
            )
        });
        if let Some((name, elapsed, exit)) = summary {
            self.status = format!("{name} exited with {exit} after {elapsed}");
            if exit_code != 0 {
                let log_file = crate::error_log::job_log_path(&self.data_root, job_id, &name);
                self.error_log.record(
                    crate::error_log::LogLevel::Error,
                    "job",
                    format!("{name} exited with {exit} after {elapsed}"),
                    Some(log_file.display().to_string()),
                );
            }
            if exit_code == 0 && name == "engine-updates-check" {
                self.refresh_bench_rates();
            }
            self.persist_jobs("finish");
        }
    }

    pub(crate) fn sidebar_job_rows(&self) -> Vec<JobRow> {
        self.job_history
            .records()
            .iter()
            .map(|job| {
                let (dot, dot_style) = sidebar::job_dot(&job.status);
                let subject = if job.name.is_empty() {
                    job.kind.clone()
                } else {
                    format!("{} · {}", job.kind, job.name)
                };
                JobRow {
                    dot,
                    dot_style,
                    label: subject,
                    age: job.elapsed_label.clone(),
                }
            })
            .collect()
    }

    pub(crate) fn draw_jobs(&mut self, frame: &mut Frame, area: Rect) {
        use crate::ui::jobs::{self, JobTableRow, JobsViewData};
        let records = self.job_history.records();
        let running = records
            .iter()
            .filter(|job| job.is_running() || job.status == "queued")
            .count();
        let names: Vec<String> = records.iter().map(|job| job.display_name()).collect();
        let rows: Vec<JobTableRow<'_>> = records
            .iter()
            .zip(&names)
            .map(|(job, name)| {
                let (status_dot, status_style) = sidebar::job_dot(&job.status);
                JobTableRow {
                    id: job.id,
                    kind: job.kind.as_str(),
                    name: name.as_str(),
                    status: job.status.as_str(),
                    status_dot,
                    status_style,
                    started: job.started_label.as_str(),
                    elapsed: job.elapsed_label.as_str(),
                    exit: job.exit_label.as_str(),
                }
            })
            .collect();
        let (title_owned, custom_lines);
        let (activity_title, activity_ref): (&str, &VecDeque<String>) =
            if let Some((job_id, ref job_name)) = self.jobs_inspect_log {
                let tail = self
                    .error_log
                    .read_job_log(job_id, job_name, 80)
                    .map(|(_, lines)| lines.into_iter().collect::<VecDeque<_>>())
                    .unwrap_or_else(|| {
                        VecDeque::from([format!("No saved output for job #{job_id} ({job_name}).")])
                    });
                title_owned = format!("Job #{job_id} log · {job_name}");
                custom_lines = tail;
                (&title_owned, &custom_lines)
            } else if self.jobs_errors_only {
                custom_lines = self.error_log.error_lines();
                ("Errors (persisted)", &custom_lines)
            } else {
                ("Activity", &self.log)
            };
        let data = JobsViewData {
            jobs: &rows,
            running,
            selected: self.jobs_state.selected(),
            activity: activity_ref,
            activity_title,
            errors_only: self.jobs_errors_only,
            headless: self.host.headless,
            timers: &self.host.timers,
        };
        jobs::draw(frame, area, &data);
        if self.jobs_ops_open {
            jobs::draw_ops_modal(
                frame,
                area,
                self.jobs_ops_selected,
                self.host.headless,
                self.jobs_ops_confirm == Some(self.jobs_ops_selected),
            );
        }
    }
}
