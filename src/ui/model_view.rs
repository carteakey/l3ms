//! Model view: what the selected profile is, how it is served, and how it
//! benched. `app.rs` gathers the facts; this module reads serving flags out
//! of a llama-swap `cmd` and draws the view.

use ratatui::{
    layout::{Constraint, Direction, Layout, Rect},
    style::{Modifier, Style},
    text::{Line, Span},
    widgets::{Paragraph, Wrap},
    Frame,
};

use crate::theme;
use crate::ui::{
    glyphs,
    widgets::{self, Cell, Column, Table},
};

/// Flags worth showing, with their label. Long and short spellings share a
/// label; the first occurrence wins.
const FLAGS: &[(&[&str], &str)] = &[
    (&["-c", "--ctx-size"], "ctx"),
    (&["-ngl", "--n-gpu-layers", "--gpu-layers"], "ngl"),
    (&["-ncmoe", "--n-cpu-moe"], "ncmoe"),
    (&["-ctk", "--cache-type-k"], "kv-k"),
    (&["-ctv", "--cache-type-v"], "kv-v"),
    (&["-fa", "--flash-attn"], "fa"),
    (&["-np", "--parallel"], "parallel"),
    (&["-md", "--model-draft"], "draft"),
    (&["--spec-draft-n-max", "--draft-max"], "draft-max"),
    (&["--mmproj"], "mmproj"),
    (&["--engine"], "engine"),
    (&["--config"], "config"),
    (&["--models"], "models"),
    (&["-ot", "--override-tensor"], "override"),
];

/// The server binary or macro (`${qwen38_master_server}` → `qwen38_master`)
/// and the notable flags of a llama-swap `cmd`.
pub fn cmd_facts(cmd: &str) -> (Option<String>, Vec<(&'static str, String)>) {
    let tokens = shell_words::split(cmd)
        .unwrap_or_else(|_| cmd.split_whitespace().map(str::to_owned).collect());
    // The server is the first `${…_server}` macro or known binary; flags
    // before it (such as `taskset -c`) belong to wrappers.
    let server_at = tokens.iter().position(|token| {
        token
            .strip_prefix("${")
            .and_then(|rest| rest.strip_suffix('}'))
            .is_some_and(|name| name.ends_with("_server"))
            || matches!(
                token.rsplit('/').next(),
                Some("llama-server" | "audiocpp-server")
            )
    });
    let server = server_at.map(|at| {
        let token = &tokens[at];
        token
            .strip_prefix("${")
            .and_then(|rest| rest.strip_suffix('}'))
            .and_then(|name| name.strip_suffix("_server"))
            .map(str::to_owned)
            .unwrap_or_else(|| token.rsplit('/').next().unwrap_or(token).to_owned())
    });
    let mut facts: Vec<(&'static str, String)> = Vec::new();
    let mut index = server_at.map_or(0, |at| at + 1);
    while index < tokens.len() {
        let token = tokens[index].as_str();
        let (flag, inline) = match token.split_once('=') {
            Some((flag, value)) if flag.starts_with('-') => (flag, Some(value.to_owned())),
            _ => (token, None),
        };
        if let Some((_, label)) = FLAGS.iter().find(|(names, _)| names.contains(&flag)) {
            let value = inline.or_else(|| {
                tokens
                    .get(index + 1)
                    .filter(|next| !next.starts_with('-') || next.parse::<i64>().is_ok())
                    .cloned()
            });
            if let Some(value) = value {
                if !facts.iter().any(|(existing, _)| existing == label) {
                    let value = value
                        .strip_prefix("${")
                        .and_then(|rest| rest.strip_suffix('}'))
                        .map(str::to_owned)
                        .unwrap_or(value);
                    facts.push((label, value));
                }
                index += 1;
            }
        }
        index += 1;
    }
    (server, facts)
}

/// A readable name for a macro value: the `vendor/<checkout>` directory for
/// binaries under `vendor/`, otherwise the file name.
pub fn macro_display(value: &str) -> String {
    if let Some((_, rest)) = value.split_once("/vendor/") {
        if let Some(checkout) = rest.split('/').next().filter(|part| !part.is_empty()) {
            let file = value.rsplit('/').next().unwrap_or_default();
            return if file.ends_with(".json") {
                format!("{checkout}/{file}")
            } else {
                checkout.to_owned()
            };
        }
    }
    value.rsplit('/').next().unwrap_or(value).to_owned()
}

/// Human size such as `46.1 GB`.
pub fn human_bytes(bytes: u64) -> String {
    const UNITS: [&str; 5] = ["B", "KB", "MB", "GB", "TB"];
    let mut value = bytes as f64;
    let mut unit = 0;
    while value >= 1000.0 && unit < UNITS.len() - 1 {
        value /= 1000.0;
        unit += 1;
    }
    if unit == 0 {
        format!("{bytes} B")
    } else {
        format!("{value:.1} {}", UNITS[unit])
    }
}

/// `3600` → `1 h`, `300` → `5 min`.
pub fn human_ttl(seconds: u64) -> String {
    match seconds {
        0 => "never unloads".into(),
        s if s % 3600 == 0 => format!("{} h", s / 3600),
        s if s % 60 == 0 => format!("{} min", s / 60),
        s => format!("{s} s"),
    }
}

/// Quantization named in a model file name or variant string: `UD-Q4_K_XL`,
/// `IQ3_S`, `Q8_0`, `BF16`, `MXFP4`, `INT8` and the like. `None` when absent.
pub fn quant_of(file: &str) -> Option<String> {
    let name = if file.contains('/') {
        file.rsplit('/').next().unwrap_or(file)
    } else {
        file
    };
    let stem = name
        .strip_suffix(".gguf")
        .or_else(|| name.strip_suffix(".safetensors"))
        .unwrap_or(name);
    // Shards end in `-00001-of-00002`; drop that before reading the tail.
    let stem = match stem.rfind("-of-") {
        Some(at) => stem[..at].rsplit_once('-').map_or(stem, |(head, _)| head),
        None => stem,
    };
    let parts: Vec<&str> = stem
        .split(['-', '.', '_', ' ', '(', ')', ',', ';'])
        .filter(|part| !part.is_empty())
        .collect();
    let upper = stem.to_ascii_uppercase();
    for (index, part) in parts.iter().enumerate() {
        let part = part.to_ascii_uppercase();
        let is_quant = (part.starts_with("IQ") || part.starts_with('Q'))
            && part[if part.starts_with("IQ") { 2 } else { 1 }..]
                .chars()
                .next()
                .is_some_and(|c| c.is_ascii_digit())
            || matches!(
                part.as_str(),
                "BF16"
                    | "F16"
                    | "F32"
                    | "FP16"
                    | "FP32"
                    | "FP8"
                    | "FP4"
                    | "MXFP4"
                    | "NVFP4"
                    | "INT8"
                    | "INT4"
            );
        if !is_quant {
            continue;
        }
        // Rejoin the suffix pieces (`Q4` `K` `XL` → `Q4_K_XL`).
        let start = upper
            .match_indices(&part)
            .map(|(at, _)| at)
            .find(|at| *at == 0 || !upper.as_bytes()[at - 1].is_ascii_alphanumeric())?;
        let mut end = start + part.len();
        for piece in &parts[index + 1..] {
            let piece = piece.to_ascii_uppercase();
            if matches!(
                piece.as_str(),
                "K" | "S" | "M" | "L" | "XS" | "XL" | "XXS" | "NL" | "0" | "1"
            ) {
                end += 1 + piece.len();
            } else {
                break;
            }
        }
        let mut quant = upper[start..end.min(upper.len())].replace('-', "_");
        if upper[..start].ends_with("UD-") || upper[..start].ends_with("UD_") {
            quant = format!("UD-{quant}");
        }
        return Some(quant);
    }
    None
}

/// Where a model file came from: the publisher directory under a `models`
/// folder (`~/models/unsloth/…` → `unsloth`), `strata pack` for local Strata
/// packs, otherwise the parent directory.
pub fn source_of(path: &str) -> String {
    let parts: Vec<&str> = path.split('/').filter(|part| !part.is_empty()).collect();
    if parts.iter().any(|part| part.ends_with("-strata-pack")) {
        return "strata pack".into();
    }
    if let Some(at) = parts.iter().position(|part| *part == "models") {
        if let Some(publisher) = parts.get(at + 1).filter(|_| parts.len() > at + 2) {
            return (*publisher).to_owned();
        }
    }
    parts
        .len()
        .checked_sub(2)
        .and_then(|at| parts.get(at))
        .map_or_else(String::new, |part| (*part).to_owned())
}

/// One bench run as shown in the view.
#[derive(Debug, Clone, PartialEq)]
pub struct BenchRow {
    pub date: String,
    pub tg: Option<f64>,
    pub pp: Option<f64>,
    /// Engine build the run used (`b13148`, a short commit), or empty.
    pub build: String,
    pub setup: String,
}

pub struct ModelViewData<'a> {
    pub id: &'a str,
    pub lane_style: Style,
    pub state: Option<&'a str>,
    /// Whether router state applies (language entries and media profiles
    /// served by an engine). Others show no state at all.
    pub routed: bool,
    pub title: Option<&'a str>,
    pub description: Option<&'a str>,
    /// Label/value rows: serving, model file, flags, ttl, tasks, runtime.
    pub facts: Vec<(&'static str, String)>,
    pub bench: &'a [BenchRow],
    /// Keys that apply to this profile, e.g. `Enter chat · L load`.
    pub keys: String,
    pub focused: bool,
    /// Rain clock for unused space (`0` in static renders). It stops while
    /// a model generates, so the screen is still when you read numbers.
    pub tick: u64,
}

fn state_span(state: Option<&str>, routed: bool) -> Span<'static> {
    if !routed {
        return Span::raw("");
    }
    match state {
        Some("loaded") => Span::styled(format!("{} loaded", glyphs::dot_ok()), theme::title()),
        Some("loading") => {
            Span::styled(format!("{} loading", glyphs::dot_warn()), theme::warning())
        }
        Some("unloaded") => Span::styled(format!("{} unloaded", glyphs::dot_empty()), theme::dim()),
        Some(other) => Span::styled(other.to_owned(), theme::dim()),
        None => Span::styled(
            format!("{} not listed by the router", glyphs::dot_dim()),
            theme::dim(),
        ),
    }
}

/// `Enter chat · L load` → key/action pairs for [`widgets::key_hints`].
fn hint_pairs(keys: &str) -> Vec<(&str, &str)> {
    keys.split(" · ")
        .map(|hint| hint.split_once(' ').unwrap_or((hint, "")))
        .collect()
}

const BENCH_COLUMNS: &[Column] = &[
    Column::left("DATE", 10, 0),
    Column::right("TG T/S", 7, 0),
    Column::right("PP T/S", 8, 1),
    Column::left("BUILD", 9, 2),
    Column::left("SETUP", 0, 3),
];

/// Draw the profile: a header with its router state, what it is, how it is
/// served, its bench history and the keys that apply. The caller draws any
/// task or result section below it.
pub fn draw(frame: &mut Frame, area: Rect, data: &ModelViewData) {
    let inner = widgets::padded(area);
    if inner.height == 0 || inner.width == 0 {
        return;
    }
    let width = inner.width;
    // The id carries focus: phosphor when the pane has the keys, the lane
    // colour when the sidebar does.
    let id_style = if data.focused {
        theme::title()
    } else {
        data.lane_style.add_modifier(Modifier::BOLD)
    };
    let mut lines = vec![
        Line::from(vec![
            Span::styled(data.id.to_owned(), id_style),
            Span::raw(" "),
            state_span(data.state, data.routed),
        ]),
        widgets::rule(width),
    ];
    if let Some(title) = data.title {
        lines.push(Line::from(Span::styled(title.to_owned(), theme::text())));
    }
    if let Some(description) = data.description {
        lines.push(Line::from(Span::styled(
            description.to_owned(),
            theme::dim(),
        )));
    }
    if data.title.is_some() || data.description.is_some() {
        lines.push(Line::from(""));
    }
    for (label, value) in &data.facts {
        lines.extend(widgets::fact_wrapped(label, value, width));
    }

    // Facts, then bench history right below them, with the key hints pinned
    // to the last row. Bench rows give way first on short panes.
    let text_height = widgets::wrapped_height(&lines, width).min(inner.height.saturating_sub(1));
    let bench_height = if data.bench.is_empty() {
        0
    } else {
        (data.bench.len() as u16 + 3).min(inner.height.saturating_sub(text_height + 1))
    };
    let parts = Layout::default()
        .direction(Direction::Vertical)
        .constraints([
            Constraint::Length(text_height),
            Constraint::Length(bench_height),
            Constraint::Min(0),
            Constraint::Length(1),
        ])
        .split(inner);
    frame.render_widget(
        Paragraph::new(lines)
            .style(theme::text())
            .wrap(Wrap { trim: false }),
        parts[0],
    );
    if bench_height > 0 {
        let rows: Vec<Vec<Cell>> = data
            .bench
            .iter()
            .map(|run| {
                let rate = |value: Option<f64>| {
                    value.map_or_else(|| glyphs::dash().to_owned(), |v| format!("{v:.1}"))
                };
                vec![
                    Cell::new(run.date.clone()),
                    Cell::styled(rate(run.tg), theme::title()),
                    Cell::new(rate(run.pp)),
                    Cell::styled(
                        if run.build.is_empty() {
                            glyphs::dash().to_owned()
                        } else {
                            run.build.clone()
                        },
                        theme::dim(),
                    ),
                    Cell::styled(run.setup.clone(), theme::dim()),
                ]
            })
            .collect();
        let bench_area = parts[1];
        // Runs are newest first; the trend reads oldest to newest.
        let rates: Vec<f64> = data.bench.iter().rev().filter_map(|run| run.tg).collect();
        let mut heading =
            widgets::section("Bench history", Some(format!("{} runs", data.bench.len())));
        if rates.len() >= 2 {
            let best = rates.iter().copied().fold(0.0_f64, f64::max);
            heading.spans.push(Span::styled(
                format!("{}best {best:.1} tok/s  ", glyphs::sep()),
                theme::dim(),
            ));
            let trend: Vec<u64> = rates.iter().map(|rate| rate.round() as u64).collect();
            heading.spans.extend(
                widgets::spark(
                    &trend,
                    best.ceil() as u64,
                    trend.len().min(24),
                    theme::Level::Ok,
                )
                .spans,
            );
        }
        frame.render_widget(
            Paragraph::new(vec![Line::from(""), heading]),
            Rect {
                height: 2.min(bench_area.height),
                ..bench_area
            },
        );
        widgets::draw_table(
            frame,
            Rect {
                y: bench_area.y + 2,
                height: bench_area.height.saturating_sub(2),
                ..bench_area
            },
            &Table {
                columns: BENCH_COLUMNS,
                rows: &rows,
                selected: None,
                flex_min: 10,
                flex_max: 60,
            },
        );
    }
    if parts[2].height >= 4 {
        widgets::draw_rain(
            frame,
            Rect {
                y: parts[2].y + 1,
                height: parts[2].height - 1,
                ..parts[2]
            },
            data.tick,
            0x5D1,
            crate::ui::brand::Rain::Full,
        );
    }
    frame.render_widget(
        Paragraph::new(widgets::key_hints(&hint_pairs(&data.keys))),
        parts[3],
    );
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn facts_read_macros_and_both_flag_spellings() {
        let cmd = "taskset -c ${cpu_range} ${qwen38_master_server}\n-m /m/x.gguf -c 98304 -ngl 99 --n-cpu-moe 45\n-ctk q8_0 -ctv q4_0 -fa on --port ${PORT}\n";
        let (server, facts) = cmd_facts(cmd);
        assert_eq!(server.as_deref(), Some("qwen38_master"));
        let get = |label: &str| {
            facts
                .iter()
                .find(|(l, _)| *l == label)
                .map(|(_, v)| v.as_str())
        };
        assert_eq!(get("ctx"), Some("98304"));
        assert_eq!(get("ngl"), Some("99"));
        assert_eq!(get("ncmoe"), Some("45"));
        assert_eq!(get("kv-k"), Some("q8_0"));
        assert_eq!(get("kv-v"), Some("q4_0"));
        assert_eq!(get("fa"), Some("on"));
        // `-c` in `taskset -c` precedes the server; it is the cpu range macro.
        assert_eq!(facts.iter().filter(|(l, _)| *l == "ctx").count(), 1);
    }

    #[test]
    fn strata_and_engine_commands_yield_their_engine_and_config() {
        let (server, facts) = cmd_facts(
            "taskset -c ${cpu_range} ${strata_python}\n${strata_server}\n--engine strata\n--config ${strata_iq3_config}\n--fit-max-tokens\n",
        );
        assert_eq!(server.as_deref(), Some("strata"));
        assert!(facts.contains(&("engine", "strata".into())));
        assert!(facts.contains(&("config", "strata_iq3_config".into())));
        let (server, _) = cmd_facts(
            "/usr/bin/bash -c 'cd x && exec python /v/ComfyUI/main.py --listen 127.0.0.1'",
        );
        assert_eq!(server, None);
    }

    #[test]
    fn macro_values_show_their_vendor_checkout() {
        assert_eq!(
            macro_display("${env.L3MS_ROOT}/vendor/llama.cpp-exp-stack-v2/build/bin/llama-server"),
            "llama.cpp-exp-stack-v2"
        );
        assert_eq!(
            macro_display("${env.L3MS_ROOT}/vendor/strata-v0.1.44.1/strata-iq3_xxs.json"),
            "strata-v0.1.44.1/strata-iq3_xxs.json"
        );
        assert_eq!(macro_display("/usr/bin/llama-server"), "llama-server");
    }

    #[test]
    fn quant_and_source_read_from_paths() {
        let cases = [
            ("gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf", Some("UD-Q4_K_XL")),
            ("Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf", Some("IQ3_S")),
            (
                "Qwen3.8-Flash-Next-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf",
                Some("IQ3_XXS"),
            ),
            ("Qwen3.8-27B-UD-IQ3_XXS.gguf", Some("UD-IQ3_XXS")),
            ("model-IQ4_NL.gguf", Some("IQ4_NL")),
            ("Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf", Some("Q8_0")),
            ("qwen4-35b-a3b-ud-q4_k_xl-trunk40.gguf", Some("UD-Q4_K_XL")),
            ("model-bf16.gguf", Some("BF16")),
            ("embeddinggemma.gguf", None),
            ("flux3_image_klein_int8_convrot.safetensors", Some("INT8")),
            ("MiniMax-H3-Image-Pruned-Q4_K_M.gguf", Some("Q4_K_M")),
            (
                "INT8 ConvRot diffusion model, Qwen3-VL 4B encoder",
                Some("INT8"),
            ),
            ("Kokoro 82M Q8_0 GGUF (181 MiB)", Some("Q8_0")),
            ("Breeze-TTS-2 Q8_0 GGUF, CUDA", Some("Q8_0")),
        ];
        for (file, quant) in cases {
            assert_eq!(quant_of(file).as_deref(), quant, "{file}");
        }
        assert_eq!(
            source_of("/home/k/models/unsloth/gemma-GGUF/x.gguf"),
            "unsloth"
        );
        assert_eq!(
            source_of("/mnt/dev/models/unsloth/Qwen4-GGUF/Q8_0/x.gguf"),
            "unsloth"
        );
        assert_eq!(
            source_of("/home/k/models/qwen4-strata-pack/trunk.gguf"),
            "strata pack"
        );
        assert_eq!(source_of("/opt/weights/x.gguf"), "weights");
    }

    #[test]
    fn human_units() {
        assert_eq!(human_bytes(46_100_000_000), "46.1 GB");
        assert_eq!(human_bytes(512), "512 B");
        assert_eq!(human_ttl(3600), "1 h");
        assert_eq!(human_ttl(300), "5 min");
        assert_eq!(human_ttl(45), "45 s");
    }
}
