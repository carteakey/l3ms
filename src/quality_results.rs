//! Teacher-forced quality rows for the Model view's `quality` fact.
//!
//! `bench-models/qwen4-strata-kld.py` and friends append JSONL rows to
//! `logs/results/<run>/kld.jsonl`. A row speaks for a served profile when it
//! carries `"profile"`; the newest such row per profile (by `"date"`, then by
//! file order) is shown with its reference and noise floor, so a top-1 figure
//! never appears without the scale it is read against. Method:
//! `logs/results/qwen4-kld-20261209/README.md`.

use std::collections::HashMap;
use std::fs;
use std::path::Path;

use serde::Deserialize;

const MAX_FILE_BYTES: u64 = 4 * 1024 * 1024;
const MAX_RUN_DIRS: usize = 2_000;

#[derive(Debug, Clone, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct QualityRow {
    pub profile: String,
    pub date: String,
    pub top1_agree: Option<f64>,
    pub kld_mean: Option<f64>,
    /// What the profile was compared with, e.g. `llama.cpp f16, same GGUF`.
    pub reference: String,
    /// The reference against itself: the best agreement this method can show.
    pub floor: Option<f64>,
}

impl QualityRow {
    /// `top-1 94.3% vs llama.cpp f16, same GGUF · floor 99.7% · 2026-12-09`
    pub fn display(&self) -> Option<String> {
        let top1 = self.top1_agree?;
        let mut parts = vec![format!("top-1 {:.1}%", top1 * 100.0)];
        if !self.reference.is_empty() {
            parts[0].push_str(&format!(" vs {}", self.reference));
        }
        if let Some(kld) = self.kld_mean {
            parts.push(format!("KLD {kld:.4}"));
        }
        if let Some(floor) = self.floor {
            parts.push(format!("floor {:.1}%", floor * 100.0));
        }
        if !self.date.is_empty() {
            parts.push(self.date.clone());
        }
        Some(parts.join(" · "))
    }
}

/// Newest row per profile from `<root>/logs/results/*/kld.jsonl`.
pub fn load_latest(root: &Path) -> HashMap<String, QualityRow> {
    let mut latest: HashMap<String, QualityRow> = HashMap::new();
    let Ok(runs) = fs::read_dir(root.join("logs/results")) else {
        return latest;
    };
    let mut files: Vec<_> = runs
        .flatten()
        .take(MAX_RUN_DIRS)
        .map(|run| run.path().join("kld.jsonl"))
        .filter(|path| {
            fs::metadata(path).is_ok_and(|meta| meta.is_file() && meta.len() <= MAX_FILE_BYTES)
        })
        .collect();
    files.sort();
    for file in files {
        let Ok(text) = fs::read_to_string(&file) else {
            continue;
        };
        for line in text.lines() {
            let Ok(row) = serde_json::from_str::<QualityRow>(line) else {
                continue;
            };
            if row.profile.is_empty() || row.top1_agree.is_none() {
                continue;
            }
            match latest.get(&row.profile) {
                Some(seen) if seen.date > row.date => {}
                _ => {
                    latest.insert(row.profile.clone(), row);
                }
            }
        }
    }
    latest
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn newest_row_per_profile_wins_and_rows_without_a_profile_are_ignored() {
        let temp = tempfile::tempdir().unwrap();
        let run = temp.path().join("logs/results/run-a");
        fs::create_dir_all(&run).unwrap();
        fs::write(
            run.join("kld.jsonl"),
            [
                r#"{"label": "arm", "top1_agree": 0.5}"#,
                r#"{"profile": "q", "date": "2026-12-01", "top1_agree": 0.90}"#,
                r#"{"profile": "q", "date": "2026-12-09", "top1_agree": 0.943, "reference": "llama.cpp f16, same GGUF", "floor": 0.997}"#,
                r#"not json"#,
            ]
            .join("\n"),
        )
        .unwrap();
        let latest = load_latest(temp.path());
        assert_eq!(latest.len(), 1);
        assert_eq!(
            latest["q"].display().as_deref(),
            Some("top-1 94.3% vs llama.cpp f16, same GGUF · floor 99.7% · 2026-12-09")
        );
    }

    #[test]
    fn no_results_directory_is_no_rows() {
        let temp = tempfile::tempdir().unwrap();
        assert!(load_latest(temp.path()).is_empty());
    }
}
