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
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    /// A dropdown. The current value is kept even when it is not listed.
    Choice(&'static [&'static str]),
    /// Free text checked to be a number.
    Number,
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

#[derive(Debug, PartialEq, Eq)]
pub struct Spec {
    /// The flag (first is the one written when adding), or the env name.
    pub flags: &'static [&'static str],
    pub label: &'static str,
    pub kind: Kind,
    pub help: &'static str,
}

impl Spec {
    /// The name the tuning matrix and docs use.
    pub fn key(&self) -> &'static str {
        self.flags[0]
    }
}

/// One setting as currently configured. `value` is `None` when the setting
/// is absent (the engine default applies); a present toggle reads `on`.
#[derive(Debug, Clone, PartialEq)]
pub struct Field {
    pub spec: &'static Spec,
    pub target: Target,
    pub value: Option<String>,
}

const KV_TYPES: &[&str] = &[
    "f16", "bf16", "q8_0", "q5_1", "q5_0", "q4_1", "q4_0", "iq4_nl",
];
const CONTEXTS: &[&str] = &["8192", "16384", "32768", "65536", "131072", "262144"];
const BATCHES: &[&str] = &["256", "512", "1024", "2048", "4096"];

pub const LLAMA_FIELDS: &[Spec] = &[
    Spec {
        flags: &["-c", "--ctx-size"],
        label: "Context",
        kind: Kind::Choice(CONTEXTS),
        help: "Tokens of context; 0 uses the model's own.",
    },
    Spec {
        flags: &["-ctk", "--cache-type-k"],
        label: "KV cache K",
        kind: Kind::Choice(KV_TYPES),
        help: "Key cache type; q8_0 halves KV VRAM at little cost.",
    },
    Spec {
        flags: &["-ctv", "--cache-type-v"],
        label: "KV cache V",
        kind: Kind::Choice(KV_TYPES),
        help: "Value cache type; quantized V needs flash attention.",
    },
    Spec {
        flags: &["--flash-attn", "-fa"],
        label: "Flash attention",
        kind: Kind::Choice(&["on", "off", "auto"]),
        help: "Required for a quantized V cache.",
    },
    Spec {
        flags: &["-ngl", "--n-gpu-layers", "--gpu-layers"],
        label: "GPU layers",
        kind: Kind::Number,
        help: "Layers offloaded to the GPU; 99 means all.",
    },
    Spec {
        flags: &["--n-cpu-moe", "-ncmoe"],
        label: "CPU MoE layers",
        kind: Kind::Number,
        help: "Keep the experts of the first N layers on the CPU.",
    },
    Spec {
        flags: &["--cpu-moe", "-cmoe"],
        label: "All experts on CPU",
        kind: Kind::Toggle,
        help: "Keep every MoE expert in system RAM.",
    },
    Spec {
        flags: &["--spec-draft-n-max", "--draft-max"],
        label: "Draft tokens",
        kind: Kind::Number,
        help: "Most tokens drafted per speculative step.",
    },
    Spec {
        flags: &["--batch-size", "-b"],
        label: "Batch",
        kind: Kind::Choice(BATCHES),
        help: "Logical batch for prompt processing.",
    },
    Spec {
        flags: &["--ubatch-size", "-ub"],
        label: "Micro-batch",
        kind: Kind::Choice(BATCHES),
        help: "Physical batch; larger speeds prefill, costs VRAM.",
    },
    Spec {
        flags: &["--threads", "-t"],
        label: "Threads",
        kind: Kind::Number,
        help: "Decode threads; the P-cores are usually best.",
    },
    Spec {
        flags: &["--threads-batch", "-tb"],
        label: "Batch threads",
        kind: Kind::Number,
        help: "Threads for prompt processing.",
    },
    Spec {
        flags: &["--parallel", "-np"],
        label: "Slots",
        kind: Kind::Number,
        help: "Concurrent requests; each splits the context.",
    },
    Spec {
        flags: &["--temp"],
        label: "Temperature",
        kind: Kind::Number,
        help: "Default sampling temperature.",
    },
    Spec {
        flags: &["--top-p"],
        label: "Top-p",
        kind: Kind::Number,
        help: "Default nucleus sampling.",
    },
    Spec {
        flags: &["--top-k"],
        label: "Top-k",
        kind: Kind::Number,
        help: "Default top-k sampling.",
    },
    Spec {
        flags: &["--min-p"],
        label: "Min-p",
        kind: Kind::Number,
        help: "Default min-p sampling.",
    },
    Spec {
        flags: &["--no-warmup"],
        label: "Skip warmup",
        kind: Kind::Toggle,
        help: "Start serving without a warmup pass.",
    },
];

pub const STRATA_ARG_FIELDS: &[Spec] = &[
    Spec {
        flags: &["--max-context"],
        label: "Context",
        kind: Kind::Choice(CONTEXTS),
        help: "Longest context the server accepts.",
    },
    Spec {
        flags: &["--kv"],
        label: "KV cache",
        kind: Kind::Choice(&["k8v4", "fp8", "f16"]),
        help: "k8v4: FP8 keys, int4 values.",
    },
    Spec {
        flags: &["--kv-grow"],
        label: "Elastic KV",
        kind: Kind::Toggle,
        help: "Grow the KV cache on demand instead of reserving it.",
    },
    Spec {
        flags: &["--spec"],
        label: "MTP draft depth",
        kind: Kind::Choice(&["0", "1", "2", "3", "4", "5"]),
        help: "Tokens drafted per step by the MTP head.",
    },
    Spec {
        flags: &["--spec-min-p"],
        label: "Draft min-p",
        kind: Kind::Number,
        help: "Stop drafting below this probability.",
    },
    Spec {
        flags: &["--pcie-frac"],
        label: "PCIe fraction",
        kind: Kind::Number,
        help: "Share of expert misses streamed over PCIe.",
    },
    Spec {
        flags: &["--expert-cache"],
        label: "Expert cache",
        kind: Kind::Choice(&["auto"]),
        help: "VRAM for resident experts; auto fills what is free.",
    },
    Spec {
        flags: &["--prefill"],
        label: "Prefill",
        kind: Kind::Choice(&["auto"]),
        help: "Prefill path selection.",
    },
    Spec {
        flags: &["--prompt-batch"],
        label: "Prompt batch",
        kind: Kind::Choice(BATCHES),
        help: "Prompt tokens per prefill chunk.",
    },
    Spec {
        flags: &["--threads"],
        label: "Threads",
        kind: Kind::Number,
        help: "CPU threads for expert work.",
    },
    Spec {
        flags: &["--window"],
        label: "Window",
        kind: Kind::Number,
        help: "DFlash draft window.",
    },
    Spec {
        flags: &["--lookup"],
        label: "Lookup",
        kind: Kind::Number,
        help: "DFlash lookup depth.",
    },
    Spec {
        flags: &["--vram-pool"],
        label: "VRAM pool",
        kind: Kind::Toggle,
        help: "Pool KV and expert VRAM.",
    },
    Spec {
        flags: &["--lock-experts"],
        label: "Lock experts",
        kind: Kind::Toggle,
        help: "Pin the resident experts.",
    },
    Spec {
        flags: &["--conversation-cache-mib"],
        label: "Conv. cache MiB",
        kind: Kind::Number,
        help: "Host RAM for parked conversations.",
    },
    Spec {
        flags: &["--conversation-cache-slots"],
        label: "Conv. cache slots",
        kind: Kind::Number,
        help: "Conversations kept parked.",
    },
];

const ON_OFF: &[&str] = &["1", "0"];

pub const STRATA_ENV_FIELDS: &[Spec] = &[
    Spec {
        flags: &["STRATA_HC_Q8"],
        label: "HC weights Q8",
        kind: Kind::Choice(ON_OFF),
        help: "Quantize hyper-connection weights; frees ~0.4 GiB.",
    },
    Spec {
        flags: &["STRATA_ADAPT_FETCH"],
        label: "Adaptive fetch",
        kind: Kind::Choice(ON_OFF),
        help: "Admit PCIe-streamed misses into the cache.",
    },
    Spec {
        flags: &["STRATA_PREFILL_CPU_SHARE_MAX"],
        label: "CPU prefill max",
        kind: Kind::Number,
        help: "Prompt chunks up to this size use CPU experts.",
    },
    Spec {
        flags: &["STRATA_PREFILL_LEND_PCT"],
        label: "Prefill lend %",
        kind: Kind::Number,
        help: "Expert cache share lent to prefill.",
    },
    Spec {
        flags: &["STRATA_GR_NORM_FAST"],
        label: "Fast GR norm",
        kind: Kind::Choice(ON_OFF),
        help: "Fused gated-RMS norm kernel.",
    },
    Spec {
        flags: &["STRATA_FORCE_BLOCK_DRAFT"],
        label: "Block draft",
        kind: Kind::Choice(ON_OFF),
        help: "Force block drafting for DFlash.",
    },
    Spec {
        flags: &["STRATA_PREFILL_NVFP4"],
        label: "Prefill NVFP4",
        kind: Kind::Choice(&["w4a8", "off"]),
        help: "NVFP4 prefill path.",
    },
    Spec {
        flags: &["STRATA_PREFILL_IQ1S"],
        label: "Prefill IQ1_S",
        kind: Kind::Choice(&["int8", "off"]),
        help: "IQ1_S prefill path.",
    },
];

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

pub fn read_llama(cmd: &str) -> Vec<Field> {
    let lines: Vec<&str> = cmd.lines().collect();
    let all = cmd_tokens(cmd);
    let text = |(line, start, end): (usize, usize, usize)| &lines[line][start..end];
    LLAMA_FIELDS
        .iter()
        .map(|spec| {
            let position = all
                .iter()
                .position(|token| spec.flags.contains(&text(*token)));
            let value = position.and_then(|at| match spec.kind {
                Kind::Toggle => Some("on".to_owned()),
                _ => all.get(at + 1).map(|token| text(*token).to_owned()),
            });
            Field {
                spec,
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
        .find(|(_, (line, start, end))| spec.flags.contains(&&lines[*line][*start..*end]));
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

pub fn read_strata(config: &Value) -> Vec<Field> {
    let args: Vec<&str> = config["args"]
        .as_array()
        .map(|args| args.iter().filter_map(Value::as_str).collect())
        .unwrap_or_default();
    let mut fields: Vec<Field> = STRATA_ARG_FIELDS
        .iter()
        .map(|spec| {
            let at = args.iter().position(|arg| spec.flags.contains(arg));
            let value = at.and_then(|at| match spec.kind {
                Kind::Toggle => Some("on".to_owned()),
                _ => args
                    .get(at + 1)
                    .filter(|v| !v.starts_with("--"))
                    .map(|v| (*v).to_owned()),
            });
            Field {
                spec,
                target: Target::StrataArg,
                value,
            }
        })
        .collect();
    fields.extend(STRATA_ENV_FIELDS.iter().map(|spec| Field {
        spec,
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
                .position(|arg| arg.as_str().is_some_and(|a| spec.flags.contains(&a)));
            let has_value = |args: &Vec<Value>, at: usize| {
                args.get(at + 1)
                    .and_then(Value::as_str)
                    .is_some_and(|v| !v.starts_with("--"))
            };
            match (at, value, spec.kind) {
                (Some(_), Some(_), Kind::Toggle) | (None, None, _) => {}
                (Some(at), None, _) => {
                    let values = usize::from(spec.kind != Kind::Toggle && has_value(args, at));
                    args.drain(at..=at + values);
                }
                (Some(at), Some(value), _) => {
                    if has_value(args, at) {
                        args[at + 1] = Value::from(value);
                    } else {
                        args.insert(at + 1, Value::from(value));
                    }
                }
                (None, Some(value), kind) => {
                    args.push(Value::from(spec.key()));
                    if kind != Kind::Toggle {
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

    fn spec(flag: &str) -> &'static Spec {
        LLAMA_FIELDS
            .iter()
            .chain(STRATA_ARG_FIELDS)
            .chain(STRATA_ENV_FIELDS)
            .find(|spec| spec.key() == flag)
            .unwrap()
    }

    fn value(fields: &[Field], flag: &str) -> Option<String> {
        fields
            .iter()
            .find(|f| f.spec.key() == flag)
            .and_then(|f| f.value.clone())
    }

    #[test]
    fn reads_llama_flags_by_any_alias() {
        let fields = read_llama(CMD);
        assert_eq!(value(&fields, "-c").as_deref(), Some("65536"));
        assert_eq!(value(&fields, "-ctv").as_deref(), Some("q8_0"));
        assert_eq!(value(&fields, "--flash-attn").as_deref(), Some("on"));
        assert_eq!(value(&fields, "--no-warmup").as_deref(), Some("on"));
        assert_eq!(value(&fields, "--threads"), None);
    }

    #[test]
    fn sets_adds_and_removes_llama_flags_in_place() {
        let changed = set_llama(CMD, spec("-c"), Some("131072"));
        assert!(changed.contains("-c 131072 --parallel 1"), "{changed}");
        assert_eq!(changed.lines().count(), CMD.lines().count());

        let added = set_llama(CMD, spec("--threads"), Some("10"));
        let lines: Vec<&str> = added.lines().collect();
        assert_eq!(lines[lines.len() - 2], "--threads 10");

        let removed = set_llama(CMD, spec("-ctk"), None);
        assert!(removed.contains("\n-ctv q8_0\n"), "{removed}");
        let off = set_llama(CMD, spec("--no-warmup"), None);
        assert!(
            !off.contains("--no-warmup") && !off.contains("\n\n"),
            "{off}"
        );
        // Quoted values never split.
        assert_eq!(set_llama(CMD, spec("--temp"), None), CMD);
    }

    #[test]
    fn swaps_one_cmd_block_in_the_yaml() {
        let yaml = "models:\n  \"a\":\n    name: \"A\"\n    cmd: |\n      server\n      -c 4096\n\n  b:\n    cmd: |\n      other\n      -c 8192\n";
        assert_eq!(entry_cmd(yaml, "b").as_deref(), Some("other\n-c 8192"));
        let cmd = entry_cmd(yaml, "a").unwrap();
        let updated =
            replace_entry_cmd(yaml, "a", &set_llama(&cmd, spec("-c"), Some("8192"))).unwrap();
        assert_eq!(updated, yaml.replacen("-c 4096", "-c 8192", 1));
        assert!(replace_entry_cmd(yaml, "missing", "x").is_err());
    }

    const STRATA: &str = "{\n \"exe\": \"strata\",\n \"args\": [\n  \"--spec\",\n  \"3\",\n  \"--kv-grow\",\n  \"--kv\",\n  \"k8v4\"\n ],\n \"env\": {\n  \"STRATA_HC_Q8\": \"1\"\n },\n \"port\": 8089\n}\n";

    #[test]
    fn strata_edits_keep_order_and_layout() {
        let fields = read_strata(&serde_json::from_str(STRATA).unwrap());
        assert_eq!(value(&fields, "--spec").as_deref(), Some("3"));
        assert_eq!(value(&fields, "--kv-grow").as_deref(), Some("on"));
        assert_eq!(value(&fields, "STRATA_HC_Q8").as_deref(), Some("1"));

        let spec4 = set_strata(STRATA, spec("--spec"), Target::StrataArg, Some("4")).unwrap();
        assert_eq!(changed_lines(STRATA, &spec4), ["- \"3\",", "+ \"4\","]);
        let no_grow = set_strata(STRATA, spec("--kv-grow"), Target::StrataArg, None).unwrap();
        assert_eq!(changed_lines(STRATA, &no_grow), ["- \"--kv-grow\","]);
        let env = set_strata(
            STRATA,
            spec("STRATA_ADAPT_FETCH"),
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
            set_strata(STRATA, spec("--spec"), Target::StrataArg, Some("3")).unwrap(),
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
            let fields = read_llama(&cmd);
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
