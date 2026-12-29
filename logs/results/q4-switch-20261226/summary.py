import sys
import json
from statistics import median
from pathlib import Path

groups = {}
for line in Path(__file__).with_name(sys.argv[1] if len(sys.argv) > 1 else "rows.jsonl").read_text().splitlines():
    row = json.loads(line)
    groups.setdefault((row["arm"], row["model"]), []).append(row)
for key, rows in groups.items():
    expected = 8 if key[0].startswith("warm") and key[1].startswith("qwen") else 7
    if len(rows) != expected:
        continue
    measured = rows[-6:]
    elapsed = sum(r["ttft_s"] + r["gen_s"] for r in rows)
    print(*key, "median", round(median(r["decode_tps"] for r in measured), 2),
          "load+first token", rows[0]["ttft_s"], "all seconds", round(elapsed, 2),
          "tokens", sum(r["completion_tokens"] for r in measured))
