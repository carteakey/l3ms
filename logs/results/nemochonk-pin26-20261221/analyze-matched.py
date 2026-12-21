#!/usr/bin/env python3
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WARM = ROOT / "matched"
NAMES = ("matched24-a", "matched26", "matched24-b")
rows = {}
probes = {}
for name in NAMES:
    rows[name] = json.loads((WARM / name / "summary.json").read_text())
    probes[name] = [json.loads(line) for line in (WARM / name / "probes.jsonl").read_text().splitlines() if line]
    probes[name] = [row for row in probes[name] if row["phase"] == "measured"]

a, c, b = (rows[name] for name in NAMES)
control_mean = statistics.mean((a["measured_mean_tps"], b["measured_mean_tps"]))
control_drift = abs(a["measured_mean_tps"] - b["measured_mean_tps"]) / control_mean * 100
candidate_delta = (c["measured_mean_tps"] / control_mean - 1) * 100
beats_both = c["measured_mean_tps"] > a["measured_mean_tps"] and c["measured_mean_tps"] > b["measured_mean_tps"]
max_read = {name: max(row["read_bytes"] for row in probes[name]) for name in NAMES}
near_zero = all(value <= 8 * 1024 * 1024 for value in max_read.values())
delta_vs_a = (c["measured_mean_tps"] / a["measured_mean_tps"] - 1) * 100
delta_vs_b = (c["measured_mean_tps"] / b["measured_mean_tps"] - 1) * 100
control_read_mean = statistics.mean((a["measured_read_bytes"], b["measured_read_bytes"]))
control_read_drift = abs(a["measured_read_bytes"] - b["measured_read_bytes"]) / control_read_mean * 100 if control_read_mean else 0
token_parity = all(
    [row["prompt_n"] for row in probes["matched24-a"]] == [row["prompt_n"] for row in probes[name]]
    and [row["predicted_n"] for row in probes["matched24-a"]] == [row["predicted_n"] for row in probes[name]]
    for name in NAMES
)
output_parity = all(
    [row["output_sha256"] for row in probes["matched24-a"]] == [row["output_sha256"] for row in probes[name]]
    for name in NAMES
)
checks = {
    "six_measured_probes_per_arm": all(len(probes[name]) == 6 for name in NAMES),
    "all_measured_384_tokens": all(row["predicted_n"] == 384 for name in NAMES for row in probes[name]),
    "token_parity": token_parity,
    "greedy_output_hash_parity": output_parity,
    "steady_control_drift_under_5pct": control_drift < 5,
    "candidate_beats_both_controls": beats_both,
    "candidate_gain_over_3pct": candidate_delta > 3,
    "candidate_gain_over_3pct_vs_each_control": delta_vs_a > 3 and delta_vs_b > 3,
    "measured_reads_near_zero_max_8mib": near_zero,
    "control_measured_read_drift_under_20pct": control_read_drift < 20,
    "candidate_ram_floor_6144": c["ram_floor_6144_pass"],
    "all_swap_zero": all(str(rows[name]["swap_peak"]) == "0" for name in NAMES),
}
if all(checks.values()):
    verdict = "PASS_TO_LONG_CONTEXT"
elif beats_both and not output_parity:
    verdict = "HOLD_FOR_OUTPUT_REVIEW"
else:
    verdict = "NO_PROMOTION"
result = {
    "verdict": verdict,
    "checks": checks,
    "steady": {
        "control_a": a["measured_mean_tps"], "candidate": c["measured_mean_tps"], "control_b": b["measured_mean_tps"],
        "control_mean": control_mean, "control_drift_pct": control_drift,
        "candidate_delta_pct": candidate_delta, "beats_both": beats_both,
        "candidate_delta_vs_a_pct": delta_vs_a, "candidate_delta_vs_b_pct": delta_vs_b,
        "samples": {name: rows[name]["measured_samples_tps"] for name in NAMES},
        "medians": {name: rows[name]["measured_median_tps"] for name in NAMES},
    },
    "reads": {
        name: {
            "measured_total_bytes": rows[name]["measured_read_bytes"],
            "max_probe_bytes": max_read[name],
            "per_probe_bytes": [row["read_bytes"] for row in probes[name]],
        } for name in NAMES
    },
    "resources": {
        name: {
            "startup_s": rows[name]["startup_s"], "min_ram_mib": rows[name]["min_ram_mib"],
            "peak_vram_mib": rows[name]["peak_vram_mib"], "swap_peak": rows[name]["swap_peak"],
        } for name in NAMES
    },
    "output_hash_parity": output_parity,
    "control_measured_read_drift_pct": control_read_drift,
    "notes": [
        "Near-zero reads are required for kernel attribution; mixed-prompt pin-config comparisons must instead report matched work and residency drift.",
        "HOLD_FOR_OUTPUT_REVIEW is not a serving promotion. Full outputs are saved for divergence analysis; the separate 4K KLD diagnostic already passed in kld-analysis.md.",
    ],
}
(ROOT / "matched-analysis.json").write_text(json.dumps(result, indent=2) + "\n")
lines = ["# Prewarm-matched 24 → 26 → 24 analysis", "", f"Verdict: **{verdict}**", "", "## Checks", ""]
lines += [f"- {'PASS' if value else 'FAIL'}: {key}" for key, value in checks.items()]
lines += ["", "## Six-probe measured decode", "", f"- Control A / candidate / control B: {a['measured_mean_tps']:.2f} / {c['measured_mean_tps']:.2f} / {b['measured_mean_tps']:.2f} t/s", f"- Control mean: {control_mean:.2f} t/s; drift: {control_drift:.2f}%", f"- Candidate delta: {candidate_delta:+.2f}%", f"- Candidate delta vs A / B: {delta_vs_a:+.2f}% / {delta_vs_b:+.2f}%", f"- Control measured-read drift: {control_read_drift:.2f}%", "", "| Arm | Mean t/s | Median t/s | Measured read bytes | Max probe read bytes | Min RAM MiB |", "|---|---:|---:|---:|---:|---:|"]
for name in NAMES:
    lines.append(f"| {name} | {rows[name]['measured_mean_tps']:.2f} | {rows[name]['measured_median_tps']:.2f} | {rows[name]['measured_read_bytes']} | {max_read[name]} | {rows[name]['min_ram_mib']} |")
(ROOT / "matched-analysis.md").write_text("\n".join(lines) + "\n")
print(json.dumps(result, indent=2))
