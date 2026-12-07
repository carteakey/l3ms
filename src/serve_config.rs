//! Typed view of a model's serving settings, for the config editor.
//!
//! llama.cpp entries keep their flags in the `cmd: |` block of
//! `llama-swap.yaml`; Strata entries keep theirs in the JSON config the
//! entry's `--config` names (`args` plus `env`). Both are edited as text in
//! place so comments, macros, ordering and formatting survive: only the
//! value that changed moves in the diff.

use anyhow::{bail, Result};
use serde_json::Value;

/// What values a setting takes, which decides the editor control.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Kind {
    /// A dropdown of the build's allowed values. A current value outside the
    /// list is kept and shown as is.
    Choice(Vec<String>),
    /// Free text checked to be a number; `Spec::suggest` offers values.
    Number,
    /// Free text: a path, a pattern, anything the build does not type.
    Text,
    /// A bare flag: present or absent.
    Toggle,
}

/// Where a setting lives.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Target {
    /// A flag in a llama.cpp `cmd` block.
    LlamaCmd,
    /// An element pair in a Strata JSON `args` list.
    StrataArg,
    /// A key in a Strata JSON `env` map.
    StrataEnv,
}

/// One editable setting: the overlay's choice of what to show and how,
/// merged with what the engine build says about it.
#[derive(Debug, Clone, PartialEq)]
pub struct Spec {
    /// Written when the setting is added; the overlay's spelling.
    pub key: String,
    /// Every spelling the build accepts (aliases), the key included.
    pub flags: Vec<String>,
    pub label: String,
    pub group: String,
    pub kind: Kind,
    pub help: String,
    /// The overlay's own remark (VRAM cost, AGENTS.md rules).
    pub note: Option<String>,
    /// Values offered for a number field.
    pub suggest: Vec<String>,
    /// The engine's default, when its help states one.
    pub default: Option<String>,
    /// False when this build does not parse the flag at all.
    pub supported: bool,
}

impl Spec {
    /// The name the tuning matrix and docs use.
    pub fn key(&self) -> &str {
        &self.key
    }

    fn matches(&self, token: &str) -> bool {
        self.flags.iter().any(|flag| flag == token)
    }
}

/// One setting as currently configured. `value` is `None` when the setting
/// is absent (the engine default applies); a present toggle reads `on`.
#[derive(Debug, Clone, PartialEq)]
pub struct Field {
    pub spec: Spec,
    pub target: Target,
    pub value: Option<String>,
}

/// The editable settings of one engine build: `schemas/serve/overlay.json`
/// (which settings, labels, groups) over `schemas/serve/<build>.json` (what
/// the build accepts), both from `maintenance/gen-serve-schema.py`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct Schema {
    pub engine: String,
    /// `None` when no schema was generated for this build; every overlay
    /// field then counts as supported and takes the overlay's type.
    pub build: Option<String>,
    pub rev: Option<String>,
    pub groups: Vec<String>,
    pub args: Vec<Spec>,
    /// Strata `env` switches.
    pub env: Vec<Spec>,
}

/// `vendor/<dir>/…/llama-server` → `<dir>`; a Strata exe adds its name
/// (`polystrata-lean-strata-poly`). Matches the generator's naming.
pub fn build_name(binary: &str) -> String {
    let parts: Vec<&str> = binary.split('/').filter(|part| !part.is_empty()).collect();
    let file = parts.last().copied().unwrap_or_default();
    let vendor = parts
        .iter()
        .position(|part| *part == "vendor")
        .and_then(|at| parts.get(at + 1))
        .or_else(|| parts.len().checked_sub(2).and_then(|at| parts.get(at)))
        .copied()
        .unwrap_or_default();
    if file == "llama-server" {
        vendor.to_owned()
    } else {
        format!("{vendor}-{file}")
    }
}

fn kind_from(kind: &str, choices: Vec<String>) -> Kind {
    match kind {
        "toggle" => Kind::Toggle,
        "enum" if !choices.is_empty() => Kind::Choice(choices),
        "int" | "float" => Kind::Number,
        _ => Kind::Text,
    }
}

fn strings(value: &Value) -> Vec<String> {
    value
        .as_array()
        .map(|items| {
            items
                .iter()
                .filter_map(|item| item.as_str().map(str::to_owned))
                .collect()
        })
        .unwrap_or_default()
}

/// Load the schema for `engine` (`llama.cpp` or `strata`) and `build`.
pub fn load(root: &std::path::Path, engine: &str, build: Option<&str>) -> Result<Schema> {
    let folder = root.join("schemas").join("serve");
    let overlay: Value =
        serde_json::from_str(&std::fs::read_to_string(folder.join("overlay.json"))?)?;
    let generated: Option<Value> = build
        .map(|build| folder.join(format!("{build}.json")))
        .and_then(|path| std::fs::read_to_string(path).ok())
        .and_then(|text| serde_json::from_str(&text).ok());
    let build_flags: Vec<&Value> = generated
        .as_ref()
        .and_then(|schema| schema["flags"].as_array())
        .map(|flags| flags.iter().collect())
        .unwrap_or_default();
    let text = |value: &Value| value.as_str().map(str::to_owned);
    let args = overlay[engine]
        .as_array()
        .into_iter()
        .flatten()
        .map(|item| {
            let key = text(&item["flag"]).unwrap_or_default();
            let found = build_flags.iter().find(|spec| {
                strings(&spec["flags"]).contains(&key) || strings(&spec["negations"]).contains(&key)
            });
            // `--no-warmup` is the negation of `--warmup`: a toggle of its own.
            let negation = found.is_some_and(|spec| strings(&spec["negations"]).contains(&key));
            let build_kind = found
                .and_then(|spec| text(&spec["kind"]))
                .filter(|kind| kind != "unknown");
            let kind = if negation {
                Kind::Toggle
            } else {
                let choices = found
                    .map(|spec| strings(&spec["choices"]))
                    .filter(|choices| !choices.is_empty())
                    .unwrap_or_else(|| strings(&item["choices"]));
                let kind = build_kind
                    .or_else(|| text(&item["kind"]))
                    .unwrap_or_else(|| "text".into());
                kind_from(&kind, choices)
            };
            let flags = match found {
                Some(spec) if !negation => strings(&spec["flags"]),
                _ => vec![key.clone()],
            };
            Spec {
                label: text(&item["label"]).unwrap_or_else(|| key.clone()),
                group: text(&item["group"]).unwrap_or_default(),
                kind,
                help: found
                    .and_then(|spec| text(&spec["help"]))
                    .filter(|help| !help.is_empty())
                    .or_else(|| text(&item["help"]))
                    .unwrap_or_default(),
                note: text(&item["note"]),
                suggest: strings(&item["suggest"]),
                default: found.and_then(|spec| text(&spec["default"])),
                // A declared flag (overlay `kind`) is known to every build of
                // its engine: Strata parses `--mtp` without listing it.
                supported: generated.is_none() || found.is_some() || item.get("kind").is_some(),
                flags,
                key,
            }
        })
        .collect();
    let env = if engine == "strata" {
        overlay["strata_env"]
            .as_array()
            .into_iter()
            .flatten()
            .map(|item| {
                let key = text(&item["name"]).unwrap_or_default();
                Spec {
                    flags: vec![key.clone()],
                    label: text(&item["label"]).unwrap_or_else(|| key.clone()),
                    group: text(&item["group"]).unwrap_or_default(),
                    kind: kind_from(
                        &text(&item["kind"]).unwrap_or_default(),
                        strings(&item["choices"]),
                    ),
                    help: text(&item["help"]).unwrap_or_default(),
                    note: text(&item["note"]),
                    suggest: strings(&item["suggest"]),
                    default: None,
                    supported: true,
                    key,
                }
            })
            .collect()
    } else {
        Vec::new()
    };
    Ok(Schema {
        engine: engine.to_owned(),
        build: generated.as_ref().and_then(|schema| text(&schema["build"])),
        rev: generated.as_ref().and_then(|schema| text(&schema["rev"])),
        groups: strings(&overlay["groups"]),
        args,
        env,
    })
}

// ---------------------------------------------------------------- llama.cpp

/// Whitespace-separated tokens of a line with their byte spans; a quoted
/// token keeps its quotes.
fn tokens(line: &str) -> Vec<(usize, usize)> {
    let bytes = line.as_bytes();
    let mut spans = Vec::new();
    let mut at = 0;
    while at < bytes.len() {
        if bytes[at].is_ascii_whitespace() {
            at += 1;
            continue;
        }
        let start = at;
        let mut quote = None;
        while at < bytes.len() {
            let byte = bytes[at];
            match quote {
                Some(open) if byte == open => quote = None,
                Some(_) => {}
                None if byte == b'"' || byte == b'\'' => quote = Some(byte),
                None if byte.is_ascii_whitespace() => break,
                None => {}
            }
            at += 1;
        }
        spans.push((start, at));
    }
    spans
}

/// The server's tokens of a `cmd` block as (line, start, end): everything
/// after the server binary, so a wrapper's own flags (`taskset -c 0-9`)
/// are never read as the server's.
fn cmd_tokens(cmd: &str) -> Vec<(usize, usize, usize)> {
    let lines: Vec<&str> = cmd.lines().collect();
    let all: Vec<(usize, usize, usize)> = lines
        .iter()
        .enumerate()
        .flat_map(|(line, text)| tokens(text).into_iter().map(move |(s, e)| (line, s, e)))
        .collect();
    let server = all
        .iter()
        .position(|(line, start, end)| lines[*line][*start..*end].contains("server"))
        .map_or(0, |at| at + 1);
    all[server..].to_vec()
}

pub fn read_llama(cmd: &str, schema: &Schema) -> Vec<Field> {
    let lines: Vec<&str> = cmd.lines().collect();
    let all = cmd_tokens(cmd);
    let text = |(line, start, end): (usize, usize, usize)| &lines[line][start..end];
    schema
        .args
        .iter()
        .map(|spec| {
            let position = all.iter().position(|token| spec.matches(text(*token)));
            let value = position.and_then(|at| match spec.kind {
                Kind::Toggle => Some("on".to_owned()),
                _ => all.get(at + 1).map(|token| text(*token).to_owned()),
            });
            Field {
                spec: spec.clone(),
                target: Target::LlamaCmd,
                value,
            }
        })
        .collect()
}

/// `cmd` with one flag set (`Some`) or removed (`None`). A toggle is set by
/// any value. A new flag goes on its own line before `--host`, or last,
/// indented like the line it follows.
pub fn set_llama(cmd: &str, spec: &Spec, value: Option<&str>) -> String {
    let mut lines: Vec<String> = cmd.lines().map(str::to_owned).collect();
    let found = cmd_tokens(cmd)
        .into_iter()
        .enumerate()
        .find(|(_, (line, start, end))| spec.matches(&lines[*line][*start..*end]));
    let toggle = spec.kind == Kind::Toggle;
    match (found, value) {
        (Some((index, (line, start, end))), value) => {
            let all = cmd_tokens(cmd);
            let next = all
                .get(index + 1)
                .copied()
                .filter(|(next_line, _, _)| *next_line == line);
            if toggle {
                if value.is_none() {
                    remove_span(&mut lines[line], start, end);
                }
            } else if let Some((_, value_start, value_end)) = next {
                match value {
                    Some(value) => lines[line].replace_range(value_start..value_end, value),
                    None => remove_span(&mut lines[line], start, value_end),
                }
            }
        }
        (None, Some(value)) => {
            let at = lines
                .iter()
                .position(|line| line.split_whitespace().any(|token| token == "--host"))
                .unwrap_or(lines.len());
            let indent: String = lines
                .get(at.saturating_sub(1))
                .map(|line| line.chars().take_while(|c| c.is_whitespace()).collect())
                .unwrap_or_default();
            let text = if toggle {
                spec.key().to_owned()
            } else {
                format!("{} {value}", spec.key())
            };
            lines.insert(at, format!("{indent}{text}"));
        }
        (None, None) => {}
    }
    lines.retain(|line| !line.trim().is_empty());
    let mut out = lines.join("\n");
    if cmd.ends_with('\n') {
        out.push('\n');
    }
    out
}

fn remove_span(line: &mut String, start: usize, end: usize) {
    let end = line[end..]
        .find(|c: char| !c.is_whitespace())
        .map_or(line.len(), |gap| end + gap);
    line.replace_range(start..end, "");
    let trimmed = line.trim_end().len();
    line.truncate(trimmed);
}

/// The `cmd: |` block of entry `id` in `llama-swap.yaml`, without its
/// indentation, and the yaml with that block replaced by `new_cmd`.
pub fn entry_cmd(yaml: &str, id: &str) -> Option<String> {
    let (start, end, indent) = cmd_block(yaml, id)?;
    let lines: Vec<&str> = yaml.lines().collect();
    Some(
        lines[start..end]
            .iter()
            .map(|line| line.get(indent..).unwrap_or("").trim_end())
            .collect::<Vec<_>>()
            .join("\n"),
    )
}

pub fn replace_entry_cmd(yaml: &str, id: &str, new_cmd: &str) -> Result<String> {
    let Some((start, end, indent)) = cmd_block(yaml, id) else {
        bail!("no cmd block for {id:?} in llama-swap.yaml");
    };
    let lines: Vec<&str> = yaml.lines().collect();
    let pad = " ".repeat(indent);
    let mut out: Vec<String> = lines[..start].iter().map(|l| (*l).to_owned()).collect();
    out.extend(new_cmd.lines().map(|line| format!("{pad}{line}")));
    out.extend(lines[end..].iter().map(|l| (*l).to_owned()));
    let mut text = out.join("\n");
    if yaml.ends_with('\n') {
        text.push('\n');
    }
    Ok(text)
}

/// Lines `[start, end)` of the block and its indentation. Trailing blank
/// lines stay outside the block.
fn cmd_block(yaml: &str, id: &str) -> Option<(usize, usize, usize)> {
    let lines: Vec<&str> = yaml.lines().collect();
    let header = |line: &str| {
        let trimmed = line.trim_start();
        line.len() - trimmed.len() == 2
            && (trimmed == format!("\"{id}\":") || trimmed == format!("{id}:"))
    };
    let entry = lines.iter().position(|line| header(line))?;
    let cmd = (entry + 1..lines.len())
        .take_while(|at| {
            let line = lines[*at];
            line.trim().is_empty() || line.len() - line.trim_start().len() > 2
        })
        .find(|at| lines[*at].trim_start().starts_with("cmd: |"))?;
    let body_start = cmd + 1;
    let indent = lines
        .get(body_start)
        .map(|l| l.len() - l.trim_start().len())?;
    let cmd_indent = lines[cmd].len() - lines[cmd].trim_start().len();
    if indent <= cmd_indent {
        return None;
    }
    let mut end = body_start;
    for (at, line) in lines.iter().enumerate().skip(body_start) {
        if line.trim().is_empty() {
            continue;
        }
        if line.len() - line.trim_start().len() < indent {
            break;
        }
        end = at + 1;
    }
    Some((body_start, end, indent))
}

// ---------------------------------------------------------------- Strata

pub fn read_strata(config: &Value, schema: &Schema) -> Vec<Field> {
    let args: Vec<&str> = config["args"]
        .as_array()
        .map(|args| args.iter().filter_map(Value::as_str).collect())
        .unwrap_or_default();
    let mut fields: Vec<Field> = schema
        .args
        .iter()
        .map(|spec| {
            let at = args.iter().position(|arg| spec.matches(arg));
            let value = at.and_then(|at| match spec.kind {
                Kind::Toggle => Some("on".to_owned()),
                _ => args
                    .get(at + 1)
                    .filter(|v| !v.starts_with("--"))
                    .map(|v| (*v).to_owned()),
            });
            Field {
                spec: spec.clone(),
                target: Target::StrataArg,
                value,
            }
        })
        .collect();
    fields.extend(schema.env.iter().map(|spec| Field {
        spec: spec.clone(),
        target: Target::StrataEnv,
        value: config["env"][spec.key()].as_str().map(str::to_owned),
    }));
    fields
}

/// The config text with one setting changed, editing the text in place so
/// the file's own layout survives. Strata configs are written one element
/// per line (`json.dump(indent=1)`); a value is replaced inside its line,
/// and an added or removed setting adds or removes whole lines.
pub fn set_strata(text: &str, spec: &Spec, target: Target, value: Option<&str>) -> Result<String> {
    let config: Value = serde_json::from_str(text)?;
    let mut updated = config.clone();
    match target {
        Target::StrataArg => {
            let args = updated["args"]
                .as_array_mut()
                .ok_or_else(|| anyhow::anyhow!("config has no args list"))?;
            let at = args
                .iter()
                .position(|arg| arg.as_str().is_some_and(|a| spec.matches(a)));
            let has_value = |args: &Vec<Value>, at: usize| {
                args.get(at + 1)
                    .and_then(Value::as_str)
                    .is_some_and(|v| !v.starts_with("--"))
            };
            let toggle = spec.kind == Kind::Toggle;
            match (at, value) {
                (Some(_), Some(_)) if toggle => {}
                (None, None) => {}
                (Some(at), None) => {
                    let values = usize::from(!toggle && has_value(args, at));
                    args.drain(at..=at + values);
                }
                (Some(at), Some(value)) => {
                    if has_value(args, at) {
                        args[at + 1] = Value::from(value);
                    } else {
                        args.insert(at + 1, Value::from(value));
                    }
                }
                (None, Some(value)) => {
                    args.push(Value::from(spec.key()));
                    if !toggle {
                        args.push(Value::from(value));
                    }
                }
            }
        }
        Target::StrataEnv => {
            if !updated["env"].is_object() {
                updated["env"] = Value::Object(Default::default());
            }
            let env = updated["env"].as_object_mut().expect("env is an object");
            match value {
                Some(value) => {
                    env.insert(spec.key().to_owned(), Value::from(value));
                }
                None => {
                    env.remove(spec.key());
                }
            }
        }
        Target::LlamaCmd => bail!("{} is a llama.cpp flag, not a Strata setting", spec.key()),
    }
    if updated == config {
        return Ok(text.to_owned());
    }
    Ok(write_like(text, &updated))
}

/// Serialize `value` with the indentation `original` uses, ending as it
/// ends. Key order follows `value` (serde_json keeps insertion order with
/// the `preserve_order` feature, which this crate enables).
fn write_like(original: &str, value: &Value) -> String {
    use serde::Serialize;
    let indent: String = original
        .lines()
        .nth(1)
        .map(|line| {
            line.chars()
                .take_while(|c| *c == ' ' || *c == '\t')
                .collect()
        })
        .filter(|indent: &String| !indent.is_empty())
        .unwrap_or_else(|| " ".into());
    let mut out = Vec::new();
    let formatter = serde_json::ser::PrettyFormatter::with_indent(indent.as_bytes());
    let mut serializer = serde_json::Serializer::with_formatter(&mut out, formatter);
    value
        .serialize(&mut serializer)
        .expect("a JSON value always serializes");
    let mut text = String::from_utf8(out).expect("serde_json writes UTF-8");
    if original.ends_with('\n') {
        text.push('\n');
    }
    text
}

// ---------------------------------------------------------------- review

/// Changed lines between two texts, `- old` then `+ new`, for the editor's
/// confirm step. A plain line diff: edits here touch a handful of lines.
pub fn changed_lines(old: &str, new: &str) -> Vec<String> {
    let old: Vec<&str> = old.lines().collect();
    let new: Vec<&str> = new.lines().collect();
    let prefix = old.iter().zip(&new).take_while(|(a, b)| a == b).count();
    let suffix = old[prefix..]
        .iter()
        .rev()
        .zip(new[prefix..].iter().rev())
        .take_while(|(a, b)| a == b)
        .count();
    let mut out: Vec<String> = old[prefix..old.len() - suffix]
        .iter()
        .map(|l| format!("- {}", l.trim()))
        .collect();
    out.extend(
        new[prefix..new.len() - suffix]
            .iter()
            .map(|l| format!("+ {}", l.trim())),
    );
    out
}

/// What the tuning matrix says about a setting: the first table row that
/// names it, as `section: verdict`. Lets the editor warn before a change
/// that was already measured and rejected.
pub fn matrix_note(matrix: &str, key: &str) -> Option<String> {
    let needle = format!("`{key}`");
    let mut section = "";
    for line in matrix.lines() {
        if let Some(title) = line.strip_prefix("## ") {
            section =
                title.trim_start_matches(|c: char| c.is_ascii_digit() || c == '.' || c == ' ');
            continue;
        }
        if line.starts_with('|') && line.contains(&needle) {
            let cells: Vec<&str> = line.trim_matches('|').split('|').map(str::trim).collect();
            let verdict = cells.last().copied().unwrap_or_default();
            let verdict = verdict.replace("**", "");
            let short: String = verdict.chars().take(90).collect();
            return Some(format!("{section}: {short}"));
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    const CMD: &str = "taskset -c ${cpu_range} ${qwen4_llama_server}\n-m /m/Q4.gguf\n--jinja --flash-attn on\n-c 65536 --parallel 1\n-ot \"per_layer_token_embd\\.weight=CPU\"\n-ctk q8_0 -ctv q8_0\n--no-warmup\n--host 0.0.0.0 --port ${inference_port}";

    fn root() -> &'static std::path::Path {
        std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
    }

    fn llama() -> Schema {
        load(root(), "llama.cpp", Some("llama.cpp-master")).unwrap()
    }

    fn strata() -> Schema {
        load(root(), "strata", Some("polystrata-lean-strata")).unwrap()
    }

    fn spec(flag: &str) -> Spec {
        let (llama, strata) = (llama(), strata());
        llama
            .args
            .iter()
            .chain(&strata.args)
            .chain(&strata.env)
            .find(|spec| spec.matches(flag))
            .cloned()
            .unwrap_or_else(|| panic!("{flag} not in the schemas"))
    }

    fn value(fields: &[Field], flag: &str) -> Option<String> {
        fields
            .iter()
            .find(|f| f.spec.matches(flag))
            .and_then(|f| f.value.clone())
    }

    #[test]
    fn reads_llama_flags_by_any_alias() {
        let fields = read_llama(CMD, &llama());
        assert_eq!(value(&fields, "-c").as_deref(), Some("65536"));
        assert_eq!(value(&fields, "-ctv").as_deref(), Some("q8_0"));
        assert_eq!(value(&fields, "--flash-attn").as_deref(), Some("on"));
        assert_eq!(value(&fields, "--no-warmup").as_deref(), Some("on"));
        assert_eq!(value(&fields, "--threads"), None);
    }

    #[test]
    fn sets_adds_and_removes_llama_flags_in_place() {
        let changed = set_llama(CMD, &spec("-c"), Some("131072"));
        assert!(changed.contains("-c 131072 --parallel 1"), "{changed}");
        assert_eq!(changed.lines().count(), CMD.lines().count());

        let added = set_llama(CMD, &spec("--threads"), Some("10"));
        let lines: Vec<&str> = added.lines().collect();
        assert_eq!(lines[lines.len() - 2], "--threads 10");

        let removed = set_llama(CMD, &spec("-ctk"), None);
        assert!(removed.contains("\n-ctv q8_0\n"), "{removed}");
        let off = set_llama(CMD, &spec("--no-warmup"), None);
        assert!(
            !off.contains("--no-warmup") && !off.contains("\n\n"),
            "{off}"
        );
        // Quoted values never split.
        assert_eq!(set_llama(CMD, &spec("--temp"), None), CMD);
    }

    #[test]
    fn swaps_one_cmd_block_in_the_yaml() {
        let yaml = "models:\n  \"a\":\n    name: \"A\"\n    cmd: |\n      server\n      -c 4096\n\n  b:\n    cmd: |\n      other\n      -c 8192\n";
        assert_eq!(entry_cmd(yaml, "b").as_deref(), Some("other\n-c 8192"));
        let cmd = entry_cmd(yaml, "a").unwrap();
        let updated =
            replace_entry_cmd(yaml, "a", &set_llama(&cmd, &spec("-c"), Some("8192"))).unwrap();
        assert_eq!(updated, yaml.replacen("-c 4096", "-c 8192", 1));
        assert!(replace_entry_cmd(yaml, "missing", "x").is_err());
    }

    const STRATA: &str = "{\n \"exe\": \"strata\",\n \"args\": [\n  \"--spec\",\n  \"3\",\n  \"--kv-grow\",\n  \"--kv\",\n  \"k8v4\"\n ],\n \"env\": {\n  \"STRATA_HC_Q8\": \"1\"\n },\n \"port\": 8089\n}\n";

    #[test]
    fn strata_edits_keep_order_and_layout() {
        let fields = read_strata(&serde_json::from_str(STRATA).unwrap(), &strata());
        assert_eq!(value(&fields, "--spec").as_deref(), Some("3"));
        assert_eq!(value(&fields, "--kv-grow").as_deref(), Some("on"));
        assert_eq!(value(&fields, "STRATA_HC_Q8").as_deref(), Some("1"));

        let spec4 = set_strata(STRATA, &spec("--spec"), Target::StrataArg, Some("4")).unwrap();
        assert_eq!(changed_lines(STRATA, &spec4), ["- \"3\",", "+ \"4\","]);
        let no_grow = set_strata(STRATA, &spec("--kv-grow"), Target::StrataArg, None).unwrap();
        assert_eq!(changed_lines(STRATA, &no_grow), ["- \"--kv-grow\","]);
        let env = set_strata(
            STRATA,
            &spec("STRATA_ADAPT_FETCH"),
            Target::StrataEnv,
            Some("1"),
        )
        .unwrap();
        assert_eq!(
            changed_lines(STRATA, &env),
            [
                "- \"STRATA_HC_Q8\": \"1\"",
                "+ \"STRATA_HC_Q8\": \"1\",",
                "+ \"STRATA_ADAPT_FETCH\": \"1\""
            ]
        );
        assert_eq!(
            set_strata(STRATA, &spec("--spec"), Target::StrataArg, Some("3")).unwrap(),
            STRATA
        );
    }

    #[test]
    fn real_strata_configs_round_trip_unchanged() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
        for path in [
            "vendor/strata-q4/strata-qwen4-35b-a3b.json",
            "vendor/polystrata-lean/strata-ud-iq2_xs-ple_q8.json",
        ] {
            let Ok(text) = std::fs::read_to_string(root.join(path)) else {
                continue;
            };
            let value: Value = serde_json::from_str(&text).unwrap();
            assert_eq!(
                write_like(&text, &value),
                text,
                "{path} would be reformatted"
            );
        }
    }

    #[test]
    fn schemas_merge_overlay_labels_with_build_facts() {
        let llama = llama();
        assert_eq!(llama.build.as_deref(), Some("llama.cpp-master"));
        let ctk = spec("-ctk");
        assert_eq!(
            (ctk.key(), ctk.label.as_str()),
            ("--cache-type-k", "KV cache K")
        );
        assert!(matches!(&ctk.kind, Kind::Choice(values) if values.iter().any(|v| v == "q8_0")));
        assert_eq!(ctk.default.as_deref(), Some("f16"));
        let ctx = spec("--ctx-size");
        assert_eq!(
            (ctx.kind.clone(), ctx.suggest.contains(&"131072".into())),
            (Kind::Number, true)
        );
        assert_eq!(spec("--no-warmup").kind, Kind::Toggle);
        // Only some builds parse a flag; the schema says which.
        let moe = |build| {
            load(root(), "llama.cpp", Some(build))
                .unwrap()
                .args
                .into_iter()
                .find(|spec| spec.key == "--moe-cache-mib")
                .unwrap()
                .supported
        };
        assert!(moe("llama.cpp-master"));
        assert!(!moe("llama.cpp-exp-stack-v2"));
        let strata = strata();
        let find = |key: &str| strata.args.iter().find(|spec| spec.key == key).unwrap();
        assert!(find("--pcie-frac").supported && find("--mtp").supported);
        assert!(!find("--window").supported, "--window is strata-poly only");
        assert!(matches!(&find("--kv").kind, Kind::Choice(v) if v.iter().any(|v| v == "k8v4")));
        // No generated schema: the overlay alone, everything allowed.
        let bare = load(root(), "llama.cpp", Some("not-built")).unwrap();
        assert!(bare.build.is_none() && bare.args.iter().all(|spec| spec.supported));
        assert_eq!(
            build_name("/r/vendor/llama.cpp-d3/build/bin/llama-server"),
            "llama.cpp-d3"
        );
        assert_eq!(
            build_name("/r/vendor/polystrata-lean/build/strata-poly"),
            "polystrata-lean-strata-poly"
        );
    }

    #[test]
    fn real_yaml_entries_read_and_rewrite_unchanged() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
        let Ok(yaml) = std::fs::read_to_string(root.join("llama-swap.yaml")) else {
            return;
        };
        let mut read = 0;
        for entry in crate::swap_yaml::parse_entries(&yaml) {
            let Some(cmd) = entry_cmd(&yaml, &entry.id) else {
                continue;
            };
            assert_eq!(
                replace_entry_cmd(&yaml, &entry.id, &cmd).unwrap(),
                yaml,
                "{}",
                entry.id
            );
            let fields = read_llama(&cmd, &llama());
            if let Some(ctx) = value(&fields, "-c") {
                assert!(
                    ctx.chars().all(|c| c.is_ascii_digit()) || ctx.starts_with("${"),
                    "{}: -c {ctx}",
                    entry.id
                );
            }
            read += 1;
        }
        assert!(read > 0);
    }

    #[test]
    fn matrix_rows_become_notes() {
        let matrix = "## 1. Active Production Serving Flags (Promoted)\n| Switch | Value | Date | Impact |\n| **`STRATA_HC_Q8`** | `\"1\"` | 2026-11-09 | **Quantizes** weights. |\n## 2. Evaluated & Rejected Switches\n| **`STRATA_ROUTE_PRIOR`** | `1.5` | 102 tok/s | **Fails Agent Quality Gate**. |\n";
        assert_eq!(
            matrix_note(matrix, "STRATA_HC_Q8").as_deref(),
            Some("Active Production Serving Flags (Promoted): Quantizes weights.")
        );
        assert!(matrix_note(matrix, "STRATA_ROUTE_PRIOR")
            .unwrap()
            .starts_with("Evaluated & Rejected Switches: Fails"));
        assert_eq!(matrix_note(matrix, "--kv"), None);
    }
}
