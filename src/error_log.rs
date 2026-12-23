//! Persistent structured error/event capture (`<data_root>/logs/l3ms.jsonl`)
//! and per-job stdout/stderr log files (`<data_root>/logs/jobs/<id>-<name>.log`).
//!
//! Keeps an in-memory ring of recent entries for the Jobs view (`e` errors-only
//! filter) while appending size-rotated JSONL records to disk so failures survive
//! restarts and crashes.

use std::collections::{HashMap, HashSet, VecDeque};
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use serde::{Deserialize, Serialize};

const MAX_MEMORY_ENTRIES: usize = 200;
const MAX_JSONL_BYTES: u64 = 2 * 1024 * 1024;
const MAX_JOB_LOG_BYTES: u64 = 512 * 1024;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum LogLevel {
    Info,
    Warn,
    Error,
}

impl LogLevel {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::Info => "info",
            Self::Warn => "warn",
            Self::Error => "error",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ErrorEntry {
    pub ts_unix: u64,
    pub level: LogLevel,
    pub source: String,
    pub message: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub context: Option<String>,
}

impl ErrorEntry {
    /// Human-readable single-line display for the Jobs activity pane.
    pub fn display_line(&self) -> String {
        let mut out = format!("[{}:{}] {}", self.level.as_str(), self.source, self.message);
        if let Some(ctx) = self.context.as_deref().filter(|s| !s.is_empty()) {
            out.push_str(&format!(" ({ctx})"));
        }
        out
    }
}

/// Sanitize a job name into a safe filename slug.
pub fn safe_slug(name: &str) -> String {
    let mut out = String::with_capacity(name.len().min(48));
    for ch in name.chars() {
        if out.len() >= 48 {
            break;
        }
        if ch.is_ascii_alphanumeric() || ch == '-' || ch == '_' {
            out.push(ch);
        } else {
            out.push('_');
        }
    }
    let trimmed = out.trim_matches('_');
    if trimmed.is_empty() {
        "job".to_owned()
    } else {
        trimmed.to_owned()
    }
}

pub fn jsonl_path(data_root: &Path) -> PathBuf {
    data_root.join("logs").join("l3ms.jsonl")
}

pub fn job_log_path(data_root: &Path, job_id: u64, job_name: &str) -> PathBuf {
    data_root
        .join("logs")
        .join("jobs")
        .join(format!("{job_id}-{}.log", safe_slug(job_name)))
}

fn unix_now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_secs())
}

fn append_jsonl(path: &Path, entry: &ErrorEntry) {
    let Some(parent) = path.parent() else {
        return;
    };
    if fs::create_dir_all(parent).is_err() {
        return;
    }
    if fs::metadata(path).is_ok_and(|meta| meta.len() >= MAX_JSONL_BYTES) {
        let rotated = path.with_extension("jsonl.1");
        let _ = fs::rename(path, rotated);
    }
    let Ok(line) = serde_json::to_string(entry) else {
        return;
    };
    if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(path) {
        let _ = writeln!(file, "{line}");
    }
}

/// Install a panic hook that restores terminal state (if TUI was active) and
/// appends a structured panic entry to `<data_root>/logs/l3ms.jsonl` before
/// delegating to stderr.
pub fn install_panic_hook() {
    let default_hook = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        // Restore raw mode / alternate screen so a panic never leaves the TTY mangled.
        let _ = crossterm::execute!(
            std::io::stdout(),
            crossterm::event::DisableBracketedPaste,
            crossterm::terminal::LeaveAlternateScreen
        );
        let _ = crossterm::terminal::disable_raw_mode();

        let payload = if let Some(s) = info.payload().downcast_ref::<&str>() {
            (*s).to_owned()
        } else if let Some(s) = info.payload().downcast_ref::<String>() {
            s.clone()
        } else {
            "panic".to_owned()
        };
        let location = info
            .location()
            .map(|loc| format!("{}:{}:{}", loc.file(), loc.line(), loc.column()));
        if let Ok(data_root) = crate::state_store::data_root() {
            let entry = ErrorEntry {
                ts_unix: unix_now(),
                level: LogLevel::Error,
                source: "panic".into(),
                message: payload,
                context: location,
            };
            append_jsonl(&jsonl_path(&data_root), &entry);
        }
        default_hook(info);
    }));
}

/// Durable error/event log owned by `App`.
pub struct ErrorLog {
    data_root: PathBuf,
    entries: VecDeque<ErrorEntry>,
    unread_errors: usize,
    last_dedup: HashMap<String, String>,
    seen_failed_requests: HashSet<String>,
}

impl ErrorLog {
    pub fn new(data_root: PathBuf) -> Self {
        let mut entries = VecDeque::new();
        let path = jsonl_path(&data_root);
        if let Ok(text) = fs::read_to_string(&path) {
            for line in text.lines().rev().take(MAX_MEMORY_ENTRIES) {
                if let Ok(entry) = serde_json::from_str::<ErrorEntry>(line) {
                    entries.push_front(entry);
                }
            }
        }
        Self {
            data_root,
            entries,
            unread_errors: 0,
            last_dedup: HashMap::new(),
            seen_failed_requests: HashSet::new(),
        }
    }

    pub fn data_root(&self) -> &Path {
        &self.data_root
    }

    pub fn log_path(&self) -> PathBuf {
        jsonl_path(&self.data_root)
    }

    pub fn entries(&self) -> &VecDeque<ErrorEntry> {
        &self.entries
    }

    pub fn unread_errors(&self) -> usize {
        self.unread_errors
    }

    pub fn mark_seen(&mut self) {
        self.unread_errors = 0;
    }

    pub fn record(
        &mut self,
        level: LogLevel,
        source: &str,
        message: impl Into<String>,
        context: Option<String>,
    ) {
        let entry = ErrorEntry {
            ts_unix: unix_now(),
            level,
            source: source.to_owned(),
            message: message.into(),
            context,
        };
        append_jsonl(&jsonl_path(&self.data_root), &entry);
        if level == LogLevel::Error {
            self.unread_errors = self.unread_errors.saturating_add(1);
        }
        self.entries.push_back(entry);
        while self.entries.len() > MAX_MEMORY_ENTRIES {
            self.entries.pop_front();
        }
    }

    /// Record a periodic background error only when its message changes for `key`.
    pub fn record_dedup(
        &mut self,
        key: &str,
        level: LogLevel,
        source: &str,
        message: impl Into<String>,
        context: Option<String>,
    ) {
        let msg = message.into();
        if self.last_dedup.get(key).is_some_and(|prev| prev == &msg) {
            return;
        }
        self.last_dedup.insert(key.to_owned(), msg.clone());
        self.record(level, source, msg, context);
    }

    /// Clear dedup state for `key` once the subsystem recovers.
    pub fn clear_dedup(&mut self, key: &str) {
        self.last_dedup.remove(key);
    }

    /// Capture non-2xx router request failures once per `(time, model, status)`.
    pub fn observe_request_records(&mut self, records: &[crate::activity::RequestRecord]) {
        for rec in records {
            if rec.ok() || rec.client_left() || rec.status_code == 0 {
                continue;
            }
            let sig = format!("{}|{}|{}", rec.time, rec.model, rec.status_code);
            if self.seen_failed_requests.insert(sig) {
                if self.seen_failed_requests.len() > 500 {
                    self.seen_failed_requests.clear();
                }
                self.record(
                    LogLevel::Error,
                    "inference",
                    format!("{} returned HTTP {}", rec.model, rec.status_code),
                    Some(format!("at {}", rec.time)),
                );
            }
        }
    }

    /// Append one stdout/stderr line to a bounded per-job log file.
    pub fn append_job_line(&self, job_id: u64, job_name: &str, line: &str) {
        let path = job_log_path(&self.data_root, job_id, job_name);
        let Some(parent) = path.parent() else {
            return;
        };
        if fs::create_dir_all(parent).is_err() {
            return;
        }
        if fs::metadata(&path).is_ok_and(|meta| meta.len() >= MAX_JOB_LOG_BYTES) {
            return;
        }
        if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(&path) {
            let _ = writeln!(file, "{line}");
        }
    }

    /// Read the last `max_lines` of a persisted job log file, if present.
    pub fn read_job_log(
        &self,
        job_id: u64,
        job_name: &str,
        max_lines: usize,
    ) -> Option<(PathBuf, Vec<String>)> {
        let path = job_log_path(&self.data_root, job_id, job_name);
        let text = fs::read_to_string(&path).ok()?;
        let lines: Vec<String> = text.lines().map(str::to_owned).collect();
        let skip = lines.len().saturating_sub(max_lines);
        Some((path, lines[skip..].to_vec()))
    }

    /// Lines formatted for the Jobs Activity pane when errors-only filter is active.
    pub fn error_lines(&self) -> VecDeque<String> {
        self.entries
            .iter()
            .filter(|e| matches!(e.level, LogLevel::Error | LogLevel::Warn))
            .map(ErrorEntry::display_line)
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn records_persists_dedups_and_reloads_jsonl() {
        let temp = tempfile::tempdir().unwrap();
        let mut log = ErrorLog::new(temp.path().to_path_buf());
        log.record_dedup("router", LogLevel::Error, "router", "timeout", None);
        log.record_dedup("router", LogLevel::Error, "router", "timeout", None);
        assert_eq!(log.entries().len(), 1);
        assert_eq!(log.unread_errors(), 1);

        log.clear_dedup("router");
        log.record_dedup(
            "router",
            LogLevel::Error,
            "router",
            "timeout",
            Some("retry".into()),
        );
        assert_eq!(log.entries().len(), 2);
        assert_eq!(log.unread_errors(), 2);

        log.mark_seen();
        assert_eq!(log.unread_errors(), 0);

        let reloaded = ErrorLog::new(temp.path().to_path_buf());
        assert_eq!(reloaded.entries().len(), 2);
        assert_eq!(reloaded.entries()[0].source, "router");
        assert_eq!(reloaded.entries()[1].context.as_deref(), Some("retry"));
    }

    #[test]
    fn persists_and_reads_per_job_output_tail() {
        let temp = tempfile::tempdir().unwrap();
        let log = ErrorLog::new(temp.path().to_path_buf());
        for i in 1..=5 {
            log.append_job_line(14, "bench/qwen4:test", &format!("line {i}"));
        }
        let (path, tail) = log.read_job_log(14, "bench/qwen4:test", 3).unwrap();
        assert!(path.ends_with("14-bench_qwen4_test.log"), "{path:?}");
        assert_eq!(tail, vec!["line 3", "line 4", "line 5"]);
    }

    #[test]
    fn observes_failed_inference_requests_once() {
        let temp = tempfile::tempdir().unwrap();
        let mut log = ErrorLog::new(temp.path().to_path_buf());
        let recs = vec![
            crate::activity::RequestRecord {
                time: "15:00:01".into(),
                model: "nemochonk".into(),
                status_code: 500,
                ..Default::default()
            },
            crate::activity::RequestRecord {
                time: "15:00:02".into(),
                model: "nemochonk".into(),
                status_code: 200,
                ..Default::default()
            },
            crate::activity::RequestRecord {
                time: "15:00:03".into(),
                model: "cohere".into(),
                status_code: 499,
                ..Default::default()
            },
        ];
        log.observe_request_records(&recs);
        log.observe_request_records(&recs);
        assert_eq!(log.entries().len(), 1);
        assert!(log.entries()[0].message.contains("HTTP 500"));
    }
}
