"""Read separate Wave 10 pp2048 bench streams. No engine or device access."""
import argparse
import json
import math
import re
from pathlib import Path
from statistics import median

MATCHED = ("A2b-pre", "A3", "A2b-post")
ARMS = ("Ref-start", *MATCHED, "Ref-end")
MISS = "lookups vram_hits peer_hits cpu_misses gpu_fetches promotions"
DIRECT = "direct_experts direct_bytes fallback_experts fallback_bytes"
TAGS = ("[nc-bench", "[nc-miss-stats", "[nc-prefill-direct-stats")
FAILURE = re.compile(r"\[bench\] skipping pp|direct converter launch FAILED|"
                     r"FAIL-CLOSED|alloc mode clamped|\bERROR\b")
ROW = re.compile(r"\| Base \| 1 \| 2048 \| 1 \| ([0-9]+\.[0-9]{2}) \| "
                 r"[0-9]+\.[0-9]{2} \| [0-9]+\.[0-9]% \| [0-9]+ \|")


def counters(lines, tag, fields, rep):
    keys = fields.split()
    pattern = " ".join(key + r"=([0-9]+)" for key in keys)
    match = re.fullmatch(re.escape(tag) + " " + pattern, next(lines, ""))
    if not match:
        raise ValueError(f"rep {rep}: expected {tag} with exact counters")
    return dict(zip(keys, map(int, match.groups())))


def parse_arm(arm, stdout, stderr):
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm}")
    for stream in (stdout, stderr):
        failure = FAILURE.search(stream)
        if failure:
            raise ValueError(f"{arm}: {failure.group()}")
    if any(tag in stdout for tag in TAGS) or re.search(r"^\| Base ", stderr, re.M):
        raise ValueError("expected separate stdout and stderr")

    rates = []
    for line in stdout.splitlines():
        if not line.startswith("|") or line.startswith(("| Mode |", "|---")):
            continue
        row = ROW.fullmatch(line)
        if not row:
            raise ValueError(f"invalid bench row: {line}")
        rate = float(row[1])
        if not math.isfinite(rate) or rate <= 0:
            raise ValueError(f"invalid pp_tps: {row[1]}")
        rates.append(rate)
    if len(rates) != 10:
        raise ValueError(f"expected 10 pp2048 rows, got {len(rates)}")

    lines = iter(stderr.splitlines())
    reps = []
    pinned = armed = 0
    for line in lines:
        if "[nc] pin_experts: mode=" in line:
            pinned += 1
            if not line.startswith("[nc] pin_experts: mode=alloc budget=8.00 GiB pinned=8.00 GiB "):
                raise ValueError("expected unclamped 8 GiB allocation")
        if "prefill_direct_pin: ARMED" in line:
            armed += 1
            if " arena=8.00 GiB UVA=identity-ok ram_floor=8.0 GiB " not in line:
                raise ValueError("invalid direct arena or RAM floor")
        if not any(tag in line for tag in TAGS):
            continue
        rep = len(reps)
        if arm not in MATCHED or rep >= 10 or line != f"[nc-bench-prefill] pp_n=2048 rep={rep}":
            raise ValueError(f"{arm}: unexpected receipt at rep {rep}: {line}")
        data = counters(lines, "[nc-miss-stats]", MISS, rep)
        misses = data["cpu_misses"]
        if (data["peer_hits"] or data["gpu_fetches"] or not data["lookups"]
                or data["lookups"] != data["vram_hits"] + misses):
            raise ValueError(f"rep {rep}: inconsistent single-GPU lookups")
        if arm == "A3":
            data.update(counters(lines, "[nc-prefill-direct-stats]", DIRECT, rep))
            direct, fallback = data["direct_experts"], data["fallback_experts"]
            # One cold entry can serve multiple token lookups.
            if direct + fallback > misses:
                raise ValueError(f"rep {rep}: cold entries exceed CPU misses")
            if rep >= 2 and not (direct and data["direct_bytes"]):
                raise ValueError(f"rep {rep}: inactive direct path")
            if rep >= 2 and direct >= fallback:
                raise ValueError(f"rep {rep}: investigate direct attribution at 8 GiB")
        reps.append(data)

    if pinned != int(arm in MATCHED) or armed != int(arm == "A3"):
        raise ValueError(f"{arm}: unexpected pin or ARMED receipt count")
    if arm in MATCHED and len(reps) != 10:
        raise ValueError(f"{arm}: expected 10 receipt blocks, got {len(reps)}")
    measured = rates[2:]
    mid = median(measured)
    spread = max(measured) - min(measured)
    return dict(arm=arm, pp_n=2048, median=mid, min=min(measured), max=max(measured),
                spread=spread, spread_pct=100 * spread / mid,
                repeats=[dict(rep=i, pp_tps=rates[i], **(reps[i] if reps else {}))
                         for i in range(2, 10)])


def check_routing(pre, a3, post, *, max_delta=0):
    """Require aligned measured CPU misses before comparing throughput."""
    arms = (pre, a3, post)
    if tuple(a["arm"] for a in arms) != MATCHED or not isinstance(max_delta, int) or max_delta < 0:
        raise ValueError("expected A2b-pre, A3, A2b-post and nonnegative integer tolerance")
    for i in range(8):
        counts = [a["repeats"][i]["cpu_misses"] for a in arms]
        if max(counts) - min(counts) > max_delta:
            raise ValueError(f"rep {i+2}: routing mismatch {counts}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("arm", choices=ARMS)
    cli.add_argument("stdout", type=Path)
    cli.add_argument("stderr", type=Path)
    args = cli.parse_args()
    try:
        print(json.dumps(parse_arm(args.arm, args.stdout.read_text(), args.stderr.read_text()),
                         allow_nan=False))
    except (ValueError, OSError) as exc:
        cli.error(str(exc))
