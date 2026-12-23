//! Recent router requests for the Overview dashboard.
//!
//! Read from llama-swap's `/api/metrics/activity` and `/api/metrics/stats`.
//! Both are plain reads of the router's own request log: they never route to
//! a model, so polling them cannot trigger a load. Only counts, rates and
//! timings are kept; request and response bodies are never read.

use serde::Deserialize;

/// One finished request, newest first in a listing.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct RequestRecord {
    /// Local wall-clock time, `HH:MM:SS`.
    pub time: String,
    /// The same moment in Unix seconds; 0 when unreadable.
    pub ended_at: i64,
    pub model: String,
    pub status_code: u16,
    pub input_tokens: u64,
    pub cache_tokens: u64,
    pub output_tokens: u64,
    pub prompt_per_second: f64,
    pub tokens_per_second: f64,
    /// Accepted / proposed draft tokens, when the server speculates.
    pub draft: Option<(u64, u64)>,
    pub duration_ms: u64,
}

impl RequestRecord {
    pub fn ok(&self) -> bool {
        (200..300).contains(&self.status_code)
    }

    /// The client hung up before the reply was finished. Not a server error.
    pub fn client_left(&self) -> bool {
        self.status_code == 499
    }

    /// Draft acceptance as a whole percentage.
    pub fn draft_accept_percent(&self) -> Option<u64> {
        let (accepted, proposed) = self.draft?;
        (proposed > 0).then(|| accepted * 100 / proposed)
    }
}

/// Router-wide request totals and generation-rate percentiles.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct RequestStats {
    pub total_requests: u64,
    pub total_input_tokens: u64,
    pub total_output_tokens: u64,
    pub total_cache_tokens: u64,
    pub gen_p50: Option<f64>,
    pub prompt_p50: Option<f64>,
}

#[derive(Deserialize)]
struct ActivityPage {
    #[serde(default)]
    data: Vec<ActivityEntry>,
    #[serde(default)]
    total_pages: u64,
}

#[derive(Deserialize)]
struct ActivityEntry {
    #[serde(default)]
    id: u64,
    #[serde(default)]
    timestamp: String,
    #[serde(default)]
    model: String,
    #[serde(default)]
    resp_status_code: u16,
    #[serde(default)]
    tokens: ActivityTokens,
    #[serde(default)]
    duration_ms: i64,
}

#[derive(Deserialize, Default)]
struct ActivityTokens {
    #[serde(default)]
    cache_tokens: i64,
    #[serde(default)]
    input_tokens: i64,
    #[serde(default)]
    output_tokens: i64,
    #[serde(default)]
    prompt_per_second: f64,
    #[serde(default)]
    tokens_per_second: f64,
    #[serde(default)]
    draft_tokens: i64,
    #[serde(default)]
    draft_acc_tokens: i64,
}

#[derive(Deserialize)]
struct StatsBody {
    #[serde(default)]
    total_requests: u64,
    #[serde(default)]
    total_input_tokens: u64,
    #[serde(default)]
    total_output_tokens: u64,
    #[serde(default)]
    total_cache_tokens: u64,
    gen_histogram: Option<Histogram>,
    prompt_histogram: Option<Histogram>,
}

#[derive(Deserialize)]
struct Histogram {
    p50: Option<f64>,
}

/// `2026-12-06T18:07:21-05:00` → `18:07:21`. The router already writes local
/// time, so no zone conversion is needed.
fn clock_time(timestamp: &str) -> String {
    timestamp
        .split_once('T')
        .map(|(_, rest)| rest.chars().take(8).collect())
        .unwrap_or_default()
}

pub fn parse_activity(body: &[u8]) -> serde_json::Result<Vec<RequestRecord>> {
    let page: ActivityPage = serde_json::from_slice(body)?;
    Ok(page
        .data
        .into_iter()
        .map(|entry| {
            // The router writes -1 for values it did not measure (embeddings
            // have no generation rate or draft); those read as zero here and
            // render as a dash.
            let count = |value: i64| value.max(0) as u64;
            let rate = |value: f64| value.max(0.0);
            let tokens = entry.tokens;
            RequestRecord {
                time: clock_time(&entry.timestamp),
                ended_at: crate::usage::parse_time(&entry.timestamp).map_or(0, |(_, end)| end),
                model: entry.model,
                status_code: entry.resp_status_code,
                input_tokens: count(tokens.input_tokens),
                cache_tokens: count(tokens.cache_tokens),
                output_tokens: count(tokens.output_tokens),
                prompt_per_second: rate(tokens.prompt_per_second),
                tokens_per_second: rate(tokens.tokens_per_second),
                draft: (tokens.draft_tokens > 0)
                    .then(|| (count(tokens.draft_acc_tokens), count(tokens.draft_tokens))),
                duration_ms: count(entry.duration_ms),
            }
        })
        .collect())
}

/// One page of the router's log as history rows, and how many pages it has.
pub fn parse_usage(body: &[u8]) -> serde_json::Result<(Vec<crate::usage::UsageRow>, u64)> {
    let page: ActivityPage = serde_json::from_slice(body)?;
    let count = |value: i64| value.max(0) as u64;
    let rows = page
        .data
        .into_iter()
        .map(|entry| crate::usage::UsageRow {
            ts: entry.timestamp,
            id: entry.id,
            model: entry.model,
            status: entry.resp_status_code,
            input: count(entry.tokens.input_tokens),
            cached: count(entry.tokens.cache_tokens),
            output: count(entry.tokens.output_tokens),
            read_tps: entry.tokens.prompt_per_second.max(0.0),
            write_tps: entry.tokens.tokens_per_second.max(0.0),
            ms: count(entry.duration_ms),
        })
        .collect();
    Ok((rows, page.total_pages))
}

pub fn parse_stats(body: &[u8]) -> serde_json::Result<RequestStats> {
    let stats: StatsBody = serde_json::from_slice(body)?;
    Ok(RequestStats {
        total_requests: stats.total_requests,
        total_input_tokens: stats.total_input_tokens,
        total_output_tokens: stats.total_output_tokens,
        total_cache_tokens: stats.total_cache_tokens,
        gen_p50: stats.gen_histogram.and_then(|h| h.p50),
        prompt_p50: stats.prompt_histogram.and_then(|h| h.p50),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn activity_keeps_counts_and_rates_only() {
        let body = br#"{"data":[{"id":20,"timestamp":"2026-12-06T18:07:21-05:00",
            "src":"ip:1.2.3.4","model":"inkling-2-mini","req_path":"/v1/chat/completions",
            "resp_status_code":200,"tokens":{"cache_tokens":7,"draft_tokens":152,
            "draft_acc_tokens":101,"input_tokens":1155,"output_tokens":165,
            "prompt_per_second":993.4,"tokens_per_second":104.7},"duration_ms":13094,
            "has_capture":true,"metadata":{"x":1}},
            {"timestamp":"2026-12-06T18:00:00-05:00","model":"m","resp_status_code":500,
            "tokens":{},"duration_ms":5},
            {"timestamp":"2026-12-06T17:00:00-05:00","model":"embed","resp_status_code":200,
            "tokens":{"cache_tokens":-1,"draft_tokens":-1,"draft_acc_tokens":-1,
            "input_tokens":12,"prompt_per_second":-1,"tokens_per_second":-1},"duration_ms":40}],"page":1}"#;
        let records = parse_activity(body).unwrap();
        assert_eq!(records.len(), 3);
        // -1 means not measured.
        let embed = &records[2];
        assert_eq!(
            (embed.cache_tokens, embed.tokens_per_second, embed.draft),
            (0, 0.0, None)
        );
        assert_eq!(embed.input_tokens, 12);
        let first = &records[0];
        assert_eq!(first.time, "18:07:21");
        assert_eq!(first.model, "inkling-2-mini");
        assert_eq!(
            (first.input_tokens, first.cache_tokens, first.output_tokens),
            (1155, 7, 165)
        );
        assert_eq!(first.draft_accept_percent(), Some(66));
        assert!(first.ok());
        assert!(!records[1].ok());
        assert_eq!(records[1].draft, None);
        let (rows, pages) = parse_usage(body).unwrap();
        assert_eq!((rows[0].id, rows[0].input, rows[0].cached), (20, 1155, 7));
        assert_eq!((rows[2].cached, rows[2].write_tps, pages), (0, 0.0, 0));
    }

    #[test]
    fn stats_read_totals_and_medians() {
        let body = br#"{"total_requests":20,"total_input_tokens":26724,"total_output_tokens":1820,
            "total_cache_tokens":7280,"prompt_histogram":{"p50":993.4},
            "gen_histogram":{"bins":[5,1],"p50":114.7}}"#;
        let stats = parse_stats(body).unwrap();
        assert_eq!(stats.total_requests, 20);
        assert_eq!(stats.gen_p50, Some(114.7));
        assert_eq!(stats.prompt_p50, Some(993.4));
        assert_eq!(parse_stats(b"{}").unwrap(), RequestStats::default());
    }
}

/// What a Strata server says about itself on its own `GET /metrics` (JSON),
/// the same feed its web Monitor draws. llama.cpp servers answer that path
/// with Prometheus text or not at all, so this is Strata-only; their prompt
/// cache still shows through the router's request log.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct EngineLive {
    /// `idle`, `reading`, `generating` or `unloaded`.
    pub state: String,
    /// Decode rate of the request being generated.
    pub tok_s: Option<f64>,
    /// Prompt reading rate of the running request (`live.prefill_tok_s_mean`).
    pub prefill_tok_s: Option<f64>,
    /// Prompt tokens read so far in the running request (`live.prompt_read`).
    pub prompt_read: Option<u64>,
    /// Total prompt tokens in the running request (`live.prompt_tokens`).
    pub live_prompt_tokens: Option<u64>,
    /// Expert cache hit rate of the newest request that measured one (0–1).
    pub expert_hit: Option<f64>,
    /// Share of routed experts read over PCIe in that request (0–1).
    pub pcie_share: Option<f64>,
    /// Prompt tokens the conversation cache already held, and all prompt
    /// tokens, since the server started.
    pub prompt_reused: u64,
    pub prompt_tokens: u64,
    pub totals_prompt_ms: u64,
    pub totals_decode_ms: u64,
    pub totals_output_tokens: u64,
    pub drafts_offered: u64,
    pub drafts_accepted: u64,
    /// Cached expert slots in VRAM (`engine.expert_slots` / `engine.experts`).
    pub expert_slots: Option<u64>,
    pub expert_total: Option<u64>,
    pub expert_cache_mib: Option<u64>,
    /// Live PCIe receive bandwidth to GPU in MB/s (`hardware.gpu_pcie_rx_mb`).
    pub pcie_rx_mb: Option<f64>,
}

impl EngineLive {
    pub fn prompt_cache_rate(&self) -> Option<f64> {
        (self.prompt_tokens > 0).then(|| self.prompt_reused as f64 / self.prompt_tokens as f64)
    }

    pub fn draft_rate(&self) -> Option<f64> {
        (self.drafts_offered > 0).then(|| self.drafts_accepted as f64 / self.drafts_offered as f64)
    }

    /// Token-weighted run-average decode speed from server totals.
    pub fn run_avg_decode(&self) -> Option<f64> {
        (self.totals_output_tokens >= 2 && self.totals_decode_ms > 0)
            .then(|| self.totals_output_tokens as f64 / (self.totals_decode_ms as f64 / 1000.0))
    }

    /// Token-weighted run-average prefill speed (excluding reused cache tokens).
    pub fn run_avg_prefill(&self) -> Option<f64> {
        let read = self.prompt_tokens.saturating_sub(self.prompt_reused);
        (read > 0 && self.totals_prompt_ms > 0)
            .then(|| read as f64 / (self.totals_prompt_ms as f64 / 1000.0))
    }
}

pub fn parse_engine_live(bytes: &[u8]) -> anyhow::Result<EngineLive> {
    let value: serde_json::Value = serde_json::from_slice(bytes)?;
    let live = value.get("live").filter(|live| live.is_object());
    let Some(live) = live else {
        anyhow::bail!("not a Strata metrics document");
    };
    let count = |key: &str| value["totals"][key].as_u64().unwrap_or(0);
    let newest_measured = value["requests"].as_array().and_then(|requests| {
        requests
            .iter()
            .find(|request| request["hit_rate"].is_number())
    });
    let engine = &value["engine"];
    let hardware = &value["hardware"];
    Ok(EngineLive {
        state: live["state"].as_str().unwrap_or("idle").to_owned(),
        tok_s: live["tok_s"].as_f64().filter(|v| v.is_finite() && *v > 0.0),
        prefill_tok_s: live["prefill_tok_s_mean"]
            .as_f64()
            .filter(|v| v.is_finite() && *v > 0.0),
        prompt_read: live["prompt_read"].as_u64(),
        live_prompt_tokens: live["prompt_tokens"].as_u64(),
        expert_hit: newest_measured.and_then(|request| request["hit_rate"].as_f64()),
        pcie_share: newest_measured.and_then(|request| request["pcie_share"].as_f64()),
        prompt_reused: count("reused"),
        prompt_tokens: count("prompt_tokens"),
        totals_prompt_ms: count("prompt_ms"),
        totals_decode_ms: count("decode_ms"),
        totals_output_tokens: count("output_tokens"),
        drafts_offered: count("drafts_offered"),
        drafts_accepted: count("drafts_accepted"),
        expert_slots: engine["expert_slots"].as_u64(),
        expert_total: engine["experts"].as_u64(),
        expert_cache_mib: engine["expert_cache_mib"].as_u64(),
        pcie_rx_mb: hardware["gpu_pcie_rx_mb"]
            .as_f64()
            .filter(|v| v.is_finite() && *v >= 0.0),
    })
}

/// Prompt cache share over a request log: cached tokens over all prompt
/// tokens (read plus cached). `None` when no request carried a prompt.
pub fn prompt_cache_rate<'a>(records: impl IntoIterator<Item = &'a RequestRecord>) -> Option<f64> {
    let (cached, total) = records
        .into_iter()
        .fold((0u64, 0u64), |(cached, total), record| {
            (
                cached + record.cache_tokens,
                total + record.cache_tokens + record.input_tokens,
            )
        });
    (total > 0).then(|| cached as f64 / total as f64)
}

#[cfg(test)]
mod engine_live_tests {
    use super::*;

    #[test]
    fn reads_strata_metrics_and_skips_unmeasured_requests() {
        let body = br#"{"engine":{"model":"q","expert_slots":142,"experts":256,"expert_cache_mib":6400},
            "hardware":{"gpu_pcie_rx_mb":842.5},
            "live":{"state":"generating","tok_s":104.2,"prefill_tok_s_mean":1850.0,"prompt_read":4096,"prompt_tokens":8192},
            "requests":[{"hit_rate":null},{"hit_rate":0.913,"pcie_share":0.04}],
            "totals":{"prompt_tokens":1000,"reused":750,"prompt_ms":500,"output_tokens":200,"decode_ms":2000,"drafts_offered":40,"drafts_accepted":30}}"#;
        let live = parse_engine_live(body).unwrap();
        assert_eq!(live.state, "generating");
        assert_eq!(live.tok_s, Some(104.2));
        assert_eq!(live.prefill_tok_s, Some(1850.0));
        assert_eq!(live.prompt_read, Some(4096));
        assert_eq!(live.live_prompt_tokens, Some(8192));
        assert_eq!(live.expert_hit, Some(0.913));
        assert_eq!(live.expert_slots, Some(142));
        assert_eq!(live.expert_total, Some(256));
        assert_eq!(live.pcie_rx_mb, Some(842.5));
        assert_eq!(live.prompt_cache_rate(), Some(0.75));
        assert_eq!(live.draft_rate(), Some(0.75));
        assert_eq!(live.run_avg_decode(), Some(100.0));
        assert_eq!(live.run_avg_prefill(), Some(500.0));
        assert!(parse_engine_live(b"# HELP llamacpp:x").is_err());
        assert!(parse_engine_live(br#"{"status":"ok"}"#).is_err());
    }
}
