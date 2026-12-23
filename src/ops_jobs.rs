//! Curated operational jobs launchable directly from the Jobs view (`n`).
//!
//! Every entry maps to an explicit, shell-free argv invoking an existing
//! repository script under `maintenance/`. Destructive or host-level actions
//! (like toggling `display-manager` for headless mode) default to read-only /
//! print-command forms unless explicitly safe.

use std::ffi::OsString;
use std::path::Path;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OpsRisk {
    /// Read-only inspection or git fetch (never modifies live servers or files).
    ReadOnly,
    /// Modifies staged builds or cleans recognized `/tmp` caches.
    Mutating,
}

impl OpsRisk {
    pub fn label(self) -> &'static str {
        match self {
            Self::ReadOnly => "read-only",
            Self::Mutating => "staged/write",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct OpsJobSpec {
    pub id: &'static str,
    pub label: &'static str,
    pub summary: &'static str,
    pub script_rel: &'static str,
    pub args: &'static [&'static str],
    pub risk: OpsRisk,
}

pub const OPS_JOBS: &[OpsJobSpec] = &[
    OpsJobSpec {
        id: "engine-updates-check",
        label: "Check engine upstream updates",
        summary: "git fetch active vendor/ checkouts & refresh +N counts",
        script_rel: "maintenance/check-engine-updates.sh",
        args: &[],
        risk: OpsRisk::ReadOnly,
    },
    OpsJobSpec {
        id: "llama-refresh-dry-run",
        label: "llama.cpp master dry-run",
        summary: "Preview upstream llama.cpp commits & PRs without building",
        script_rel: "maintenance/refresh-llama.sh",
        args: &["--gold", "--dry-run"],
        risk: OpsRisk::ReadOnly,
    },
    OpsJobSpec {
        id: "llama-staged-build",
        label: "Build llama.cpp (staged)",
        summary: "Build in existing vendor/llama.cpp-master-next; no live promotion",
        script_rel: "maintenance/refresh-llama.sh",
        args: &["--gold", "--staged"],
        risk: OpsRisk::Mutating,
    },
    OpsJobSpec {
        id: "audio-cpp-check",
        label: "audio.cpp upstream check",
        summary: "Check audio.cpp upstream commits without rebuilding",
        script_rel: "maintenance/refresh-audio-cpp.sh",
        args: &["--dry-run"],
        risk: OpsRisk::ReadOnly,
    },
    OpsJobSpec {
        id: "inference-ram-status",
        label: "Inference RAM & headless status",
        summary: "Available RAM, model anon, zram, /tmp, desktop & open apps",
        script_rel: "maintenance/inference-mode.py",
        args: &["status"],
        risk: OpsRisk::ReadOnly,
    },
    OpsJobSpec {
        id: "clean-tmp-dry-run",
        label: "Scan /tmp RAM leftovers (dry-run)",
        summary: "List stale /tmp folders in RAM safe to delete",
        script_rel: "maintenance/inference-mode.py",
        args: &["clean-tmp"],
        risk: OpsRisk::ReadOnly,
    },
    OpsJobSpec {
        id: "clean-tmp-apply",
        label: "Clean /tmp RAM leftovers",
        summary: "Delete recognized stale /tmp caches (>12h, not in use)",
        script_rel: "maintenance/inference-mode.py",
        args: &["clean-tmp", "--yes"],
        risk: OpsRisk::Mutating,
    },
    OpsJobSpec {
        id: "serving-config-check",
        label: "Validate serving configs",
        summary: "Run check-serving-configs.py against llama-swap.yaml",
        script_rel: "maintenance/check-serving-configs.py",
        args: &[],
        risk: OpsRisk::ReadOnly,
    },
    OpsJobSpec {
        id: "serve-bench-drift-check",
        label: "Check serve/bench drift",
        summary: "Compare serving flags with supported bench entry points",
        script_rel: "maintenance/check-serve-bench-drift.sh",
        args: &[],
        risk: OpsRisk::ReadOnly,
    },
    OpsJobSpec {
        id: "cpu-power-check",
        label: "Check CPU power state",
        summary: "Run cpu-power-state.sh check without changing the host",
        script_rel: "maintenance/cpu-power-state.sh",
        args: &["check"],
        risk: OpsRisk::ReadOnly,
    },
    OpsJobSpec {
        id: "host-tuning-check",
        label: "Host tuning & CPU power check",
        summary: "Verify performance governor & host bench readiness",
        script_rel: "maintenance/host-tuning-check.sh",
        args: &[],
        risk: OpsRisk::ReadOnly,
    },
    OpsJobSpec {
        id: "router-health",
        label: "Router /health check",
        summary: "Check llama-swap router health via l3ms-ctl.sh",
        script_rel: "maintenance/l3ms-ctl.sh",
        args: &["health"],
        risk: OpsRisk::ReadOnly,
    },
    OpsJobSpec {
        id: "headless-command",
        label: "Print headless mode command (2h)",
        summary: "Show exact sudo command to stop display-manager for 2h",
        script_rel: "maintenance/inference-mode.py",
        args: &["headless", "--for", "2h"],
        risk: OpsRisk::ReadOnly,
    },
    OpsJobSpec {
        id: "desktop-command",
        label: "Print restore desktop command",
        summary: "Show exact sudo command to restart display-manager",
        script_rel: "maintenance/inference-mode.py",
        args: &["desktop"],
        risk: OpsRisk::ReadOnly,
    },
];

/// Where the entry behind job `name` is in the catalog, when it has `risk`.
/// Retries of an entry count as that entry.
pub fn index_with_risk(name: &str, risk: OpsRisk) -> Option<usize> {
    let id = name.split(" (retry)").next().unwrap_or(name);
    OPS_JOBS
        .iter()
        .position(|spec| spec.id == id && spec.risk == risk)
}

/// Build a shell-free argv for an ops job rooted at `repo_root`.
pub fn build_argv(repo_root: &Path, spec: &OpsJobSpec) -> anyhow::Result<Vec<OsString>> {
    let script_path = repo_root.join(spec.script_rel);
    if !script_path.is_file() {
        anyhow::bail!("ops script not found: {}", script_path.display());
    }
    if spec.id == "llama-staged-build" {
        let slot_path = repo_root.join("maintenance/gpu-slot.sh");
        if !slot_path.is_file() {
            anyhow::bail!("GPU slot wrapper not found: {}", slot_path.display());
        }
        let mut argv = vec![
            OsString::from("bash"),
            slot_path.into_os_string(),
            OsString::from("run"),
            OsString::from("--who"),
            OsString::from("l3ms-ops"),
            OsString::from("--why"),
            OsString::from("staged llama.cpp build requested from Jobs"),
            OsString::from("--"),
            OsString::from("bash"),
            script_path.into_os_string(),
        ];
        for arg in spec.args {
            argv.push(OsString::from(arg));
        }
        return Ok(argv);
    }
    let mut argv: Vec<OsString> = if script_path
        .extension()
        .and_then(|ext| ext.to_str())
        .is_some_and(|ext| ext.eq_ignore_ascii_case("py"))
    {
        vec![OsString::from("python3"), script_path.into_os_string()]
    } else {
        vec![OsString::from("bash"), script_path.into_os_string()]
    };
    for arg in spec.args {
        argv.push(OsString::from(arg));
    }
    Ok(argv)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashSet;

    #[test]
    fn every_ops_job_has_unique_id_and_exists_in_repo() {
        let repo = Path::new(env!("CARGO_MANIFEST_DIR"));
        let mut ids = HashSet::new();
        for spec in OPS_JOBS {
            assert!(ids.insert(spec.id), "duplicate ops job id {}", spec.id);
            let argv = build_argv(repo, spec)
                .unwrap_or_else(|e| panic!("ops job {} missing script: {e}", spec.id));
            assert!(argv.len() >= 2);
        }
    }

    #[test]
    fn staged_build_uses_gpu_slot_and_never_promotes_live_engine() {
        let repo = Path::new(env!("CARGO_MANIFEST_DIR"));
        let spec = OPS_JOBS
            .iter()
            .find(|spec| spec.id == "llama-staged-build")
            .unwrap();
        let argv = build_argv(repo, spec).unwrap();
        let words: Vec<String> = argv
            .iter()
            .map(|word| word.to_string_lossy().into_owned())
            .collect();
        assert!(words.windows(2).any(|pair| pair == ["run", "--who"]));
        assert!(words
            .iter()
            .any(|word| word.ends_with("maintenance/gpu-slot.sh")));
        assert!(words.iter().any(|word| word == "--staged"));
        assert!(!words.iter().any(|word| word == "--smoke"));
    }
}
