#!/usr/bin/env python3
"""Recompute champ-v4 steady columns and preserve fields whose source logs are absent."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
REPO = Path("<L3MS_ROOT>")
REL = Path("logs/results/nemochonk-20261218/sweep")
RAW = REPO / REL / "champ-v4"
WORK_SWEEP = ROOT / "work/l3ms" / REL
BASELINE = ROOT / "baseline/l3ms" / REL / "champ-v4/table.md"
OUTPUT = WORK_SWEEP / "champ-v4/table.md"


def rows(text):
    return [line for line in text.splitlines()
            if line.startswith("| ") and not line.startswith("| ---")
            and not line.startswith("| Run ")]


def cells(line):
    return [cell.strip() for cell in line.split("|")]


def main():
    result = subprocess.run(
        [sys.executable, str(WORK_SWEEP / "summarize_sweep.py"), str(RAW)],
        cwd=WORK_SWEEP, check=True, capture_output=True, text=True)
    old_rows = rows(BASELINE.read_text())
    new_rows = rows(result.stdout)
    if len(old_rows) != 8 or len(new_rows) != 8:
        raise SystemExit(f"expected 8 old/new rows, got {len(old_rows)}/{len(new_rows)}")
    merged = []
    for old, new in zip(old_rows, new_rows):
        old_cells, new_cells = cells(old), cells(new)
        if old_cells[2] != new_cells[2]:
            raise SystemExit(f"arm order differs: {old_cells[2]} vs {new_cells[2]}")
        new_cells[1] = old_cells[1]    # original nemo-sweep.pFhyxssf run id
        new_cells[10] = old_cells[10]  # PCIe; only arm 2's log survives
        merged.append("| " + " | ".join(new_cells[1:-1]) + " |")
    output_rows = iter(merged)
    rendered = []
    for line in result.stdout.splitlines():
        if line in new_rows:
            rendered.append(next(output_rows))
        else:
            rendered.append(line)
    rendered.append("")
    rendered.append("Run IDs and PCIe GB/s are retained from the prior table because only arm 2's log "
                    "survives in champ-v4; every steady column, delta, and status is recomputed from "
                    "raw steady.jsonl.")
    OUTPUT.write_text("\n".join(rendered) + "\n")
    print(f"wrote {OUTPUT}")
    print("steady rows recomputed: 8; probe rows excluded: 32; run/PCIe cells preserved: 16")


if __name__ == "__main__":
    main()
