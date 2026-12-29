"""Compress the run logs to the measurements used in the report."""
from pathlib import Path
import json
import re

root = Path(__file__).resolve().parent
for run in ("iq", "mx", "stress", "wide"):
    rows = [json.loads(s) for s in (root / (run + ".jsonl")).read_text().splitlines()]
    for tag in dict.fromkeys(row["tag"] for row in rows):
        folder = root / run / tag
        router = (folder / "router.log").read_text(errors="replace")
        engine = folder / "engine.log"
        log = engine.read_text(errors="replace") if engine.exists() else router
        probes = [line.split(" | ")[0] for line in router.splitlines()
                  if re.match(r"^\[.*?\] (PASS|FAIL) ", line)]
        metrics = {
            "tag": tag,
            "min_free_mib": min(map(int, (folder / "vram.txt").read_text().split())),
            "host_link_gbs": re.findall(r"host link ([0-9.]+) GB/s", log),
            "pinned": re.findall(r"pinning (\d+/28) MoE layers", log),
            "prefill_s": re.findall(r"prefill ([0-9.]+)s since begin", log),
            "super_chunks": re.findall(r"super \d+, S=(\d+)", log),
            "probes": probes,
        }
        samples = [r for r in rows if r["tag"] == tag]
        assert all(r["ok"] for r in samples)
        if "stress" in tag:
            assert len(samples) == 2 and samples[0]["usage"]["prompt_tokens"] >= 72628
        else:
            assert len(samples) == (3 if tag.startswith("mx") else 4)
            assert len(probes) == 5 and all(" PASS " in p for p in probes)
        if tag.startswith("mx"):
            assert metrics["pinned"] == ["21/28"]
        else:
            assert min(map(float, metrics["host_link_gbs"])) >= 20
        print(json.dumps(metrics))
