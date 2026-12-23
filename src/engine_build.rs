//! Which build of an engine a profile runs, and how far its checkout is
//! behind upstream.
//!
//! Read once per refresh (never per frame) from the checkout a server macro
//! points into: `${env.L3MS_ROOT}/vendor/<checkout>/...`. A git checkout
//! reports `git describe`, its commit date and the commits on the first local
//! upstream ref that HEAD lacks, with the date of the last fetch so a stale
//! count reads as stale. A release bundle without git (`vendor/strata-q4`)
//! reports its `BUILD.json` version. Nothing here fetches: the count is only
//! as fresh as the last `git fetch`.

use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, SystemTime};

/// Remote refs compared against, first one that exists wins.
const UPSTREAM_REFS: &[&str] = &["upstream/main", "origin/master", "origin/main"];

/// The checkout directory a server macro value points into, if any.
pub fn checkout_dir(macro_value: &str, root: &Path) -> Option<PathBuf> {
    let (_, rest) = macro_value.split_once("/vendor/")?;
    let name = rest.split('/').next().filter(|part| !part.is_empty())?;
    Some(root.join("vendor").join(name))
}

/// Read `"version"` from `BUILD.json` next to a resolved engine binary, when present.
pub fn binary_build(binary: &str, root: &Path) -> Option<String> {
    let bin = Path::new(binary);
    let resolved = if bin.is_absolute() {
        bin.to_path_buf()
    } else {
        root.join(bin)
    };
    let build_json = resolved.parent()?.join("BUILD.json");
    let text = std::fs::read_to_string(build_json).ok()?;
    let value: serde_json::Value = serde_json::from_str(&text).ok()?;
    let version = value.get("version")?.as_str()?.trim();
    (!version.is_empty()).then(|| version.to_owned())
}

/// One line for the Model view's `engine` fact, or `None` when the
/// checkout is neither a git tree nor a bundle with `BUILD.json`.
pub fn describe(dir: &Path) -> Option<String> {
    if dir.join(".git").exists() {
        return describe_git(dir);
    }
    // Any file name works: the version is read from the folder it sits in.
    binary_build("engine", dir).map(|version| bundle_line(&version))
}

/// `describe` for a release bundle of a known version.
pub fn bundle_line(version: &str) -> String {
    format!("bundle {version} · updates via strata update")
}

fn git(dir: &Path, args: &[&str]) -> Option<String> {
    let output = Command::new("git")
        .arg("-C")
        .arg(dir)
        .args(args)
        .output()
        .ok()?;
    if !output.status.success() {
        return None;
    }
    let text = String::from_utf8(output.stdout).ok()?;
    let text = text.trim();
    (!text.is_empty()).then(|| text.to_owned())
}

fn describe_git(dir: &Path) -> Option<String> {
    let described = git(dir, &["describe", "--tags", "--always"])?;
    let date = git(dir, &["log", "-1", "--format=%cs"]).unwrap_or_default();
    let mut parts = vec![short_describe(&described)];
    if !date.is_empty() {
        parts.push(date);
    }
    let upstream = UPSTREAM_REFS
        .iter()
        .find(|reference| git(dir, &["rev-parse", "--verify", "-q", reference]).is_some());
    if let Some(reference) = upstream {
        if let Some(count) = git(dir, &["rev-list", "--count", &format!("HEAD..{reference}")]) {
            let fetched = git(dir, &["rev-parse", "--git-common-dir"])
                .map(|common| {
                    let common = PathBuf::from(common);
                    if common.is_absolute() {
                        common
                    } else {
                        dir.join(common)
                    }
                })
                .and_then(|common| std::fs::metadata(common.join("FETCH_HEAD")).ok())
                .and_then(|meta| meta.modified().ok())
                .map(fetch_age);
            parts.push(match fetched {
                Some(age) => format!("upstream +{count} ({age})"),
                None => format!("upstream +{count}"),
            });
        }
    }
    Some(parts.join(" · "))
}

/// `b13119-29-g3a4d30417` → `b13119+29 3a4d304`; a bare tag or hash stays.
pub fn short_describe(described: &str) -> String {
    let mut pieces = described.rsplitn(3, '-');
    let (hash, count, tag) = (pieces.next(), pieces.next(), pieces.next());
    match (tag, count, hash) {
        (Some(tag), Some(count), Some(hash))
            if count.chars().all(|c| c.is_ascii_digit()) && hash.starts_with('g') =>
        {
            let hash = &hash[1..hash.len().min(8)];
            format!("{tag}+{count} {hash}")
        }
        _ => described.to_owned(),
    }
}

/// A table cell's build: the short commit of a describe with a distance
/// (`v0.2.20-poly.6-60-gfd9486a75` → `fd9486a`), else the tag or version as is.
/// llama.cpp's `b<N>` tags count commits, so `b13119-29-g…` is build `b13148`.
pub fn cell_label(described: &str) -> String {
    let short = short_describe(described);
    let Some((tag_count, hash)) = short.rsplit_once(' ') else {
        return described.to_owned();
    };
    let llama_build = tag_count.split_once('+').and_then(|(tag, count)| {
        let number: u64 = tag.strip_prefix('b')?.parse().ok()?;
        Some(format!("b{}", number + count.parse::<u64>().ok()?))
    });
    llama_build.unwrap_or_else(|| hash.to_owned())
}

fn fetch_age(modified: SystemTime) -> String {
    let age = SystemTime::now()
        .duration_since(modified)
        .unwrap_or(Duration::ZERO);
    let days = age.as_secs() / 86_400;
    match days {
        0 => "fetched today".to_owned(),
        1 => "fetched 1 day ago".to_owned(),
        n => format!("fetched {n} days ago"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn describe_is_shortened_only_when_it_has_a_distance() {
        assert_eq!(short_describe("b13119-29-g3a4d30417"), "b13119+29 3a4d304");
        assert_eq!(
            short_describe("v0.2.20-poly.6-60-gfd9486a75"),
            "v0.2.20-poly.6+60 fd9486a"
        );
        assert_eq!(short_describe("b13043"), "b13043");
        assert_eq!(short_describe("6606b17dd"), "6606b17dd");
        assert_eq!(cell_label("b13119-29-g3a4d30417"), "b13148");
        assert_eq!(cell_label("v0.2.20-poly.6-60-gfd9486a75"), "fd9486a");
        assert_eq!(cell_label("0.1.74"), "0.1.74");
    }

    #[test]
    fn checkout_is_the_vendor_directory() {
        let root = Path::new("/r");
        assert_eq!(
            checkout_dir(
                "${env.L3MS_ROOT}/vendor/llama.cpp-master/build/bin/llama-server",
                root
            ),
            Some(PathBuf::from("/r/vendor/llama.cpp-master"))
        );
        assert_eq!(checkout_dir("/usr/bin/llama-server", root), None);
    }

    #[test]
    fn a_bundle_reports_its_build_json_version() {
        let temp = tempfile::tempdir().unwrap();
        std::fs::write(temp.path().join("BUILD.json"), r#"{"version": "0.1.74"}"#).unwrap();
        assert_eq!(
            describe(temp.path()).as_deref(),
            Some("bundle 0.1.74 · updates via strata update")
        );
    }
}
