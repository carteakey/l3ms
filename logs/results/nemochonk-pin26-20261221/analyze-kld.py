#!/usr/bin/env python3
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KLD = ROOT / "kld"
NAMES = ("floor-rerun", "control24", "candidate26")


def number(pattern, text, flags=0):
    match = re.search(pattern, text, flags)
    return float(match.group(1)) if match else None


def parse(name):
    result = json.loads((KLD / f"{name}.result.json").read_text())
    text = "\n".join(result["metrics"])
    kld = re.search(r"Mean\s+KLD:\s*([-0-9.]+)\s*±\s*([-0-9.]+)", text)
    top = re.search(r"Same top p:\s*([-0-9.]+)\s*±\s*([-0-9.]+)", text)
    return {
        "name": name,
        "returncode": result["returncode"],
        "seconds": result["seconds"],
        "mean_kld": float(kld.group(1)) if kld else None,
        "mean_kld_se": float(kld.group(2)) if kld else None,
        "max_kld": number(r"Maximum KLD:\s*([-0-9.]+)", text),
        "median_kld": number(r"Median\s+KLD:\s*([-0-9.]+)", text),
        "same_top_p_pct": float(top.group(1)) if top else None,
        "same_top_p_se": float(top.group(2)) if top else None,
        "mean_ppl_q": number(r"Mean PPL\(Q\)\s*:\s*([-0-9.]+)", text),
        "mean_ppl_base": number(r"Mean PPL\(base\)\s*:\s*([-0-9.]+)", text),
        "swap_peak": result.get("swap_peak"),
        "avail_start_mib": result.get("avail_start_mib"),
        "avail_end_mib": result.get("avail_end_mib"),
        "metrics": result["metrics"],
    }


rows = {name: parse(name) for name in NAMES}
floor, control, candidate = (rows[name] for name in NAMES)
kld_delta = candidate["mean_kld"] - control["mean_kld"]
kld_se = math.hypot(candidate["mean_kld_se"], control["mean_kld_se"])
top_delta = candidate["same_top_p_pct"] - control["same_top_p_pct"]
top_se = math.hypot(candidate["same_top_p_se"], control["same_top_p_se"])
checks = {
    "all_returncodes_zero": all(rows[name]["returncode"] == 0 for name in NAMES),
    "all_swap_zero": all(str(rows[name]["swap_peak"]) == "0" for name in NAMES),
    "floor_top1_at_least_99_9": floor["same_top_p_pct"] >= 99.9,
    "candidate_kld_well_below_0_013": candidate["mean_kld"] < 0.013,
    "kld_delta_within_2_combined_se": abs(kld_delta) <= 2 * kld_se,
    "top1_delta_within_2_combined_se": abs(top_delta) <= 2 * top_se,
}
verdict = "KLD_DIAGNOSTIC_PASS" if all(checks.values()) else "KLD_DIAGNOSTIC_FAIL"
result = {
    "verdict": verdict,
    "checks": checks,
    "arms": rows,
    "candidate_minus_control": {
        "mean_kld": kld_delta, "combined_kld_se": kld_se, "kld_delta_sigma": kld_delta / kld_se if kld_se else None,
        "same_top_p_percentage_points": top_delta, "combined_top_p_se": top_se,
        "top_p_delta_sigma": top_delta / top_se if top_se else None,
    },
    "scope": "Diagnostic only. A pass does not promote 26 layers; the warm speed bracket was residency-confounded and the greedy essay hash mismatch still requires explanation.",
}
(ROOT / "kld-analysis.json").write_text(json.dumps(result, indent=2) + "\n")
lines = ["# KLD diagnostic", "", f"Verdict: **{verdict}**", "", "| Arm | Mean KLD | Max KLD | Median KLD | Same top p | Return code | Swap |", "|---|---:|---:|---:|---:|---:|---:|"]
for name in NAMES:
    row = rows[name]
    lines.append(f"| {name} | {row['mean_kld']:.6f} ± {row['mean_kld_se']:.6f} | {row['max_kld']:.6f} | {row['median_kld']:.6f} | {row['same_top_p_pct']:.3f} ± {row['same_top_p_se']:.3f}% | {row['returncode']} | {row['swap_peak']} |")
lines += ["", f"Candidate minus control: KLD {kld_delta:+.6f} ({kld_delta / kld_se if kld_se else 0:+.2f}σ), Same top p {top_delta:+.3f} pp ({top_delta / top_se if top_se else 0:+.2f}σ).", "", result["scope"]]
(ROOT / "kld-analysis.md").write_text("\n".join(lines) + "\n")
print(json.dumps(result, indent=2))
