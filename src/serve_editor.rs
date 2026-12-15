//! The serve-config editor: one model's serving settings as a list of typed
//! fields, edited with dropdowns and checked input, reviewed as a diff and
//! saved with a backup and the repo's config check.
//!
//! `serve_config` knows the settings and edits the text in place; this
//! module holds the editing session (what changed, what is selected, which
//! dropdown is open) and the save. `ui::config_editor` draws it and `app.rs`
//! routes keys and runs the apply step (restart + smoke test).

use std::path::{Path, PathBuf};

use anyhow::{bail, Context, Result};

use crate::serve_config::{self, Field, Kind, Schema, Target};

/// The file a model's settings live in.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Source {
    /// The entry's `cmd: |` block in `llama-swap.yaml`.
    Yaml { path: PathBuf },
    /// The Strata JSON config the entry's `--config` names.
    Strata { path: PathBuf },
}

impl Source {
    pub fn path(&self) -> &Path {
        match self {
            Self::Yaml { path } | Self::Strata { path } => path,
        }
    }
}

/// A dropdown entry: a value, or one of the two actions every dropdown ends
/// with.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Choice {
    Value(String),
    /// Remove the setting so the engine default applies.
    Default,
    /// Type a value by hand.
    Custom,
}

impl Choice {
    pub fn label(&self, default: Option<&str>) -> String {
        match self {
            Self::Value(value) => value.clone(),
            Self::Default => match default {
                Some(default) => format!("engine default ({default})"),
                None => "engine default (remove)".into(),
            },
            Self::Custom => "custom…".into(),
        }
    }
}

#[derive(Debug, Clone, PartialEq)]
pub enum Mode {
    Browse,
    /// A dropdown over the selected field.
    Pick {
        choices: Vec<Choice>,
        at: usize,
    },
    /// Typing a value for the selected field. While `fresh`, the buffer
    /// holds the old value selected: the first character replaces it.
    Type {
        buffer: String,
        fresh: bool,
    },
    /// The diff, before anything is written.
    Review {
        diff: Vec<String>,
    },
    /// Written (or refused by the check and restored).
    Saved(SaveOutcome),
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SaveOutcome {
    pub backup: PathBuf,
    /// `check-serving-configs.py --local-paths` passed.
    pub passed: bool,
    /// The checker's last lines.
    pub check: Vec<String>,
    /// The check failed and the backup was written back.
    pub restored: bool,
    /// Set when the check failed and rolling back the target file failed; the
    /// file on disk was not restored and `backup` holds the pre-edit snapshot.
    pub rollback_error: Option<String>,
    /// `u` put the backup back after a successful save.
    pub reverted: bool,
}

/// Outcome of restoring a config file after a failed check or post-check step.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum RollbackStatus {
    /// Original contents were atomically written back to disk.
    Restored,
    /// Rollback failed; disk may still hold the rejected edit while the
    /// `.local/backups/...` snapshot retains the original file.
    Failed { error: String },
}

/// Result of a `backup -> atomic_write -> check-serving-configs -> rollback`
/// transaction on a serving config file.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ConfigTransactionOutcome {
    pub backup: PathBuf,
    pub passed: bool,
    pub check: Vec<String>,
    /// Error from the caller's post-check commit step, if one failed.
    pub after_check_error: Option<String>,
    /// `None` when committed; `Some(...)` when check or `after_check` failed
    /// and rollback was attempted.
    pub rollback: Option<RollbackStatus>,
}

impl ConfigTransactionOutcome {
    pub fn committed(&self) -> bool {
        self.passed && self.after_check_error.is_none()
    }

    pub fn restored(&self) -> bool {
        matches!(self.rollback, Some(RollbackStatus::Restored))
    }

    pub fn rollback_error(&self) -> Option<&str> {
        match &self.rollback {
            Some(RollbackStatus::Failed { error }) => Some(error.as_str()),
            _ => None,
        }
    }
}

/// Errors before a candidate config reached validation.
#[derive(Debug)]
pub enum ConfigTransactionError {
    /// Creating the snapshot under `.local/backups/` failed.
    Backup(anyhow::Error),
    /// Atomically writing the candidate config failed after the backup was created.
    Write {
        backup: PathBuf,
        error: anyhow::Error,
    },
}

pub struct ServeEditor {
    pub id: String,
    pub source: Source,
    pub schema: Schema,
    /// The file as it was read at open (and after each save).
    pub original: String,
    /// The file with the edits so far.
    pub text: String,
    /// Shown settings, in group order; see [`ServeEditor::rows`].
    pub fields: Vec<Field>,
    /// Index into `fields`.
    pub selected: usize,
    pub mode: Mode,
    /// `docs/strata-tuning-matrix.md`, for measured verdicts.
    matrix: String,
    /// A one-line message: a refused value, a discard warning.
    pub message: Option<String>,
    discard_armed: bool,
}

/// One drawn row: a group heading or a field.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Row<'a> {
    Group(&'a str),
    Field(usize),
}

impl ServeEditor {
    /// Open `id`. `config` is the Strata JSON path when the entry reads one;
    /// `binary` is the resolved server binary (for the llama.cpp build) and
    /// is ignored for Strata, whose build comes from the config's `exe`.
    pub fn open(
        root: &Path,
        id: &str,
        config: Option<&Path>,
        binary: Option<&str>,
    ) -> Result<Self> {
        let (source, original, schema) = match config {
            Some(path) => {
                let text = std::fs::read_to_string(path)
                    .with_context(|| format!("read {}", path.display()))?;
                let json: serde_json::Value = serde_json::from_str(&text)
                    .with_context(|| format!("parse {}", path.display()))?;
                let build = json["exe"].as_str().map(serve_config::build_name);
                let schema = serve_config::load(root, "strata", build.as_deref())?;
                (
                    Source::Strata {
                        path: path.to_owned(),
                    },
                    text,
                    schema,
                )
            }
            None => {
                let path = root.join("llama-swap.yaml");
                let text = std::fs::read_to_string(&path)
                    .with_context(|| format!("read {}", path.display()))?;
                if serve_config::entry_cmd(&text, id).is_none() {
                    bail!("{id} has no cmd block in llama-swap.yaml");
                }
                let build = binary.map(serve_config::build_name);
                let schema = serve_config::load(root, "llama.cpp", build.as_deref())?;
                (Source::Yaml { path }, text, schema)
            }
        };
        let matrix =
            std::fs::read_to_string(root.join("docs/strata-tuning-matrix.md")).unwrap_or_default();
        let mut editor = Self {
            id: id.to_owned(),
            source,
            schema,
            text: original.clone(),
            original,
            fields: Vec::new(),
            selected: 0,
            mode: Mode::Browse,
            matrix,
            message: None,
            discard_armed: false,
        };
        editor.reread();
        Ok(editor)
    }

    /// Fields from `text`, kept to what the build parses (plus anything
    /// already set, so a stray setting still shows), sorted by group.
    fn reread(&mut self) {
        let key = self.fields.get(self.selected).map(|f| f.spec.key.clone());
        let mut fields = match &self.source {
            Source::Yaml { .. } => serve_config::entry_cmd(&self.text, &self.id)
                .map(|cmd| serve_config::read_llama(&cmd, &self.schema))
                .unwrap_or_default(),
            Source::Strata { .. } => serde_json::from_str(&self.text)
                .map(|json| serve_config::read_strata(&json, &self.schema))
                .unwrap_or_default(),
        };
        fields.retain(|field| field.spec.supported || field.value.is_some());
        let rank = |group: &str| {
            self.schema
                .groups
                .iter()
                .position(|g| g == group)
                .unwrap_or(usize::MAX)
        };
        fields.sort_by_key(|field| rank(&field.spec.group));
        self.fields = fields;
        self.selected = key
            .and_then(|key| self.fields.iter().position(|f| f.spec.key == key))
            .unwrap_or(0)
            .min(self.fields.len().saturating_sub(1));
    }

    /// Group headings interleaved with field indices, for drawing.
    pub fn rows(&self) -> Vec<Row<'_>> {
        let mut rows = Vec::new();
        let mut group: Option<&str> = None;
        for (index, field) in self.fields.iter().enumerate() {
            if group != Some(field.spec.group.as_str()) {
                group = Some(field.spec.group.as_str());
                rows.push(Row::Group(field.spec.group.as_str()));
            }
            rows.push(Row::Field(index));
        }
        rows
    }

    pub fn selected_field(&self) -> Option<&Field> {
        self.fields.get(self.selected)
    }

    /// The value `key` had when the file was opened.
    pub fn original_value(&self, field: &Field) -> Option<String> {
        let fields = match &self.source {
            Source::Yaml { .. } => serve_config::entry_cmd(&self.original, &self.id)
                .map(|cmd| serve_config::read_llama(&cmd, &self.schema))
                .unwrap_or_default(),
            Source::Strata { .. } => serde_json::from_str(&self.original)
                .map(|json| serve_config::read_strata(&json, &self.schema))
                .unwrap_or_default(),
        };
        fields
            .into_iter()
            .find(|f| f.spec.key == field.spec.key && f.target == field.target)
            .and_then(|f| f.value)
    }

    pub fn is_changed(&self, field: &Field) -> bool {
        self.original_value(field) != field.value
    }

    pub fn dirty(&self) -> bool {
        self.text != self.original
    }

    /// What the tuning matrix measured for the selected setting.
    pub fn matrix_note(&self) -> Option<String> {
        let field = self.selected_field()?;
        serve_config::matrix_note(&self.matrix, field.spec.key())
    }

    pub fn move_selection(&mut self, delta: isize) {
        if self.fields.is_empty() {
            return;
        }
        let last = self.fields.len() as isize - 1;
        self.selected = (self.selected as isize + delta).clamp(0, last) as usize;
    }

    /// Set (or remove, with `None`) the selected field's value.
    pub fn set(&mut self, value: Option<&str>) -> Result<()> {
        let Some(field) = self.selected_field().cloned() else {
            return Ok(());
        };
        if !field.spec.supported && value.is_some() {
            bail!(
                "{} is not parsed by {}",
                field.spec.key,
                self.schema.build.as_deref().unwrap_or("this build")
            );
        }
        if let (Some(value), Kind::Number) = (value, &field.spec.kind) {
            if !value.starts_with("${") && value.parse::<f64>().is_err() && value != "auto" {
                bail!("{} takes a number, not {value:?}", field.spec.label);
            }
        }
        if value.is_some_and(|value| value.chars().any(char::is_whitespace)) {
            bail!("values cannot contain spaces");
        }
        self.text = match field.target {
            Target::LlamaCmd => {
                let cmd = serve_config::entry_cmd(&self.text, &self.id)
                    .context("the entry's cmd block went missing")?;
                let updated = serve_config::set_llama(&cmd, &field.spec, value);
                serve_config::replace_entry_cmd(&self.text, &self.id, &updated)?
            }
            target => serve_config::set_strata(&self.text, &field.spec, target, value)?,
        };
        self.reread();
        Ok(())
    }

    /// Enter on the selected field: flip a toggle, open a dropdown, or start
    /// typing when there is nothing to choose from.
    pub fn activate(&mut self) {
        self.message = None;
        let Some(field) = self.selected_field().cloned() else {
            return;
        };
        if !field.spec.supported {
            self.message = Some(format!(
                "{} is not parsed by {}: x removes it",
                field.spec.key,
                self.schema.build.as_deref().unwrap_or("this build")
            ));
            return;
        }
        let mut values: Vec<String> = match &field.spec.kind {
            Kind::Toggle => {
                let next = if field.value.is_some() {
                    None
                } else {
                    Some("on")
                };
                self.apply(next);
                return;
            }
            Kind::Choice(choices) => choices.clone(),
            Kind::Number | Kind::Text => field.spec.suggest.clone(),
        };
        if let Some(current) = &field.value {
            if !values.contains(current) {
                values.insert(0, current.clone());
            }
        }
        if values.is_empty() {
            self.mode = Mode::Type {
                buffer: field.value.unwrap_or_default(),
                fresh: true,
            };
            return;
        }
        let mut choices: Vec<Choice> = values.into_iter().map(Choice::Value).collect();
        if !matches!(field.spec.kind, Kind::Choice(_)) {
            choices.push(Choice::Custom);
        }
        choices.push(Choice::Default);
        let at = field
            .value
            .as_ref()
            .and_then(|value| {
                choices
                    .iter()
                    .position(|c| *c == Choice::Value(value.clone()))
            })
            .unwrap_or_else(|| choices.len() - 1);
        self.mode = Mode::Pick { choices, at };
    }

    /// Type a value for the selected field, starting from the current one.
    pub fn start_typing(&mut self) {
        if let Some(field) = self.selected_field() {
            self.mode = Mode::Type {
                buffer: field.value.clone().unwrap_or_default(),
                fresh: true,
            };
        }
    }

    /// Set a value and report a refusal in `message` rather than failing.
    pub fn apply(&mut self, value: Option<&str>) {
        self.discard_armed = false;
        match self.set(value) {
            Ok(()) => self.message = None,
            Err(error) => self.message = Some(format!("{error:#}")),
        }
    }

    /// Put the selected field back to its value at open.
    pub fn undo_field(&mut self) {
        if let Some(field) = self.selected_field().cloned() {
            let original = self.original_value(&field);
            self.apply(original.as_deref());
        }
    }

    /// Esc in the list: close when clean; otherwise warn once, then discard.
    /// Returns true when the editor should close.
    pub fn escape(&mut self) -> bool {
        if !self.dirty() || self.discard_armed {
            return true;
        }
        self.discard_armed = true;
        self.message = Some("Unsaved changes: Esc again discards them, s reviews".into());
        false
    }

    pub fn review(&mut self) {
        self.discard_armed = false;
        if !self.dirty() {
            self.message = Some("Nothing changed".into());
            return;
        }
        self.message = None;
        self.mode = Mode::Review {
            diff: serve_config::changed_lines(&self.original, &self.text),
        };
    }

    /// Write the edits: back up the file into `.local/backups/`, write it,
    /// run `check-serving-configs.py --local-paths`, and put the backup back
    /// if the check fails. Refuses when the file changed on disk since it
    /// was opened, so a concurrent edit is never overwritten.
    pub fn save(&mut self, root: &Path) -> Result<()> {
        let path = self.source.path().to_owned();
        let on_disk =
            std::fs::read_to_string(&path).with_context(|| format!("read {}", path.display()))?;
        if on_disk != self.original {
            bail!(
                "{} changed on disk since the editor opened it; close and reopen to edit the new version",
                path.display()
            );
        }
        let tx = match commit_config_transaction(root, &path, &on_disk, &self.text, || Ok(())) {
            Ok(tx) => tx,
            Err(ConfigTransactionError::Backup(error)) => return Err(error),
            Err(ConfigTransactionError::Write { backup, error }) => {
                return Err(error.context(format!("backup at {}", backup.display())));
            }
        };
        let restored = tx.restored();
        let rollback_error = tx.rollback_error().map(str::to_owned);
        if tx.passed {
            self.original = self.text.clone();
            self.reread();
        } else if restored {
            self.text = on_disk;
            self.reread();
        }
        let backup_path = tx.backup.clone();
        self.mode = Mode::Saved(SaveOutcome {
            backup: tx.backup,
            passed: tx.passed,
            check: tx.check,
            restored,
            rollback_error: rollback_error.clone(),
            reverted: false,
        });
        if let Some(error) = rollback_error {
            let message = format!(
                "Config check failed and rollback failed ({error}); {} was NOT restored — backup at {}",
                path.display(),
                backup_path.display()
            );
            self.message = Some(message.clone());
            bail!("{message}");
        }
        Ok(())
    }

    /// After a save, write the backup back and re-run the check.
    pub fn revert(&mut self, root: &Path) -> Result<()> {
        let Mode::Saved(outcome) = &self.mode else {
            return Ok(());
        };
        if outcome.restored || outcome.reverted {
            return Ok(());
        }
        let previous = std::fs::read_to_string(&outcome.backup)
            .with_context(|| format!("read {}", outcome.backup.display()))?;
        let path = self.source.path().to_owned();
        crate::swap_yaml::atomic_write(&path, &previous)?;
        let (passed, check) = run_check(root);
        self.original = previous.clone();
        self.text = previous;
        self.message = None;
        self.reread();
        if let Mode::Saved(outcome) = &mut self.mode {
            outcome.reverted = true;
            outcome.passed = passed;
            outcome.check = check;
            outcome.rollback_error = None;
        }
        Ok(())
    }
}

/// Atomically restore `original` to `path`, surfacing any failure instead of
/// discarding it.
pub fn rollback_config_file(path: &Path, original: &str) -> RollbackStatus {
    match crate::swap_yaml::atomic_write(path, original) {
        Ok(()) => RollbackStatus::Restored,
        Err(error) => RollbackStatus::Failed {
            error: format!("{error:#}"),
        },
    }
}

/// Shared backup -> atomic write -> `check-serving-configs` -> rollback
/// transaction used by serve-config edit, delete, and restore paths.
pub fn commit_config_transaction<F>(
    root: &Path,
    path: &Path,
    original: &str,
    updated: &str,
    after_check: F,
) -> std::result::Result<ConfigTransactionOutcome, ConfigTransactionError>
where
    F: FnOnce() -> Result<()>,
{
    let backup = backup(root, path, original).map_err(ConfigTransactionError::Backup)?;
    if let Err(error) = crate::swap_yaml::atomic_write(path, updated) {
        return Err(ConfigTransactionError::Write { backup, error });
    }
    let (passed, check) = run_check(root);
    if !passed {
        let rollback = rollback_config_file(path, original);
        return Ok(ConfigTransactionOutcome {
            backup,
            passed: false,
            check,
            after_check_error: None,
            rollback: Some(rollback),
        });
    }
    if let Err(error) = after_check() {
        let rollback = rollback_config_file(path, original);
        return Ok(ConfigTransactionOutcome {
            backup,
            passed: true,
            check,
            after_check_error: Some(format!("{error:#}")),
            rollback: Some(rollback),
        });
    }
    Ok(ConfigTransactionOutcome {
        backup,
        passed: true,
        check,
        after_check_error: None,
        rollback: None,
    })
}

/// `.local/backups/<file>.bak-YYYYmmdd-HHMMSS`, the repo's snapshot spot.
pub(crate) fn backup(root: &Path, path: &Path, text: &str) -> Result<PathBuf> {
    let folder = root.join(".local").join("backups");
    std::fs::create_dir_all(&folder)?;
    let seconds = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs();
    let name = path
        .file_name()
        .map(|name| name.to_string_lossy().into_owned())
        .unwrap_or_else(|| "config".into());
    let stamp = crate::swap_yaml::format_utc_timestamp(seconds);
    let mut target = folder.join(format!("{name}.bak-{stamp}"));
    let mut suffix = 1;
    while target.exists() {
        target = folder.join(format!("{name}.bak-{stamp}-{suffix}"));
        suffix += 1;
    }
    std::fs::write(&target, text).with_context(|| format!("write {}", target.display()))?;
    Ok(target)
}

/// Run the config check; (passed, its last lines).
pub(crate) fn run_check(root: &Path) -> (bool, Vec<String>) {
    let output = {
        #[cfg(test)]
        let _fixture_guard = crate::control::process::executable_fixture_guard();
        std::process::Command::new("python3")
            .arg(root.join("maintenance/check-serving-configs.py"))
            .arg("--local-paths")
            .current_dir(root)
            .output()
    };
    match output {
        Ok(output) => {
            let text = format!(
                "{}{}",
                String::from_utf8_lossy(&output.stdout),
                String::from_utf8_lossy(&output.stderr)
            );
            let lines: Vec<String> = text
                .lines()
                .filter(|line| !line.trim().is_empty())
                .map(str::to_owned)
                .collect();
            let tail = lines[lines.len().saturating_sub(8)..].to_vec();
            (output.status.success(), tail)
        }
        Err(error) => (false, vec![format!("could not run the check: {error}")]),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const YAML: &str = "models:\n  \"tiny\":\n    cmd: |\n      ${qwen38_master_server}\n      -m /m/tiny.gguf\n      -c 8192\n      -ctk q8_0\n      --no-warmup\n      --host 0.0.0.0 --port ${inference_port}\n    ttl: 60\n";

    fn repo() -> &'static Path {
        Path::new(env!("CARGO_MANIFEST_DIR"))
    }

    /// A scratch root holding a yaml and the repo's schemas.
    fn scratch(name: &str) -> PathBuf {
        let root =
            std::env::temp_dir().join(format!("l3ms-serve-editor-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(root.join("schemas")).unwrap();
        std::fs::create_dir_all(root.join("maintenance")).unwrap();
        let serve = root.join("schemas/serve");
        std::fs::create_dir_all(&serve).unwrap();
        for file in ["overlay.json", "llama.cpp-master.json"] {
            std::fs::copy(repo().join("schemas/serve").join(file), serve.join(file)).unwrap();
        }
        std::fs::write(root.join("llama-swap.yaml"), YAML).unwrap();
        root
    }

    fn open(root: &Path) -> ServeEditor {
        ServeEditor::open(
            root,
            "tiny",
            None,
            Some("/x/vendor/llama.cpp-master/build/bin/llama-server"),
        )
        .unwrap()
    }

    fn select(editor: &mut ServeEditor, key: &str) {
        editor.selected = editor
            .fields
            .iter()
            .position(|f| f.spec.key == key)
            .unwrap_or_else(|| panic!("{key} not shown"));
    }

    #[test]
    fn fields_follow_overlay_groups_and_read_current_values() {
        let root = scratch("groups");
        let editor = open(&root);
        let rows = editor.rows();
        assert_eq!(rows[0], Row::Group("Context & KV"));
        let ctx = editor
            .fields
            .iter()
            .find(|f| f.spec.key == "--ctx-size")
            .unwrap();
        assert_eq!(ctx.value.as_deref(), Some("8192"));
        let warmup = editor
            .fields
            .iter()
            .find(|f| f.spec.key == "--no-warmup")
            .unwrap();
        assert_eq!(warmup.value.as_deref(), Some("on"));
        assert!(!editor.dirty());
    }

    #[test]
    fn dropdowns_offer_build_choices_then_default() {
        let root = scratch("pick");
        let mut editor = open(&root);
        select(&mut editor, "--cache-type-k");
        editor.activate();
        let Mode::Pick { choices, at } = &editor.mode else {
            panic!("expected a dropdown, got {:?}", editor.mode);
        };
        assert_eq!(choices[*at], Choice::Value("q8_0".into()));
        assert!(choices.contains(&Choice::Value("q4_0".into())));
        assert_eq!(choices.last(), Some(&Choice::Default));
        assert!(
            !choices.contains(&Choice::Custom),
            "enums take no custom value"
        );

        select(&mut editor, "--ctx-size");
        editor.activate();
        let Mode::Pick { choices, .. } = &editor.mode else {
            panic!("numbers with suggestions open a dropdown");
        };
        assert!(choices.contains(&Choice::Custom));
    }

    #[test]
    fn edits_change_one_line_and_undo_restores_it() {
        let root = scratch("edit");
        let mut editor = open(&root);
        select(&mut editor, "--ctx-size");
        editor.apply(Some("65536"));
        assert!(editor.dirty());
        assert_eq!(
            serve_config::changed_lines(&editor.original, &editor.text),
            vec!["- -c 8192", "+ -c 65536"]
        );
        editor.apply(Some("lots"));
        assert!(editor.message.as_deref().unwrap().contains("number"));
        editor.undo_field();
        assert!(!editor.dirty());

        select(&mut editor, "--no-warmup");
        editor.activate();
        assert!(
            !editor.text.contains("--no-warmup"),
            "Enter flips a toggle off"
        );
    }

    #[test]
    fn esc_warns_once_before_discarding() {
        let root = scratch("esc");
        let mut editor = open(&root);
        assert!(editor.escape(), "a clean editor closes at once");
        select(&mut editor, "--ctx-size");
        editor.apply(Some("16384"));
        assert!(!editor.escape());
        assert!(editor.escape());
    }

    #[test]
    fn save_backs_up_and_restores_when_the_check_fails() {
        let root = scratch("save");
        // A checker that always fails, standing in for a rejected config.
        std::fs::write(
            root.join("maintenance/check-serving-configs.py"),
            "import sys\nprint('bad flag')\nsys.exit(1)\n",
        )
        .unwrap();
        let mut editor = open(&root);
        select(&mut editor, "--ctx-size");
        editor.apply(Some("32768"));
        editor.save(&root).unwrap();
        let Mode::Saved(outcome) = &editor.mode else {
            panic!("expected a save outcome");
        };
        assert!(!outcome.passed && outcome.restored);
        assert_eq!(outcome.check, vec!["bad flag"]);
        assert_eq!(std::fs::read_to_string(&outcome.backup).unwrap(), YAML);
        assert_eq!(
            std::fs::read_to_string(root.join("llama-swap.yaml")).unwrap(),
            YAML
        );
        assert!(!editor.dirty());

        // A passing check keeps the write; revert puts the backup back.
        std::fs::write(
            root.join("maintenance/check-serving-configs.py"),
            "print('ok')\n",
        )
        .unwrap();
        select(&mut editor, "--ctx-size");
        editor.apply(Some("32768"));
        editor.save(&root).unwrap();
        let written = std::fs::read_to_string(root.join("llama-swap.yaml")).unwrap();
        assert!(written.contains("-c 32768"));
        editor.revert(&root).unwrap();
        assert_eq!(
            std::fs::read_to_string(root.join("llama-swap.yaml")).unwrap(),
            YAML
        );
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn save_refuses_when_the_file_changed_underneath() {
        let root = scratch("conflict");
        let mut editor = open(&root);
        select(&mut editor, "--ctx-size");
        editor.apply(Some("32768"));
        std::fs::write(root.join("llama-swap.yaml"), format!("{YAML}# edited\n")).unwrap();
        let error = editor.save(&root).unwrap_err();
        assert!(format!("{error:#}").contains("changed on disk"));
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn save_surfaces_failed_rollback_with_backup_path_and_never_claims_restored() {
        let root = scratch("rollback-fail");
        // Replace llama-swap.yaml with a directory during check so rollback
        // atomic_write fails deterministically with EISDIR (even under root).
        std::fs::write(
            root.join("maintenance/check-serving-configs.py"),
            "import os, sys\nos.remove('llama-swap.yaml')\nos.mkdir('llama-swap.yaml')\nprint('bad flag')\nsys.exit(1)\n",
        )
        .unwrap();
        let mut editor = open(&root);
        select(&mut editor, "--ctx-size");
        editor.apply(Some("32768"));
        let error = editor.save(&root).unwrap_err();
        let error_text = format!("{error:#}");
        let Mode::Saved(outcome) = &editor.mode else {
            panic!("expected Mode::Saved after rollback failure");
        };
        assert!(!outcome.passed);
        assert!(!outcome.restored);
        assert!(outcome.rollback_error.is_some());
        assert_eq!(outcome.check, vec!["bad flag"]);
        assert!(error_text.contains("rollback failed"), "{error_text}");
        assert!(error_text.contains("NOT restored"), "{error_text}");
        assert!(
            error_text.contains(".local/backups/"),
            "error must report backup path: {error_text}"
        );
        assert!(
            error_text.contains(&outcome.backup.display().to_string()),
            "{error_text}"
        );
        assert_eq!(std::fs::read_to_string(&outcome.backup).unwrap(), YAML);
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn commit_config_transaction_handles_after_check_failure_and_rollback_failure() {
        let root = scratch("tx-after-check");
        let yaml_path = root.join("llama-swap.yaml");
        std::fs::write(
            root.join("maintenance/check-serving-configs.py"),
            "print('ok')\n",
        )
        .unwrap();

        let updated = YAML.replace("-c 8192", "-c 16384");
        let tx = commit_config_transaction(&root, &yaml_path, YAML, &updated, || {
            anyhow::bail!("trash write failed")
        })
        .unwrap();
        assert!(!tx.committed());
        assert!(tx.passed);
        assert!(tx.restored());
        assert_eq!(tx.after_check_error.as_deref(), Some("trash write failed"));
        assert_eq!(std::fs::read_to_string(&yaml_path).unwrap(), YAML);

        let tx_failed = commit_config_transaction(&root, &yaml_path, YAML, &updated, || {
            std::fs::remove_file(&yaml_path)?;
            std::fs::create_dir(&yaml_path)?;
            anyhow::bail!("trash write failed")
        })
        .unwrap();
        assert!(!tx_failed.committed());
        assert!(!tx_failed.restored());
        assert!(tx_failed.rollback_error().is_some());
        assert!(tx_failed.backup.starts_with(root.join(".local/backups")));
        assert_eq!(std::fs::read_to_string(&tx_failed.backup).unwrap(), YAML);
        let _ = std::fs::remove_dir_all(&root);
    }
}
