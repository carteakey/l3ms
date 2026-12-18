"""Print one Markdown row per arm, excluding request zero (warm-up)."""

import json
import sys
from pathlib import Path
from statistics import median


def summarize(folder):
    stats = list(folder.glob("*.json"))
    if len(stats) != 1:
        raise ValueError("expected one stats file")
    arm = stats[0].stem
    peak = json.loads(stats[0].read_text())["peak_card_mib"]
    ledger = folder / "ledger.jsonl"
    if not ledger.exists():
        return [arm, "-", "-", "-", "-", peak, "-", "missing ledger"]
    rows = [json.loads(line) for line in ledger.read_text().splitlines()]
    if [r["index"] for r in rows] != list(range(7)) or any(r["arm"] != arm for r in rows):
        raise ValueError("incomplete or inconsistent ledger")
    warm = rows[1:]
    prompt = median(r["timings"]["prompt_per_second"] for r in warm)
    decode = median(r["timings"]["predicted_per_second"] for r in warm)
    wall = median(r["wall_s"] for r in warm)
    reads = sum(r["read_bytes"] for r in warm) / 2**30
    exact = sum(r["exact"] for r in warm)
    status = "ok" if exact == 6 and all(r["finish"] == "stop" for r in warm) else "review"
    return [arm, f"{prompt:.2f}", f"{decode:.2f}", f"{wall:.2f}",
            f"{reads:.2f}", peak, f"{exact}/6", status]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python3 summarize.py RUN_DIR [RUN_DIR ...]")
    print("| Run | Arm | Prompt t/s | Decode t/s | Wall s | Read GiB | Peak MiB | Exact | Status |")
    print("| --- " * 9 + "|")
    for arg in sys.argv[1:]:
        run = Path(arg)
        for folder in sorted(run.iterdir()):
            if not (folder.is_dir() and folder.name.isdigit()):
                continue
            try:
                cells = summarize(folder)
            except (OSError, KeyError, ValueError, TypeError) as error:
                cells = ["-"] * 7 + [str(error)]
            print("| " + " | ".join(map(str, [f"{run.name}/{folder.name}", *cells])) + " |")
