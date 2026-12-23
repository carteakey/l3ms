//! Usage history: every finished router request, kept across router restarts.
//!
//! llama-swap holds its request log in memory only, so [`record`] copies new
//! entries to `<data_root>/usage.jsonl`. A systemd timer runs it with
//! `l3ms --usage-record`, and the TUI runs it while a view shows usage. Rows
//! hold a model name, counts and timings: never prompts, replies or client
//! addresses.

use std::collections::{BTreeMap, HashSet};
use std::fs::{self, File, OpenOptions};
use std::io::{BufRead, BufReader, Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};

use anyhow::{Context, Result};
use serde::{Deserialize, Serialize};

/// One finished request. Token counts and rates are 0 when not measured.
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct UsageRow {
    /// Local time the request finished, as the router wrote it (RFC 3339).
    pub ts: String,
    /// Router request number; restarts from 0 with the router.
    pub id: u64,
    pub model: String,
    pub status: u16,
    /// Prompt tokens the model had to read, without the cached ones.
    pub input: u64,
    pub cached: u64,
    pub output: u64,
    pub read_tps: f64,
    pub write_tps: f64,
    pub ms: u64,
}

pub fn usage_path(data_root: &Path) -> PathBuf {
    data_root.join("usage.jsonl")
}

fn parse_rows(reader: impl Read) -> Vec<UsageRow> {
    // A torn line (power cut mid-write) loses that line only.
    BufReader::new(reader)
        .split(b'\n')
        .map_while(Result::ok)
        .filter_map(|line| serde_json::from_slice(&line).ok())
        .collect()
}

/// Append the router's requests that are not in the file yet, and return the
/// whole history. The file is locked meanwhile, so the timer and an open TUI
/// can both record.
pub fn record(
    path: &Path,
    fetch: impl FnOnce(&dyn Fn(&UsageRow) -> bool) -> Result<Vec<UsageRow>>,
) -> Result<(Vec<UsageRow>, usize)> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)
            .with_context(|| format!("could not create {}", parent.display()))?;
    }
    let mut file = OpenOptions::new()
        .create(true)
        .read(true)
        .append(true)
        .open(path)
        .with_context(|| format!("could not open {}", path.display()))?;
    file.lock().context("could not lock the usage file")?;
    let mut rows = parse_rows(&file);
    let mut known: HashSet<(String, u64)> =
        rows.iter().map(|row| (row.ts.clone(), row.id)).collect();
    let mut fresh = fetch(&|row| known.contains(&(row.ts.clone(), row.id)))?;
    fresh.retain(|row| known.insert((row.ts.clone(), row.id)));
    fresh.reverse(); // the router lists newest first
    let mut text = String::new();
    if !ends_with_newline(&mut file)? {
        text.push('\n');
    }
    for row in &fresh {
        text.push_str(&serde_json::to_string(row)?);
        text.push('\n');
    }
    if !fresh.is_empty() {
        file.write_all(text.as_bytes())
            .context("could not write the usage file")?;
    }
    let added = fresh.len();
    rows.append(&mut fresh);
    Ok((rows, added))
}

fn ends_with_newline(file: &mut File) -> Result<bool> {
    if file.metadata()?.len() == 0 {
        return Ok(true);
    }
    file.seek(SeekFrom::End(-1))?;
    let mut last = [0u8];
    file.read_exact(&mut last)?;
    Ok(last[0] == b'\n')
}

/// Read the history without asking the router. A missing file is empty.
pub fn load(path: &Path) -> Result<Vec<UsageRow>> {
    match File::open(path) {
        Ok(file) => Ok(parse_rows(file)),
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => Ok(Vec::new()),
        Err(error) => Err(error).with_context(|| format!("could not read {}", path.display())),
    }
}

// ------------------------------------------------------------------ summary

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum UsageRange {
    Today,
    Week,
    Month,
    All,
}

impl UsageRange {
    pub const ALL: [Self; 4] = [Self::Today, Self::Week, Self::Month, Self::All];
    pub const NAMES: [&'static str; 4] = ["Today", "7 days", "30 days", "All"];

    pub fn step(self, step: isize) -> Self {
        Self::ALL[(self as isize + step).rem_euclid(4) as usize]
    }

    /// Days covered, today included.
    fn days(self) -> i64 {
        match self {
            Self::Today => 1,
            Self::Week => 7,
            Self::Month => 30,
            Self::All => i64::MAX,
        }
    }
}

#[derive(Debug, Clone, Default, PartialEq)]
pub struct Totals {
    pub requests: u64,
    /// Server errors; a client that hung up is not one.
    pub failed: u64,
    pub input: u64,
    pub cached: u64,
    pub output: u64,
    /// Time with at least one request running: overlaps count once.
    pub busy_secs: u64,
    /// Tokens over the time spent on them, so long replies weigh more.
    pub read_tps: Option<f64>,
    pub write_tps: Option<f64>,
}

#[derive(Debug, Clone, Default, PartialEq)]
pub struct Summary {
    pub total: Totals,
    /// Per model, busiest first.
    pub models: Vec<(String, Totals)>,
}

#[derive(Debug, Clone, Default, PartialEq)]
pub struct DayUsage {
    /// `Dec 23`.
    pub label: String,
    pub input: u64,
    pub cached: u64,
    pub output: u64,
}

/// Everything the views show, worked out once per refresh.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct UsageReport {
    /// In [`UsageRange::ALL`] order.
    ranges: [Summary; 4],
    /// Newest first, at most 30, back to the first recorded day.
    pub days: Vec<DayUsage>,
}

impl UsageReport {
    /// `today` is a local day number, see [`local_today`].
    pub fn new(rows: &[UsageRow], today: i64) -> Self {
        let dated: Vec<(i64, i64, &UsageRow)> = rows
            .iter()
            .filter_map(|row| {
                let (day, end) = parse_time(&row.ts)?;
                Some((day, end, row))
            })
            .collect();
        let ranges = UsageRange::ALL.map(|range| {
            let mut models: BTreeMap<&str, Vec<(i64, &UsageRow)>> = BTreeMap::new();
            let mut all = Vec::new();
            for &(day, end, row) in &dated {
                if today.saturating_sub(day) < range.days() {
                    models.entry(&row.model).or_default().push((end, row));
                    all.push((end, row));
                }
            }
            let mut models: Vec<_> = models
                .into_iter()
                .map(|(model, rows)| (model.to_owned(), totals(&rows)))
                .collect();
            models.sort_by_key(|(_, totals)| std::cmp::Reverse(totals.busy_secs));
            Summary {
                total: totals(&all),
                models,
            }
        });
        let first = dated.iter().map(|(day, ..)| *day).min().unwrap_or(today);
        let days = (first.max(today - 29)..=today)
            .rev()
            .map(|day| {
                let mut usage = DayUsage {
                    label: day_label(day),
                    ..Default::default()
                };
                for (_, _, row) in dated.iter().filter(|(d, ..)| *d == day) {
                    usage.input += row.input;
                    usage.cached += row.cached;
                    usage.output += row.output;
                }
                usage
            })
            .collect();
        Self { ranges, days }
    }

    pub fn range(&self, range: UsageRange) -> &Summary {
        &self.ranges[range as usize]
    }
}

fn totals(rows: &[(i64, &UsageRow)]) -> Totals {
    let mut out = Totals::default();
    let mut spans = Vec::with_capacity(rows.len());
    let (mut read, mut write) = ((0.0, 0.0), (0.0, 0.0));
    let add = |sum: &mut (f64, f64), tokens: u64, rate: f64| {
        if tokens > 0 && rate > 0.0 {
            sum.0 += tokens as f64;
            sum.1 += tokens as f64 / rate;
        }
    };
    for (end, row) in rows {
        out.requests += 1;
        out.failed += u64::from(row.status >= 400 && row.status != 499);
        out.input += row.input;
        out.cached += row.cached;
        out.output += row.output;
        add(&mut read, row.input, row.read_tps);
        add(&mut write, row.output, row.write_tps);
        let end_ms = end * 1000;
        spans.push((end_ms - row.ms as i64, end_ms));
    }
    spans.sort_unstable();
    let (mut busy_ms, mut covered) = (0, i64::MIN);
    for (start, end) in spans {
        busy_ms += (end - start.max(covered)).max(0);
        covered = covered.max(end);
    }
    out.busy_secs = (busy_ms / 1000) as u64;
    let rate = |sum: (f64, f64)| (sum.1 > 0.0).then(|| sum.0 / sum.1);
    out.read_tps = rate(read);
    out.write_tps = rate(write);
    out
}

/// `45s`, `12m`, `2h 14m`.
pub fn duration(secs: u64) -> String {
    match secs {
        0..=59 => format!("{secs}s"),
        60..=3_599 => format!("{}m", secs / 60),
        _ => format!("{}h {:02}m", secs / 3600, secs % 3600 / 60),
    }
}

// --------------------------------------------------------------------- time

/// `2026-12-23T17:18:22-05:00` → its local day number and its Unix time.
pub(crate) fn parse_time(ts: &str) -> Option<(i64, i64)> {
    let number = |range: std::ops::Range<usize>| ts.get(range)?.parse::<i64>().ok();
    let day = day_number(number(0..4)?, number(5..7)?, number(8..10)?);
    let clock = number(11..13)? * 3600 + number(14..16)? * 60 + number(17..19)?;
    // Skip fractional seconds; what is left is `Z` or `±HH:MM`.
    let zone = ts
        .get(19..)?
        .trim_start_matches(|c: char| c == '.' || c.is_ascii_digit());
    let offset = match zone.as_bytes().first() {
        Some(sign @ (b'+' | b'-')) => {
            let secs = zone.get(1..3)?.parse::<i64>().ok()? * 3600
                + zone.get(4..6)?.parse::<i64>().ok()? * 60;
            if *sign == b'-' {
                -secs
            } else {
                secs
            }
        }
        _ => 0,
    };
    Some((day, day * 86_400 + clock - offset))
}

/// Days since 1970-01-01 (Howard Hinnant's `days_from_civil`).
fn day_number(year: i64, month: i64, day: i64) -> i64 {
    let year = if month <= 2 { year - 1 } else { year };
    let era = year.div_euclid(400);
    let of_era = year.rem_euclid(400);
    let of_year = (153 * ((month + 9) % 12) + 2) / 5 + day - 1;
    era * 146_097 + of_era * 365 + of_era / 4 - of_era / 100 + of_year - 719_468
}

fn day_label(day: i64) -> String {
    const MONTHS: [&str; 12] = [
        "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    ];
    let shifted = day + 719_468;
    let of_era = shifted.rem_euclid(146_097);
    let year = (of_era - of_era / 1_460 + of_era / 36_524 - of_era / 146_096) / 365;
    let of_year = of_era - (365 * year + year / 4 - year / 100);
    let month = (5 * of_year + 2) / 153;
    let date = of_year - (153 * month + 2) / 5 + 1;
    format!("{} {date:>2}", MONTHS[((month + 2) % 12) as usize])
}

/// Today's day number in the machine's time zone.
pub fn local_today() -> i64 {
    let mut local: libc::tm = unsafe { std::mem::zeroed() };
    // SAFETY: both pointers are to live stack values for the whole call.
    unsafe {
        let now = libc::time(std::ptr::null_mut());
        libc::localtime_r(&now, &mut local);
    }
    day_number(
        local.tm_year as i64 + 1900,
        local.tm_mon as i64 + 1,
        local.tm_mday as i64,
    )
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;

    pub(crate) fn row(ts: &str, id: u64, model: &str, ms: u64) -> UsageRow {
        UsageRow {
            ts: ts.into(),
            id,
            model: model.into(),
            status: 200,
            input: 1_000,
            cached: 4_000,
            output: 200,
            read_tps: 1_000.0,
            write_tps: 100.0,
            ms,
        }
    }

    /// Two models over ten days; today is Dec 23.
    pub(crate) fn report() -> UsageReport {
        let mut rows = Vec::new();
        for day in 14..=23 {
            for n in 0..(day % 5 + 1) * 3 {
                let model = if n % 4 == 3 {
                    "inkling-2-mini"
                } else {
                    "qwen4-35b-a3b"
                };
                rows.push(row(
                    &format!("2026-12-{day}T{:02}:10:00-05:00", 8 + n % 12),
                    n,
                    model,
                    90_000,
                ));
            }
        }
        UsageReport::new(&rows, day_number(2026, 12, 23))
    }

    #[test]
    fn times_and_day_numbers_survive_zones_and_leap_years() {
        assert_eq!(day_number(1970, 1, 1), 0);
        assert_eq!(day_label(day_number(2028, 2, 29)), "Feb 29");
        assert_eq!(day_label(day_number(2028, 2, 29) + 1), "Mar  1");
        assert_eq!(day_label(day_number(2027, 1, 1) - 1), "Dec 31");
        let (_, new_york) = parse_time("2026-12-23T17:18:22-05:00").unwrap();
        let (_, utc) = parse_time("2026-12-23T22:18:22.123456Z").unwrap();
        assert_eq!(new_york, utc);
        // The day is the local one, whatever UTC says.
        let (day, _) = parse_time("2026-12-23T23:59:00-05:00").unwrap();
        assert_eq!(day, day_number(2026, 12, 23));
        assert_eq!(parse_time("garbage"), None);
        assert!(local_today() > day_number(2026, 1, 1));
    }

    #[test]
    fn overlapping_requests_count_as_busy_once() {
        let rows = [
            row("2026-12-23T10:01:00-05:00", 1, "a", 60_000),
            // Runs inside the first, on another model.
            row("2026-12-23T10:00:50-05:00", 0, "b", 30_000),
            row("2026-12-23T10:03:00-05:00", 2, "a", 60_000),
        ];
        let report = UsageReport::new(&rows, day_number(2026, 12, 23));
        let today = report.range(UsageRange::Today);
        assert_eq!(today.total.busy_secs, 120);
        assert_eq!(today.models[0].0, "a");
        assert_eq!(today.models[1].1.busy_secs, 30);
    }

    #[test]
    fn speed_is_weighted_by_tokens_and_errors_exclude_hang_ups() {
        let mut short = row("2026-12-23T10:00:00-05:00", 0, "a", 1_000);
        (short.output, short.write_tps, short.status) = (100, 100.0, 499);
        let mut long = row("2026-12-23T11:00:00-05:00", 1, "a", 1_000);
        (long.output, long.write_tps, long.status) = (900, 50.0, 500);
        let report = UsageReport::new(&[short, long], day_number(2026, 12, 23));
        let total = &report.range(UsageRange::Today).total;
        // 1000 tokens in 1 s + 18 s.
        assert!((total.write_tps.unwrap() - 1000.0 / 19.0).abs() < 1e-9);
        assert_eq!((total.requests, total.failed), (2, 1));
    }

    #[test]
    fn ranges_count_calendar_days_and_days_fill_gaps() {
        let rows = [
            row("2026-12-16T23:59:00-05:00", 0, "a", 1),
            row("2026-12-17T00:01:00-05:00", 1, "a", 1),
            row("2026-12-23T00:01:00-05:00", 2, "a", 1),
        ];
        let report = UsageReport::new(&rows, day_number(2026, 12, 23));
        let count = |range| report.range(range).total.requests;
        assert_eq!(UsageRange::ALL.map(count), [1, 2, 3, 3]);
        assert_eq!(report.days.len(), 8);
        assert_eq!(report.days[0].label, "Dec 23");
        assert_eq!(report.days[1].output, 0);
        assert_eq!(UsageRange::Today.step(-1), UsageRange::All);
    }

    #[test]
    fn recording_twice_adds_nothing_and_a_router_restart_keeps_history() {
        let dir = tempfile::tempdir().unwrap();
        let path = usage_path(dir.path());
        let first = vec![
            row("2026-12-23T10:01:00-05:00", 1, "a", 1),
            row("2026-12-23T10:00:00-05:00", 0, "a", 1),
        ];
        let (rows, added) = record(&path, |_| Ok(first.clone())).unwrap();
        assert_eq!((rows.len(), added), (2, 2));
        assert_eq!(rows[0].id, 0, "stored oldest first");
        let (_, added) = record(&path, |known| {
            assert!(known(&first[0]));
            Ok(first.clone())
        })
        .unwrap();
        assert_eq!(added, 0);
        // A torn last line, then a restarted router reusing id 0.
        OpenOptions::new()
            .append(true)
            .open(&path)
            .unwrap()
            .write_all(b"{\"ts\":\"2026")
            .unwrap();
        let after = row("2026-12-23T12:00:00-05:00", 0, "a", 1);
        let (rows, added) = record(&path, |_| Ok(vec![after])).unwrap();
        assert_eq!((rows.len(), added), (3, 1));
        assert_eq!(load(&path).unwrap(), rows);
        assert!(load(&dir.path().join("none")).unwrap().is_empty());
    }
}
