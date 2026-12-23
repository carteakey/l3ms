"""Summarize a sweep run directory: one row per arm, paired against its bracketing base arms.

Primary metric is tg_steady_mean from steady.py's TG_PROBES long greedy probes, not the six short
scored prompts (those stay as the correctness gate and a secondary median). A row whose own probe
spread exceeds 3% is marked "not comparable", per the supervisor's rule.

Extends ../summarize.py (same medians, same warm-up exclusion) without editing it, and adds the
fields the sweep needs: startup seconds, the PCIe H2D probe line, expert hit rate, promotions,
peak VRAM and read bytes. Hit rate comes from the /v1 response's timings.vram_hit_pct, which is
nc_http_server.hpp:1210-1227; promotions are still only printed on the bench path
(nc_main.cpp:955), so server-mode runs report "-" and the number is parsed from the log when the
line happens to be present.
"""

import json
from pathlib import Path
import re
import sys
from statistics import median

from steady import summarize_steady

TG_PROBES = int(__import__("os").environ.get("TG_PROBES", "4"))
TG_WARMUP = int(__import__("os").environ.get("TG_WARMUP", "2"))
TG_TOKENS = int(__import__("os").environ.get("TG_TOKENS", "384"))

PROBE = re.compile(r"PCIe H2D probe:\s*([\d.]+) GB/s")
FILEBACKED = re.compile(r"file-backed GGUF experts:\s*(\d+) MiB")
PROMOS = re.compile(r"promos=(\d+)")
HITS = re.compile(r"VRAM expert hits:\s*([\d.]+)%")


def arm_row(folder: Path):
    stats_files = list(folder.glob("*.json"))
    if len(stats_files) != 1 or stats_files[0].name == "ledger.jsonl":
        return None, "expected one stats file"
    stats = json.loads(stats_files[0].read_text())
    arm = stats_files[0].stem
    ledger = folder / "ledger.jsonl"
    log = folder / f"{arm}.log"
    text = log.read_text(errors="replace") if log.is_file() else ""
    row = dict(arm=arm, status="ok", notes=[],
               startup_s=stats.get("startup_s"),
               peak_card_mib=stats.get("peak_card_mib"),
               min_available_mib=stats.get("min_available_mib"))
    steady_path = folder / "steady.jsonl"
    if steady_path.is_file():
        steady_rows = [json.loads(line) for line in steady_path.read_text().splitlines() if line.strip()]
        steady = summarize_steady([r for r in steady_rows if r.get("phase") == "probe"],
                                  TG_WARMUP, TG_PROBES, TG_TOKENS)
    else:
        steady = stats.get("steady") or {}
    row["tg_steady_mean"] = steady.get("tg_steady_mean")
    row["tg_steady_spread_pct"] = steady.get("tg_steady_spread_pct")
    row["steady_probes"] = len(steady.get("tg") or [])
    row["steady_hit_pct"] = steady.get("hit_pct")
    row["tg_excluded"] = steady.get("tg_excluded") or {}
    row["short_probes"] = steady.get("short_probes") or []
    probe = PROBE.search(text)
    row["pcie_gbs"] = float(probe.group(1)) if probe else None
    spilled = FILEBACKED.search(text)
    row["filebacked_mib"] = int(spilled.group(1)) if spilled else 0
    promos = PROMOS.search(text)
    row["promotions"] = int(promos.group(1)) if promos else None
    log_hits = HITS.search(text)
    row["log_hit_pct"] = float(log_hits.group(1)) if log_hits else None

    if not ledger.exists():
        row["status"] = "missing ledger"
        return row, None
    rows = [json.loads(line) for line in ledger.read_text().splitlines()]
    if [r["index"] for r in rows] != list(range(7)) or any(r["arm"] != arm for r in rows):
        row["status"] = "incomplete or inconsistent ledger"
        return row, None
    warm = rows[1:]
    row["prompt_tps"] = median(r["timings"]["prompt_per_second"] for r in warm)
    row["decode_tps"] = median(r["timings"]["predicted_per_second"] for r in warm)
    row["wall_s"] = median(r["wall_s"] for r in warm)
    row["read_gib"] = sum(r["read_bytes"] for r in warm) / 2**30
    row["exact"] = sum(r["exact"] for r in warm)
    hits = [r["timings"].get("vram_hit_pct") for r in warm if r["timings"].get("vram_hit_pct") is not None]
    row["hit_pct"] = median(hits) if hits else None
    # Steady-state probes are the primary metric; the six short prompts stay as the gate and
    # never silently become a substitute steady-state number when every long probe is invalid.
    row["decode_metric"] = row.get("tg_steady_mean")

    if row["exact"] != 6 or any(r["finish"] != "stop" for r in warm):
        row["status"] = "review"
    if row["pcie_gbs"] is not None and row["pcie_gbs"] < 20:
        row["notes"].append("PCIe probe < 20 GB/s")
    return row, None


def fmt(value, digits=2, dash=" - "):
    if value is None:
        return dash.strip()
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def main(argv):
    if len(argv) != 2:
        sys.exit("usage: python3 summarize_sweep.py RUN_DIR")
    run = Path(argv[1])
    manifest = {}
    path = run / "manifest.tsv"
    if path.exists():
        for line in path.read_text().splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) >= 2:
                manifest[parts[0]] = parts[1]

    rows = []
    for folder in sorted((d for d in run.iterdir() if d.is_dir() and d.name.isdigit()),
                         key=lambda d: int(d.name)):
        row, error = arm_row(folder)
        if row is None:
            rows.append(dict(arm=manifest.get(folder.name, folder.name), status=error or "?",
                             index=folder.name, notes=[]))
            continue
        row["index"] = folder.name
        row["arm"] = manifest.get(folder.name, row["arm"])
        rows.append(row)

    print("| Run | Arm | tg_steady t/s | vs flanking base | spread % | steady hit % | "
          "Short-prompt t/s | Promos | Start s | PCIe GB/s | Read GiB | Peak MiB | Exact | Status |")
    print("| " + " | ".join(["---"] * 14) + " |")
    for row in rows:
        probes = row.get("steady_probes") or 0
        spread = row.get("tg_steady_spread_pct")
        row["comparable"] = bool(row.get("decode_metric") is not None and probes >= 2
                                 and spread is not None and spread <= 3.0)
    base_values = [r["decode_metric"] for r in rows
                   if r["arm"] == "base" and r.get("comparable")]
    base_mean = sum(base_values) / len(base_values) if base_values else None
    for i, row in enumerate(rows):
        flank = []
        for step in (-1, 1):
            j = i + step
            if 0 <= j < len(rows) and rows[j]["arm"] == "base" and rows[j].get("comparable"):
                flank.append(rows[j]["decode_metric"])
        metric = row.get("decode_metric")
        delta = "-"
        if row.get("comparable") and metric is not None:
            if flank:
                base = sum(flank) / len(flank)
                delta = f"{100.0 * (metric - base) / base:+.1f}% ({len(flank)} base)"
            elif base_mean and row["arm"] != "base":
                delta = f"{100.0 * (metric - base_mean) / base_mean:+.1f}% (mean base)"
        status = row.get("status", "ok")
        notes = list(row.get("notes") or [])
        probes = row.get("steady_probes") or 0
        spread = row.get("tg_steady_spread_pct")
        if metric is None:
            notes.append("no valid steady probes")
        elif probes < 2:
            notes.append(f"only {probes} valid steady probe(s)")
        if spread is not None and spread > 3.0:
            notes.append(f"spread {spread:.1f}% > 3%")
        elif metric is not None and spread is None:
            notes.append("steady spread unavailable")
        if row.get("short_probes"):
            notes.append(f"probe(s) {row['short_probes']} ended before "
                         f"{TG_TOKENS} tokens")
        if not row.get("comparable"):
            status = "not comparable" if status == "ok" else f"{status}; not comparable"
        if notes:
            status += " [" + "; ".join(notes) + "]"
        cells = [f"{run.name}/{row['index']}", row["arm"],
                 fmt(row.get("tg_steady_mean")), delta, fmt(spread, 1),
                 fmt(row.get("steady_hit_pct"), 1), fmt(row.get("decode_tps")),
                 fmt(row.get("promotions"), 0, "-"), fmt(row.get("startup_s"), 1),
                 fmt(row.get("pcie_gbs"), 1), fmt(row.get("read_gib")),
                 fmt(row.get("peak_card_mib"), 0, "-"),
                 f"{row.get('exact', '-')}/6", status]
        print("| " + " | ".join(cells) + " |")

    print(f"\ntg_steady = mean of valid rows among the last {TG_PROBES} greedy probes "
          f"(after {TG_WARMUP} discarded warm-ups). Valid means nonzero rate, finish=length, "
          f"and predicted_n >= {TG_TOKENS}; steady hit % uses the same rows.")
    print("Short-prompt t/s is the median of the six scored prompts: the gate, not the metric.")
    print("A paired delta uses comparable flanking base arms; with one bracket it falls back to "
          "the comparable mean base. Fewer than two valid probes, unavailable spread, or spread "
          "above 3% makes a row not comparable and excludes it from every base delta.")


if __name__ == "__main__":
    main(sys.argv)
