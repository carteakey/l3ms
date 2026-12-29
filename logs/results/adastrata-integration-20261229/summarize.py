"""Summarize each completed, isolated router run from compare.py."""

import json
import statistics
import sys
from pathlib import Path

for path in map(Path, sys.argv[1:]):
    records = [json.loads(line) for line in path.read_text().splitlines()]
    for tag in dict.fromkeys(row["tag"] for row in records):
        folder = path.with_suffix("") / tag
        rows = {row["label"]: row for row in records if row["tag"] == tag}
        probes = [rows[f"probe{i}"] for i in range(4)]
        if any(row["tps"] is None for row in probes):
            raise ValueError(f"short probe in {tag}")
        link = json.loads((folder / "link.json").read_text())
        print(
            json.dumps(
                {
                    "run": path.stem,
                    "tag": tag,
                    "initial_ttft": rows["warm0"]["ttft"],
                    "probe_ttft": round(
                        statistics.mean(row["ttft"] for row in probes), 3
                    ),
                    "tg_steady_mean": round(
                        statistics.mean(row["tps"] for row in probes), 2
                    ),
                    "notes_ttft": rows["notes"]["ttft"],
                    "notes_tokens": rows["notes"]["pt"],
                    "min_free_mib": min(
                        map(int, (folder / "vram").read_text().split())
                    ),
                    "checks": {
                        k: rows[k]["ok"]
                        for k in ("notes", "image", "history", "recovery")
                        if k in rows
                    },
                    "link_gbs": link,
                    "link_pass": all(v >= 20 for v in link.values() if v is not None),
                }
            )
        )
