//! Teacher-forced quality rows for the Model view's `quality` fact.
//!
//! `bench-models/qwen4-strata-kld.py` and friends append JSONL rows to
//! `logs/results/<run>/kld.jsonl`. A row speaks for a served profile when it
//! carries `"profile"`; the newest such row per profile (by `"date"`, then by
//! file order) is shown with its reference and noise floor, so a top-1 figure
//! never appears without the scale it is read against. Method:
//! `logs/results/qwen4-kld-20261209/README.md`.

use std::collections::{BTreeMap, HashMap};
use std::fs;
use std::path::Path;

use serde::Deserialize;

const MAX_FILE_BYTES: u64 = 4 * 1024 * 1024;
const MAX_RUN_DIRS: usize = 2_000;
/// KLD yardstick (`q8_0` KV on Qwen4 under llama.cpp); anything above is a quality regression.
pub const KLD_REGRESSION_THRESHOLD: f64 = 0.013;

#[derive(Debug, Clone, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct QualityHardware {
    pub gpu: Option<String>,
    pub cpu_governor: Option<String>,
    pub mem_total_mib: Option<u64>,
}

#[derive(Debug, Clone, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct QualityFingerprint {
    pub schema_version: Option<u32>,
    pub profile_signature: Option<String>,
    pub engine_build: Option<String>,
    pub engine_binary_sha256: Option<String>,
    pub weights: Option<serde_json::Value>,
    pub drafter: Option<serde_json::Value>,
    pub kv_context: Option<serde_json::Value>,
    pub env: Option<BTreeMap<String, String>>,
    pub hardware: Option<QualityHardware>,
    pub method: Option<serde_json::Value>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum QualityStatus {
    Verified,
    Stale { reason: String },
    Unmeasured,
    Regressed { reason: String },
}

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
    pub profile_signature: Option<String>,
    pub engine_build: Option<String>,
    pub fingerprint: Option<QualityFingerprint>,
    pub metric: Option<String>,
    pub positions: Option<u64>,
    #[serde(alias = "next_token_acc")]
    pub next_acc: Option<f64>,
}

/// Evaluate whether a profile's latest quality row verifies its current serving recipe.
pub fn evaluate(
    row: Option<&QualityRow>,
    expected_signature: Option<&str>,
    expected_engine_build: Option<&str>,
) -> QualityStatus {
    let Some(row) = row else {
        return QualityStatus::Unmeasured;
    };
    let row_sig = row
        .profile_signature
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let Some(row_sig) = row_sig else {
        return QualityStatus::Stale {
            reason: "legacy row (no fingerprint)".to_owned(),
        };
    };
    if let Some(expected_sig) = expected_signature {
        if row_sig != expected_sig {
            return QualityStatus::Stale {
                reason: "config changed".to_owned(),
            };
        }
    }
    let expected_build = expected_engine_build
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let row_build = row
        .engine_build
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty());
    if let (Some(expected), Some(actual)) = (expected_build, row_build) {
        if crate::engine_build::cell_label(expected) != crate::engine_build::cell_label(actual) {
            return QualityStatus::Stale {
                reason: "engine build changed".to_owned(),
            };
        }
    }
    if let Some(kld) = row.kld_mean {
        if kld > KLD_REGRESSION_THRESHOLD {
            return QualityStatus::Regressed {
                reason: format!("KLD {kld:.4} > {KLD_REGRESSION_THRESHOLD:.3}"),
            };
        }
    }
    if let Some(top1) = row.top1_agree {
        if let Some(floor) = row.floor {
            if (floor - top1) > 0.10 {
                return QualityStatus::Regressed {
                    reason: format!(
                        "top-1 {:.1}% >10pp below floor {:.1}%",
                        top1 * 100.0,
                        floor * 100.0
                    ),
                };
            }
        }
        if top1 < 0.85 {
            return QualityStatus::Regressed {
                reason: format!("top-1 {:.1}% < 85.0%", top1 * 100.0),
            };
        }
    }
    QualityStatus::Verified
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

    /// Format the quality line with its verification status prefix.
    pub fn display_with_status(&self, status: &QualityStatus) -> Option<String> {
        let body = self.display()?;
        let tag = match status {
            QualityStatus::Verified => "[verified]".to_owned(),
            QualityStatus::Stale { reason } => format!("[stale: {reason}]"),
            QualityStatus::Regressed { reason } => format!("[regressed: {reason}]"),
            QualityStatus::Unmeasured => "[unmeasured]".to_owned(),
        };
        Some(format!("{tag} {body}"))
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

    #[test]
    fn legacy_row_without_profile_signature_parses_and_is_stale() {
        let legacy = r#"{"profile":"qwen4-35b-a3b","date":"2026-12-09","top1_agree":0.953,"kld_mean":0.004,"reference":"llama.cpp f16, same GGUF","floor":0.997}"#;
        let row: QualityRow = serde_json::from_str(legacy).expect("legacy row parses");
        assert_eq!(row.profile, "qwen4-35b-a3b");
        assert!(row.profile_signature.is_none());
        let status = evaluate(Some(&row), Some("sha256:abc"), Some("0.1.77"));
        assert_eq!(
            status,
            QualityStatus::Stale {
                reason: "legacy row (no fingerprint)".to_owned()
            }
        );
        assert!(row
            .display_with_status(&status)
            .unwrap()
            .starts_with("[stale: legacy row (no fingerprint)] "));
    }

    #[test]
    fn evaluate_detects_unmeasured_stale_regressed_and_verified() {
        assert_eq!(
            evaluate(None, Some("sha256:aaa"), None),
            QualityStatus::Unmeasured
        );

        let full_json = r#"{
            "profile": "qwen4-35b-a3b",
            "date": "2026-12-14",
            "top1_agree": 0.955,
            "kld_mean": 0.004,
            "reference": "llama.cpp f16, same GGUF",
            "floor": 0.997,
            "profile_signature": "sha256:aaa",
            "engine_build": "v0.2.20-poly.12-76-gbe488820f",
            "metric": "poly_logits_dump teacher-forced decode",
            "positions": 1024,
            "next_token_acc": 0.708,
            "fingerprint": {
                "schema_version": 1,
                "profile_signature": "sha256:aaa",
                "engine_build": "v0.2.20-poly.12-76-gbe488820f",
                "engine_binary_sha256": "sha256:bin",
                "hardware": {
                    "gpu": "NVIDIA GeForce RTX 4070",
                    "cpu_governor": "performance",
                    "mem_total_mib": 63112
                }
            }
        }"#;
        let row: QualityRow = serde_json::from_str(full_json).unwrap();
        assert_eq!(row.next_acc, Some(0.708));
        assert_eq!(row.positions, Some(1024));
        assert_eq!(
            row.fingerprint
                .as_ref()
                .and_then(|fp| fp.hardware.as_ref())
                .and_then(|hw| hw.mem_total_mib),
            Some(63112)
        );

        // Matching signature + short git commit label from engine_build::cell_label
        assert_eq!(
            evaluate(Some(&row), Some("sha256:aaa"), Some("be48882")),
            QualityStatus::Verified
        );
        assert!(row
            .display_with_status(&QualityStatus::Verified)
            .unwrap()
            .starts_with("[verified] "));

        // Signature mismatch -> Stale config changed
        assert_eq!(
            evaluate(Some(&row), Some("sha256:bbb"), Some("be48882")),
            QualityStatus::Stale {
                reason: "config changed".to_owned()
            }
        );

        // Engine build mismatch -> Stale engine build changed
        assert_eq!(
            evaluate(Some(&row), Some("sha256:aaa"), Some("fd9486a")),
            QualityStatus::Stale {
                reason: "engine build changed".to_owned()
            }
        );

        // KLD > 0.013 -> Regressed
        let mut high_kld = row.clone();
        high_kld.kld_mean = Some(0.025);
        assert!(matches!(
            evaluate(Some(&high_kld), Some("sha256:aaa"), Some("be48882")),
            QualityStatus::Regressed { .. }
        ));

        // Severe top-1 drop -> Regressed
        let mut low_top1 = row.clone();
        low_top1.top1_agree = Some(0.84);
        assert!(matches!(
            evaluate(Some(&low_top1), Some("sha256:aaa"), Some("be48882")),
            QualityStatus::Regressed { .. }
        ));

        // >10pp below floor -> Regressed (even when floor is 0.99 and top1 is 0.88)
        let mut below_floor = row;
        below_floor.floor = Some(0.995);
        below_floor.top1_agree = Some(0.88);
        assert!(matches!(
            evaluate(Some(&below_floor), Some("sha256:aaa"), Some("be48882")),
            QualityStatus::Regressed { .. }
        ));
    }
}
