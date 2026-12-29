"""Collect diagnostics from the server and client files, without storing prompts."""

import json
import re
import statistics
import sys
from pathlib import Path

root = Path(sys.argv[1])
baseline = {}
for name in sys.argv[2:]:
    rows = list(
        map(
            json.loads,
            (root / ("results.jsonl" if name == "raw" else f"{name}.jsonl"))
            .read_text()
            .splitlines(),
        )
    )
    for tag in dict.fromkeys(row["tag"] for row in rows):
        folder = root / name / tag
        log = (folder / "engine.log").read_text()
        server = (folder / "router.log").read_text()
        probes = [r for r in rows if r["tag"] == tag and r["label"].startswith("probe")]
        notes = next(r for r in rows if r["tag"] == tag and r["label"] == "notes")
        assert len(probes) == 4 and all(r["ct"] == 384 and r["ok"] for r in probes)
        if not baseline:
            baseline = {r["label"]: r["digest"] for r in probes}
        slots, scratch = re.search(
            r"POOL (\d+) exact-size hot slots . (\d+) scratch", log
        ).groups()
        pci = float(re.search(r"host link ([\d.]+) GB/s", log)[1])
        hits = list(
            map(
                float, re.findall(r"done: 384 tokens .*?expert cache ([\d.]+)%", server)
            )
        )
        counts = re.findall(
            r"MTP_STATS used=\d+ accepted=(\d+) drafted=(\d+).*?emitted=383", log
        )
        assert len(counts) == len(hits) == 4 and pci >= 20
        print(
            json.dumps(
                {
                    "run": name,
                    "tag": tag,
                    "host_GBs": pci,
                    "slots": int(slots),
                    "scratch": int(scratch),
                    "free_MiB": min(map(int, (folder / "vram").read_text().split())),
                    "hits_pct": round(statistics.mean(hits), 2),
                    "accepted": sum(int(x) for x, y in counts),
                    "drafted": sum(int(y) for x, y in counts),
                    "mean_tps": round(statistics.mean(r["tps"] for r in probes), 3),
                    "matches": sum(r["digest"] == baseline[r["label"]] for r in probes),
                    "notes_ttft": notes["ttft"],
                    "recalled": notes["ok"],
                }
            )
        )
