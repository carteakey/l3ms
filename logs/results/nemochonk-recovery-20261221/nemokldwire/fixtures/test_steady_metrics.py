#!/usr/bin/env python3
"""Offline receipts for the shared steady throughput/hit-rate validity mask."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SWEEP = ROOT / "work/l3ms/logs/results/nemochonk-20261218/sweep"
spec = importlib.util.spec_from_file_location("steady", SWEEP / "steady.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def row(index, predicted_n, finish, rate, hit):
    return {"index": index, "predicted_n": predicted_n, "finish": finish,
            "timings": {"predicted_n": predicted_n, "predicted_per_second": rate,
                        "vram_hit_pct": hit}}


rows = [
    row(2, 384, "length", 10.0, 50.0),
    row(3, 383, "length", 1000.0, 99.0),
    row(4, 384, "stop", 20.0, 70.0),
    row(5, 385, "length", 30.0, 70.0),
    row(6, 384, "length", 0.0, 100.0),
]
summary = module.summarize_steady(rows, 2, 5, 384)
assert summary["tg"] == [10.0, 30.0], summary
assert summary["tg_steady_mean"] == 20.0, summary
assert summary["hit_pct"] == 60.0 and summary["hit_n"] == 2, summary
assert summary["hit_tail"] == 70.0, summary
assert summary["tg_excluded"] == {"3": "short", "4": "finish=stop", "6": "no_rate"}, summary
assert summary["short_probes"] == [3], summary
assert summary["tg_steady_spread"] == 20.0, summary
assert summary["tg_steady_spread_pct"] == 100.0, summary
print("PASS synthetic shared mask: valid t/s=[10,30], mean=20; valid hits=[50,70], mean=60")
print("PASS invalid extreme rows excluded: short rate=1000/hit=99, stop, and no_rate/hit=100")

raw_root = Path("<L3MS_ROOT>/logs/results/nemochonk-20261218/sweep/champ-v4")
total = 0
for folder in sorted((p for p in raw_root.iterdir() if p.is_dir() and p.name.isdigit()),
                     key=lambda p: int(p.name)):
    stats_path = next(folder.glob("*.json"))
    old = json.loads(stats_path.read_text())["steady"]
    raw = [json.loads(line) for line in (folder / "steady.jsonl").read_text().splitlines() if line.strip()]
    probes = [r for r in raw if r.get("phase") == "probe"]
    revised = module.summarize_steady(probes, 2, 4, 384)
    assert len(probes) == 4 and all(r["predicted_n"] == 383 for r in probes), folder
    assert revised["tg_steady_mean"] is None and revised["hit_pct"] is None, revised
    assert revised["hit_n"] == 0 and len(revised["tg_excluded"]) == 4, revised
    total += len(probes)
    print(f"PASS archive {folder.name}/{stats_path.stem}: published mean={old.get('tg_steady_mean')} -> None; "
          "hit=None; excluded=4")
assert total == 32, total

table = (SWEEP / "champ-v4/table.md").read_text()
readme = (SWEEP / "champ-v4/README.md").read_text()
table_rows = [line for line in table.splitlines()
              if line.startswith("| nemo-sweep.pFhyxssf/")]
assert len(table_rows) == 8, len(table_rows)
for line in table_rows:
    cells = [cell.strip() for cell in line.split("|")]
    assert cells[3:7] == ["-", "-", "-", "-"], line
    assert "not comparable" in cells[14], line
assert "50.17" not in table
assert "No steady-state champion is supported" in readme
assert "steady-state champion at" not in readme
print("PASS archived table/README: 32/32 probes excluded; 8 rows not comparable; no crowned champion")
