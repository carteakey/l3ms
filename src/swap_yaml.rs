//! Deterministic, text-level handling of `llama-swap.yaml`.
//!
//! llama-swap v247 has no runtime enable/disable API, so model enablement is
//! a config edit plus SIGHUP hot-reload. This module keeps that edit
//! deterministic: parse top-level model entries, toggle a `disabled:` line
//! inside the entry block, snapshot the file before writing, then signal the
//! router. No YAML library — the file is house-authored text and the parser
//! only needs the subset of structure we write ourselves.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicU64, Ordering};

use anyhow::{bail, Context, Result};
use serde::{Deserialize, Serialize};

static ATOMIC_WRITE_COUNTER: AtomicU64 = AtomicU64::new(0);

use crate::llama_swap::SwapModel;

/// A top-level model entry parsed from the yaml text.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SwapYamlEntry {
    pub id: String,
    pub disabled: bool,
    /// `unlisted: true`: served on request but hidden from `/v1/models`
    /// (used for short alias entries such as `plat`).
    pub unlisted: bool,
    /// First `-m` (or `--model`) path found in the entry's cmd block.
    pub model_path: Option<String>,
    /// Entry-level `name:` and `description:` scalars.
    pub name: Option<String>,
    pub description: Option<String>,
    /// Entry-level `ttl:` in seconds.
    pub ttl: Option<u64>,
    /// The entry declares its own `proxy:`: a non-OpenAI engine (ComfyUI,
    /// audio.cpp) that llama-swap swaps like a model.
    pub proxy: bool,
    /// The entry's `cmd` with block indentation removed (first `cmd` only).
    pub cmd: String,
    /// Tasks inferred from active flags in the entry's `cmd` value.
    ///
    /// The current serving convention is `--embedding`/`--embeddings` for
    /// embedding profiles, explicit metadata.task for native decisions, and
    /// chat otherwise. Model names and comments are not capability evidence.
    pub tasks: Vec<String>,
}

const MODELS_SECTION: &str = "models:";

/// Byte-range (line indices) of the `models:` section: from the `models:`
/// line to the next top-level (0-indent, non-comment) key. Everything
/// inside is indented, so a 0-indent key definitively ends the section.
fn models_section_span(lines: &[&str]) -> Option<(usize, usize)> {
    let start = lines.iter().position(|line| *line == MODELS_SECTION)?;
    let mut end = lines.len();
    for (offset, line) in lines[start + 1..].iter().enumerate() {
        let trimmed = line.trim_end();
        if trimmed.is_empty() || trimmed.starts_with('#') {
            continue;
        }
        if !trimmed.starts_with(' ') {
            end = start + 1 + offset;
            break;
        }
    }
    Some((start, end))
}

/// Line span (start index of the entry key line, exclusive end) of the
/// top-level entry with key `id`, or `None`. Used by text-level entry edits.
pub(crate) fn entry_span(lines: &[&str], id: &str) -> Option<(usize, usize)> {
    let (section_start, section_end) = models_section_span(lines)?;
    let mut index = section_start + 1;
    while index < section_end {
        let mut end = index + 1;
        while end < section_end && !is_entry_boundary(lines[end]) {
            end += 1;
        }
        if entry_key(lines[index]) == Some(id) {
            return Some((index, end));
        }
        index = end;
    }
    None
}

/// The top-level `macros:` map (`"name": "value"` lines), values unquoted.
pub fn parse_macros(text: &str) -> std::collections::HashMap<String, String> {
    let mut macros = std::collections::HashMap::new();
    let mut inside = false;
    for line in text.lines() {
        let trimmed = line.trim_end();
        if trimmed.is_empty() || trimmed.trim_start().starts_with('#') {
            continue;
        }
        if !trimmed.starts_with(' ') {
            inside = trimmed == "macros:";
            continue;
        }
        if !inside || indentation(trimmed) != 2 {
            continue;
        }
        if let Some((key, value)) = trimmed.trim().split_once(':') {
            let key = unquote_yaml_scalar(key.trim());
            let value = unquote_yaml_scalar(strip_yaml_inline_comment(value.trim()).trim());
            if !key.is_empty() && !value.is_empty() {
                macros.insert(key.to_owned(), value.to_owned());
            }
        }
    }
    macros
}

/// Parse `env:` lists (`KEY=VALUE`) for every active model entry.
pub fn parse_entry_envs(text: &str) -> std::collections::HashMap<String, Vec<String>> {
    let lines: Vec<&str> = text.lines().collect();
    let Some((section_start, section_end)) = models_section_span(&lines) else {
        return std::collections::HashMap::new();
    };
    let mut envs = std::collections::HashMap::new();
    let mut index = section_start + 1;
    while index < section_end {
        let Some(id) = entry_key(lines[index]) else {
            index += 1;
            continue;
        };
        let entry_indent = indentation(lines[index]);
        let mut end = index + 1;
        while end < section_end && !is_entry_boundary(lines[end]) {
            end += 1;
        }
        let body = &lines[index + 1..end];
        let mut values = Vec::new();
        let mut in_env = false;
        for line in body {
            let trimmed = line.trim();
            if trimmed.is_empty() || trimmed.starts_with('#') {
                continue;
            }
            let indent = indentation(line);
            if indent == entry_indent + 2 {
                in_env = trimmed == "env:";
            } else if in_env && indent > entry_indent + 2 {
                if let Some(rest) = trimmed.strip_prefix('-') {
                    let val = unquote_yaml_scalar(strip_yaml_inline_comment(rest.trim()).trim());
                    if !val.is_empty() {
                        values.push(val.to_owned());
                    }
                }
            } else if indent <= entry_indent + 2 {
                in_env = false;
            }
        }
        envs.insert(id.to_owned(), values);
        index = end;
    }
    envs
}

/// Parse every active (non-commented) top-level model entry.
/// Top-level `globalTTL:` in seconds.
pub fn global_ttl(text: &str) -> Option<u64> {
    let value = text.lines().find_map(|l| l.strip_prefix("globalTTL:"))?;
    strip_yaml_inline_comment(value).trim().parse().ok()
}

pub fn parse_entries(text: &str) -> Vec<SwapYamlEntry> {
    let lines: Vec<&str> = text.lines().collect();
    let Some((section_start, section_end)) = models_section_span(&lines) else {
        return Vec::new();
    };

    let mut entries = Vec::new();
    let mut index = section_start + 1;
    while index < section_end {
        let Some(id) = entry_key(lines[index]) else {
            index += 1;
            continue;
        };
        let mut end = index + 1;
        while end < section_end && !is_entry_boundary(lines[end]) {
            end += 1;
        }
        let body = &lines[index + 1..end];
        entries.push(SwapYamlEntry {
            id: id.to_owned(),
            disabled: body.iter().any(|line| is_disabled_line(line)),
            unlisted: body.iter().any(|line| {
                indentation(line) == indentation(lines[index]) + 2
                    && strip_yaml_inline_comment(line.trim()).trim() == "unlisted: true"
            }),
            model_path: body.iter().find_map(|line| model_path(line)),
            name: entry_scalar(body, indentation(lines[index]), "name"),
            description: entry_scalar(body, indentation(lines[index]), "description"),
            ttl: entry_scalar(body, indentation(lines[index]), "ttl")
                .and_then(|value| value.parse().ok()),
            proxy: entry_scalar(body, indentation(lines[index]), "proxy").is_some(),
            cmd: entry_commands(body, indentation(lines[index]))
                .into_iter()
                .next()
                .unwrap_or_default(),
            tasks: inferred_tasks(body, indentation(lines[index])),
        });
        index = end;
    }
    entries
}

fn inferred_tasks(body: &[&str], entry_indent: usize) -> Vec<String> {
    let mut metadata = false;
    for line in body {
        let text = strip_yaml_inline_comment(line.trim());
        if text.is_empty() {
            continue;
        }
        let indent = indentation(line);
        if indent <= entry_indent + 2 {
            metadata = indent == entry_indent + 2 && text == "metadata:";
        } else if metadata && indent == entry_indent + 4 {
            if let Some((key, value)) = text.split_once(':') {
                if key == "task" && unquote_yaml_scalar(value.trim()) == "decision" {
                    return vec!["decision".to_owned()];
                }
            }
        }
    }
    if cmd_has_embedding_flag(body, entry_indent) {
        vec!["embeddings".to_owned()]
    } else {
        vec!["chat".to_owned()]
    }
}

/// Detect embedding mode only in active shell tokens from a `cmd:` value.
/// The parser deliberately handles this narrow YAML/shell subset without
/// treating comments, metadata, descriptions, or quoted option values as
/// executable flags.
/// A one-line scalar `key: value` directly under the entry, unquoted.
fn entry_scalar(body: &[&str], entry_indent: usize, key: &str) -> Option<String> {
    body.iter().find_map(|line| {
        if indentation(line) != entry_indent + 2 {
            return None;
        }
        let (name, value) = line.trim().split_once(':')?;
        if name.trim() != key {
            return None;
        }
        let value = unquote_yaml_scalar(strip_yaml_inline_comment(value.trim()).trim());
        (!value.is_empty()).then(|| value.to_owned())
    })
}

/// Every `cmd` value of an entry, as shell text. Literal and folded blocks
/// keep their lines; malformed block indentation yields no command, since it
/// is not executable input.
fn entry_commands(body: &[&str], entry_indent: usize) -> Vec<String> {
    let mut commands = Vec::new();
    let mut index = 0;
    while index < body.len() {
        let line = body[index];
        let Some((indent, value)) = cmd_value(line, entry_indent + 2) else {
            index += 1;
            continue;
        };

        let value = value.trim();
        let is_block = value.starts_with('|') || value.starts_with('>');
        if is_block {
            index += 1;
            let mut command = String::new();
            let content_indent = body[index..]
                .iter()
                .find(|line| !line.trim().is_empty())
                .map(|line| indentation(line))
                .unwrap_or(indent + 2);
            while index < body.len() {
                let next = body[index];
                if !next.trim().is_empty() && indentation(next) <= indent {
                    break;
                }
                if !next.trim().is_empty() {
                    // Check indentation before slicing so a shorter prefix
                    // followed by UTF-8 text cannot panic at a byte boundary.
                    if indentation(next) < content_indent {
                        return commands;
                    }
                    let Some(content) = next.get(content_indent..) else {
                        return commands;
                    };
                    command.push_str(content);
                }
                command.push('\n');
                index += 1;
            }
            commands.push(command);
        } else {
            // YAML permits one-line `cmd` scalars as well as literal blocks.
            // Remove only an outer YAML quote pair; shell-level quotes inside
            // the value remain visible to the shell token scanner.
            commands.push(unquote_yaml_scalar(strip_yaml_inline_comment(value)).to_owned());
            index += 1;
        }
    }
    commands
}

fn cmd_has_embedding_flag(body: &[&str], entry_indent: usize) -> bool {
    entry_commands(body, entry_indent)
        .iter()
        .any(|command| shell_has_embedding_flag(command))
}

fn cmd_value(line: &str, expected_indent: usize) -> Option<(usize, &str)> {
    let trimmed = line.trim_start();
    if trimmed.is_empty() || trimmed.starts_with('#') {
        return None;
    }
    let (key, value) = trimmed.split_once(':')?;
    let indent = indentation(line);
    (indent == expected_indent && key.trim() == "cmd").then_some((indent, value))
}

fn indentation(line: &str) -> usize {
    line.len() - line.trim_start().len()
}

fn unquote_yaml_scalar(value: &str) -> &str {
    if value.len() >= 2 {
        let bytes = value.as_bytes();
        if (bytes[0] == b'\'' && bytes[value.len() - 1] == b'\'')
            || (bytes[0] == b'"' && bytes[value.len() - 1] == b'"')
        {
            return &value[1..value.len() - 1];
        }
    }
    value
}

fn strip_yaml_inline_comment(value: &str) -> &str {
    let mut quote = None;
    let mut escaped = false;
    let mut previous_whitespace = true;
    for (index, character) in value.char_indices() {
        if escaped {
            escaped = false;
            previous_whitespace = false;
            continue;
        }
        match (quote, character) {
            (Some('"'), '\\') => escaped = true,
            (Some(current), candidate) if current == candidate => quote = None,
            (None, '\'') | (None, '"') => quote = Some(character),
            (None, '#') if previous_whitespace => return &value[..index],
            _ => {}
        }
        previous_whitespace = character.is_whitespace();
    }
    value
}

/// Return whether a shell command contains an active, exact embedding flag.
/// Shell quote removal is applied before matching, then known value-taking
/// options prevent their following argument from being mistaken for a flag.
fn shell_has_embedding_flag(command: &str) -> bool {
    let Ok(tokens) = shell_words::split(command) else {
        // Malformed quoting or a trailing escape is not evidence enough to
        // classify the profile as embeddings.
        return false;
    };
    let mut skip_value = false;
    for token in tokens {
        if skip_value {
            skip_value = false;
            continue;
        }
        if matches!(token.as_str(), "--embedding" | "--embeddings") {
            return true;
        }
        skip_value = option_takes_value(&token);
    }
    false
}

fn option_takes_value(token: &str) -> bool {
    if matches!(token, "-m" | "--model" | "--description") {
        return true;
    }
    crate::param_registry::find_by_flag(token)
        .is_some_and(|index| crate::param_registry::REGISTRY[index].takes_value())
}

/// Parse model entries and merge their config-level state into `models`.
pub fn merge_into(models: &mut [SwapModel], text: &str) {
    let entries = parse_entries(text);
    for model in models.iter_mut() {
        if let Some(entry) = entries.iter().find(|entry| entry.id == model.id) {
            model.disabled = entry.disabled;
            model.size_bytes = entry.model_path.as_deref().and_then(disk_size);
        }
    }
}

/// Toggle `disabled: true` inside the entry block for `id`.
///
/// Disabling inserts `    disabled: true` directly under the entry key.
/// Enabling removes any active `disabled:` line from the block. Commented
/// lines are never touched, matching the house style of commented-out
/// historical config.
pub fn set_disabled(text: &str, id: &str, disable: bool) -> Result<String> {
    let trailing_newline = text.ends_with('\n');
    let lines: Vec<&str> = text.lines().collect();
    let Some((section_start, section_end)) = models_section_span(&lines) else {
        bail!("no models section found");
    };

    let mut index = section_start + 1;
    while index < section_end {
        let Some(entry_id) = entry_key(lines[index]) else {
            index += 1;
            continue;
        };
        let mut end = index + 1;
        while end < section_end && !is_entry_boundary(lines[end]) {
            end += 1;
        }
        if entry_id != id {
            index = end;
            continue;
        }

        let mut updated: Vec<&str> = Vec::with_capacity(lines.len() + 1);
        if disable {
            if lines[index + 1..end]
                .iter()
                .any(|line| is_disabled_line(line))
            {
                return Ok(text.to_owned());
            }
            updated.extend_from_slice(&lines[..index + 1]);
            updated.push("    disabled: true");
            updated.extend_from_slice(&lines[index + 1..]);
        } else {
            updated.extend_from_slice(&lines[..index + 1]);
            updated.extend(
                lines[index + 1..end]
                    .iter()
                    .filter(|line| !is_disabled_line(line)),
            );
            updated.extend_from_slice(&lines[end..]);
        }
        let mut joined = updated.join("\n");
        if trailing_newline {
            joined.push('\n');
        }
        return Ok(joined);
    }

    bail!("model {id:?} not found in llama-swap.yaml");
}

/// Snapshot the yaml beside itself before a write, per repo convention.
pub fn snapshot(path: impl AsRef<Path>) -> Result<PathBuf> {
    let path = path.as_ref();
    let seconds = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs();
    let stamp = format_utc_timestamp(seconds);
    let file_name = path
        .file_name()
        .map(|name| name.to_string_lossy().into_owned())
        .unwrap_or_else(|| "llama-swap.yaml".into());
    let mut candidate = path.with_file_name(format!("{file_name}.bak-{stamp}"));
    let mut suffix = 1u32;
    while candidate.exists() {
        if suffix > 10_000 {
            anyhow::bail!(
                "could not allocate a unique snapshot name for {}",
                path.display()
            );
        }
        candidate = path.with_file_name(format!("{file_name}.bak-{stamp}-{suffix}"));
        suffix += 1;
    }
    fs::copy(path, &candidate).with_context(|| format!("failed to snapshot {}", path.display()))?;
    Ok(candidate)
}

/// Atomically write `content` to `path` via a temporary file in the same directory.
pub fn atomic_write(path: impl AsRef<Path>, content: &str) -> Result<()> {
    use std::io::{ErrorKind, Write};
    let path = path.as_ref();
    let parent = path
        .parent()
        .ok_or_else(|| anyhow::anyhow!("path has no parent: {}", path.display()))?;
    let file_name = path
        .file_name()
        .map(|name| name.to_string_lossy().into_owned())
        .unwrap_or_else(|| "file".into());
    let nonce = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();

    for attempt in 0_u32..100 {
        let counter = ATOMIC_WRITE_COUNTER.fetch_add(1, Ordering::Relaxed);
        let temp = parent.join(format!(
            ".{file_name}.tmp-{}-{nonce}-{counter}-{attempt}",
            std::process::id()
        ));
        let mut file = match std::fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&temp)
        {
            Ok(file) => file,
            Err(error) if error.kind() == ErrorKind::AlreadyExists => continue,
            Err(error) => {
                return Err(error).with_context(|| {
                    format!("failed to create temporary file for {}", path.display())
                })
            }
        };
        let write_result = (|| -> Result<()> {
            file.write_all(content.as_bytes())?;
            file.sync_all()?;
            drop(file);
            fs::rename(&temp, path)
                .with_context(|| format!("failed to replace {}", path.display()))?;
            Ok(())
        })();
        if write_result.is_err() {
            let _ = fs::remove_file(&temp);
        }
        return write_result;
    }
    anyhow::bail!("could not allocate a temporary file for {}", path.display())
}

pub fn format_utc_timestamp(seconds: u64) -> String {
    let days = (seconds / 86_400) as i64;
    let seconds_of_day = seconds % 86_400;
    let hour = seconds_of_day / 3_600;
    let minute = (seconds_of_day % 3_600) / 60;
    let second = seconds_of_day % 60;

    let z = days + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let day_of_era = z - era * 146_097;
    let year_of_era =
        (day_of_era - day_of_era / 1_460 + day_of_era / 36_524 - day_of_era / 146_096) / 365;
    let mut year = year_of_era + era * 400;
    let day_of_year = day_of_era - (365 * year_of_era + year_of_era / 4 - year_of_era / 100);
    let month_prime = (5 * day_of_year + 2) / 153;
    let day = day_of_year - (153 * month_prime + 2) / 5 + 1;
    let month = month_prime + if month_prime < 10 { 3 } else { -9 };
    year += i64::from(month <= 2);

    format!("{year:04}{month:02}{day:02}-{hour:02}{minute:02}{second:02}")
}

/// Default systemd user unit managing the local `llama-swap` router.
pub const DEFAULT_ROUTER_SERVICE_UNIT: &str = "llama-swap.service";

/// Strategy for applying a `llama-swap.yaml` reload to the running router.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum RouterReloadStrategy {
    /// Restart the managed systemd user service whenever a model is resident
    /// (or loading) so the old backend releases fixed port `:8089` before
    /// startup preload runs; send `SIGHUP` when nothing is resident.
    #[default]
    RestartWhenResident,
    /// Always restart the managed systemd user service.
    AlwaysRestartService,
    /// Always send `SIGHUP` to the router process.
    AlwaysSighup,
}

/// Process and polling configuration for router reload / restart operations.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RouterReloadConfig {
    pub strategy: RouterReloadStrategy,
    pub service_unit: String,
    pub poll_interval: std::time::Duration,
    pub systemctl_bin: PathBuf,
    pub journalctl_bin: PathBuf,
    pub pgrep_bin: PathBuf,
    pub kill_bin: PathBuf,
}

impl Default for RouterReloadConfig {
    fn default() -> Self {
        Self {
            strategy: RouterReloadStrategy::RestartWhenResident,
            service_unit: DEFAULT_ROUTER_SERVICE_UNIT.to_owned(),
            poll_interval: std::time::Duration::from_millis(500),
            systemctl_bin: PathBuf::from("systemctl"),
            journalctl_bin: PathBuf::from("journalctl"),
            pgrep_bin: PathBuf::from("pgrep"),
            kill_bin: PathBuf::from("kill"),
        }
    }
}

fn run_process(bin: &Path, args: &[&str]) -> std::io::Result<std::process::Output> {
    #[cfg(test)]
    let _fixture_guard = crate::control::process::executable_fixture_guard();
    Command::new(bin).args(args).output()
}

fn output_detail(output: &std::process::Output) -> String {
    let stderr = String::from_utf8_lossy(&output.stderr).trim().to_owned();
    if !stderr.is_empty() {
        return stderr;
    }
    let stdout = String::from_utf8_lossy(&output.stdout).trim().to_owned();
    if !stdout.is_empty() {
        return stdout;
    }
    "no output".into()
}

fn service_main_pid(config: &RouterReloadConfig) -> Option<i32> {
    if config.service_unit.is_empty() {
        return None;
    }
    let output = run_process(
        &config.systemctl_bin,
        &[
            "--user",
            "show",
            "-p",
            "MainPID",
            "--value",
            &config.service_unit,
        ],
    )
    .ok()?;
    if !output.status.success() {
        return None;
    }
    String::from_utf8_lossy(&output.stdout)
        .trim()
        .parse::<i32>()
        .ok()
        .filter(|pid| *pid > 1)
}

fn verify_router_service_active(config: &RouterReloadConfig) -> Result<()> {
    let output = run_process(
        &config.systemctl_bin,
        &["--user", "is-active", &config.service_unit],
    )
    .with_context(|| format!("failed to check {} via systemctl", config.service_unit))?;
    let state = String::from_utf8_lossy(&output.stdout).trim().to_owned();
    if !output.status.success() || state != "active" {
        bail!(
            "{} is not active ({}): {}",
            config.service_unit,
            output.status,
            output_detail(&output)
        );
    }
    Ok(())
}

/// Restart the managed `llama-swap.service` systemd user unit and confirm it
/// enters the `active` state.
pub fn restart_router_service(config: &RouterReloadConfig) -> Result<()> {
    let output = run_process(
        &config.systemctl_bin,
        &["--user", "restart", &config.service_unit],
    )
    .with_context(|| {
        format!(
            "failed to run systemctl restart for {}",
            config.service_unit
        )
    })?;
    if !output.status.success() {
        bail!(
            "failed to restart {} ({}): {}",
            config.service_unit,
            output.status,
            output_detail(&output)
        );
    }
    verify_router_service_active(config)
}

/// SIGHUP the running llama-swap router so config edits hot-reload.
pub fn reload_router() -> Result<usize> {
    reload_router_with_config(&RouterReloadConfig::default())
}

/// SIGHUP the managed `llama-swap.service` MainPID (falling back to
/// `pgrep -x llama-swap` when no active systemd unit PID is available).
/// Returns an error if `kill` exits unsuccessfully rather than counting it as
/// signalled.
pub fn reload_router_with_config(config: &RouterReloadConfig) -> Result<usize> {
    let pids = if let Some(pid) = service_main_pid(config) {
        vec![pid]
    } else {
        let output =
            run_process(&config.pgrep_bin, &["-x", "llama-swap"]).context("failed to run pgrep")?;
        let text = String::from_utf8_lossy(&output.stdout);
        let parsed: Vec<i32> = text
            .lines()
            .filter_map(|line| line.trim().parse::<i32>().ok())
            .filter(|pid| *pid > 1)
            .collect();
        if !output.status.success() {
            if output.status.code() == Some(1) && parsed.is_empty() {
                bail!("no running llama-swap process found");
            }
            bail!(
                "pgrep failed ({}): {}",
                output.status,
                output_detail(&output)
            );
        }
        parsed
    };
    if pids.is_empty() {
        bail!("no running llama-swap process found");
    }
    let mut signalled = 0;
    for pid in pids {
        let pid_str = pid.to_string();
        let output =
            run_process(&config.kill_bin, &["-HUP", &pid_str]).context("failed to run kill")?;
        if !output.status.success() {
            bail!(
                "failed to signal llama-swap pid {pid} with SIGHUP ({}): {}",
                output.status,
                output_detail(&output)
            );
        }
        signalled += 1;
    }
    Ok(signalled)
}

/// Model ids under `hooks: on_startup: preload:` — loaded after every start
/// and every reload of the router.
pub fn startup_preload(text: &str) -> Vec<String> {
    let mut in_hooks = false;
    let mut in_preload = false;
    let mut ids = Vec::new();
    for line in text.lines() {
        let trimmed = line.trim();
        if trimmed.is_empty() || trimmed.starts_with('#') {
            continue;
        }
        let indent = line.len() - line.trim_start().len();
        if indent == 0 {
            in_hooks = trimmed == "hooks:";
            in_preload = false;
        } else if in_hooks && trimmed == "preload:" {
            in_preload = true;
        } else if in_preload {
            let Some(item) = trimmed.strip_prefix("- ") else {
                in_preload = false;
                continue;
            };
            ids.push(item.trim().trim_matches('"').trim_matches('\'').to_owned());
        }
    }
    ids
}

/// Journal cursor before a reload, so only lines written after the signal are
/// scanned. `None` when the journal is unreadable; the reload then relies on
/// the router listing alone.
fn journal_cursor(config: &RouterReloadConfig) -> Option<String> {
    let output = run_process(
        &config.journalctl_bin,
        &[
            "--user",
            "-u",
            &config.service_unit,
            "-n",
            "0",
            "--show-cursor",
        ],
    )
    .ok()?;
    if !output.status.success() {
        return None;
    }
    String::from_utf8_lossy(&output.stdout)
        .lines()
        .find_map(|line| line.strip_prefix("-- cursor: "))
        .map(|cursor| cursor.trim().to_owned())
}

/// First router log line after `cursor` that reports a failed config load/reload.
fn journal_reload_failure(config: &RouterReloadConfig, cursor: &str) -> Option<String> {
    let output = run_process(
        &config.journalctl_bin,
        &[
            "--user",
            "-u",
            &config.service_unit,
            "-o",
            "cat",
            "--no-pager",
            "--after-cursor",
            cursor,
        ],
    )
    .ok()?;
    if !output.status.success() {
        return None;
    }
    String::from_utf8_lossy(&output.stdout)
        .lines()
        .find(|line| {
            let lower = line.to_ascii_lowercase();
            lower.contains("failed to reload config") || lower.contains("failed to load config")
        })
        .map(|line| line.trim().to_owned())
}

/// Reload or restart the router, then confirm recovery.
///
/// With the default strategy (`RestartWhenResident`), a resident or loading
/// model triggers a targeted `systemctl --user restart llama-swap.service` so
/// the old backend releases fixed port `:8089` before startup preload runs;
/// when nothing is resident, `SIGHUP` hot-reloads the router. Returns a
/// one-line summary naming the confirmation signal.
pub fn reload_router_confirmed(
    client: &crate::llama_swap::SwapClient,
    resident: Option<&str>,
    timeout: std::time::Duration,
) -> Result<String> {
    reload_router_confirmed_with_config(client, resident, timeout, &RouterReloadConfig::default())
}

/// Configurable version of [`reload_router_confirmed`].
pub fn reload_router_confirmed_with_config(
    client: &crate::llama_swap::SwapClient,
    resident: Option<&str>,
    timeout: std::time::Duration,
    config: &RouterReloadConfig,
) -> Result<String> {
    let effective_resident = match resident {
        Some(id) => Some(id.to_owned()),
        None if config.strategy == RouterReloadStrategy::RestartWhenResident => {
            client.list_models().ok().and_then(|models| {
                models
                    .into_iter()
                    .find(|model| {
                        let state = model.model_state();
                        state.is_loaded() || state.is_loading()
                    })
                    .map(|model| model.id)
            })
        }
        None => None,
    };

    let use_service_restart = match config.strategy {
        RouterReloadStrategy::RestartWhenResident => effective_resident.is_some(),
        RouterReloadStrategy::AlwaysRestartService => true,
        RouterReloadStrategy::AlwaysSighup => false,
    };

    let cursor = journal_cursor(config);
    if use_service_restart {
        restart_router_service(config)?;
        let deadline = std::time::Instant::now() + timeout;
        loop {
            if let Some(line) = cursor
                .as_deref()
                .and_then(|cursor| journal_reload_failure(config, cursor))
            {
                bail!("router failed to load config after restart: {line}");
            }
            match client.list_models() {
                Ok(models) => {
                    // Allow journald/systemd one poll interval after the first
                    // HTTP answer so a delayed post-start config error is never
                    // missed before reporting success.
                    let wait = config
                        .poll_interval
                        .min(deadline.saturating_duration_since(std::time::Instant::now()));
                    if !wait.is_zero() {
                        std::thread::sleep(wait);
                    }
                    if let Some(line) = cursor
                        .as_deref()
                        .and_then(|cursor| journal_reload_failure(config, cursor))
                    {
                        bail!("router failed to load config after restart: {line}");
                    }
                    verify_router_service_active(config)?;
                    let detail = match effective_resident.as_deref() {
                        Some(id) => format!(
                            "evicted {id}, {} model(s) listed, router answering",
                            models.len()
                        ),
                        None => format!("{} model(s) listed, router answering", models.len()),
                    };
                    return Ok(format!(
                        "Router restarted ({}) · {detail}",
                        config.service_unit
                    ));
                }
                Err(error) => {
                    if let Err(service_error) = verify_router_service_active(config) {
                        if let Some(line) = cursor
                            .as_deref()
                            .and_then(|cursor| journal_reload_failure(config, cursor))
                        {
                            bail!("{service_error:#}: {line}");
                        }
                        return Err(service_error);
                    }
                    let now = std::time::Instant::now();
                    if now >= deadline {
                        bail!(
                            "router service {} restarted but did not answer within {}s ({error:#}); check `journalctl --user -u {}`",
                            config.service_unit,
                            timeout.as_secs(),
                            config.service_unit
                        );
                    }
                    std::thread::sleep(config.poll_interval.min(deadline - now));
                }
            }
        }
    }

    let signalled = reload_router_with_config(config)?;
    let deadline = std::time::Instant::now() + timeout;
    loop {
        let now = std::time::Instant::now();
        let wait = config
            .poll_interval
            .min(deadline.saturating_duration_since(now));
        if !wait.is_zero() {
            std::thread::sleep(wait);
        }
        if let Some(line) = cursor
            .as_deref()
            .and_then(|cursor| journal_reload_failure(config, cursor))
        {
            bail!("router rejected the new config and kept the old one: {line}");
        }
        if let Ok(models) = client.list_models() {
            let evicted = effective_resident.as_deref().is_none_or(|id| {
                !models
                    .iter()
                    .any(|model| model.id == id && model.model_state().is_loaded())
            });
            if evicted {
                return Ok(format!(
                    "Router reloaded ({signalled} process signalled) · {}",
                    if effective_resident.is_some() {
                        "resident model evicted, router answering"
                    } else {
                        "router answering; nothing was resident"
                    }
                ));
            }
        }
        if std::time::Instant::now() >= deadline {
            let reason = if effective_resident.is_some() {
                "the resident model is still loaded"
            } else {
                "the router did not answer /v1/models"
            };
            bail!(
                "reload signalled but not confirmed within {}s: {reason}; check `journalctl --user -u {}`",
                timeout.as_secs(),
                config.service_unit
            );
        }
    }
}

/// Match a top-level (exactly 2-space indented, non-comment) entry key line
/// under `models:` and return its unquoted id. Model entries are mappings,
/// so the key must end with a bare colon — scalar children like
/// `preload: [...]` under sibling top-level blocks are skipped.
fn entry_key(line: &str) -> Option<&str> {
    let rest = line.strip_prefix("  ")?;
    if rest.starts_with(' ') || rest.starts_with('#') {
        return None;
    }
    let colon = rest.find(':')?;
    if !rest[colon + 1..].trim().is_empty() {
        return None;
    }
    let key = rest[..colon].trim();
    if key.is_empty() || key.contains(' ') {
        return None;
    }
    let key = key.strip_prefix('"').unwrap_or(key);
    let key = key.strip_suffix('"').unwrap_or(key);
    Some(key)
}

fn is_entry_boundary(line: &str) -> bool {
    entry_key(line).is_some()
}

fn is_disabled_line(line: &str) -> bool {
    let trimmed = line.trim_start();
    trimmed.starts_with("disabled:")
        && trimmed
            .trim_start_matches("disabled:")
            .trim()
            .starts_with("true")
}

fn model_path(line: &str) -> Option<String> {
    let trimmed = line.trim_start();
    if trimmed.starts_with('#') {
        return None;
    }
    let tokens: Vec<&str> = trimmed.split_whitespace().collect();
    tokens
        .windows(2)
        .find(|pair| pair[0] == "-m" || pair[0] == "--model")
        .and_then(|pair| {
            let path = pair[1];
            (!path.is_empty() && !path.starts_with('-')).then(|| path.to_owned())
        })
}

/// Size in bytes of the model file at `raw`, expanding GGUF shard sets so a
/// `-00001-of-00033.gguf` entry reports the full shard set size. When `raw`
/// points to a bundle directory, sums weight files inside (`.gguf`,
/// `.safetensors`, `.bin`, `.pt`, `.pth`, `.onnx`).
pub fn disk_size(raw: &str) -> Option<u64> {
    let path = Path::new(raw.trim());
    if let Some(((start, end), count)) = shard_span(&path.file_name()?.to_string_lossy()) {
        if count > 1 {
            let summed = sum_shards(path, start, end);
            if summed.is_some() {
                return summed;
            }
        }
    }
    let meta = fs::metadata(path).ok()?;
    if meta.is_file() {
        return Some(meta.len());
    }
    if meta.is_dir() {
        let mut total = 0u64;
        let mut found = false;
        sum_dir_weights(path, 0, &mut total, &mut found);
        return found.then_some(total);
    }
    None
}

fn is_weight_file(path: &Path) -> bool {
    path.extension()
        .and_then(|ext| ext.to_str())
        .is_some_and(|ext| {
            matches!(
                ext.to_ascii_lowercase().as_str(),
                "gguf" | "safetensors" | "bin" | "pt" | "pth" | "onnx"
            )
        })
}

fn sum_dir_weights(dir: &Path, depth: usize, total: &mut u64, found: &mut bool) {
    if depth > 3 {
        return;
    }
    let Ok(entries) = fs::read_dir(dir) else {
        return;
    };
    for entry in entries.flatten() {
        let name = entry.file_name();
        if name.to_string_lossy().starts_with('.') {
            continue;
        }
        let path = entry.path();
        let Ok(meta) = fs::metadata(&path) else {
            continue;
        };
        if meta.is_dir() {
            sum_dir_weights(&path, depth + 1, total, found);
        } else if meta.is_file() && is_weight_file(&path) {
            *total += meta.len();
            *found = true;
        }
    }
}

/// Sum every sibling shard matching `prefix*-of-NNNNN.gguf` where the prefix
/// and suffix have the same length as the reference shard's name.
fn sum_shards(path: &Path, index_start: usize, index_end: usize) -> Option<u64> {
    let file_name = path.file_name()?.to_string_lossy().into_owned();
    let prefix = &file_name[..index_start];
    let suffix = &file_name[index_end..];
    let parent = path.parent()?;
    let mut total = 0u64;
    let mut found = false;
    for entry in fs::read_dir(parent).ok()?.flatten() {
        let name = entry.file_name().to_string_lossy().into_owned();
        if name.len() == file_name.len() && name.starts_with(prefix) && name.ends_with(suffix) {
            total += entry.metadata().ok()?.len();
            found = true;
        }
    }
    found.then_some(total)
}

/// Match names shaped `*-NNNNN-of-NNNNN.gguf` and return the digit span of
/// the shard index plus the shard count.
fn shard_span(file_name: &str) -> Option<((usize, usize), usize)> {
    let of = file_name.find("-of-")?;
    let index_start = file_name[..of]
        .char_indices()
        .rev()
        .take_while(|(_, character)| character.is_ascii_digit())
        .map(|(index, _)| index)
        .last()?;
    if index_start == of {
        return None;
    }
    let index: usize = file_name[index_start..of].parse().ok()?;
    let count: usize = file_name[of + 4..]
        .chars()
        .take_while(|character| character.is_ascii_digit())
        .collect::<String>()
        .parse()
        .ok()?;
    (index <= count).then_some(((index_start, of), count))
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DeletedConfig {
    pub id: String,
    pub deleted_at: String,
    pub yaml_block: String,
}

const DELETED_CONFIGS_FILE: &str = ".local/deleted-configs.json";

/// Members of `exclusive: false` groups: small models that run beside the main
/// one, so a loaded one says nothing about what holds the GPU.
pub fn side_models(yaml: &str) -> Vec<String> {
    let mut found = Vec::new();
    let mut members: Vec<String> = Vec::new();
    let mut shared = false;
    let mut in_groups = false;
    for line in yaml.lines().chain(["end:"]) {
        let text = line.trim();
        if text.is_empty() || text.starts_with('#') {
            continue;
        }
        let indent = line.len() - line.trim_start().len();
        // A new group, or the end of the section, closes the last group.
        if indent <= 2 && !text.starts_with('-') {
            if shared {
                found.append(&mut members);
            }
            members.clear();
            shared = false;
        }
        if indent == 0 {
            in_groups = text == "groups:";
        } else if in_groups {
            if let Some(member) = text.strip_prefix("- ") {
                members.push(member.trim().trim_matches(['"', '\'']).to_owned());
            } else if text == "exclusive: false" {
                shared = true;
            }
        }
    }
    found
}

/// Top-level sections outside `models:` and `macros:` (`groups`, `hooks`)
/// that reference `id` in list items.
pub fn entry_references(text: &str, id: &str) -> Vec<&'static str> {
    let mut refs = Vec::new();
    let mut section: Option<&'static str> = None;
    for line in text.lines() {
        let stripped = strip_yaml_inline_comment(line);
        let trimmed = stripped.trim();
        if trimmed.is_empty() {
            continue;
        }
        if !line.starts_with(' ') {
            let name = trimmed.trim_end_matches(':');
            section = match name {
                "groups" => Some("groups"),
                "hooks" => Some("hooks"),
                "models" | "macros" => None,
                _ => Some("other"),
            };
            continue;
        }
        let Some(sec) = section else {
            continue;
        };
        let matched = if let Some(item) = trimmed.strip_prefix("- ") {
            unquote_yaml_scalar(item.trim()) == id
        } else if let (Some(open), Some(close)) = (trimmed.find('['), trimmed.rfind(']')) {
            open < close
                && trimmed[open + 1..close]
                    .split(',')
                    .any(|item| unquote_yaml_scalar(item.trim()) == id)
        } else {
            false
        };
        if matched && !refs.contains(&sec) {
            refs.push(sec);
        }
    }
    refs
}

/// Remove the top-level entry `id` from `models:` without touching trailing
/// blank lines or comments that belong to the next entry or section. Returns
/// `(updated_yaml, removed_block)`.
pub fn remove_entry(text: &str, id: &str) -> Result<(String, String)> {
    let trailing_newline = text.ends_with('\n');
    let lines: Vec<&str> = text.lines().collect();
    let Some((start, raw_end)) = entry_span(&lines, id) else {
        bail!("model {id:?} not found in llama-swap.yaml");
    };
    // Trailing blanks and comments at the entry-key indent (or shallower) are
    // banners for whatever follows, so they stay. A deeper comment belongs to
    // this entry: left behind, it would read as part of the previous entry's
    // `cmd: |` block.
    let key_indent = leading_spaces(lines[start]);
    let mut content_end = raw_end;
    while content_end > start + 1 && {
        let line = lines[content_end - 1];
        line.trim().is_empty()
            || (line.trim_start().starts_with('#') && leading_spaces(line) <= key_indent)
    } {
        content_end -= 1;
    }
    let removed_block = lines[start..content_end].join("\n");
    let skip_to = if content_end < lines.len() && lines[content_end].trim().is_empty() {
        content_end + 1
    } else {
        content_end
    };
    let mut updated = Vec::with_capacity(lines.len());
    updated.extend_from_slice(&lines[..start]);
    updated.extend_from_slice(&lines[skip_to..]);
    let mut joined = updated.join("\n");
    if trailing_newline && !joined.is_empty() {
        joined.push('\n');
    }
    Ok((joined, removed_block))
}

fn leading_spaces(line: &str) -> usize {
    line.len() - line.trim_start_matches(' ').len()
}

/// Re-insert a previously removed model block at the end of `models:` before
/// any trailing section banner comments.
pub fn insert_entry(text: &str, id: &str, block: &str) -> Result<String> {
    let trailing_newline = text.ends_with('\n');
    let lines: Vec<&str> = text.lines().collect();
    if entry_span(&lines, id).is_some() {
        bail!("model {id:?} already exists in llama-swap.yaml");
    }
    let Some((section_start, section_end)) = models_section_span(&lines) else {
        bail!("no models section found");
    };
    let mut insert_at = section_end;
    while insert_at > section_start + 1
        && (lines[insert_at - 1].trim().is_empty()
            || lines[insert_at - 1].trim_start().starts_with('#'))
    {
        insert_at -= 1;
    }
    let mut updated = Vec::with_capacity(lines.len() + block.lines().count() + 2);
    updated.extend_from_slice(&lines[..insert_at]);
    if insert_at > section_start + 1 && !lines[insert_at - 1].trim().is_empty() {
        updated.push("");
    }
    updated.extend(block.lines());
    if insert_at < lines.len() && !lines[insert_at].trim().is_empty() {
        updated.push("");
    }
    updated.extend_from_slice(&lines[insert_at..]);
    let mut joined = updated.join("\n");
    if trailing_newline {
        joined.push('\n');
    }
    Ok(joined)
}

pub fn load_deleted_configs(root: &Path) -> Result<Vec<DeletedConfig>> {
    let path = root.join(DELETED_CONFIGS_FILE);
    if !path.exists() {
        return Ok(Vec::new());
    }
    let raw = fs::read_to_string(&path).with_context(|| format!("read {}", path.display()))?;
    serde_json::from_str(&raw).with_context(|| format!("parse {}", path.display()))
}

pub fn save_deleted_configs(root: &Path, items: &[DeletedConfig]) -> Result<()> {
    let path = root.join(DELETED_CONFIGS_FILE);
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).with_context(|| format!("create {}", parent.display()))?;
    }
    let json = serde_json::to_string_pretty(items)?;
    atomic_write(&path, &format!("{json}\n"))
}

#[cfg(test)]
mod tests {
    #[test]
    fn side_models_come_only_from_non_exclusive_groups() {
        let yaml = "models:\n  a:\n    aliases:\n      - \"x\"\ngroups:\n  side:\n    exclusive: false\n    members:\n      - \"embed\"\n      - triage\n  big:\n    exclusive: true\n    members:\n      - main\nhooks:\n  on_startup:\n    preload:\n      - main\n";
        assert_eq!(side_models(yaml), ["embed", "triage"]);
        assert!(side_models("models:\n  a:\n    cmd: x\n").is_empty());
    }

    #[test]
    fn startup_preload_lists_the_hook_ids() {
        let yaml = "models:\n  a:\n    preload:\n      - \"not-this\"\n\
                    hooks:\n  # note\n  on_startup:\n    preload:\n      - \"plat\"\n      - other\n\
                    groups:\n  g: {}\n";
        assert_eq!(startup_preload(yaml), vec!["plat", "other"]);
        assert!(startup_preload("models: {}\n").is_empty());
    }

    #[test]
    fn entry_facts_come_from_entry_level_keys_and_the_cmd_block() {
        let yaml = "models:\n  \"m\":\n    name: \"Model M\"\n    description: 'A model' # note\n    ttl: 3600\n    metadata:\n      name: nested\n    cmd: |\n      ${server}\n      -m /m.gguf -c 4096\n  \"engine\":\n    cmd: >-\n      engine --port ${PORT}\n    proxy: http://127.0.0.1:${PORT}\n";
        let entries = super::parse_entries(yaml);
        assert_eq!(entries[0].name.as_deref(), Some("Model M"));
        assert_eq!(entries[0].description.as_deref(), Some("A model"));
        assert_eq!(entries[0].ttl, Some(3600));
        assert!(!entries[0].proxy);
        assert_eq!(entries[0].cmd, "${server}\n-m /m.gguf -c 4096\n");
        assert!(entries[1].proxy);
        assert_eq!(entries[1].name, None);
        assert!(entries[1].cmd.starts_with("engine --port"));
    }

    #[test]
    fn macros_are_read_from_the_top_level_map_only() {
        let yaml = "macros:\n  # binaries\n  \"llama_server\":  \"${env.L3MS_ROOT}/vendor/llama.cpp/build/bin/llama-server\"\n  cpu_range: 0-11 # pinned\nmodels:\n  \"m\":\n    cmd: x\n";
        let macros = super::parse_macros(yaml);
        assert_eq!(macros.len(), 2);
        assert_eq!(
            macros.get("llama_server").map(String::as_str),
            Some("${env.L3MS_ROOT}/vendor/llama.cpp/build/bin/llama-server")
        );
        assert_eq!(macros.get("cpu_range").map(String::as_str), Some("0-11"));
    }

    #[test]
    fn unlisted_is_read_only_from_the_entry_level() {
        let yaml = "models:\n  \"plat\":\n    unlisted: true # alias\n    cmd: |\n      llama-server -m /m.gguf\n  \"full\":\n    metadata:\n      unlisted: true\n    cmd: llama-server\n";
        let entries = super::parse_entries(yaml);
        assert_eq!(entries.len(), 2);
        assert!(entries[0].unlisted);
        assert!(!entries[1].unlisted);
    }

    use super::*;

    const SAMPLE: &str = r#"apiKeys: []
startPort: 10001

models:
  "alpha":
    name: "Alpha"
    cmd: |
      llama-server -m /models/alpha/model.gguf --port ${PORT}

  "beta-shard":
    name: "Beta"
    cmd: |
      llama-server
      -m /models/beta/beta-00001-of-00003.gguf
      --port ${PORT}

on_startup:
  preload: []
"#;
    #[test]
    fn parses_entries_with_state_and_paths() {
        let entries = parse_entries(SAMPLE);
        assert_eq!(entries.len(), 2);
        assert_eq!(entries[0].id, "alpha");
        assert_eq!(entries[0].tasks, vec!["chat"]);
        assert!(!entries[0].disabled);
        assert_eq!(
            entries[0].model_path.as_deref(),
            Some("/models/alpha/model.gguf")
        );
        assert_eq!(entries[1].id, "beta-shard");
        assert_eq!(
            entries[1].model_path.as_deref(),
            Some("/models/beta/beta-00001-of-00003.gguf")
        );
    }

    #[test]
    fn skips_commented_and_top_level_keys() {
        let text = "models:\n  # \"old\":\n  #   cmd: x\nother: 1\n";
        assert!(parse_entries(text).is_empty());
        assert!(parse_entries("no models here").is_empty());
    }

    #[test]
    fn explicit_native_decision_metadata_is_not_chat_or_comment_inference() {
        let entries = parse_entries(
            r#"models:
  "decision":
    metadata:
      task: 'decision' # explicit capability
    cmd: llama-server -m native.gguf
  "chat":
    description: "task: decision"
    # metadata:
    #   task: decision
    cmd: |
      llama-server --alias decision
"#,
        );
        assert_eq!(entries[0].tasks, vec!["decision"]);
        assert_eq!(entries[1].tasks, vec!["chat"]);
    }

    #[test]
    fn infers_embedding_tasks_from_active_cmd_flags_only() {
        let text = r#"models:
  "embed-singular":
    cmd: |
      llama-server -m /models/one.gguf
      --embedding
      --port ${PORT}
  "embed-plural":
    cmd: llama-server --embeddings # enable vector output
  "chat-model":
    cmd: |
      llama-server -m /models/chat.gguf --port ${PORT}
"#;

        let entries = parse_entries(text);
        assert_eq!(entries.len(), 3);
        assert_eq!(entries[0].tasks, vec!["embeddings"]);
        assert_eq!(entries[1].tasks, vec!["embeddings"]);
        assert_eq!(entries[2].tasks, vec!["chat"]);
    }

    #[test]
    fn ignores_embedding_text_in_comments_quoted_values_and_metadata() {
        let text = r#"models:
  "ordinary":
    description: "--embedding"
    metadata:
      cmd: --embeddings
    cmd: |
      llama-server --alias "--embedding" --description "Use --embeddings"
      --port ${PORT} # --embedding is only a comment
      # --embeddings is an old commented flag
  # "archived-embed":
  #   cmd: |
  #     llama-server --embedding
"#;

        let entries = parse_entries(text);
        assert_eq!(entries.len(), 1);
        assert_eq!(entries[0].id, "ordinary");
        assert!(!entries[0].disabled);
        assert_eq!(entries[0].tasks, vec!["chat"]);
    }

    #[test]
    fn honors_quoted_flag_argv_and_skips_known_option_values() {
        let text = r#"models:
  "quoted-flag":
    cmd: |
      llama-server "--embedding"
  "quoted-model-path":
    cmd: |
      llama-server -m "--embedding"
  "quoted-alias":
    cmd: |
      llama-server --alias "--embeddings"
  "quoted-description":
    cmd: |
      llama-server --description "--embedding"
  "continued-flag":
    cmd: |
      llama-server --embed\
      ding
  "unterminated-quote":
    cmd: |
      llama-server "--embedding
"#;

        let entries = parse_entries(text);
        assert_eq!(entries.len(), 6);
        assert_eq!(entries[0].tasks, vec!["embeddings"]);
        assert_eq!(entries[1].tasks, vec!["chat"]);
        assert_eq!(entries[2].tasks, vec!["chat"]);
        assert_eq!(entries[3].tasks, vec!["chat"]);
        assert_eq!(entries[4].tasks, vec!["embeddings"]);
        assert_eq!(entries[5].tasks, vec!["chat"]);
    }

    #[test]
    fn malformed_unicode_block_indentation_does_not_panic_or_infer_a_task() {
        let text = "models:\n  vector:\n    cmd: |\n        llama-server\n      界 --embedding\n";
        let entries = parse_entries(text);
        assert_eq!(entries.len(), 1);
        assert_eq!(entries[0].tasks, vec!["chat"]);
    }

    #[test]
    fn disabled_embedding_entry_remains_disabled_and_keeps_inferred_task() {
        let text = r#"models:
  "archived-embed":
    disabled: true
    cmd: |
      llama-server --embedding
"#;

        let entries = parse_entries(text);
        assert_eq!(entries.len(), 1);
        assert!(entries[0].disabled);
        assert_eq!(entries[0].tasks, vec!["embeddings"]);
    }

    #[test]
    fn scalar_children_of_sibling_blocks_are_not_entries() {
        let text = "models:\n  \"alpha\":\n    cmd: x\nhooks:\n  on_startup:\n    preload:\n      - \"m\"\n";
        let entries = parse_entries(text);
        assert_eq!(entries.len(), 1);
        assert_eq!(entries[0].id, "alpha");
    }

    #[test]
    fn round_trips_disable_and_enable() {
        let disabled = set_disabled(SAMPLE, "alpha", true).unwrap();
        assert!(disabled.contains("  \"alpha\":\n    disabled: true\n"));
        let entries = parse_entries(&disabled);
        assert!(entries[0].disabled);

        let enabled = set_disabled(&disabled, "alpha", false).unwrap();
        assert_eq!(enabled, SAMPLE);
        assert!(!parse_entries(&enabled)[0].disabled);
    }

    #[test]
    fn disable_is_idempotent_and_unknown_model_errors() {
        let once = set_disabled(SAMPLE, "beta-shard", true).unwrap();
        assert_eq!(set_disabled(&once, "beta-shard", true).unwrap(), once);
        assert!(set_disabled(SAMPLE, "missing", true).is_err());
        assert!(set_disabled("other: 1", "alpha", true).is_err());
    }

    #[test]
    fn enable_without_flag_is_noop() {
        assert_eq!(set_disabled(SAMPLE, "alpha", false).unwrap(), SAMPLE);
    }

    #[test]
    fn shard_span_matches_gguf_shard_names() {
        let name = "model-00001-of-00033.gguf";
        let ((start, end), count) = shard_span(name).unwrap();
        assert_eq!(count, 33);
        assert_eq!(&name[..start], "model-");
        assert_eq!(&name[end..], "-of-00033.gguf");
        assert!(shard_span("model.gguf").is_none());
        assert!(shard_span("model-00001-of-00033.bin").is_some());
    }

    #[test]
    fn disk_size_sums_shards() {
        let temp = tempfile::tempdir().unwrap();
        let dir = temp.path();
        for name in ["m-00001-of-00003.gguf", "m-00002-of-00003.gguf"] {
            fs::write(dir.join(name), vec![0u8; 10]).unwrap();
        }
        assert_eq!(
            disk_size(dir.join("m-00001-of-00003.gguf").to_str().unwrap()),
            Some(20)
        );
        fs::write(dir.join("single.gguf"), vec![0u8; 7]).unwrap();
        assert_eq!(
            disk_size(dir.join("single.gguf").to_str().unwrap()),
            Some(7)
        );
        assert_eq!(
            disk_size(dir.join("missing-00001-of-00003.gguf").to_str().unwrap()),
            None
        );
    }

    #[test]
    fn disk_size_sums_weight_files_in_directory() {
        let temp = tempfile::tempdir().unwrap();
        let bundle = temp.path().join("ACE-Step-1.5");
        let cache = bundle.join(".cache");
        fs::create_dir_all(&cache).unwrap();
        fs::write(bundle.join("a.gguf"), vec![0u8; 100]).unwrap();
        fs::write(bundle.join("b.safetensors"), vec![0u8; 250]).unwrap();
        fs::write(bundle.join("readme.md"), vec![0u8; 999]).unwrap();
        fs::write(cache.join("ignored.gguf"), vec![0u8; 500]).unwrap();
        assert_eq!(disk_size(bundle.to_str().unwrap()), Some(350));
    }

    #[test]
    fn merge_into_fills_disabled_and_size() {
        let temp = tempfile::tempdir().unwrap();
        let model_file = temp.path().join("model.gguf");
        fs::write(&model_file, vec![0u8; 5]).unwrap();
        let text = format!(
            "models:\n  \"alpha\":\n    disabled: true\n    cmd: |\n      -m {}\n",
            model_file.display()
        );
        let mut models = vec![SwapModel {
            id: "alpha".into(),
            state: "unloaded".into(),
            name: String::new(),
            description: String::new(),
            created: None,
            disabled: false,
            size_bytes: None,
        }];
        merge_into(&mut models, &text);
        assert!(models[0].disabled);
        assert_eq!(models[0].size_bytes, Some(5));
    }

    #[test]
    fn format_utc_timestamp_matches_known_dates() {
        assert_eq!(format_utc_timestamp(0), "19700101-000000");
        assert_eq!(format_utc_timestamp(1_709_164_800), "20240229-000000");
    }

    #[test]
    fn snapshot_and_atomic_write_round_trip() {
        let temp = tempfile::tempdir().unwrap();
        let target = temp.path().join("llama-swap.yaml");
        atomic_write(&target, "models: {}\n").unwrap();
        assert_eq!(fs::read_to_string(&target).unwrap(), "models: {}\n");

        let backup = snapshot(&target).unwrap();
        assert!(backup.is_file());
        assert_eq!(fs::read_to_string(&backup).unwrap(), "models: {}\n");

        atomic_write(&target, "models:\n  a: {}\n").unwrap();
        assert_eq!(fs::read_to_string(&target).unwrap(), "models:\n  a: {}\n");
        assert_eq!(fs::read_to_string(&backup).unwrap(), "models: {}\n");
    }

    #[test]
    fn remove_and_insert_entry_round_trips_without_touching_neighbor_comments() {
        let yaml = "\
models:
  \"alpha\":
    ttl: 60
    cmd: |
      llama-server -m /m/alpha.gguf

  # ===========================================================================
  # Next model group
  # ===========================================================================
  \"beta\":
    cmd: |
      llama-server -m /m/beta.gguf

  # ===========================================================================
  # Groups banner
  # ===========================================================================
groups:
  co-resident:
    members:
      - \"beta\"
";
        let (removed_yaml, block) = remove_entry(yaml, "alpha").unwrap();
        assert!(removed_yaml.contains("# Next model group"));
        assert!(removed_yaml.contains("# Groups banner"));
        assert!(!removed_yaml.contains("/m/alpha.gguf"));
        assert_eq!(parse_entries(&removed_yaml).len(), 1);
        assert_eq!(parse_entries(&removed_yaml)[0].id, "beta");

        let restored = insert_entry(&removed_yaml, "alpha", &block).unwrap();
        assert!(restored.contains("# Groups banner"));
        let entries = parse_entries(&restored);
        assert_eq!(entries.len(), 2);
        assert!(entries.iter().any(|e| e.id == "alpha" && e.ttl == Some(60)));
        assert!(insert_entry(&restored, "alpha", &block).is_err());
    }

    #[test]
    fn remove_entry_takes_its_own_trailing_comments_with_it() {
        let yaml = "\
models:
  \"alpha\":
    cmd: |
      llama-server -m /m/alpha.gguf
  \"beta\":
    cmd: |
      llama-server -m /m/beta.gguf
      # --draft-max 8

  # Banner for gamma
  \"gamma\":
    cmd: llama-server
";
        let (removed_yaml, block) = remove_entry(yaml, "beta").unwrap();
        assert!(!removed_yaml.contains("--draft-max"), "{removed_yaml}");
        assert!(
            removed_yaml.contains("# Banner for gamma"),
            "{removed_yaml}"
        );
        assert!(block.ends_with("      # --draft-max 8"), "{block}");
        let restored = insert_entry(&removed_yaml, "beta", &block).unwrap();
        assert!(restored.contains("      # --draft-max 8"));
        assert_eq!(parse_entries(&restored).len(), 3);
    }

    #[test]
    fn entry_references_detects_groups_and_hooks_preload() {
        let yaml = "\
models:
  \"alpha\":
    cmd: llama-server
  \"beta\":
    cmd: llama-server
groups:
  co-resident:
    members:
      - \"alpha\"
hooks:
  on_startup:
    preload:
      - \"alpha\"
";
        assert_eq!(entry_references(yaml, "alpha"), vec!["groups", "hooks"]);
        assert!(entry_references(yaml, "beta").is_empty());
    }

    #[test]
    fn deleted_configs_round_trip_in_temp_dir() {
        let temp = tempfile::tempdir().unwrap();
        assert!(load_deleted_configs(temp.path()).unwrap().is_empty());
        let items = vec![DeletedConfig {
            id: "alpha".into(),
            deleted_at: "20261207-153000".into(),
            yaml_block: "  \"alpha\":\n    cmd: llama-server".into(),
        }];
        save_deleted_configs(temp.path(), &items).unwrap();
        assert_eq!(load_deleted_configs(temp.path()).unwrap(), items);
    }

    #[cfg(unix)]
    mod router_reload_tests {
        use super::*;
        use std::io::{Read, Write};
        use std::net::TcpListener;
        use std::os::unix::fs::PermissionsExt;
        use std::sync::atomic::{AtomicBool, Ordering};
        use std::sync::Arc;
        use std::time::Duration;

        fn write_fake_bin(dir: &Path, name: &str, body: &str) -> PathBuf {
            let _guard = crate::control::process::executable_fixture_guard();
            let path = dir.join(name);
            fs::write(&path, format!("#!/bin/sh\n{body}\n")).unwrap();
            let mut perms = fs::metadata(&path).unwrap().permissions();
            perms.set_mode(0o755);
            fs::set_permissions(&path, perms).unwrap();
            path
        }

        fn mock_models_server(
            responses: Vec<(&'static str, &'static str)>,
        ) -> (
            crate::llama_swap::SwapClient,
            Arc<AtomicBool>,
            std::thread::JoinHandle<()>,
        ) {
            let listener = TcpListener::bind("127.0.0.1:0").unwrap();
            let addr = listener.local_addr().unwrap();
            listener.set_nonblocking(true).unwrap();
            let stop = Arc::new(AtomicBool::new(false));
            let stop_flag = Arc::clone(&stop);
            let handle = std::thread::spawn(move || {
                let mut index = 0usize;
                let deadline = std::time::Instant::now() + Duration::from_secs(5);
                while !stop_flag.load(Ordering::Relaxed) && std::time::Instant::now() < deadline {
                    match listener.accept() {
                        Ok((mut stream, _)) => {
                            let _ = stream.set_read_timeout(Some(Duration::from_secs(1)));
                            let mut buf = [0u8; 2048];
                            let _ = stream.read(&mut buf);
                            let (status, body) = responses
                                .get(index)
                                .copied()
                                .unwrap_or_else(|| *responses.last().unwrap());
                            index = index.saturating_add(1);
                            let reply = format!(
                                "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                                body.len()
                            );
                            let _ = stream.write_all(reply.as_bytes());
                        }
                        Err(err)
                            if err.kind() == std::io::ErrorKind::WouldBlock
                                || err.kind() == std::io::ErrorKind::Interrupted =>
                        {
                            std::thread::sleep(Duration::from_millis(5));
                        }
                        Err(_) => break,
                    }
                }
            });
            let client =
                crate::llama_swap::SwapClient::local_direct(&format!("http://{addr}"), None)
                    .unwrap();
            (client, stop, handle)
        }

        fn base_config(dir: &Path) -> RouterReloadConfig {
            RouterReloadConfig {
                strategy: RouterReloadStrategy::RestartWhenResident,
                service_unit: DEFAULT_ROUTER_SERVICE_UNIT.to_owned(),
                poll_interval: Duration::from_millis(10),
                systemctl_bin: write_fake_bin(dir, "systemctl", "exit 1"),
                journalctl_bin: write_fake_bin(dir, "journalctl", "exit 1"),
                pgrep_bin: write_fake_bin(dir, "pgrep", "exit 1"),
                kill_bin: write_fake_bin(dir, "kill", "exit 1"),
            }
        }

        #[test]
        fn reload_router_returns_error_when_kill_exits_unsuccessfully() {
            let temp = tempfile::tempdir().unwrap();
            let mut config = base_config(temp.path());
            config.pgrep_bin = write_fake_bin(temp.path(), "pgrep", "echo 4242");
            config.kill_bin = write_fake_bin(
                temp.path(),
                "kill",
                "echo 'kill: (4242) - Operation not permitted' >&2\nexit 1",
            );

            let error = reload_router_with_config(&config).unwrap_err();
            let text = format!("{error:#}");
            assert!(text.contains("4242"), "{text}");
            assert!(text.contains("Operation not permitted"), "{text}");
        }

        #[test]
        fn reload_router_prefers_managed_service_main_pid_and_checks_kill_status() {
            let temp = tempfile::tempdir().unwrap();
            let kill_log = temp.path().join("kill.log");
            let pgrep_marker = temp.path().join("pgrep.called");
            let mut config = base_config(temp.path());
            config.systemctl_bin = write_fake_bin(
                temp.path(),
                "systemctl",
                "if [ \"$2\" = \"show\" ]; then echo 5150; exit 0; fi\nexit 1",
            );
            config.pgrep_bin = write_fake_bin(
                temp.path(),
                "pgrep",
                &format!("touch '{}'\necho 9999", pgrep_marker.display()),
            );
            config.kill_bin = write_fake_bin(
                temp.path(),
                "kill",
                &format!("echo \"$*\" >> '{}'\nexit 0", kill_log.display()),
            );

            assert_eq!(reload_router_with_config(&config).unwrap(), 1);
            assert!(!pgrep_marker.exists(), "should not fall back to pgrep");
            assert_eq!(fs::read_to_string(&kill_log).unwrap().trim(), "-HUP 5150");

            // Failing kill on the managed MainPID must also error, never return Ok(1).
            config.kill_bin =
                write_fake_bin(temp.path(), "kill", "echo 'no such process' >&2\nexit 1");
            let error = reload_router_with_config(&config).unwrap_err();
            assert!(format!("{error:#}").contains("5150"), "{error:#}");
        }

        #[test]
        fn reload_router_confirmed_restarts_service_when_resident_and_verifies_recovery() {
            let temp = tempfile::tempdir().unwrap();
            let systemctl_log = temp.path().join("systemctl.log");
            let kill_marker = temp.path().join("kill.called");
            let mut config = base_config(temp.path());
            config.systemctl_bin = write_fake_bin(
                temp.path(),
                "systemctl",
                &format!(
                    "echo \"$*\" >> '{}'\ncase \"$2\" in\n  restart) exit 0 ;;\n  is-active) echo active; exit 0 ;;\n  *) exit 1 ;;\nesac",
                    systemctl_log.display()
                ),
            );
            config.kill_bin = write_fake_bin(
                temp.path(),
                "kill",
                &format!("touch '{}'\nexit 0", kill_marker.display()),
            );

            // First poll returns 503 while restarting; second returns 200 after recovery.
            let (client, stop, server) = mock_models_server(vec![
                ("503 Service Unavailable", r#"{"error":"restarting"}"#),
                (
                    "200 OK",
                    r#"{"data":[{"id":"qwen4-35b-a3b","state":"loading"}]}"#,
                ),
            ]);

            let summary = reload_router_confirmed_with_config(
                &client,
                Some("qwen4-35b-a3b"),
                Duration::from_secs(2),
                &config,
            )
            .unwrap();
            stop.store(true, Ordering::Relaxed);
            server.join().unwrap();

            assert!(
                summary.contains("Router restarted (llama-swap.service)"),
                "{summary}"
            );
            assert!(summary.contains("evicted qwen4-35b-a3b"), "{summary}");
            assert!(
                !kill_marker.exists(),
                "resident reload must not send SIGHUP"
            );
            let calls = fs::read_to_string(&systemctl_log).unwrap();
            assert!(
                calls.contains("--user restart llama-swap.service"),
                "{calls}"
            );
            assert!(
                calls.contains("--user is-active llama-swap.service"),
                "{calls}"
            );
        }

        #[test]
        fn reload_router_confirmed_detects_live_resident_model_and_restarts_service() {
            let temp = tempfile::tempdir().unwrap();
            let systemctl_log = temp.path().join("systemctl.log");
            let kill_marker = temp.path().join("kill.called");
            let mut config = base_config(temp.path());
            config.systemctl_bin = write_fake_bin(
                temp.path(),
                "systemctl",
                &format!(
                    "echo \"$*\" >> '{}'\ncase \"$2\" in\n  restart) exit 0 ;;\n  is-active) echo active; exit 0 ;;\n  *) exit 1 ;;\nesac",
                    systemctl_log.display()
                ),
            );
            config.kill_bin = write_fake_bin(
                temp.path(),
                "kill",
                &format!("touch '{}'\nexit 0", kill_marker.display()),
            );

            // Pre-flight query sees a loaded model even though caller passed None.
            let (client, stop, server) = mock_models_server(vec![
                (
                    "200 OK",
                    r#"{"data":[{"id":"qwen4-35b-a3b","state":"loaded"}]}"#,
                ),
                (
                    "200 OK",
                    r#"{"data":[{"id":"qwen4-35b-a3b","state":"unloaded"}]}"#,
                ),
            ]);

            let summary =
                reload_router_confirmed_with_config(&client, None, Duration::from_secs(2), &config)
                    .unwrap();
            stop.store(true, Ordering::Relaxed);
            server.join().unwrap();

            assert!(
                summary.contains("Router restarted (llama-swap.service)"),
                "{summary}"
            );
            assert!(!kill_marker.exists());
            let calls = fs::read_to_string(&systemctl_log).unwrap();
            assert!(
                calls.contains("--user restart llama-swap.service"),
                "{calls}"
            );
        }

        #[test]
        fn reload_router_confirmed_errors_when_service_restart_or_activation_fails() {
            let temp = tempfile::tempdir().unwrap();
            let mut config = base_config(temp.path());
            config.systemctl_bin = write_fake_bin(
                temp.path(),
                "systemctl",
                "echo 'Job for llama-swap.service failed.' >&2\nexit 1",
            );
            let client =
                crate::llama_swap::SwapClient::local_direct("http://127.0.0.1:9", None).unwrap();

            let err = reload_router_confirmed_with_config(
                &client,
                Some("qwen4-35b-a3b"),
                Duration::from_millis(200),
                &config,
            )
            .unwrap_err();
            let text = format!("{err:#}");
            assert!(
                text.contains("failed to restart llama-swap.service"),
                "{text}"
            );
            assert!(
                text.contains("Job for llama-swap.service failed."),
                "{text}"
            );

            // restart exits 0, but is-active reports failed.
            config.systemctl_bin = write_fake_bin(
                temp.path(),
                "systemctl",
                "case \"$2\" in\n  restart) exit 0 ;;\n  is-active) echo failed; exit 3 ;;\n  *) exit 1 ;;\nesac",
            );
            let err = reload_router_confirmed_with_config(
                &client,
                Some("qwen4-35b-a3b"),
                Duration::from_millis(200),
                &config,
            )
            .unwrap_err();
            let text = format!("{err:#}");
            assert!(text.contains("is not active"), "{text}");
            assert!(text.contains("failed"), "{text}");
        }

        #[test]
        fn reload_router_confirmed_uses_sighup_when_nothing_is_resident() {
            let temp = tempfile::tempdir().unwrap();
            let kill_log = temp.path().join("kill.log");
            let mut config = base_config(temp.path());
            config.systemctl_bin = write_fake_bin(
                temp.path(),
                "systemctl",
                "if [ \"$2\" = \"show\" ]; then echo 6160; exit 0; fi\necho unexpected-restart >&2\nexit 1",
            );
            config.kill_bin = write_fake_bin(
                temp.path(),
                "kill",
                &format!("echo \"$*\" >> '{}'\nexit 0", kill_log.display()),
            );

            let (client, stop, server) = mock_models_server(vec![(
                "200 OK",
                r#"{"data":[{"id":"qwen4-35b-a3b","state":"unloaded"}]}"#,
            )]);

            let summary =
                reload_router_confirmed_with_config(&client, None, Duration::from_secs(2), &config)
                    .unwrap();
            stop.store(true, Ordering::Relaxed);
            server.join().unwrap();

            assert!(
                summary.contains("Router reloaded (1 process signalled)"),
                "{summary}"
            );
            assert_eq!(fs::read_to_string(&kill_log).unwrap().trim(), "-HUP 6160");
        }

        #[test]
        fn global_ttl_is_top_level_only() {
            let yaml = "# globalTTL: 1\nglobalTTL: 600 # ten minutes\nmodels:\n  a:\n    ttl: 5\n";
            assert_eq!(global_ttl(yaml), Some(600));
            assert_eq!(global_ttl("models:\n  a:\n    globalTTL: 5\n"), None);
        }

        #[test]
        fn reload_router_confirmed_catches_journal_failure_after_first_successful_poll() {
            let temp = tempfile::tempdir().unwrap();
            let journal_marker = temp.path().join("journal.first_read");
            let mut config = base_config(temp.path());
            config.systemctl_bin = write_fake_bin(
                temp.path(),
                "systemctl",
                "case \"$2\" in\n  restart) exit 0 ;;\n  is-active) echo active; exit 0 ;;\n  *) exit 1 ;;\nesac",
            );
            // Emit a cursor initially; return empty on the first post-restart
            // journal read (before HTTP poll), then surface the delayed config
            // failure on the post-poll re-check.
            config.journalctl_bin = write_fake_bin(
                temp.path(),
                "journalctl",
                &format!(
                    "for arg in \"$@\"; do\n  if [ \"$arg\" = \"--show-cursor\" ]; then\n    echo '-- cursor: s=test-cursor-1'\n    exit 0\n  fi\ndone\nif [ ! -f '{}' ]; then\n  touch '{}'\n  exit 0\nfi\necho 'level=ERROR msg=\"failed to load config: missing weight file\"'\nexit 0",
                    journal_marker.display(),
                    journal_marker.display()
                ),
            );

            let (client, stop, server) = mock_models_server(vec![("200 OK", r#"{"data":[]}"#)]);

            let err = reload_router_confirmed_with_config(
                &client,
                Some("qwen4-35b-a3b"),
                Duration::from_secs(2),
                &config,
            )
            .unwrap_err();
            stop.store(true, Ordering::Relaxed);
            server.join().unwrap();

            let text = format!("{err:#}");
            assert!(
                text.contains("router failed to load config after restart"),
                "{text}"
            );
            assert!(text.contains("missing weight file"), "{text}");
        }
    }
}
