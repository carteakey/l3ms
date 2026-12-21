#!/usr/bin/env python3
import argparse
import json
import subprocess
import time
from pathlib import Path

PATHS = [
    Path("/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf"),
    Path("/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00002-of-00002.gguf"),
]


def residency():
    data = json.loads(subprocess.check_output(["fincore", "-J", "-b", *map(str, PATHS)], text=True))
    return data["fincore"]


def meminfo():
    wanted = {"MemAvailable", "MemFree", "Cached", "SwapFree"}
    return {line.split(":", 1)[0]: line.split(":", 1)[1].strip() for line in Path("/proc/meminfo").read_text().splitlines() if line.split(":", 1)[0] in wanted}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--min-ratio", type=float, default=0.95)
    args = parser.parse_args()
    result = {"before": residency(), "meminfo_before": meminfo(), "reads": []}
    for path in PATHS:
        start = time.monotonic()
        subprocess.run(["dd", f"if={path}", "of=/dev/null", "bs=16M", "status=none"], check=True)
        result["reads"].append({"file": str(path), "seconds": time.monotonic() - start})
    result["after"] = residency()
    result["meminfo_after"] = meminfo()
    result["min_ratio"] = args.min_ratio
    result["pass"] = all(item["res"] >= item["size"] * args.min_ratio for item in result["after"])
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"pass": result["pass"], "before": result["before"], "after": result["after"], "reads": result["reads"]}, indent=2), flush=True)
    if not result["pass"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
