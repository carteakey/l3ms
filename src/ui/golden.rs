//! Golden render tests and the style lint: the guard rails that keep the
//! visual language from drifting.
//!
//! Each golden is the plain text of a render at a fixed size, checked in
//! under `tests/golden/`. A change to how anything looks shows up as a diff
//! there, so restyling is a decision you see in review rather than drift.
//! Regenerate after an intended change with:
//!
//! ```text
//! UPDATE_GOLDEN=1 cargo test -j 4 golden
//! ```
//!
//! Goldens hold text only; colour comes from `theme` and is held to its own
//! contrast tests, and the lint below keeps colour choices inside `theme`.

use ratatui::buffer::Buffer;

/// The buffer as text, one line per row, trailing spaces trimmed.
pub(crate) fn buffer_text(buffer: &Buffer) -> String {
    let area = buffer.area;
    (0..area.height)
        .map(|y| {
            let row: String = (0..area.width)
                .map(|x| buffer[(area.x + x, area.y + y)].symbol())
                .collect();
            format!("{}\n", row.trim_end())
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use std::{fs, path::PathBuf};

    use ratatui::{backend::TestBackend, layout::Rect, text::Line, widgets::Paragraph, Terminal};

    use super::buffer_text;
    use crate::activity::RequestStats;
    use crate::telemetry::DiskFree;
    use crate::theme::{self, Level};
    use crate::ui::chat::{self, ChatConnection, ChatEditFocus, ChatTurn, ChatViewData};
    use crate::ui::jobs::{self, JobTableRow, JobsViewData};
    use crate::ui::model_view::{self, BenchRow, ModelViewData};
    use crate::ui::overview::{
        self, tests as fixtures, OverviewEngine, OverviewInputs, RouterState,
    };
    use crate::ui::widgets::{self, Cell, Column, Gauge, Table, Tile};

    fn golden_dir() -> PathBuf {
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/golden")
    }

    /// Compare `text` to `tests/golden/<name>.txt`, or write it when
    /// `UPDATE_GOLDEN=1`.
    fn check(name: &str, text: &str) {
        let path = golden_dir().join(format!("{name}.txt"));
        if std::env::var_os("UPDATE_GOLDEN").is_some() {
            fs::create_dir_all(golden_dir()).unwrap();
            fs::write(&path, text).unwrap();
            return;
        }
        let expected = fs::read_to_string(&path).unwrap_or_else(|_| {
            panic!(
                "missing golden {}; run UPDATE_GOLDEN=1 cargo test golden",
                path.display()
            )
        });
        if expected != text {
            let first = expected
                .lines()
                .zip(text.lines())
                .position(|(a, b)| a != b)
                .unwrap_or(expected.lines().count().min(text.lines().count()));
            panic!(
                "{name} render changed at line {}.\nexpected: {:?}\n  actual: {:?}\n\nfull render:\n{text}\nIf this change is intended, run UPDATE_GOLDEN=1 cargo test golden.",
                first + 1,
                expected.lines().nth(first).unwrap_or(""),
                text.lines().nth(first).unwrap_or(""),
            );
        }
    }

    fn render(width: u16, height: u16, draw: impl FnOnce(&mut ratatui::Frame)) -> String {
        let mut terminal = Terminal::new(TestBackend::new(width, height)).unwrap();
        terminal.draw(draw).unwrap();
        buffer_text(terminal.backend().buffer())
    }

    #[test]
    fn golden_usage() {
        use crate::ui::usage::{self, UsageViewData};
        let report = crate::usage::tests::report();
        let data = UsageViewData {
            report: Some(&report),
            range: crate::usage::UsageRange::Week,
            error: None,
        };
        for (width, height) in [(150, 40), (60, 18)] {
            let draw = || {
                render(width, height, |frame| {
                    usage::draw(frame, frame.area(), &data)
                })
            };
            check(&format!("usage-{width}x{height}"), &draw());
            let ascii = crate::ui::glyphs::with_ascii_mode(true, draw);
            assert!(ascii.is_ascii(), "{ascii}");
        }
        let empty = UsageViewData {
            report: None,
            error: Some("cannot reach llama-swap"),
            ..data
        };
        let text = render(60, 18, |frame| usage::draw(frame, frame.area(), &empty));
        assert!(text.contains("cannot reach llama-swap"), "{text}");
    }

    #[test]
    fn golden_overview() {
        let usage = crate::usage::tests::report();
        let rates = [("qwen38-flash-next-plat".to_owned(), 90.0)].into();
        let (gpu, memory) = (fixtures::gpu(), fixtures::memory());
        let records = [
            fixtures::record("qwen38-flash-next-plat", 86.5),
            fixtures::record("qwen38-flash-next-plat", 85.3),
            fixtures::record("inkling-2-mini", 109.6),
        ];
        let disks = [DiskFree {
            path: "/mnt/dev".into(),
            free_bytes: 21 * 1024 * 1024 * 1024,
            total_bytes: 500 * 1024 * 1024 * 1024,
        }];
        let stats = RequestStats {
            total_requests: 20,
            total_input_tokens: 26_724,
            total_output_tokens: 1_820,
            ..RequestStats::default()
        };
        let engines = [
            OverviewEngine {
                name: "llama.cpp".into(),
                build: "b13148".into(),
                behind: Some(0),
                unchecked: false,
                quality: overview::EngineQuality::default(),
            },
            OverviewEngine {
                name: "strata-q4".into(),
                build: "0.1.74".into(),
                behind: None,
                unchecked: true,
                quality: overview::EngineQuality {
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
                quality: overview::EngineQuality::default(),
            },
        ];
        let inputs = OverviewInputs {
            disks: &disks,
            stats: Some(&stats),
            engines: &engines,
            slot_holder: Some("nightly-bench"),
            unload: Some("unloads in 8m".into()),
            bench_rates: &rates,
            usage: Some(&usage),
            ..fixtures::inputs(&gpu, &memory, Some(&records))
        };
        for (width, height) in [(150, 40), (90, 30), (60, 18)] {
            check(
                &format!("overview-{width}x{height}"),
                &render(width, height, |frame| {
                    overview::draw(frame, frame.area(), &inputs)
                }),
            );
        }
        let text = render(150, 40, |frame| {
            overview::draw(frame, frame.area(), &inputs)
        });
        assert!(
            text.contains("GPU slot: nightly-bench · unloads in 8m"),
            "{text}"
        );
        let offline = OverviewInputs {
            router: RouterState::Offline,
            gpu: None,
            requests: None,
            requests_error: Some("Request log unavailable: llama-swap metrics returned 401"),
            ..fixtures::inputs(&gpu, &memory, None)
        };
        check(
            "overview-offline-120x30",
            &render(120, 30, |frame| {
                overview::draw(frame, frame.area(), &offline)
            }),
        );
    }

    #[test]
    fn golden_model_view() {
        let bench = [
            BenchRow {
                date: "2026-11-28".into(),
                tg: Some(76.5),
                pp: Some(1784.0),
                build: "e9d3a1f".into(),
                setup: "mtp · ctx 131072 · kv q8_0/q4_0".into(),
            },
            BenchRow {
                date: "2026-11-09".into(),
                tg: Some(61.2),
                pp: None,
                build: String::new(),
                setup: "ctx 65536".into(),
            },
        ];
        let data = ModelViewData {
            id: "qwen38-flash-next-plat",
            lane_style: theme::lane_language(),
            state: Some("loaded"),
            routed: true,
            title: Some("Qwen3.8 Flash Next (Strata · 76 t/s)"),
            description: Some("UD-IQ2_XS + Q8_0 PLE on NVMe, 128k KV, MTP."),
            facts: vec![
                ("server", "polystrata-lean".into()),
                (
                    "build",
                    "v0.2.20-poly.6+60 fd9486a · 2026-11-28 · upstream +246 (fetched today)".into(),
                ),
                (
                    "model",
                    "Qwen3.8-Flash-Next-UD-IQ2_XS.gguf · 46.1 GB".into(),
                ),
                (
                    "config",
                    "polystrata-lean/strata-ud-iq2_xs-ple_q8.json".into(),
                ),
                ("fit", "3.6× VRAM · 33.2 GB streams from RAM/NVMe".into()),
                ("idle", "never unloads".into()),
                ("tasks", "chat".into()),
                (
                    "quality",
                    "top-1 94.3% vs llama.cpp f16, same GGUF · floor 99.7% · 2026-12-09".into(),
                ),
            ],
            bench: &bench,
            focused: true,
            tick: 0,
        };
        for (width, height) in [(110, 30), (60, 18)] {
            check(
                &format!("model-view-{width}x{height}"),
                &render(width, height, |frame| {
                    model_view::draw(frame, frame.area(), &data)
                }),
            );
        }
    }

    #[test]
    fn golden_chat() {
        let turns = [
            ChatTurn {
                role: "user",
                content: "How fast is qwen38-flash-next-plat on the 4070?",
            },
            ChatTurn {
                role: "assistant",
                content: "Steady decode averages 76.5 tok/s with MTP depth 4 and 128k KV.",
            },
        ];
        let data = ChatViewData {
            connection: ChatConnection::Connected,
            endpoint: "http://127.0.0.1:8080/v1",
            endpoint_changed: false,
            selected_model: Some("qwen38-flash-next-plat"),
            system_prompt: "",
            temperature: 0.7,
            max_tokens: 2048,
            thinking: true,
            turns: &turns,
            streaming: "Measuring prefill throughput now…",
            input: "compare with qwen4",
            pending: true,
            edit_focus: ChatEditFocus::Message,
            scroll_from_bottom: 0,
            tick: 0,
            live_tok_s: Some(76.5),
            context_used: Some(31_200),
            context_limit: Some(131_072),
        };
        for (width, height) in [(120, 30), (60, 18)] {
            check(
                &format!("chat-{width}x{height}"),
                &render(width, height, |frame| {
                    chat::draw(frame, frame.area(), &data)
                }),
            );
        }
    }

    #[test]
    fn golden_jobs() {
        let jobs = [
            JobTableRow {
                id: 14,
                kind: "bench",
                name: "qwen38-flash-next-plat",
                status: "running",
                status_dot: "●",
                status_style: theme::warning(),
                started: "14:52:10",
                elapsed: "1m 12s",
                exit: "–",
            },
            JobTableRow {
                id: 13,
                kind: "reload",
                name: "llama-swap",
                status: "done",
                status_dot: "✓",
                status_style: theme::title(),
                started: "14:48:03",
                elapsed: "3s",
                exit: "0",
            },
            JobTableRow {
                id: 12,
                kind: "download",
                name: "flux-dev",
                status: "failed",
                status_dot: "✗",
                status_style: theme::error(),
                started: "14:30:00",
                elapsed: "45s",
                exit: "1",
            },
        ];
        let activity = std::collections::VecDeque::from([
            "14:48:03 Router reloaded · qwen38-flash-next-plat loaded".to_owned(),
            "14:52:10 Started bench-models/bench-strata-tuning-ab.sh".to_owned(),
        ]);
        let data = JobsViewData {
            jobs: &jobs,
            running: 1,
            selected: Some(0),
            activity: &activity,
            activity_title: "Activity",
            errors_only: false,
            headless: None,
            timers: &[],
        };
        check(
            "jobs-120x30",
            &render(120, 30, |frame| jobs::draw(frame, frame.area(), &data)),
        );
        let timers = [
            crate::telemetry::HostTimer {
                name: "l3ms-engine-check.timer".into(),
                active: Some(true),
            },
            crate::telemetry::HostTimer {
                name: "desktop-back.timer".into(),
                active: Some(false),
            },
        ];
        let timer_data = JobsViewData {
            jobs: &jobs,
            running: 1,
            selected: Some(0),
            activity: &activity,
            activity_title: "Activity",
            errors_only: false,
            headless: Some(false),
            timers: &timers,
        };
        let text = render(150, 30, |frame| {
            jobs::draw(frame, frame.area(), &timer_data)
        });
        assert!(text.contains("desktop"), "{text}");
        assert!(text.contains("l3ms-engine-check active"), "{text}");
        assert!(text.contains("desktop-back inactive"), "{text}");
    }

    /// Every widget once: the rendered reference for the design language.
    #[test]
    fn golden_widgets_gallery() {
        let text = render(100, 34, |frame| {
            let full = frame.area();
            let lines = vec![
                widgets::state_strip(
                    "Router",
                    &["Idle", "Loading", "Serving", "Offline"],
                    2,
                    Level::Ok,
                    "model · :8080",
                    100,
                ),
                widgets::rule(100),
                widgets::section("Section title", Some("dim note".into())),
                widgets::fact("server", "polystrata-lean"),
                widgets::fact("idle", "never unloads"),
                widgets::meter(0.6, 40, Level::Ok),
                widgets::meter(0.98, 40, Level::Warn),
                widgets::spark(&[10, 30, 50, 70, 90, 70, 50], 100, 40, Level::Ok),
                widgets::spark(&[40], 100, 40, Level::Ok),
            ];
            let mut lines = lines;
            lines.extend(widgets::bar(
                "System RAM",
                "40.4 / 62.0 GB",
                0.65,
                Level::Ok,
                40,
            ));
            lines.extend(widgets::bar(
                "/home",
                "15 GB free",
                0.96,
                Level::Critical,
                40,
            ));
            let mut hints =
                widgets::key_hints(&[("j/k", "move"), ("Enter", "open"), ("s", "stop")]);
            hints.spans.push(ratatui::text::Span::raw("   "));
            hints.spans.push(widgets::armed("D"));
            lines.push(hints);
            frame.render_widget(Paragraph::new(lines), Rect::new(0, 0, full.width, 15));
            widgets::draw_tiles(
                frame,
                Rect::new(0, 15, full.width, widgets::TILE_HEIGHT),
                &[
                    Tile {
                        title: "Meter",
                        value: "11.0 / 12.0 GB".into(),
                        detail: "610 MiB free".into(),
                        level: Level::Ok,
                        gauge: Gauge::Meter(0.92),
                    },
                    Tile {
                        title: "Spark",
                        value: "42 %".into(),
                        detail: "RTX 4070".into(),
                        level: Level::Ok,
                        gauge: Gauge::Spark(vec![0, 20, 40, 60, 80, 100], 100),
                    },
                    Tile {
                        title: "Warning",
                        value: "84 °C".into(),
                        detail: "over the warn line".into(),
                        level: Level::Warn,
                        gauge: Gauge::Meter(0.84),
                    },
                    Tile::missing("Missing", "not reported"),
                ],
            );
            let columns = [
                Column::left("ID", 4, 0),
                Column::left("NAME", 0, 0),
                Column::left("STATUS", 9, 0),
                Column::right("ELAPSED", 8, 1),
            ];
            let rows = vec![
                vec![
                    Cell::new("12"),
                    Cell::new("bench · qwen38"),
                    Cell::styled("running", theme::warning()),
                    Cell::new("2m 10s"),
                ],
                vec![
                    Cell::new("11"),
                    Cell::new("reload router"),
                    Cell::styled("done", theme::good()),
                    Cell::new("4s"),
                ],
                vec![
                    Cell::new("10"),
                    Cell::new("download · flux"),
                    Cell::styled("failed", theme::error()),
                    Cell::new("1m 2s"),
                ],
            ];
            frame.render_widget(Paragraph::new(Line::from("")), Rect::new(0, 20, 1, 1));
            widgets::draw_table(
                frame,
                Rect::new(0, 21, 60, 5),
                &Table {
                    columns: &columns,
                    rows: &rows,
                    selected: Some(1),
                    flex_min: 10,
                    flex_max: 30,
                },
            );
            widgets::draw_text_section(
                frame,
                Rect::new(0, 27, 60, 4),
                "Text section",
                "Prose panels use a section title and wrapped text,\nnot a bordered box.",
                theme::text(),
            );
            widgets::draw_rain(
                frame,
                Rect::new(64, 21, 36, 12),
                9,
                1,
                crate::ui::brand::Rain::Full,
            );
        });
        check("widgets-gallery", &text);
    }

    /// Colour decisions live in `theme.rs`. Everything else picks a theme
    /// style or a `Level`, so a palette change is one file and views cannot
    /// invent a colour of their own.
    #[test]
    fn colours_are_only_chosen_in_the_theme() {
        let src = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("src");
        let mut offenders = Vec::new();
        let mut stack = vec![src.clone()];
        while let Some(dir) = stack.pop() {
            for entry in fs::read_dir(&dir).unwrap() {
                let path = entry.unwrap().path();
                if path.is_dir() {
                    stack.push(path);
                    continue;
                }
                if path.extension().is_none_or(|ext| ext != "rs")
                    || path.ends_with("theme.rs")
                    || path.ends_with("golden.rs")
                {
                    continue;
                }
                let text = fs::read_to_string(&path).unwrap();
                for (number, line) in text.lines().enumerate() {
                    if [
                        "Color::",
                        ".fg(",
                        ".bg(",
                        ".yellow()",
                        ".red()",
                        ".green()",
                        ".cyan()",
                        ".blue()",
                        ".magenta()",
                        ".white()",
                        ".black()",
                        ".gray()",
                        ".dark_gray()",
                    ]
                    .iter()
                    .any(|needle| line.contains(needle))
                    {
                        offenders.push(format!(
                            "{}:{}: {}",
                            path.strip_prefix(&src).unwrap().display(),
                            number + 1,
                            line.trim()
                        ));
                    }
                }
            }
        }
        assert!(
            offenders.is_empty(),
            "pick a theme style instead of a raw colour:\n{}",
            offenders.join("\n")
        );
    }

    #[test]
    fn ascii_mode_renders_pure_seven_bit_ascii() {
        use crate::theme::{self, ColorMode};
        use crate::ui::glyphs;

        glyphs::with_ascii_mode(true, || {
            theme::with_color_mode(ColorMode::Ansi16, || {
                let (gpu, memory) = (overview::tests::gpu(), overview::tests::memory());
                let records = [overview::tests::record("qwen38-flash-next-plat", 86.5)];
                let disks = [crate::telemetry::DiskFree {
                    path: "/mnt/dev".into(),
                    free_bytes: 21 * 1024 * 1024 * 1024,
                    total_bytes: 500 * 1024 * 1024 * 1024,
                }];
                let engines = [
                    overview::OverviewEngine {
                        name: "llama.cpp".into(),
                        build: "b13148".into(),
                        behind: None,
                        unchecked: false,
                        quality: overview::EngineQuality::default(),
                    },
                    overview::OverviewEngine {
                        name: "strata-q4".into(),
                        build: "0.1.74".into(),
                        behind: None,
                        unchecked: true,
                        quality: overview::EngineQuality {
                            total: 1,
                            unmeasured: 1,
                            stale: 0,
                            regressed: 0,
                        },
                    },
                ];
                let inputs = overview::OverviewInputs {
                    disks: &disks,
                    engines: &engines,
                    ..overview::tests::inputs(&gpu, &memory, Some(&records))
                };
                let ov = render(120, 32, |frame| {
                    overview::draw(frame, frame.area(), &inputs)
                });
                let non_ascii: Vec<char> = ov.chars().filter(|c| !c.is_ascii()).collect();
                assert!(
                    non_ascii.is_empty(),
                    "Overview ASCII mode emitted non-ASCII chars {non_ascii:?}:\n{ov}"
                );
                assert!(!ov.contains("__"), "no wordmark in ASCII mode: {ov}");
                assert!(ov.contains("[* Serving]"), "{ov}");
                assert!(ov.contains("+ Speed -"), "{ov}");
                assert!(ov.contains("33 C"), "{ov}");

                let tb = render(120, 1, |frame| {
                    let line = crate::ui::toolbar::toolbar_line(
                        &["Overview", "Models", "Chat", "Jobs"],
                        Some(0),
                        Some("Bench"),
                        120,
                    );
                    frame.render_widget(ratatui::widgets::Paragraph::new(line), frame.area());
                });
                assert!(tb.is_ascii(), "Toolbar emitted non-ASCII: {tb:?}");

                let sb_inputs = crate::ui::statusbar::StatusInputs {
                    resident_model: Some("qwen38-flash-next-plat".into()),
                    live_tok_s: Some(85.0),
                    vram_mib: Some((11_500, 12_288)),
                    ram_mib: Some((47_000, 61_440)),
                    cpu_percent: Some(12.0),
                    cpu_temp_c: Some(56.0),
                    governor: Some("performance".into()),
                    headless: Some(true),
                    fullest_disk: Some(("/mnt/dev".into(), 91)),
                    error_count: 1,
                    endpoint: ":8080".into(),
                };
                let sb = render(120, 1, |frame| {
                    let line = crate::ui::statusbar::status_line(&sb_inputs, 120);
                    frame.render_widget(ratatui::widgets::Paragraph::new(line), frame.area());
                });
                assert!(sb.is_ascii(), "Statusbar emitted non-ASCII: {sb:?}");

                let ops = render(100, 24, |frame| {
                    jobs::draw_ops_modal(frame, frame.area(), 0, Some(true), false);
                });
                assert!(ops.is_ascii(), "Ops modal emitted non-ASCII: {ops:?}");
                assert!(ops.contains("Run ops job (headless)"), "{ops}");
            });
        });
    }
}
