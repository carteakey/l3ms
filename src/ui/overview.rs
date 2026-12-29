//! Overview: the at-a-glance dashboard and the first view.
//!
//! Router state, a grid of stat tiles, memory and disk bars and the router's
//! recent requests, all built from `widgets`. Everything is drawn from plain
//! data the app already polls; nothing here touches the router or the machine.

use ratatui::{
    layout::{Constraint, Direction, Layout, Rect},
    style::Style,
    text::{Line, Span},
    widgets::Paragraph,
    Frame,
};

use unicode_width::UnicodeWidthStr;

use crate::activity::{EngineLive, RequestRecord, RequestStats};
use crate::telemetry::{DiskFree, GpuProcess, GpuTelemetry, SystemMemoryTelemetry};
use crate::theme::{self, Level};
use crate::ui::statusbar::{level, Metric};
use crate::ui::widgets::{
    self, bar, compact, ratio, section, state_strip, Cell, Column, Gauge, Table, Tile,
};
use crate::ui::{brand, glyphs};

/// What the router is doing, from its model list.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum RouterState {
    /// The model list could not be read.
    Offline,
    /// The router answered but refused the API key (401/403).
    Rejected,
    Idle,
    Loading(String),
    Serving(String),
}

const ROUTER_STATES: [&str; 5] = ["Idle", "Loading", "Serving", "Offline", "Key rejected"];

impl RouterState {
    fn index(&self) -> usize {
        match self {
            Self::Idle => 0,
            Self::Loading(_) => 1,
            Self::Serving(_) => 2,
            Self::Offline => 3,
            Self::Rejected => 4,
        }
    }

    fn level(&self) -> Level {
        match self {
            Self::Offline | Self::Rejected => Level::Critical,
            Self::Loading(_) => Level::Warn,
            _ => Level::Ok,
        }
    }

    fn model(&self) -> Option<&str> {
        match self {
            Self::Loading(id) | Self::Serving(id) => Some(id),
            _ => None,
        }
    }
}

/// The serving process's disk reads, the SSD-spill signal.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum ServerRead {
    /// No llama-server or Strata process is running.
    NoServer,
    /// A server is up; the rate needs a second reading.
    Measuring,
    /// Bytes per second.
    Rate(f64),
}

/// KLD quality verification summary across active chat profiles on one checkout.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct EngineQuality {
    pub total: usize,
    pub unmeasured: usize,
    pub stale: usize,
    pub regressed: usize,
}

impl EngineQuality {
    pub fn any_issue(self) -> bool {
        self.unmeasured > 0 || self.stale > 0 || self.regressed > 0
    }

    pub fn badge(self) -> Option<String> {
        let label = |count: usize, text: &str| {
            if self.total > 1 {
                format!("{count}/{} {text}", self.total)
            } else {
                text.to_owned()
            }
        };
        let mut parts = Vec::new();
        if self.regressed > 0 {
            parts.push(label(self.regressed, "kld regressed"));
        }
        if self.stale > 0 {
            parts.push(label(self.stale, "kld stale"));
        }
        if self.unmeasured > 0 {
            parts.push(label(self.unmeasured, "no-kld"));
        }
        (!parts.is_empty()).then(|| parts.join(glyphs::sep()))
    }
}

/// One distinct engine checkout summarised in the Overview hero.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct OverviewEngine {
    /// Checkout directory name under `vendor/`, e.g. `llama.cpp`, `strata-q4`.
    pub name: String,
    /// Short build label (`b13148`, `0.1.74`, `fd9486a`), when available.
    pub build: String,
    /// Commits behind local upstream ref, if git.
    pub behind: Option<u64>,
    /// True when any active chat profile served by this checkout is not KLD-verified.
    pub unchecked: bool,
    /// Breakdown of KLD quality states across active chat profiles on this checkout.
    pub quality: EngineQuality,
}

impl OverviewEngine {
    /// Whether this checkout needs attention (behind upstream or KLD issue).
    pub fn is_flagged(&self) -> bool {
        self.behind.is_some_and(|n| n > 0) || self.unchecked || self.quality.any_issue()
    }

    /// True when any chat profile on this checkout has a KLD regression.
    pub fn is_regressed(&self) -> bool {
        self.quality.regressed > 0
    }

    /// Compact label for the hero summary line.
    pub fn label(&self) -> String {
        let mut out = self.name.clone();
        if let Some(n) = self.behind.filter(|&n| n > 0) {
            out.push_str(&format!(" +{n}"));
        } else if !self.build.is_empty() {
            out.push(' ');
            out.push_str(&self.build);
        }
        if let Some(badge) = self.quality.badge() {
            out.push(' ');
            out.push_str(&badge);
        } else if self.unchecked {
            out.push_str(" no-kld");
        }
        out
    }
}

pub struct OverviewInputs<'a> {
    pub router: RouterState,
    pub endpoint: &'a str,
    pub gpu: Option<&'a GpuTelemetry>,
    pub gpu_history: &'a [u64],
    /// Top GPU compute processes by VRAM (refreshed on a slower cadence).
    pub gpu_processes: &'a [GpuProcess],
    /// Used-VRAM samples, one per telemetry tick, oldest first.
    pub vram_history: &'a [u64],
    /// Free-VRAM alert limits of the resident profile.
    pub vram_limits: VramLimits,
    pub memory: Option<&'a SystemMemoryTelemetry>,
    pub cpu_percent: Option<f64>,
    pub cpu_history: &'a [u64],
    pub cpu_threads: usize,
    pub cpu_temp_c: Option<f64>,
    pub cpu_temp_label: Option<&'a str>,
    pub governor: Option<&'a str>,
    pub headless: Option<bool>,
    pub disks: &'a [DiskFree],
    pub server_read: ServerRead,
    /// Newest first. `None` until the first poll answers.
    pub requests: Option<&'a [RequestRecord]>,
    pub stats: Option<&'a RequestStats>,
    /// Why the request log is unavailable, when it is.
    pub requests_error: Option<&'a str>,
    /// The resident Strata server's own metrics; `None` for llama.cpp.
    pub engine: Option<&'a EngineLive>,
    /// Distinct engine checkouts summarised in the hero; empty omits the line.
    pub engines: &'a [OverviewEngine],
    /// Who has the GPU slot; `None` when it is free.
    pub slot_holder: Option<&'a str>,
    /// Newest benchmarked tok/s per model, for the Speed tile.
    pub bench_rates: &'a std::collections::HashMap<String, f64>,
    /// `unloads in 8m`, or `stays loaded`.
    pub unload: Option<String>,
    /// Saved request history; its tiles come last.
    pub usage: Option<&'a crate::usage::UsageReport>,
    /// Monotonic animation frame counter (`0` in static renders).
    pub tick: u64,
    /// Ticks since the router state last changed; drives the decode effect
    /// on the status line. `u64::MAX` shows it settled.
    pub state_age: u64,
    /// Rain clock: it stops while a model generates, so nothing moves beside
    /// the numbers you are reading. Spinners keep `tick`.
    pub rain_tick: u64,
}

/// Requests averaged by the Speed tile.
const SPEED_WINDOW: usize = 10;
/// Rows the lower half needs before tiles give way on short panes.
const LOWER_MIN_HEIGHT: u16 = 6;
/// Height of the bottom history-graph strip: title row, graph rows, scale row.
const GRAPH_STRIP_HEIGHT: u16 = 6;
/// Graph body rows inside the strip.
const GRAPH_ROWS: usize = 4;

pub fn draw(frame: &mut Frame, area: Rect, inputs: &OverviewInputs) {
    if area.height < 3 || area.width < 20 {
        return;
    }
    let inner = widgets::padded(area);
    let tiles = tiles(inputs);
    let show_hero = inner.height >= 24 && inner.width >= 78;
    let has_engines = !inputs.engines.is_empty();
    let header_height = if show_hero { 4 } else { 2 } + u16::from(has_engines);
    let room = inner
        .height
        .saturating_sub(header_height + LOWER_MIN_HEIGHT)
        / widgets::TILE_HEIGHT;
    let tile_rows = widgets::tile_rows(tiles.len(), inner.width).min(room);

    let rows = Layout::default()
        .direction(Direction::Vertical)
        .constraints([
            Constraint::Length(header_height),
            Constraint::Length(tile_rows * widgets::TILE_HEIGHT),
            Constraint::Length(u16::from(tile_rows > 0)),
            Constraint::Min(0),
        ])
        .split(inner);

    let is_busy = matches!(&inputs.router, RouterState::Loading(_))
        || inputs
            .engine
            .is_some_and(|live| live.state == "generating" || live.state == "reading");
    let is_down = matches!(&inputs.router, RouterState::Offline | RouterState::Rejected);
    let tail = brand::decode(&status_tail(inputs), inputs.state_age, inputs.tick);
    let tail_style = if is_down {
        theme::error()
    } else {
        theme::text()
    };
    if show_hero {
        draw_hero(frame, rows[0], inputs, &tail, tail_style, is_busy, is_down);
    } else {
        let mut strip = state_strip(
            "Router",
            &ROUTER_STATES,
            inputs.router.index(),
            inputs.router.level(),
            "",
            0,
        );
        let used = strip.width();
        strip.spans.push(Span::styled(
            widgets::clip(
                &format!("  {tail}"),
                (rows[0].width as usize).saturating_sub(used),
            ),
            tail_style,
        ));
        let mut lines = vec![strip];
        if has_engines {
            lines.push(engines_line(inputs.engines, rows[0].width as usize));
        }
        lines.push(widgets::rule(rows[0].width));
        frame.render_widget(Paragraph::new(lines), rows[0]);
    }
    widgets::draw_tiles(frame, rows[1], &tiles);

    let lower = rows[3];
    // Carve a history-graph strip off the bottom when the memory and request
    // sections still keep their full height above it.
    let (lower, graphs) =
        if lower.height >= GRAPH_STRIP_HEIGHT + LOWER_MIN_HEIGHT + memory_section_height(inputs) {
            let parts = Layout::default()
                .direction(Direction::Vertical)
                .constraints([Constraint::Min(0), Constraint::Length(GRAPH_STRIP_HEIGHT)])
                .split(lower);
            (parts[0], Some(parts[1]))
        } else {
            (lower, None)
        };
    if let Some(area) = graphs {
        draw_graphs(frame, area, inputs);
    }
    if lower.width >= 100 {
        let halves = Layout::default()
            .direction(Direction::Horizontal)
            .constraints([Constraint::Percentage(36), Constraint::Percentage(64)])
            .spacing(3)
            .split(lower);
        draw_memory(frame, halves[0], inputs);
        draw_requests(frame, halves[1], inputs);
    } else {
        let memory_height = memory_section_height(inputs);
        let stacked = Layout::default()
            .direction(Direction::Vertical)
            .constraints([Constraint::Min(4), Constraint::Length(memory_height)])
            .split(lower);
        draw_requests(frame, stacked[0], inputs);
        draw_memory(frame, stacked[1], inputs);
    }
}

/// What the status line says after the state: the model and what it is
/// doing, or why there is none, then the endpoint.
fn status_tail(inputs: &OverviewInputs) -> String {
    let sep = glyphs::sep();
    let what = match &inputs.router {
        RouterState::Serving(id) => match inputs.engine {
            Some(live) if live.state == "generating" => format!(
                "{id}{sep}generating{}",
                live.tok_s
                    .map(|rate| format!(" {rate:.1} tok/s"))
                    .unwrap_or_default()
            ),
            Some(live) if live.state == "reading" => {
                let mut detail = match (live.prompt_read, live.live_prompt_tokens) {
                    (Some(read), Some(total)) if total > 0 => {
                        format!("reading {}/{}", compact(read), compact(total))
                    }
                    _ => "reading prompt".into(),
                };
                if let Some(pp) = live.prefill_tok_s {
                    detail.push_str(&format!(" ({pp:.0} pp/s)"));
                }
                format!("{id}{sep}{detail}")
            }
            _ => id.clone(),
        },
        RouterState::Loading(id) => format!("{id}{sep}loading"),
        RouterState::Idle => "no model resident".into(),
        RouterState::Offline => "router not answering".into(),
        RouterState::Rejected => format!("router up, API key refused{sep}check LLAMA_SWAP_API_KEY"),
    };
    format!("{what}{sep}{}", inputs.endpoint)
}

/// The tall header: wordmark, signal wave and hardware, state, status line,
/// and digital rain in whatever width is left on the right.
fn draw_hero(
    frame: &mut Frame,
    header_area: Rect,
    inputs: &OverviewInputs,
    tail: &str,
    tail_style: ratatui::style::Style,
    is_busy: bool,
    is_down: bool,
) {
    let band = Rect::new(header_area.x, header_area.y, header_area.width, 3);
    let logo = brand::logo_shimmer(inputs.tick);
    let logo_width = if logo.is_empty() { 0 } else { 15 };
    let status_width = band.width.saturating_sub(logo_width).min(72);
    let cols = Layout::default()
        .direction(Direction::Horizontal)
        .constraints([
            Constraint::Length(logo_width),
            Constraint::Length(status_width),
            Constraint::Min(0),
        ])
        .split(band);
    frame.render_widget(Paragraph::new(logo), cols[0]);

    let wave = brand::signal_wave(inputs.tick, is_busy, is_down, 16);
    let wave_style = if is_down {
        theme::error()
    } else if is_busy {
        theme::title()
    } else {
        theme::dim()
    };
    let mut hw_note = inputs
        .gpu
        .map(|gpu| gpu.name.trim_start_matches("NVIDIA GeForce ").to_owned())
        .unwrap_or_else(|| "local inference workbench".into());
    match inputs.headless {
        Some(true) => hw_note.push_str(&format!("{}headless", glyphs::sep())),
        Some(false) => hw_note.push_str(&format!("{}desktop", glyphs::sep())),
        None => {}
    }
    let mut status_spans = Vec::new();
    let mut room = cols[1].width as usize;
    if is_busy {
        let spin = format!("{} ", brand::spinner(inputs.tick));
        room = room.saturating_sub(spin.width());
        status_spans.push(Span::styled(spin, inputs.router.level().style()));
    }
    status_spans.push(Span::styled(widgets::clip(tail, room), tail_style));
    let mut router_line = state_strip(
        "Router",
        &ROUTER_STATES,
        inputs.router.index(),
        inputs.router.level(),
        "",
        0,
    );
    router_line.spans.push(match inputs.slot_holder {
        Some(who) => Span::styled(format!("  GPU slot: {who}"), theme::warning()),
        None => Span::styled("  GPU slot free", theme::dim()),
    });
    if !inputs.gpu_processes.is_empty() {
        let top = inputs
            .gpu_processes
            .iter()
            .take(2)
            .map(|process| {
                let name = process.name.rsplit('/').next().unwrap_or(&process.name);
                format!("{name} {}G", gib(process.used_mib))
            })
            .collect::<Vec<_>>()
            .join(glyphs::sep());
        router_line
            .spans
            .push(Span::styled(format!("  VRAM {top}"), theme::dim()));
    }
    if let Some(unload) = &inputs.unload {
        router_line.spans.push(Span::styled(
            format!("{}{unload}", glyphs::sep()),
            theme::dim(),
        ));
    }
    let mut hw_spans = vec![
        Span::styled(wave, wave_style),
        Span::styled(format!("  {hw_note}"), theme::dim()),
    ];
    if let Some(gpu) = inputs.gpu {
        if let Some((gen, width, max_gen, max_width)) = gpu.pcie {
            let link_level = pcie_link_level(gpu.pcie, gpu.gpu_util_percent);
            let mut text = format!("{}PCIe gen{} x{}", glyphs::sep(), gen, width);
            if link_level != Level::Ok {
                text.push_str(&format!(" (max gen{} x{})", max_gen, max_width));
            }
            let style = if link_level == Level::Ok {
                theme::dim()
            } else {
                link_level.style()
            };
            hw_spans.push(Span::styled(text, style));
        }
    }
    let right_lines = vec![Line::from(hw_spans), router_line, Line::from(status_spans)];
    frame.render_widget(Paragraph::new(right_lines), cols[1]);
    if cols[2].width > 4 {
        let rain = Rect {
            x: cols[2].x + 2,
            width: cols[2].width - 2,
            ..cols[2]
        };
        widgets::draw_rain(frame, rain, inputs.rain_tick, 0x4E0, brand::Rain::Full);
    }
    let rule_row = if inputs.engines.is_empty() {
        3
    } else {
        frame.render_widget(
            Paragraph::new(engines_line(inputs.engines, header_area.width as usize)),
            Rect::new(header_area.x, header_area.y + 3, header_area.width, 1),
        );
        4
    };
    frame.render_widget(
        Paragraph::new(widgets::rule(header_area.width)),
        Rect::new(
            header_area.x,
            header_area.y + rule_row,
            header_area.width,
            1,
        ),
    );
}

fn engines_line(engines: &[OverviewEngine], width: usize) -> Line<'static> {
    if engines.is_empty() || width == 0 {
        return Line::default();
    }
    let mut segments: Vec<(String, ratatui::style::Style)> = Vec::with_capacity(engines.len() * 2);
    for (index, engine) in engines.iter().enumerate() {
        if index > 0 {
            segments.push((glyphs::sep().to_owned(), theme::dim()));
        }
        let style = if engine.is_regressed() {
            theme::error()
        } else if engine.is_flagged() {
            theme::warning()
        } else {
            theme::dim()
        };
        segments.push((engine.label(), style));
    }
    clip_segments(&segments, width)
}

fn clip_segments(segments: &[(String, ratatui::style::Style)], width: usize) -> Line<'static> {
    use unicode_width::UnicodeWidthChar;

    if width == 0 {
        return Line::default();
    }
    let total: usize = segments.iter().map(|(text, _)| text.width()).sum();
    if total <= width {
        return Line::from(
            segments
                .iter()
                .map(|(text, style)| Span::styled(text.clone(), *style))
                .collect::<Vec<_>>(),
        );
    }
    let ell = if glyphs::is_ascii() {
        if width >= 4 {
            "..."
        } else {
            "."
        }
    } else {
        "…"
    };
    let budget = width.saturating_sub(ell.width());
    let mut used = 0usize;
    let mut spans: Vec<Span<'static>> = Vec::new();
    let mut ellipsis_style = theme::dim();
    for (text, style) in segments {
        let seg_width = text.width();
        if used + seg_width <= budget {
            spans.push(Span::styled(text.clone(), *style));
            used += seg_width;
            ellipsis_style = *style;
            continue;
        }
        let mut partial = String::new();
        for ch in text.chars() {
            let cw = ch.width().unwrap_or(0);
            if used + cw > budget {
                break;
            }
            partial.push(ch);
            used += cw;
        }
        if !partial.is_empty() {
            spans.push(Span::styled(partial, *style));
        }
        ellipsis_style = *style;
        break;
    }
    spans.push(Span::styled(ell, ellipsis_style));
    Line::from(spans)
}

/// Rain under a block of `used` rows in `area`, after a blank row, when at
/// least three rows are left.
fn rain_below(frame: &mut Frame, area: Rect, used: u16, tick: u64, seed: u64) {
    let top = used + 1;
    if area.height >= top + 3 {
        widgets::draw_rain(
            frame,
            Rect {
                y: area.y + top,
                height: area.height - top,
                ..area
            },
            tick,
            seed,
            brand::Rain::Faint,
        );
    }
}

/// The model whose speed the Speed tile reports: the resident one, else the
/// one that answered last. Rates from different models are never mixed.
fn speed_model<'a>(inputs: &'a OverviewInputs) -> Option<&'a str> {
    inputs.router.model().or_else(|| {
        inputs
            .requests?
            .iter()
            .find(|record| record.ok() && record.tokens_per_second > 0.0)
            .map(|record| record.model.as_str())
    })
}

fn speed_tile(inputs: &OverviewInputs) -> Tile {
    let Some(model) = speed_model(inputs) else {
        return Tile::missing(
            "Speed",
            if inputs.requests_error.is_some() {
                "request log unavailable"
            } else {
                "no requests yet"
            },
        );
    };
    let recent: Vec<f64> = inputs
        .requests
        .unwrap_or_default()
        .iter()
        .filter(|r| r.model == model && r.ok() && r.output_tokens > 0 && r.tokens_per_second > 0.0)
        .take(SPEED_WINDOW)
        .map(|r| r.tokens_per_second)
        .collect();
    if recent.is_empty() {
        return Tile {
            title: "Speed",
            value: format!("{} tok/s", glyphs::dash()),
            detail: format!("{model}: no requests yet"),
            level: Level::Ok,
            gauge: Gauge::Empty,
        };
    }
    let mean = recent.iter().sum::<f64>() / recent.len() as f64;
    let mut sorted = recent.clone();
    sorted.sort_by(f64::total_cmp);
    let median = sorted[sorted.len() / 2];
    let peak = sorted.last().copied().unwrap_or(mean);
    // The resident model is already named in the header; name it here
    // only when the tile falls back to the last model that answered.
    let sep = glyphs::sep();
    let cache = cache_note(inputs, model);
    let detail = if inputs.router.model().is_some() {
        match cache {
            Some(cache) => format!("last {}{sep}{cache}", recent.len()),
            None => format!("last {}{sep}median {median:.1}", recent.len()),
        }
    } else {
        match cache {
            Some(cache) => format!("{model}{sep}last {}{sep}{cache}", recent.len()),
            None => format!("{model}{sep}last {}", recent.len()),
        }
    };
    Tile {
        title: "Speed",
        value: match inputs.bench_rates.get(model).filter(|rate| **rate > 0.0) {
            // The number, not a share of it: the bench can predate the engine.
            Some(bench) => format!("{mean:.1} tok/s{sep}bench {bench:.0}"),
            None => format!("{mean:.1} tok/s"),
        },
        detail,
        level: Level::Ok,
        gauge: Gauge::Spark(
            recent
                .iter()
                .rev()
                .map(|rate| rate.round() as u64)
                .collect(),
            peak.ceil() as u64,
        ),
    }
}

/// Prompt cache for the Speed tile: the share of prompt tokens the server
/// already held, plus draft acceptance when Strata reports it. Strata reports
/// both itself; for llama.cpp the share comes from the router's request log.
fn cache_note(inputs: &OverviewInputs, model: &str) -> Option<String> {
    if let Some(live) = inputs.engine {
        let mut parts = Vec::new();
        if let Some(rate) = live.prompt_cache_rate() {
            parts.push(format!("cache {:.0} %", rate * 100.0));
        }
        if let Some(rate) = live.draft_rate() {
            parts.push(format!("drafts {:.0} %", rate * 100.0));
        }
        return (!parts.is_empty()).then(|| parts.join(glyphs::sep()));
    }
    let recent = inputs
        .requests
        .unwrap_or_default()
        .iter()
        .filter(|r| r.model == model && r.ok())
        .take(SPEED_WINDOW);
    crate::activity::prompt_cache_rate(recent).map(|rate| format!("cache {:.0} %", rate * 100.0))
}

fn prefill_tile(inputs: &OverviewInputs) -> Tile {
    let sep = glyphs::sep();
    if let Some(live) = inputs.engine {
        if live.state != "idle" {
            if let Some(rate) = live.prefill_tok_s {
                let detail = match (
                    live.state.as_str(),
                    live.prompt_read,
                    live.live_prompt_tokens,
                ) {
                    ("reading", Some(read), Some(total)) if total > 0 => {
                        format!("reading {}/{}", compact(read), compact(total))
                    }
                    ("reading", _, _) => "prefill now".into(),
                    _ => "this request".into(),
                };
                let gauge = match (live.prompt_read, live.live_prompt_tokens) {
                    (Some(read), Some(total)) if total > 0 => Gauge::Meter(ratio(read, total)),
                    _ => Gauge::Meter((rate / 4000.0).min(1.0)),
                };
                return Tile {
                    title: "Prefill",
                    value: format!("{rate:.0} tok/s"),
                    detail,
                    level: Level::Ok,
                    gauge,
                };
            }
        }
    }
    if let Some(model) = speed_model(inputs) {
        let recent: Vec<f64> = inputs
            .requests
            .unwrap_or_default()
            .iter()
            .filter(|r| r.model == model && r.ok() && r.prompt_per_second > 0.0)
            .take(SPEED_WINDOW)
            .map(|r| r.prompt_per_second)
            .collect();
        if !recent.is_empty() {
            let mean = recent.iter().sum::<f64>() / recent.len() as f64;
            let mut sorted = recent.clone();
            sorted.sort_by(f64::total_cmp);
            let median = sorted[sorted.len() / 2];
            let peak = sorted.last().copied().unwrap_or(mean);
            let detail = if inputs.router.model().is_some() {
                format!("last {}{sep}median {median:.0}", recent.len())
            } else {
                format!("{model}{sep}last {}", recent.len())
            };
            return Tile {
                title: "Prefill",
                value: format!("{mean:.0} tok/s"),
                detail,
                level: Level::Ok,
                gauge: Gauge::Spark(
                    recent.iter().rev().map(|r| r.round() as u64).collect(),
                    peak.ceil() as u64,
                ),
            };
        }
    }
    if let Some(rate) = inputs.engine.and_then(|live| live.run_avg_prefill()) {
        return Tile {
            title: "Prefill",
            value: format!("{rate:.0} tok/s"),
            detail: "run average".into(),
            level: Level::Ok,
            gauge: Gauge::Meter((rate / 4000.0).min(1.0)),
        };
    }
    Tile::missing("Prefill", "no prompts yet")
}

/// Free VRAM (MiB) below which the resident profile is at risk.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct VramLimits {
    pub warn_mib: u64,
    pub critical_mib: u64,
}

impl Default for VramLimits {
    fn default() -> Self {
        Self::for_margin(512)
    }
}

impl VramLimits {
    /// Limits for a profile that fills the card on purpose and leaves about
    /// `margin_mib` free: warn once a quarter of it is gone, critical at half.
    fn for_margin(margin_mib: u64) -> Self {
        Self {
            warn_mib: margin_mib * 3 / 4,
            critical_mib: margin_mib / 2,
        }
    }

    /// Limits for a profile's serve command. An encoder loaded on demand
    /// allocates VRAM mid-request (647 MiB in the 2026-12-23 OOM), so it needs
    /// far more room than the `-fitt` margin the other profiles settle at.
    pub fn for_command(command: &str) -> Self {
        if command
            .split_whitespace()
            .any(|arg| arg == "--mmproj-on-demand")
        {
            return Self {
                warn_mib: 1024,
                critical_mib: 768,
            };
        }
        let mut args = command.split_whitespace();
        args.find(|arg| *arg == "-fitt")
            .and_then(|_| args.next())
            .and_then(|value| value.parse().ok())
            .map_or_else(Self::default, Self::for_margin)
    }

    fn level(self, free_mib: u64) -> Level {
        if free_mib < self.critical_mib {
            Level::Critical
        } else if free_mib < self.warn_mib {
            Level::Warn
        } else {
            Level::Ok
        }
    }
}

/// PCIe link severity from (gen, width, max gen, max width). The link drops
/// to Gen1 at idle under ASPM, which is normal, so a degraded link only warns
/// while the GPU is busy.
pub(crate) fn pcie_link_level(pcie: Option<(u32, u32, u32, u32)>, gpu_util_percent: u32) -> Level {
    let Some((gen, width, max_gen, max_width)) = pcie else {
        return Level::Ok;
    };
    let degraded = gen < max_gen || width < max_width;
    if degraded && gpu_util_percent >= 80 {
        Level::Warn
    } else {
        Level::Ok
    }
}

fn vram_tile(inputs: &OverviewInputs) -> Tile {
    let Some(gpu) = inputs.gpu else {
        return Tile::missing("VRAM", "not reported");
    };
    let fraction = ratio(gpu.used_vram_mib, gpu.total_vram_mib);
    let mut detail = format!("{} MiB free", gpu.free_vram_mib);
    if let Some(slots) = inputs.engine.and_then(|live| live.expert_slots) {
        detail = match inputs.engine.and_then(|live| live.expert_total) {
            Some(total) if total > 0 => format!("{slots}/{total} exp"),
            _ => format!("{slots} exp"),
        };
    }
    if let Some(cache_mib) = inputs.engine.and_then(|live| live.expert_cache_mib) {
        if detail.contains("exp") {
            detail.push_str(&format!("{}{}G cache", glyphs::sep(), gib(cache_mib)));
        } else {
            detail = format!("{}G expert cache", gib(cache_mib));
        }
    }
    let free_level = inputs.vram_limits.level(gpu.free_vram_mib);
    if free_level != Level::Ok && !detail.contains("free") {
        detail.push_str(&format!("{}{} MiB free", glyphs::sep(), gpu.free_vram_mib));
    }
    Tile {
        title: "VRAM",
        value: format!(
            "{} / {} GB",
            gib(gpu.used_vram_mib),
            gib(gpu.total_vram_mib)
        ),
        detail,
        level: level(Metric::VramPercent, fraction * 100.0).max(free_level),
        gauge: Gauge::Meter(fraction),
    }
}

fn gib(mib: u64) -> String {
    format!("{:.1}", mib as f64 / 1024.0)
}

fn tiles(inputs: &OverviewInputs) -> Vec<Tile> {
    let mut tiles = vec![speed_tile(inputs), prefill_tile(inputs), vram_tile(inputs)];
    match inputs.gpu {
        Some(gpu) => {
            tiles.push(Tile {
                title: "GPU load",
                value: format!("{} %", gpu.gpu_util_percent),
                detail: gpu.name.trim_start_matches("NVIDIA GeForce ").to_owned(),
                level: Level::Ok,
                gauge: Gauge::Spark(inputs.gpu_history.to_vec(), 100),
            });
            tiles.push(Tile {
                title: "GPU temp",
                value: format!("{} {}", gpu.temperature_c, glyphs::deg_c()),
                detail: format!("memory bus {} %", gpu.mem_util_percent),
                level: level(Metric::GpuTemperatureC, gpu.temperature_c as f64),
                gauge: Gauge::Meter(gpu.temperature_c as f64 / 100.0),
            });
            tiles.push(match gpu.power_limit_watts {
                Some(limit) => Tile {
                    title: "Power",
                    value: format!("{:.0} W", gpu.power_watts),
                    detail: format!("of {limit:.0} W limit"),
                    level: Level::Ok,
                    gauge: Gauge::Meter(gpu.power_watts / limit.max(1.0)),
                },
                None => Tile {
                    gauge: Gauge::Empty,
                    ..Tile::missing("Power", "limit not reported")
                },
            });
            tiles.push(match gpu.pcie {
                Some((gen, width, max_gen, max_width)) => {
                    // ASPM parks the link at Gen1 when the card is idle; that
                    // is fine. Below full speed while the GPU works is not:
                    // the bench gate wants 20 GB/s.
                    let working = gpu.gpu_util_percent >= 5
                        || inputs.engine.is_some_and(|live| live.state == "generating");
                    let slow = gen < max_gen;
                    Tile {
                        title: "PCIe",
                        value: format!("Gen{gen} x{width} of x{max_width}"),
                        detail: {
                            let mut base = match (slow, working) {
                                (true, true) => format!("busy below Gen{max_gen}: check ASPM"),
                                (true, false) => format!("idle, max Gen{max_gen}"),
                                _ => format!("max Gen{max_gen}"),
                            };
                            if let Some(rx) = inputs.engine.and_then(|live| live.pcie_rx_mb) {
                                base = format!("to GPU {rx:.0} MB/s{}{base}", glyphs::sep());
                            }
                            base
                        },
                        level: if slow && working {
                            Level::Critical
                        } else {
                            Level::Ok
                        },
                        gauge: Gauge::Meter(gen as f64 / max_gen.max(1) as f64),
                    }
                }
                None => Tile::missing("PCIe", "not reported"),
            });
        }
        None => {
            for title in ["GPU load", "GPU temp", "Power", "PCIe"] {
                tiles.push(Tile::missing(title, "not reported"));
            }
        }
    }

    tiles.push(match inputs.cpu_percent {
        Some(cpu) => Tile {
            title: "CPU",
            value: format!("{cpu:.0} %"),
            detail: match inputs.governor {
                Some(governor) => {
                    format!("{} threads{}{governor}", inputs.cpu_threads, glyphs::sep())
                }
                None => format!("{} threads", inputs.cpu_threads),
            },
            // The bench runbook gates on the performance governor.
            level: if inputs.governor.is_some_and(|g| g != "performance") {
                Level::Warn.max(level(Metric::CpuPercent, cpu))
            } else {
                level(Metric::CpuPercent, cpu)
            },
            gauge: Gauge::Spark(inputs.cpu_history.to_vec(), 100),
        },
        None => Tile::missing("CPU", &format!("measuring{}", glyphs::ellipsis())),
    });

    tiles.push(match inputs.cpu_temp_c {
        Some(temp) => Tile {
            title: "CPU temp",
            value: format!("{temp:.0} {}", glyphs::deg_c()),
            detail: inputs.cpu_temp_label.unwrap_or("package sensor").to_owned(),
            level: level(Metric::CpuTemperatureC, temp),
            gauge: Gauge::Meter((temp / 100.0).min(1.0)),
        },
        None => Tile::missing("CPU temp", "sensor not reported"),
    });

    tiles.push(match inputs.server_read {
        ServerRead::Rate(rate) => {
            let mb = rate / (1024.0 * 1024.0);
            // Reads while a model loads are expected; reads while it answers
            // mean its experts no longer fit in RAM.
            let loading = matches!(inputs.router, RouterState::Loading(_))
                || inputs.engine.is_some_and(|live| live.state == "idle");
            let spill = mb >= 1.0 && !loading;
            Tile {
                title: "Disk read",
                value: format!("{mb:.1} MB/s"),
                detail: if spill {
                    "experts read from disk".into()
                } else if mb >= 1.0 {
                    "loading from disk".into()
                } else {
                    "server reads, quiet".into()
                },
                level: if spill { Level::Warn } else { Level::Ok },
                gauge: Gauge::Meter((mb / 500.0).min(1.0)),
            }
        }
        ServerRead::Measuring => {
            Tile::missing("Disk read", &format!("measuring{}", glyphs::ellipsis()))
        }
        ServerRead::NoServer => Tile::missing("Disk read", "no model server running"),
    });
    if let Some(report) = inputs.usage {
        tiles.extend(crate::ui::usage::overview_tiles(report));
    }
    // With the router down most readings are blank; show the ones that
    // still have a value and give the room back.
    if matches!(inputs.router, RouterState::Offline | RouterState::Rejected) {
        tiles.retain(|tile| tile.value != glyphs::dash());
    }
    tiles
}

struct MemoryBar {
    label: String,
    value: String,
    fraction: f64,
    level: Level,
    note: Option<(String, Level)>,
}

fn memory_bars(inputs: &OverviewInputs) -> Vec<MemoryBar> {
    let mut bars = Vec::new();
    if let Some(memory) = inputs.memory {
        let fraction = ratio(memory.used_ram_mib, memory.total_ram_mib);
        // Inference-mode RAM math: available + resident model anon/shmem = effective free if unloaded.
        let note = if memory.model_anon_mib > 0 {
            let eff = memory.effective_free_mib();
            let note_level = if memory.available_ram_mib < 8_192 {
                Level::Warn
            } else {
                Level::Ok
            };
            Some((
                format!(
                    "{}G avail + {}G model = {}G free",
                    gib(memory.available_ram_mib),
                    gib(memory.model_anon_mib),
                    gib(eff)
                ),
                note_level,
            ))
        } else {
            None
        };
        bars.push(MemoryBar {
            label: "System RAM".into(),
            value: format!(
                "{} / {} GB",
                gib(memory.used_ram_mib),
                gib(memory.total_ram_mib)
            ),
            fraction,
            level: level(Metric::RamPercent, fraction * 100.0),
            note,
        });
        if memory.total_swap_mib > 0 {
            let value = match (memory.zram_data_mib, memory.zram_ram_mib) {
                (Some(data), Some(ram)) => format!("{}G in {}G RAM", gib(data), gib(ram)),
                _ => format!(
                    "{} / {} GB",
                    gib(memory.used_swap_mib),
                    gib(memory.total_swap_mib)
                ),
            };
            bars.push(MemoryBar {
                label: "Swap (zram)".into(),
                value,
                fraction: ratio(memory.used_swap_mib, memory.total_swap_mib),
                level: Level::Ok,
                note: None,
            });
        }
        if let Some(tmp_mib) = memory.tmpfs_used_mib.filter(|&mib| mib > 0) {
            let tmp_level = if tmp_mib >= 6_144 {
                Level::Critical
            } else if tmp_mib >= 2_048 {
                Level::Warn
            } else {
                Level::Ok
            };
            bars.push(MemoryBar {
                label: "/tmp (RAM)".into(),
                value: format!("{} GB used", gib(tmp_mib)),
                fraction: ratio(tmp_mib, memory.total_ram_mib),
                level: tmp_level,
                note: None,
            });
        }
    }
    for disk in inputs.disks {
        let percent = disk.used_percent();
        bars.push(MemoryBar {
            label: disk.path.clone(),
            value: format!("{} GB free", disk.free_bytes / (1024 * 1024 * 1024)),
            fraction: percent as f64 / 100.0,
            level: level(Metric::DiskPercent, percent as f64),
            note: None,
        });
    }
    bars
}

fn memory_section_height(inputs: &OverviewInputs) -> u16 {
    let bars = memory_bars(inputs);
    let rows: usize = bars
        .iter()
        .map(|item| 2 + usize::from(item.note.is_some()))
        .sum();
    (rows + 1) as u16
}

/// Bottom strip: three history graphs side by side — used VRAM (columns
/// colored by the free-VRAM alert levels), GPU util and CPU, one column per
/// telemetry sample.
fn draw_graphs(frame: &mut Frame, area: Rect, inputs: &OverviewInputs) {
    if area.width < 24 || area.height < GRAPH_STRIP_HEIGHT {
        return;
    }
    let panels = Layout::default()
        .direction(Direction::Horizontal)
        .constraints([
            Constraint::Percentage(34),
            Constraint::Percentage(33),
            Constraint::Percentage(33),
        ])
        .spacing(2)
        .split(area);
    let width = |rect: Rect| rect.width as usize;

    let has_gpu = inputs.gpu.is_some();
    let total = inputs.gpu.map(|gpu| gpu.total_vram_mib).unwrap_or(0);
    // The driver reserves some VRAM, so used + free is less than the total.
    let usable = inputs
        .gpu
        .map_or(0, |gpu| gpu.used_vram_mib + gpu.free_vram_mib);
    let limits = inputs.vram_limits;
    // No GPU reading means no VRAM history to draw, even if samples exist.
    let vram_series = if has_gpu { inputs.vram_history } else { &[] };
    let now = inputs.vram_history.last().copied();
    let note = match (now, inputs.gpu) {
        (Some(now), Some(gpu)) => format!(
            "now {}G{}free {} MiB",
            gib(now),
            glyphs::sep(),
            gpu.free_vram_mib
        ),
        _ => "collecting".to_owned(),
    };
    let vram_color = |value: u64| -> Style {
        match limits.level(usable.saturating_sub(value)) {
            Level::Ok => theme::title(),
            other => other.style(),
        }
    };
    let scale = format!(
        "0{}warn {}G{}crit {}G",
        glyphs::sep(),
        gib(usable.saturating_sub(limits.warn_mib)),
        glyphs::sep(),
        gib(usable.saturating_sub(limits.critical_mib))
    );
    let lines = graph_panel_lines(
        "VRAM 60s",
        &note,
        vram_series,
        total.max(1),
        width(panels[0]),
        vram_color,
        &scale,
    );
    frame.render_widget(Paragraph::new(lines), panels[0]);

    let accent = |_value: u64| theme::title();
    let pct_scale = |w: usize| format!("0{:>w$}", "100%", w = w.saturating_sub(1));
    let util_note = inputs
        .gpu_history
        .last()
        .map(|v| format!("now {v}%"))
        .unwrap_or_else(|| "collecting".to_owned());
    let lines = graph_panel_lines(
        "GPU util 60s",
        &util_note,
        if has_gpu { inputs.gpu_history } else { &[] },
        100,
        width(panels[1]),
        accent,
        &pct_scale(width(panels[1])),
    );
    frame.render_widget(Paragraph::new(lines), panels[1]);

    let cpu_note = inputs
        .cpu_history
        .last()
        .map(|v| format!("now {v}%"))
        .unwrap_or_else(|| "collecting".to_owned());
    let lines = graph_panel_lines(
        "CPU 60s",
        &cpu_note,
        inputs.cpu_history,
        100,
        width(panels[2]),
        accent,
        &pct_scale(width(panels[2])),
    );
    frame.render_widget(Paragraph::new(lines), panels[2]);
}

/// Lines for one history graph panel: section title with the current reading,
/// `GRAPH_ROWS` rows of block columns, and a dim scale row.
fn graph_panel_lines(
    title: &str,
    note: &str,
    series: &[u64],
    max: u64,
    width: usize,
    color: impl Fn(u64) -> Style,
    scale: &str,
) -> Vec<Line<'static>> {
    let mut lines = vec![section(title, Some(note.to_owned()))];
    if series.is_empty() || width == 0 || max == 0 {
        lines.push(Line::styled(
            widgets::clip("collecting history", width),
            theme::dim(),
        ));
        return lines;
    }
    lines.extend(graph_rows(series, max, width, GRAPH_ROWS, color));
    lines.push(Line::styled(widgets::clip(scale, width), theme::dim()));
    lines
}

/// Block-column rows for `series`, normalized to `[0, max]`: one column per
/// sample across `width` columns (the newest `width` samples when the series
/// is longer, nearest-neighbor stretch when shorter), each column `height`
/// rows tall with a half-block cap. `color` styles each column by value.
fn graph_rows(
    series: &[u64],
    max: u64,
    width: usize,
    height: usize,
    color: impl Fn(u64) -> Style,
) -> Vec<Line<'static>> {
    let span = max.max(1);
    let index = |x: usize| -> usize {
        if series.len() > width {
            series.len() - width + x
        } else {
            x * series.len() / width.max(1)
        }
    };
    let mut rows: Vec<Vec<Span<'static>>> =
        (0..height).map(|_| Vec::with_capacity(width)).collect();
    for x in 0..width {
        let value = series[index(x).min(series.len() - 1)];
        let filled = ((value as u128 * (height * 2) as u128) / span as u128) as usize;
        let filled = filled.min(height * 2);
        // Any value above zero shows at least a half block.
        let filled = filled.max(usize::from(value > 0));
        let style = color(value);
        for (r, row) in rows.iter_mut().enumerate() {
            // Cell r covers sub-rows 2*(height-1-r) (lower half) and +1 (upper).
            let lower_sub = 2 * (height - 1 - r);
            let ch = if filled >= lower_sub + 2 {
                glyphs::bar_filled()
            } else if filled == lower_sub + 1 {
                glyphs::graph_half()
            } else {
                " "
            };
            row.push(Span::styled(ch.to_owned(), style));
        }
    }
    rows.into_iter().map(Line::from).collect()
}

fn draw_memory(frame: &mut Frame, area: Rect, inputs: &OverviewInputs) {
    let width = area.width as usize;
    let mut lines = vec![section("Memory and disk", None)];
    for item in memory_bars(inputs) {
        lines.extend(bar(
            &item.label,
            &item.value,
            item.fraction,
            item.level,
            width,
        ));
        if let Some((note, note_level)) = item.note {
            let style = match note_level {
                Level::Ok => theme::dim(),
                other => other.style(),
            };
            lines.push(Line::styled(widgets::clip(&note, width), style));
        }
    }
    let used = lines.len() as u16;
    frame.render_widget(Paragraph::new(lines), area);
    rain_below(frame, area, used, inputs.rain_tick, 0x3E3);
}

const REQUEST_COLUMNS: &[Column] = &[
    Column::left("TIME", 8, 0),
    Column::left("MODEL", 0, 0),
    Column::left("STATUS", 6, 1),
    Column::right("PROMPT", 7, 1),
    Column::right("CACHE", 5, 2),
    Column::right("OUTPUT", 6, 1),
    Column::right("PP/S", 7, 2),
    Column::right("TOK/S", 6, 0),
    Column::right("DRAFT", 5, 3),
    Column::right("DURATION", 8, 2),
];

fn request_row(record: &RequestRecord) -> Vec<Cell> {
    let dash = glyphs::dash();
    let rate = |value: f64, precision: usize| {
        if value > 0.0 {
            format!("{value:.precision$}")
        } else {
            dash.into()
        }
    };
    vec![
        Cell::new(record.time.clone()),
        Cell::new(record.model.clone()),
        if record.ok() {
            Cell::styled("Done", theme::good())
        } else if record.client_left() {
            Cell::styled("Left", theme::dim())
        } else {
            Cell::styled(record.status_code.to_string(), theme::error())
        },
        Cell::new(compact(record.input_tokens)),
        Cell::new(
            crate::activity::prompt_cache_rate([record])
                .map(|rate| format!("{:.0}%", rate * 100.0))
                .unwrap_or_else(|| dash.into()),
        ),
        Cell::new(compact(record.output_tokens)),
        Cell::new(rate(record.prompt_per_second, 0)),
        Cell::new(rate(record.tokens_per_second, 1)),
        Cell::new(
            record
                .draft_accept_percent()
                .map(|percent| format!("{percent}%"))
                .unwrap_or_else(|| dash.into()),
        ),
        Cell::new(format!("{:.1} s", record.duration_ms as f64 / 1000.0)),
    ]
}

fn draw_requests(frame: &mut Frame, area: Rect, inputs: &OverviewInputs) {
    if area.height == 0 {
        return;
    }
    let note = inputs.stats.map(|stats| {
        let sep = glyphs::sep();
        format!(
            "{} total{sep}{} in{sep}{} out",
            stats.total_requests,
            compact(stats.total_input_tokens),
            compact(stats.total_output_tokens)
        )
    });
    let heading = section("Recent requests", note);
    let message = match (inputs.requests, inputs.requests_error) {
        (Some(records), _) if !records.is_empty() => None,
        (_, Some(error)) => Some(Line::styled(
            widgets::clip(error, area.width as usize),
            theme::warning(),
        )),
        (Some(_), None) => Some(Line::styled(
            "No requests since the router started.",
            theme::dim(),
        )),
        (None, None) => Some(Line::styled(
            format!("Reading the router log{}", glyphs::ellipsis()),
            theme::dim(),
        )),
    };
    if let Some(message) = message {
        frame.render_widget(Paragraph::new(vec![heading, message]), area);
        rain_below(frame, area, 2, inputs.rain_tick, 0x7A1);
        return;
    }
    frame.render_widget(Paragraph::new(heading), Rect { height: 1, ..area });
    let rows: Vec<Vec<Cell>> = inputs
        .requests
        .unwrap_or_default()
        .iter()
        .map(request_row)
        .collect();
    widgets::draw_table(
        frame,
        Rect {
            y: area.y + 1,
            height: area.height - 1,
            ..area
        },
        &Table {
            columns: REQUEST_COLUMNS,
            rows: &rows,
            selected: None,
            flex_min: 12,
            flex_max: 28,
        },
    );
    let used = (rows.len() as u16 + 2).min(area.height);
    rain_below(frame, area, used, inputs.rain_tick, 0x7A1);
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use ratatui::{backend::TestBackend, Terminal};

    pub(crate) fn record(model: &str, tps: f64) -> RequestRecord {
        RequestRecord {
            ended_at: 0,
            time: "15:19:19".into(),
            model: model.into(),
            status_code: 200,
            input_tokens: 25_807,
            cache_tokens: 176,
            output_tokens: 5_847,
            prompt_per_second: 1_231.0,
            tokens_per_second: tps,
            draft: Some((101, 152)),
            duration_ms: 89_600,
        }
    }

    pub(crate) fn render(width: u16, height: u16, inputs: &OverviewInputs) -> String {
        let mut terminal = Terminal::new(TestBackend::new(width, height)).unwrap();
        terminal
            .draw(|frame| draw(frame, frame.area(), inputs))
            .unwrap();
        crate::ui::golden::buffer_text(terminal.backend().buffer())
    }

    static NO_RATES: std::sync::OnceLock<std::collections::HashMap<String, f64>> =
        std::sync::OnceLock::new();
    static VRAM_HIST: std::sync::OnceLock<Vec<u64>> = std::sync::OnceLock::new();

    pub(crate) fn inputs<'a>(
        gpu: &'a GpuTelemetry,
        memory: &'a SystemMemoryTelemetry,
        requests: Option<&'a [RequestRecord]>,
    ) -> OverviewInputs<'a> {
        OverviewInputs {
            router: RouterState::Serving("qwen38-flash-next-plat".into()),
            endpoint: ":8080",
            gpu: Some(gpu),
            gpu_history: &[0, 50, 100],
            gpu_processes: &[],
            vram_history: VRAM_HIST
                .get_or_init(|| {
                    (0..60)
                        .map(|i| 9_000 + (i as u64) * 38 + (i as u64 % 5) * 40)
                        .collect()
                })
                .as_slice(),
            vram_limits: VramLimits::default(),
            memory: Some(memory),
            cpu_percent: Some(2.0),
            cpu_history: &[2, 3],
            cpu_threads: 16,
            cpu_temp_c: None,
            cpu_temp_label: None,
            governor: Some("performance"),
            headless: None,
            disks: &[],
            server_read: ServerRead::Rate(0.0),
            requests,
            stats: None,
            requests_error: None,
            engine: None,
            engines: &[],
            slot_holder: None,
            bench_rates: NO_RATES.get_or_init(Default::default),
            unload: None,
            usage: None,
            tick: 0,
            state_age: u64::MAX,
            rain_tick: 0,
        }
    }

    #[test]
    fn graph_rows_maps_columns_and_caps_half_blocks() {
        let rows = graph_rows(&[0, 25, 50, 100], 100, 4, 2, |_| theme::text());
        assert_eq!(rows.len(), 2);
        let text =
            |line: &Line| -> String { line.spans.iter().map(|s| s.content.as_ref()).collect() };
        // Bottom row: 0 empty, 25 half, 50 full, 100 full. Top row: only 100.
        assert_eq!(
            text(&rows[1]),
            format!(
                " {}{}{}",
                glyphs::graph_half(),
                glyphs::bar_filled(),
                glyphs::bar_filled()
            )
        );
        assert_eq!(text(&rows[0]), format!("   {}", glyphs::bar_filled()));
    }

    #[test]
    fn graph_rows_takes_newest_samples_when_narrow() {
        let rows = graph_rows(&[0, 0, 0, 100], 100, 2, 1, |_| theme::text());
        let text: String = rows[0].spans.iter().map(|s| s.content.as_ref()).collect();
        assert_eq!(text, format!(" {}", glyphs::bar_filled()));
    }

    #[test]
    fn graph_panel_shows_collecting_when_empty() {
        let lines = graph_panel_lines(
            "VRAM 60s",
            "collecting",
            &[],
            100,
            20,
            |_| theme::text(),
            "0  100%",
        );
        assert_eq!(lines.len(), 2);
        assert!(lines[1].spans[0].content.contains("collecting"));
    }

    #[test]
    fn graphs_render_pure_ascii_in_ascii_mode() {
        glyphs::with_ascii_mode(true, || {
            let (gpu, memory) = (gpu(), memory());
            let inputs = inputs(&gpu, &memory, None);
            let ov = render(150, 40, &inputs);
            assert!(ov.is_ascii(), "non-ASCII in ASCII mode:\n{ov}");
            assert!(ov.contains("VRAM 60s"), "{ov}");
            assert!(ov.contains('#'), "graph columns missing:\n{ov}");
            let bottom: Vec<&str> = ov.lines().rev().take(6).collect();
            println!(
                "ASCII bottom strip:\n{}",
                bottom.iter().rev().copied().collect::<Vec<_>>().join("\n")
            );
        });
    }

    #[test]
    fn vram_limits_follow_the_resident_profile() {
        // Measured free VRAM with a `-fitt 512` profile loaded: normal.
        let fitted = VramLimits::for_command("serve --moe-cache-fit -fitt 512 --jinja");
        for free in [408, 594, 604] {
            assert_eq!(fitted.level(free), Level::Ok, "{free}");
        }
        assert_eq!(fitted.level(383), Level::Warn);
        assert_eq!(fitted.level(255), Level::Critical);
        // The same reading is what ran out of memory with an on-demand encoder.
        let on_demand = VramLimits::for_command("serve --mmproj-on-demand -fitt 768");
        assert_eq!(on_demand.level(594), Level::Critical);
        assert_eq!(on_demand.level(1023), Level::Warn);
        assert_eq!(on_demand.level(1024), Level::Ok);
        assert_eq!(VramLimits::for_command("serve"), VramLimits::default());
    }

    #[test]
    fn vram_graph_and_tile_agree_when_the_driver_reserves_memory() {
        let gpu = GpuTelemetry {
            used_vram_mib: 11_330,
            free_vram_mib: 594,
            ..gpu()
        };
        let memory = memory();
        let inputs = OverviewInputs {
            vram_history: &[11_330],
            vram_limits: VramLimits::for_command("--mmproj-on-demand"),
            ..inputs(&gpu, &memory, None)
        };
        assert_eq!(vram_tile(&inputs).level, Level::Critical);
        let area = Rect::new(0, 0, 120, GRAPH_STRIP_HEIGHT);
        let mut terminal =
            ratatui::Terminal::new(ratatui::backend::TestBackend::new(120, area.height)).unwrap();
        terminal
            .draw(|frame| draw_graphs(frame, area, &inputs))
            .unwrap();
        let column = &terminal.backend().buffer()[(0, GRAPH_ROWS as u16)];
        assert_eq!(Some(column.fg), Level::Critical.style().fg);
    }

    #[test]
    fn pcie_link_level_ignores_idle_aspm_drop() {
        let gen1_idle = Some((1, 16, 4, 16));
        assert_eq!(pcie_link_level(gen1_idle, 0), Level::Ok);
        assert_eq!(pcie_link_level(gen1_idle, 79), Level::Ok);
        assert_eq!(pcie_link_level(gen1_idle, 80), Level::Warn);
        assert_eq!(pcie_link_level(Some((4, 16, 4, 16)), 100), Level::Ok);
        assert_eq!(pcie_link_level(Some((4, 8, 4, 16)), 90), Level::Warn);
        assert_eq!(pcie_link_level(None, 100), Level::Ok);
    }

    pub(crate) fn gpu() -> GpuTelemetry {
        GpuTelemetry {
            name: "NVIDIA GeForce RTX 4070".into(),
            total_vram_mib: 12_282,
            used_vram_mib: 11_678,
            free_vram_mib: 604,
            gpu_util_percent: 0,
            temperature_c: 33,
            power_watts: 5.0,
            power_limit_watts: Some(165.0),
            pcie: Some((1, 16, 4, 16)),
            ..GpuTelemetry::default()
        }
    }

    pub(crate) fn memory() -> SystemMemoryTelemetry {
        SystemMemoryTelemetry {
            total_ram_mib: 63_488,
            used_ram_mib: 41_369,
            available_ram_mib: 22_119,
            ..SystemMemoryTelemetry::default()
        }
    }

    #[test]
    fn wide_overview_shows_tiles_memory_and_requests() {
        let (gpu, memory) = (gpu(), memory());
        let model = "qwen38-flash-next-plat";
        let records = [record(model, 86.5), record(model, 85.3)];
        let text = render(150, 30, &inputs(&gpu, &memory, Some(&records)));
        for needle in [
            "[● Serving]",
            "qwen38-flash-next-plat · :8080",
            "cache 1 %",
            "25.8k",
            "85.9 tok/s",
            "RTX 4070",
            "11.4 / 12.0 GB",
            "Gen1 x16 of x16",
            "idle, max Gen4",
            "of 165 W limit",
            "16 threads · performance",
            "System RAM",
            "Recent requests",
            "DURATION",
            "66%",
            "89.6 s",
        ] {
            assert!(text.contains(needle), "missing {needle:?}\n{text}");
        }
    }

    #[test]
    fn speed_counts_only_the_resident_model() {
        let (gpu, memory) = (gpu(), memory());
        let records = [
            record("qwen38-flash-next-plat", 80.0),
            record("inkling-2-mini", 120.0),
            record("qwen38-flash-next-plat", 70.0),
        ];
        let tile = speed_tile(&inputs(&gpu, &memory, Some(&records)));
        assert_eq!(tile.value, "75.0 tok/s");
        assert!(tile.detail.contains("last 2"), "{}", tile.detail);
        // Idle: the model that answered last.
        let idle = OverviewInputs {
            router: RouterState::Idle,
            ..inputs(&gpu, &memory, Some(&records[1..]))
        };
        assert_eq!(speed_tile(&idle).value, "120.0 tok/s");
        // A resident model with no requests says so instead of borrowing.
        let fresh = OverviewInputs {
            router: RouterState::Serving("gemma".into()),
            ..inputs(&gpu, &memory, Some(&records))
        };
        assert_eq!(speed_tile(&fresh).detail, "gemma: no requests yet");
    }

    #[test]
    fn narrow_overview_drops_columns_and_tiles_without_overflow() {
        let (gpu, memory) = (gpu(), memory());
        let records = [record("qwen38-flash-next-plat", 86.5)];
        let text = render(60, 18, &inputs(&gpu, &memory, Some(&records)));
        assert!(text.contains("TOK/S"), "{text}");
        assert!(!text.contains("CACHED"), "{text}");
        assert!(text.contains("86.5"), "{text}");
        // Tiny panes do not panic.
        render(20, 3, &inputs(&gpu, &memory, None));
    }

    #[test]
    fn missing_router_log_gpu_and_server_say_so() {
        let (gpu, memory) = (gpu(), memory());
        let inputs = OverviewInputs {
            router: RouterState::Offline,
            gpu: None,
            requests: None,
            server_read: ServerRead::Measuring,
            requests_error: Some("Request log unavailable: llama-swap metrics returned 401"),
            ..inputs(&gpu, &memory, None)
        };
        let text = render(150, 30, &inputs);
        assert!(text.contains("[✕ Offline]"), "{text}");
        assert!(text.contains("router not answering"), "{text}");
        assert!(text.contains("returned 401"), "{text}");
        // Blank tiles give their room back while the router is down; the
        // ones with a reading stay.
        assert!(!text.contains("not reported"), "{text}");
        assert!(!text.contains("measuring…"), "{text}");
        assert!(text.contains("16 threads"), "{text}");

        // Up but refusing the key reads differently, with the fix.
        let rejected = OverviewInputs {
            router: RouterState::Rejected,
            ..inputs
        };
        let text = render(150, 30, &rejected);
        assert!(text.contains("[✕ Key rejected]"), "{text}");
        assert!(text.contains("LLAMA_SWAP_API_KEY"), "{text}");
    }

    #[test]
    fn pcie_below_full_speed_is_critical_only_while_the_gpu_works() {
        let (mut gpu, memory) = (gpu(), memory());
        let pcie = |gpu: &GpuTelemetry| {
            tiles(&inputs(gpu, &memory, None))
                .into_iter()
                .find(|tile| tile.title == "PCIe")
                .unwrap()
        };
        assert_eq!(pcie(&gpu).level, Level::Ok);
        gpu.gpu_util_percent = 90;
        let busy = pcie(&gpu);
        assert_eq!(busy.level, Level::Critical);
        assert!(busy.detail.contains("check ASPM"), "{}", busy.detail);
    }

    #[test]
    fn the_hero_status_line_keeps_its_ellipsis_beside_the_spinner() {
        let (gpu, memory) = (gpu(), memory());
        let inputs = OverviewInputs {
            router: RouterState::Loading(
                "a-very-long-model-name-that-will-not-fit-anywhere-near".into(),
            ),
            endpoint: "http://yeti-cachy.llama-alnair.ts.net:8080",
            ..inputs(&gpu, &memory, None)
        };
        let text = render(80, 30, &inputs);
        let line = text.lines().nth(2).unwrap();
        assert!(line.ends_with('…'), "{line:?}");
    }

    #[test]
    fn hero_engines_line_styles_warnings_and_truncates_narrow() {
        let (gpu, memory) = (gpu(), memory());
        let engines = [
            OverviewEngine {
                name: "llama.cpp".into(),
                build: "b13148".into(),
                behind: Some(0),
                unchecked: false,
                quality: EngineQuality::default(),
            },
            OverviewEngine {
                name: "strata-q4".into(),
                build: "0.1.74".into(),
                behind: None,
                unchecked: true,
                quality: EngineQuality {
                    total: 1,
                    unmeasured: 1,
                    stale: 0,
                    regressed: 0,
                },
            },
            OverviewEngine {
                name: "polystrata-lean".into(),
                build: "fd9486a".into(),
                behind: Some(246),
                unchecked: false,
                quality: EngineQuality::default(),
            },
        ];
        let inputs = OverviewInputs {
            engines: &engines,
            ..inputs(&gpu, &memory, None)
        };

        let mut terminal = Terminal::new(TestBackend::new(100, 30)).unwrap();
        terminal
            .draw(|frame| draw(frame, frame.area(), &inputs))
            .unwrap();
        let buffer = terminal.backend().buffer();
        let text = crate::ui::golden::buffer_text(buffer);
        let engine_row = text.lines().nth(3).unwrap();
        assert_eq!(
            engine_row,
            " llama.cpp b13148 · strata-q4 0.1.74 no-kld · polystrata-lean +246"
        );
        // Healthy engine uses dim, flagged entries use warning (amber).
        assert_eq!(buffer[(1, 3)].fg, theme::DIM);
        let strata_col = engine_row.find("strata-q4").unwrap() as u16;
        assert_eq!(buffer[(strata_col, 3)].fg, theme::AMBER);
        let poly_col = engine_row.find("polystrata-lean").unwrap() as u16;
        assert_eq!(buffer[(poly_col, 3)].fg, theme::AMBER);

        // Narrow render truncates cleanly and tiny panes do not panic.
        let narrow = render(60, 18, &inputs);
        let narrow_row = narrow.lines().nth(1).unwrap();
        assert!(narrow_row.ends_with('…'), "{narrow_row:?}");
        assert!(narrow_row.width() <= 59, "{narrow_row:?}");
        render(20, 3, &inputs);

        // Empty engines omit the extra row so the rule stays on row 3.
        let empty = render(100, 30, &self::inputs(&gpu, &memory, None));
        assert!(empty.lines().nth(3).unwrap().starts_with(" ───"));
    }

    #[test]
    fn mixed_quality_badge_keeps_every_state_visible() {
        let badge = EngineQuality {
            total: 3,
            unmeasured: 1,
            stale: 1,
            regressed: 1,
        }
        .badge()
        .unwrap();
        assert!(badge.contains("1/3 kld regressed"), "{badge}");
        assert!(badge.contains("1/3 kld stale"), "{badge}");
        assert!(badge.contains("1/3 no-kld"), "{badge}");
    }

    #[test]
    fn strata_prefill_cpu_temp_headless_and_inference_ram_math_render() {
        let gpu = gpu();
        let memory = SystemMemoryTelemetry {
            total_ram_mib: 63_078,
            available_ram_mib: 7_475,
            used_ram_mib: 55_603,
            total_swap_mib: 20_480,
            free_swap_mib: 13_800,
            used_swap_mib: 6_680,
            model_anon_mib: 34_201,
            zram_data_mib: Some(6_656),
            zram_ram_mib: Some(4_198),
            tmpfs_used_mib: Some(3_788),
        };
        let live = EngineLive {
            state: "reading".into(),
            prefill_tok_s: Some(1840.0),
            prompt_read: Some(12_400),
            live_prompt_tokens: Some(32_000),
            expert_slots: Some(142),
            expert_total: Some(256),
            expert_cache_mib: Some(6_400),
            pcie_rx_mb: Some(920.0),
            ..EngineLive::default()
        };
        let inputs = OverviewInputs {
            cpu_temp_c: Some(56.0),
            cpu_temp_label: Some("Package id 0"),
            headless: Some(true),
            engine: Some(&live),
            ..inputs(&gpu, &memory, None)
        };
        assert!(vram_tile(&inputs).detail.contains("6.2G cache"));
        let text = render(150, 36, &inputs);
        for needle in [
            "RTX 4070 · headless",
            "reading 12.4k/32.0k (1840 pp/s)",
            "Prefill",
            "1840 tok/s",
            "142/256 exp",
            "6.2G cache",
            "to GPU 920 MB/s",
            "CPU temp",
            "56 °C",
            "Package id 0",
            "7.3G avail + 33.4G model = 40.7G free",
            "6.5G in 4.1G RAM",
            "/tmp (RAM)",
            "3.7 GB used",
        ] {
            assert!(text.contains(needle), "missing {needle:?}\n{text}");
        }
    }
}
