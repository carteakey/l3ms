#!/usr/bin/env python3
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ABA = ROOT / "aba"
NAMES = ("control24-a", "candidate26", "control24-b")
rows = {}
probes = {}
for name in NAMES:
    rows[name] = json.loads((ABA / name / "summary.json").read_text())
    probes[name] = [json.loads(line) for line in (ABA / name / "probes.jsonl").read_text().splitlines() if line]

a, c, b = (rows[name] for name in NAMES)
control_steady = statistics.mean((a["steady_mean"], b["steady_mean"]))
control_drift_steady = abs(a["steady_mean"] - b["steady_mean"]) / control_steady * 100
candidate_delta_steady = (c["steady_mean"] / control_steady - 1) * 100
beats_both = c["steady_mean"] > a["steady_mean"] and c["steady_mean"] > b["steady_mean"]

warm = {}
for name in NAMES:
    selected = [row for row in probes[name] if row["label"] in ("steady4", "steady5")]
    warm[name] = {
        "mean_tps": statistics.mean(row["predicted_per_second"] for row in selected),
        "samples_tps": [row["predicted_per_second"] for row in selected],
        "read_bytes": [row["read_bytes"] for row in selected],
    }
warm_control = statistics.mean((warm["control24-a"]["mean_tps"], warm["control24-b"]["mean_tps"]))
warm_drift = abs(warm["control24-a"]["mean_tps"] - warm["control24-b"]["mean_tps"]) / warm_control * 100
warm_delta = (warm["candidate26"]["mean_tps"] / warm_control - 1) * 100
warm_beats_both = all(warm["candidate26"]["mean_tps"] > warm[name]["mean_tps"] for name in ("control24-a", "control24-b"))
warm_near_zero = all(max(value["read_bytes"]) <= 8 * 1024 * 1024 for value in warm.values())

metrics = {}
for key in ("pp512_med", "pp2048_med", "pp4096_med"):
    control = statistics.mean((a[key], b[key]))
    drift = abs(a[key] - b[key]) / control * 100 if control else float("inf")
    delta = (c[key] / control - 1) * 100 if control else None
    metrics[key] = {
        "control_a": a[key], "candidate": c[key], "control_b": b[key],
        "control_mean": control, "control_drift_pct": drift,
        "candidate_delta_pct": delta,
        "candidate_regression_over_3pct": delta is not None and delta < -3,
    }

parity = {}
for label in ("pp512", "pp2048", "pp4096"):
    key = label + "_med"
    token_key = label
    counts = {name: rows[name]["pp_tokens"][token_key] for name in NAMES}
    parity[label] = {"token_counts": counts, "identical": len({json.dumps(v) for v in counts.values()}) == 1}
steady_counts = {name: rows[name]["steady_tokens"] for name in NAMES}
parity["steady"] = {"predicted_token_counts": steady_counts, "identical": len({json.dumps(v) for v in steady_counts.values()}) == 1}

control_reads = (a["post_load_read_bytes"], b["post_load_read_bytes"])
read_spread = abs(control_reads[0] - control_reads[1])
read_mean = statistics.mean(control_reads)
control_read_drift_pct = read_spread / read_mean * 100 if read_mean else 0

checks = {
    "all_smoke_exact": all(rows[name]["exact"] == "6/6" for name in NAMES),
    "token_parity": all(value["identical"] for value in parity.values()),
    "steady_control_drift_under_5pct": control_drift_steady < 5,
    "pp_control_drift_under_5pct": all(value["control_drift_pct"] < 5 for value in metrics.values()),
    "candidate_beats_both_steady_controls": beats_both,
    "candidate_steady_gain_over_3pct": candidate_delta_steady > 3,
    "warm_probes_near_zero_reads": warm_near_zero,
    "warm_control_drift_under_5pct": warm_drift < 5,
    "candidate_beats_both_warm_controls": warm_beats_both,
    "candidate_warm_gain_over_3pct": warm_delta > 3,
    "no_pp_regression_over_3pct": not any(value["candidate_regression_over_3pct"] for value in metrics.values()),
    "candidate_ram_floor_6144": c["ram_floor_6144_pass"],
    "all_swap_zero": all(str(rows[name]["swap_peak"]) == "0" for name in NAMES),
    "control_read_drift_under_20pct": control_read_drift_pct < 20,
}
verdict = "PASS_TO_EXTENDED_GATES" if all(checks.values()) else "NO_PROMOTION"
result = {
    "verdict": verdict,
    "checks": checks,
    "steady": {
        "control_a": a["steady_mean"], "candidate": c["steady_mean"], "control_b": b["steady_mean"],
        "control_mean": control_steady, "control_drift_pct": control_drift_steady,
        "candidate_delta_pct": candidate_delta_steady, "beats_both": beats_both,
        "control_samples": {"a": a["steady_tg"], "b": b["steady_tg"]},
        "candidate_samples": c["steady_tg"],
    },
    "warm_steady": {
        "arms": warm, "control_mean": warm_control, "control_drift_pct": warm_drift,
        "candidate_delta_pct": warm_delta, "beats_both": warm_beats_both,
        "near_zero_threshold_bytes": 8 * 1024 * 1024,
    },
    "prefill": metrics,
    "parity": parity,
    "resources": {
        name: {
            "startup_s": rows[name]["startup_s"], "avail_start_mib": rows[name]["avail_start_mib"],
            "min_ram_mib": rows[name]["min_ram_mib"], "peak_vram_mib": rows[name]["peak_vram_mib"],
            "swap_peak": rows[name]["swap_peak"], "post_load_read_bytes": rows[name]["post_load_read_bytes"],
        } for name in NAMES
    },
    "control_read_drift_pct": control_read_drift_pct,
    "notes": [
        "Pin count intentionally changes expert residency; candidate read volume is part of the end-to-end mechanism, not an isolated kernel comparison.",
        "PASS_TO_EXTENDED_GATES is not a serving promotion. A dedicated six-probe warm repeat, long-context retrieval, and teacher-forced KLD remain required.",
    ],
}
(ROOT / "analysis.json").write_text(json.dumps(result, indent=2) + "\n")

lines = ["# 24 → 26 → 24 A/B/A analysis", "", f"Verdict: **{verdict}**", "", "## Checks", ""]
lines += [f"- {'PASS' if value else 'FAIL'}: {key}" for key, value in checks.items()]
lines += ["", "## Steady decode", "", f"- Control A / candidate / control B: {a['steady_mean']:.2f} / {c['steady_mean']:.2f} / {b['steady_mean']:.2f} t/s", f"- Control mean: {control_steady:.2f} t/s; drift: {control_drift_steady:.2f}%", f"- Candidate delta: {candidate_delta_steady:+.2f}%", f"- Warm last-two control mean: {warm_control:.2f} t/s; drift: {warm_drift:.2f}%; candidate delta: {warm_delta:+.2f}%", f"- Warm read bytes: { {name: warm[name]['read_bytes'] for name in NAMES} }", "", "## Prefill", "", "| Metric | Control A | Candidate | Control B | Drift | Candidate delta |", "|---|---:|---:|---:|---:|---:|"]
for key, value in metrics.items():
    lines.append(f"| {key} | {value['control_a']:.2f} | {value['candidate']:.2f} | {value['control_b']:.2f} | {value['control_drift_pct']:.2f}% | {value['candidate_delta_pct']:+.2f}% |")
lines += ["", "## Resources", "", "| Arm | Min RAM MiB | Peak VRAM MiB | Post-load read bytes | Swap peak |", "|---|---:|---:|---:|---:|"]
for name in NAMES:
    r = result["resources"][name]
    lines.append(f"| {name} | {r['min_ram_mib']} | {r['peak_vram_mib']} | {r['post_load_read_bytes']} | {r['swap_peak']} |")
(ROOT / "analysis.md").write_text("\n".join(lines) + "\n")
print(json.dumps(result, indent=2))
