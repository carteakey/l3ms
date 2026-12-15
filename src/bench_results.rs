//! Bounded discovery and comparison of benchmark result records.
//!
//! Benchmark runners write JSONL under `bench-models/logs/results/`; the
//! paired A/B harnesses (`bench-qwen38-refresh-probe.py`) write theirs to
//! `logs/results/*.jsonl` in their own shape (`tg_steady_mean`, a `pp` map),
//! which is mapped onto the same record. Older hand-written benchmark notes
//! may still be Markdown, so the reader accepts both formats without allowing
//! an untrusted result file to consume unbounded memory.

use std::cmp::Ordering;
use std::collections::BTreeMap;
use std::fs;
use std::io::ErrorKind;
use std::path::{Path, PathBuf};

use anyhow::{Context, Result};
use serde::{Deserialize, Serialize};
use serde_json::Value;

const MAX_RESULT_FILE_BYTES: usize = 8 * 1024 * 1024;
const MAX_RESULT_LINE_BYTES: usize = 512 * 1024;
const MAX_RESULTS: usize = 10_000;

/// A normalized benchmark result record. Unknown JSON fields are intentionally
/// ignored so newer runner metadata remains readable by older binaries.
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct BenchResult {
    pub ts: String,
    pub model_key: String,
    pub profile: String,
    pub profile_signature: String,
    pub model: String,
    pub backend: String,
    pub strategy: String,
    pub ngl: Option<u64>,
    pub n_cpu_moe: Option<u64>,
    pub override_tensor: String,
    pub fit_ctx: Option<u64>,
    pub fit_target: Option<u64>,
    pub ctx: String,
    pub ctk: String,
    pub ctv: String,
    pub threads: Option<u64>,
    pub repetitions: Option<u64>,
    pub pp_tokens: Option<u64>,
    pub pp_ts: Option<f64>,
    pub pp_std: Option<f64>,
    pub tg_tokens: Option<u64>,
    pub tg_ts: Option<f64>,
    pub tg_std: Option<f64>,
    pub git_sha: String,
    pub llama_version: String,
    pub log_file: String,
    pub notes: String,
    /// Engine build that produced the row (`git describe` or a bundle version).
    pub engine_build: String,
    #[serde(skip)]
    pub source: PathBuf,
}

/// A malformed row or file omitted from a result listing.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct BenchResultIssue {
    pub source: PathBuf,
    pub line: Option<usize>,
    pub error: String,
}

/// Bounded result discovery output suitable for a UI or CLI browser.
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct BenchResultLoad {
    pub results: Vec<BenchResult>,
    pub issues: Vec<BenchResultIssue>,
    pub files_read: usize,
    pub truncated_rows: usize,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ResultSort {
    TimestampDesc,
    ModelAsc,
    PromptThroughputDesc,
    GenerationThroughputDesc,
}

#[derive(Debug, Clone, PartialEq)]
pub struct ResultComparison {
    pub left: BenchResult,
    pub right: BenchResult,
    pub metrics: BTreeMap<String, MetricDelta>,
}

#[derive(Debug, Clone, PartialEq)]
pub struct MetricDelta {
    pub left: Option<f64>,
    pub right: Option<f64>,
    pub delta: Option<f64>,
}

/// Discover results in the canonical repository location and the historical
/// `bench-results/` location used by the original TODO.
pub fn load_results(root: impl AsRef<Path>) -> Result<BenchResultLoad> {
    load_results_in(root.as_ref())
}

pub fn load_results_in(root: &Path) -> Result<BenchResultLoad> {
    let mut files = Vec::new();
    // (directory, Markdown accepted): `logs/results/` also holds READMEs and run notes.
    for (relative, markdown) in [
        ("bench-models/logs/results", true),
        ("bench-results", true),
        ("logs/results", false),
    ] {
        let directory = root.join(relative);
        let entries = match fs::read_dir(&directory) {
            Ok(entries) => entries,
            Err(error) if error.kind() == ErrorKind::NotFound => continue,
            Err(error) => {
                return Err(error).with_context(|| {
                    format!("failed to read result directory {}", directory.display())
                })
            }
        };
        for entry in entries {
            let entry = entry.with_context(|| {
                format!("failed to inspect result directory {}", directory.display())
            })?;
            let path = entry.path();
            if !path.is_file() {
                continue;
            }
            let extension = path
                .extension()
                .and_then(|value| value.to_str())
                .unwrap_or_default();
            let extension = extension.to_ascii_lowercase();
            let wanted = matches!(extension.as_str(), "jsonl" | "json")
                || (markdown && matches!(extension.as_str(), "md" | "markdown"));
            if wanted {
                files.push(path);
            }
        }
    }
    files.sort();
    files.dedup();

    let mut load = BenchResultLoad::default();
    for path in files {
        load.files_read += 1;
        let bytes = fs::read(&path)
            .with_context(|| format!("failed to read benchmark result {}", path.display()))?;
        if bytes.len() > MAX_RESULT_FILE_BYTES {
            load.issues.push(BenchResultIssue {
                source: path,
                line: None,
                error: format!("result file exceeds {MAX_RESULT_FILE_BYTES} bytes"),
            });
            continue;
        }
        let source = path.clone();
        let extension = path
            .extension()
            .and_then(|value| value.to_str())
            .unwrap_or_default();
        if matches!(extension.to_ascii_lowercase().as_str(), "md" | "markdown") {
            parse_markdown_results(&String::from_utf8_lossy(&bytes), &source, &mut load);
        } else if extension.eq_ignore_ascii_case("json") {
            parse_json_document(&bytes, &source, &mut load);
        } else {
            parse_json_results(&bytes, &source, &mut load);
        }
        if load.results.len() >= MAX_RESULTS {
            load.truncated_rows += load.results.len() - MAX_RESULTS;
            load.results.truncate(MAX_RESULTS);
            break;
        }
    }
    sort_results(&mut load.results, ResultSort::TimestampDesc);
    Ok(load)
}

pub fn sort_results(results: &mut [BenchResult], sort: ResultSort) {
    results.sort_by(|left, right| {
        let ordering = match sort {
            ResultSort::TimestampDesc => right.ts.cmp(&left.ts),
            ResultSort::ModelAsc => left.model_key.cmp(&right.model_key),
            ResultSort::PromptThroughputDesc => compare_optional_f64(right.pp_ts, left.pp_ts),
            ResultSort::GenerationThroughputDesc => compare_optional_f64(right.tg_ts, left.tg_ts),
        };
        ordering
            .then_with(|| left.model_key.cmp(&right.model_key))
            .then_with(|| left.strategy.cmp(&right.strategy))
            .then_with(|| left.source.cmp(&right.source))
    });
}

pub fn compare_results(left: &BenchResult, right: &BenchResult) -> ResultComparison {
    let mut metrics = BTreeMap::new();
    for (name, left_value, right_value) in [
        ("pp_ts", left.pp_ts, right.pp_ts),
        ("tg_ts", left.tg_ts, right.tg_ts),
        ("pp_std", left.pp_std, right.pp_std),
        ("tg_std", left.tg_std, right.tg_std),
    ] {
        metrics.insert(
            name.to_owned(),
            MetricDelta {
                left: left_value,
                right: right_value,
                delta: left_value.zip(right_value).map(|(a, b)| b - a),
            },
        );
    }
    ResultComparison {
        left: left.clone(),
        right: right.clone(),
        metrics,
    }
}

/// A `.json` file is one document: a row object or an array of rows. Read line
/// by line, a pretty-printed file was one "invalid JSON" issue per line.
fn parse_json_document(bytes: &[u8], source: &Path, load: &mut BenchResultLoad) {
    let issue = |error: String| BenchResultIssue {
        source: source.to_owned(),
        line: None,
        error,
    };
    let value: Value = match serde_json::from_slice(bytes) {
        Ok(value) => value,
        Err(error) => {
            load.issues.push(issue(format!("invalid JSON: {error}")));
            return;
        }
    };
    let rows = match value {
        Value::Array(rows) => rows,
        object @ Value::Object(_) => vec![object],
        _ => {
            load.issues.push(issue(
                "result file must be a JSON object or array".to_owned(),
            ));
            return;
        }
    };
    for row in rows {
        let Value::Object(object) = row else {
            load.issues
                .push(issue("result row must be a JSON object".to_owned()));
            continue;
        };
        match serde_json::from_value::<BenchResult>(Value::Object(object.clone())) {
            Ok(mut result) => {
                normalize_ab_row(&mut result, &object);
                result.source = source.to_owned();
                load.results.push(result);
            }
            Err(error) => load
                .issues
                .push(issue(format!("invalid result row: {error}"))),
        }
    }
}

fn parse_json_results(bytes: &[u8], source: &Path, load: &mut BenchResultLoad) {
    for (line_number, line) in bytes.split(|byte| *byte == b'\n').enumerate() {
        if line.len() > MAX_RESULT_LINE_BYTES {
            load.issues.push(BenchResultIssue {
                source: source.to_owned(),
                line: Some(line_number + 1),
                error: format!("result row exceeds {MAX_RESULT_LINE_BYTES} bytes"),
            });
            continue;
        }
        let line = String::from_utf8_lossy(line).trim().to_owned();
        if line.is_empty() {
            continue;
        }
        let value: Value = match serde_json::from_str(&line) {
            Ok(value) => value,
            Err(error) => {
                load.issues.push(BenchResultIssue {
                    source: source.to_owned(),
                    line: Some(line_number + 1),
                    error: format!("invalid JSON: {error}"),
                });
                continue;
            }
        };
        let Some(object) = value.as_object() else {
            load.issues.push(BenchResultIssue {
                source: source.to_owned(),
                line: Some(line_number + 1),
                error: "result row must be a JSON object".to_owned(),
            });
            continue;
        };
        let mut result: BenchResult = match serde_json::from_value(Value::Object(object.clone())) {
            Ok(result) => result,
            Err(error) => {
                load.issues.push(BenchResultIssue {
                    source: source.to_owned(),
                    line: Some(line_number + 1),
                    error: format!("invalid result row: {error}"),
                });
                continue;
            }
        };
        normalize_ab_row(&mut result, object);
        result.source = source.to_owned();
        load.results.push(result);
    }
}

/// A paired A/B probe row: steady decode is the last probes' mean, prompt
/// speed the mean of the 2,048-token probes, the arm label the notes, and an
/// arm that names its served profile (`"profile"`) belongs to that profile.
/// Only fills what the row left empty.
fn normalize_ab_row(result: &mut BenchResult, object: &serde_json::Map<String, Value>) {
    if result.tg_ts.is_none() {
        result.tg_ts = object.get("tg_steady_mean").and_then(Value::as_f64);
    }
    if result.pp_ts.is_none() {
        let probes = object
            .get("pp")
            .and_then(|pp| pp.get("2048"))
            .and_then(Value::as_array);
        let rates: Vec<f64> = probes
            .into_iter()
            .flatten()
            .filter_map(|probe| probe.get("pp").and_then(Value::as_f64))
            .collect();
        if !rates.is_empty() {
            result.pp_ts = Some(rates.iter().sum::<f64>() / rates.len() as f64);
            result.pp_tokens = Some(2048);
        }
    }
    if result.model_key.is_empty() {
        if let Some(profile) = object.get("profile").and_then(Value::as_str) {
            result.model_key = profile.to_owned();
        }
    }
    if result.notes.is_empty() {
        if let Some(label) = object.get("label").and_then(Value::as_str) {
            result.notes = label.to_owned();
        }
    }
}

fn parse_markdown_results(text: &str, source: &Path, load: &mut BenchResultLoad) {
    let mut current = BenchResult {
        model_key: source
            .file_stem()
            .and_then(|value| value.to_str())
            .unwrap_or_default()
            .to_owned(),
        source: source.to_owned(),
        ..BenchResult::default()
    };
    for (line_number, line) in text.lines().enumerate() {
        if line.len() > MAX_RESULT_LINE_BYTES {
            load.issues.push(BenchResultIssue {
                source: source.to_owned(),
                line: Some(line_number + 1),
                error: format!("result row exceeds {MAX_RESULT_LINE_BYTES} bytes"),
            });
            continue;
        }
        if !line.trim_start().starts_with('|') || line.contains("---") {
            continue;
        }
        let cells = line
            .trim()
            .trim_matches('|')
            .split('|')
            .map(str::trim)
            .collect::<Vec<_>>();
        for index in 0..cells.len().saturating_sub(1) {
            let Some((kind, tokens)) = parse_test_cell(cells[index]) else {
                continue;
            };
            let Some(speed) = parse_speed(cells[index + 1]) else {
                continue;
            };
            if kind == "pp" {
                current.pp_tokens = Some(tokens);
                current.pp_ts = Some(speed.0);
                current.pp_std = speed.1;
            } else {
                current.tg_tokens = Some(tokens);
                current.tg_ts = Some(speed.0);
                current.tg_std = speed.1;
            }
        }
    }
    if current.pp_ts.is_some() || current.tg_ts.is_some() {
        load.results.push(current);
    } else {
        load.issues.push(BenchResultIssue {
            source: source.to_owned(),
            line: None,
            error: "no pp/tg throughput rows found".to_owned(),
        });
    }
}

fn parse_test_cell(cell: &str) -> Option<(&str, u64)> {
    let mut parts = cell.split_whitespace();
    let kind = parts.next()?;
    if kind != "pp" && kind != "tg" {
        return None;
    }
    Some((kind, parts.next()?.parse().ok()?))
}

fn parse_speed(cell: &str) -> Option<(f64, Option<f64>)> {
    let mut parts = cell.split('±');
    let value = parts.next()?.trim().parse().ok()?;
    let std = parts.next().and_then(|part| part.trim().parse().ok());
    Some((value, std))
}

fn compare_optional_f64(left: Option<f64>, right: Option<f64>) -> Ordering {
    left.zip(right).map_or_else(
        || right.is_some().cmp(&left.is_some()),
        |(a, b)| a.partial_cmp(&b).unwrap_or(Ordering::Equal),
    )
}

#[cfg(test)]
mod tests {
    use std::fs;

    use tempfile::TempDir;

    use super::*;

    #[test]
    fn loads_jsonl_and_reports_malformed_rows() {
        let temp = TempDir::new().unwrap();
        let directory = temp.path().join("bench-models/logs/results");
        fs::create_dir_all(&directory).unwrap();
        fs::write(
            directory.join("qwen.jsonl"),
            "{\"ts\":\"2026-08-10T00:00:00Z\",\"model_key\":\"qwen\",\"pp_ts\":12.5,\"tg_ts\":4.5}\nnot json\n",
        )
        .unwrap();
        let load = load_results_in(temp.path()).unwrap();
        assert_eq!(load.results.len(), 1);
        assert_eq!(load.results[0].model_key, "qwen");
        assert_eq!(load.results[0].pp_ts, Some(12.5));
        assert_eq!(load.issues.len(), 1);
    }

    #[test]
    fn a_pretty_printed_json_file_is_one_document_not_one_issue_per_line() {
        let temp = TempDir::new().unwrap();
        let directory = temp.path().join("bench-models/logs/results");
        fs::create_dir_all(&directory).unwrap();
        fs::write(
            directory.join("sweep.json"),
            "[\n  {\n    \"model_key\": \"a\",\n    \"tg_ts\": 1.0\n  },\n  {\"model_key\": \"b\"}\n]\n",
        )
        .unwrap();
        fs::write(directory.join("one.json"), "{\n  \"model_key\": \"c\"\n}\n").unwrap();
        let load = load_results_in(temp.path()).unwrap();
        assert!(load.issues.is_empty(), "{:?}", load.issues);
        assert_eq!(load.results.len(), 3);
    }

    #[test]
    fn reads_ab_probe_rows_from_logs_results_and_skips_its_markdown() {
        let temp = TempDir::new().unwrap();
        let directory = temp.path().join("logs/results");
        fs::create_dir_all(&directory).unwrap();
        fs::write(
            directory.join("ab.jsonl"),
            concat!(
                r#"{"label":"base","profile":"qwen38-flash-next-plat","engine_build":"v0.2.20-poly.6+60 fd9486a","ts":"2026-12-09 18:44:00","#,
                r#""tg_steady_mean":69.0,"pp":{"2048":[{"pp":1230.0},{"pp":1238.0}],"8192":[{"pp":1779.0}]}}"#,
                "\n",
                r#"{"label":"b:env:STRATA_X=1","ts":"2026-12-09 18:49:00","tg_steady_mean":57.0}"#,
            ),
        )
        .unwrap();
        fs::write(directory.join("README.md"), "| pp512 | 1.0 |\n").unwrap();
        let load = load_results_in(temp.path()).unwrap();
        assert_eq!(load.files_read, 1);
        assert_eq!(load.results.len(), 2);
        let served = load.results.iter().find(|row| row.notes == "base").unwrap();
        assert_eq!(served.model_key, "qwen38-flash-next-plat");
        assert_eq!(served.tg_ts, Some(69.0));
        assert_eq!(served.pp_ts, Some(1234.0));
        assert_eq!(served.pp_tokens, Some(2048));
        assert_eq!(served.engine_build, "v0.2.20-poly.6+60 fd9486a");
        let arm = load.results.iter().find(|row| row.notes != "base").unwrap();
        assert!(
            arm.model_key.is_empty(),
            "an arm that is not a profile stays unattached"
        );
    }

    #[test]
    fn parses_markdown_pp_and_tg_rows() {
        let temp = TempDir::new().unwrap();
        let directory = temp.path().join("bench-results");
        fs::create_dir_all(&directory).unwrap();
        fs::write(
            directory.join("run.md"),
            "| test | speed |\n| --- | --- |\n| pp 512 | 123.4 ± 1.2 |\n| tg 128 | 45.6 ± 0.7 |\n",
        )
        .unwrap();
        let load = load_results_in(temp.path()).unwrap();
        assert_eq!(load.results.len(), 1);
        assert_eq!(load.results[0].pp_tokens, Some(512));
        assert_eq!(load.results[0].tg_ts, Some(45.6));
    }

    #[test]
    fn comparison_uses_none_for_missing_metrics() {
        let left = BenchResult {
            pp_ts: Some(10.0),
            ..BenchResult::default()
        };
        let right = BenchResult::default();
        let comparison = compare_results(&left, &right);
        assert_eq!(comparison.metrics["pp_ts"].delta, None);
        assert_eq!(comparison.metrics["tg_ts"].left, None);
    }

    #[test]
    fn preserves_profile_and_profile_signature_when_present_and_defaults_on_legacy() {
        let temp = TempDir::new().unwrap();
        let directory = temp.path().join("logs/results");
        fs::create_dir_all(&directory).unwrap();
        fs::write(
            directory.join("fingerprinted.jsonl"),
            concat!(
                r#"{"label":"served","profile":"qwen4-35b-a3b","profile_signature":"sha256:deadbeef","engine_build":"0.1.77","ts":"2026-12-14 01:00:00","tg_steady_mean":218.2}"#,
                "\n",
                r#"{"label":"legacy","profile":"qwen4-35b-a3b-q4","ts":"2026-12-09 18:00:00","tg_steady_mean":122.1}"#,
            ),
        )
        .unwrap();
        let load = load_results_in(temp.path()).unwrap();
        assert!(load.issues.is_empty(), "{:?}", load.issues);
        let fp = load
            .results
            .iter()
            .find(|r| r.notes == "served")
            .expect("served row");
        assert_eq!(fp.profile, "qwen4-35b-a3b");
        assert_eq!(fp.profile_signature, "sha256:deadbeef");

        let legacy = load
            .results
            .iter()
            .find(|r| r.notes == "legacy")
            .expect("legacy row");
        assert_eq!(legacy.profile, "qwen4-35b-a3b-q4");
        assert_eq!(legacy.profile_signature, "");
    }
}
