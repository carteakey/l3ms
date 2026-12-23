#!/usr/bin/env python3
"""Teacher-forced top-1 parity with a same-binary repeat noise floor."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

import run_bracket as rb

PERF = rb.PERF
TOKEN_DIR = Path("/mnt/dev/kld-tmp/nemochonk/tok")
MODEL = "/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf"


def specs(phase: str) -> list[dict]:
    if phase == "default":
        return [
            rb.make_arm("ref_a", rb.REF, False),
            rb.make_arm("cand_off", rb.CAND, False),
            rb.make_arm("ref_b", rb.REF, False),
        ]
    return [
        rb.make_arm("mech_a", rb.CAND, True),
        rb.make_arm("mech_c1", rb.CAND, True, pin_gb=2),
        rb.make_arm("mech_b", rb.CAND, True, pin_gb=2, overlap=True, miss_max=1),
        rb.make_arm("mech_c2", rb.CAND, True, pin_gb=2),
    ]


def combined_tokens(out: Path) -> Path:
    chunks = [TOKEN_DIR / "chunk0.tok", TOKEN_DIR / "chunk1.tok"]
    ids = []
    for chunk in chunks:
        ids.extend(int(x) for x in re.split(r"[,\s]+", chunk.read_text().strip()) if x)
    if len(ids) != 2048:
        raise RuntimeError(f"Expected 2048 teacher-forced ids, got {len(ids)}")
    path = out / "combined.tok"
    path.write_text(",".join(map(str, ids)) + "\n")
    return path


def available_mib() -> int:
    return rb.available_mib()


def execute(spec: dict, out: Path, tokens: Path) -> dict:
    name = spec["name"]
    arm = out / name
    arm.mkdir()
    profile = arm / "profile.eprof"
    shutil.copyfile(rb.FROZEN_PROFILE, profile)
    hashes = arm / "top1.hashes"
    log_path = arm / "engine.log"
    cmd = [
        spec["binary"], "--model", MODEL, "--ctx", "2048", "--chunk", "128",
        "--vram-reserve-gb", "0.375", "--cpu-threads", "10",
        "--cuda-graph", spec["graph"], "--promote", "3",
        "--expert-profile", str(profile), "--score-tokens", str(tokens),
        "--score-out", str(hashes),
    ]
    env = os.environ.copy()
    for key in rb.NEW_ENV:
        env.pop(key, None)
    env.update(spec["env"])
    before = available_mib()
    minimum = before
    stop = threading.Event()
    started = time.monotonic()
    with log_path.open("w") as log:
        proc = subprocess.Popen(cmd, cwd=rb.REPO, env=env, stdout=log, stderr=subprocess.STDOUT,
                                start_new_session=True)
        def watch() -> None:
            nonlocal minimum
            while not stop.is_set() and proc.poll() is None:
                minimum = min(minimum, available_mib())
                if minimum < 8192:
                    os.killpg(proc.pid, signal.SIGTERM)
                    return
                stop.wait(0.5)
        guard = threading.Thread(target=watch, daemon=True)
        guard.start()
        try:
            rc = proc.wait(timeout=900)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=30)
            raise RuntimeError(f"{name}: teacher-forced arm timed out")
        finally:
            stop.set()
            guard.join()
    elapsed = time.monotonic() - started
    after = available_mib()
    log = log_path.read_text(errors="replace")
    if rc != 0:
        raise RuntimeError(f"{name}: scorer exited {rc}; see {log_path}")
    if minimum < 8192 or after < 8192:
        raise RuntimeError(f"{name}: RAM guard failed: min={minimum} after={after}")
    if "cudaHostRegister failed" in log or "cudaHostAlloc failed" in log or "CUDA error" in log:
        raise RuntimeError(f"{name}: CUDA failure receipt")
    pin = re.findall(r"\[nc\] pin_experts:.*?(\d+)/(\d+) MoE layer\(s\) eligible", log)
    overlap = re.findall(r"\[nc\] decode_miss_overlap:.*?(\d+) layer\(s\) eligible", log)
    if spec["pin_gb"] is not None and (not pin or int(pin[-1][0]) != 1):
        raise RuntimeError(f"{name}: expected one pinned eligible layer, got {pin}")
    if spec["overlap"] and (not overlap or int(overlap[-1]) < 1):
        raise RuntimeError(f"{name}: missing/zero overlap eligibility: {overlap}")
    if not hashes.is_file() or hashes.stat().st_size == 0:
        raise RuntimeError(f"{name}: no top-1 hash output")
    result = {
        "name": name, "binary": spec["binary"], "binary_sha256": rb.sha256(Path(spec["binary"])),
        "env": spec["env"], "graph": spec["graph"], "returncode": rc,
        "elapsed_s": round(elapsed, 3), "ram_before_mib": before, "ram_min_mib": minimum,
        "ram_after_mib": after, "pin_receipt": pin, "overlap_receipt": overlap,
        "hashes_sha256": rb.sha256(hashes), "log_sha256": rb.sha256(log_path),
        "cmd": cmd,
    }
    (arm / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(f"OK {name} elapsed={elapsed:.1f}s min_ram={minimum} hashes={result['hashes_sha256'][:16]}", flush=True)
    return result


def top1(path: Path) -> dict[int, int]:
    rows = {}
    for line in path.read_text().splitlines():
        parts = line.split()
        if len(parts) < 5:
            continue
        rows[int(parts[1])] = int(parts[4])
    return rows


def discordance(a: dict[int, int], b: dict[int, int]) -> dict:
    if set(a) != set(b):
        raise RuntimeError("Teacher-forced scored positions differ between arms")
    positions = sorted(pos for pos in a if a[pos] != b[pos])
    return {"count": len(positions), "total": len(a), "positions_first_100": positions[:100]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("default", "mechanism"), default="default")
    parser.add_argument("--pin-mode", choices=("map", "alloc"))
    args = parser.parse_args()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    suffix = f"-{args.pin_mode}" if args.pin_mode else ""
    out = PERF / "teacher-forced" / f"{args.phase}{suffix}-{stamp}"
    out.mkdir(parents=True)
    lock_file = rb.LOCK.open("w")
    fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        pre = rb.preflight(require_governor=True, require_unit=True, require_teacher_forced=False)
        tokens = combined_tokens(out)
        arm_specs = specs(args.phase)
        if args.pin_mode:
            for spec in arm_specs:
                if spec["pin_gb"] is not None:
                    spec["env"]["NC_PIN_MODE"] = args.pin_mode
                    spec["env"]["NC_PIN_RAM_FLOOR_GB"] = "8"
        results = [execute(spec, out, tokens) for spec in arm_specs]
        maps = {r["name"]: top1(out / r["name"] / "top1.hashes") for r in results}
        totals = {len(v) for v in maps.values()}
        if totals != {1023}:
            raise RuntimeError(f"Expected exactly 1023 scored positions per arm, got {totals}")
        if args.phase == "default":
            pairs = [("ref_a", "ref_b"), ("ref_a", "cand_off"), ("ref_b", "cand_off")]
        else:
            pairs = [("mech_c1", "mech_c2"), ("mech_a", "mech_c1"),
                     ("mech_c1", "mech_b"), ("mech_c2", "mech_b")]
        comparisons = {f"{a}__{b}": discordance(maps[a], maps[b]) for a, b in pairs}
        if args.phase == "default":
            floor = comparisons["ref_a__ref_b"]["count"]
            allowance = floor + 2 * math.ceil(math.sqrt(floor + 1)) + 2
            pass_ = (comparisons["ref_a__cand_off"]["count"] <= allowance and
                     comparisons["ref_b__cand_off"]["count"] <= allowance)
            receipt = PERF / "receipts/teacher-forced-default-off.json"
        else:
            floor = comparisons["mech_c1__mech_c2"]["count"]
            allowance = floor + 2 * math.ceil(math.sqrt(floor + 1)) + 2
            pass_ = (comparisons["mech_a__mech_c1"]["count"] <= allowance and
                     comparisons["mech_c1__mech_b"]["count"] <= allowance and
                     comparisons["mech_c2__mech_b"]["count"] <= allowance)
            receipt = PERF / "receipts/teacher-forced-mechanism.json"
        summary = {
            "phase": args.phase, "pin_mode": args.pin_mode, "pass": pass_, "out": str(out), "preflight": pre,
            "tokens": str(tokens), "tokens_sha256": rb.sha256(tokens), "scored_positions": 1023,
            "reference_repeat_floor_discordances": floor,
            "noise_allowance_discordances": allowance,
            "allowance_formula": "floor + 2*ceil(sqrt(floor+1)) + 2",
            "comparisons": comparisons, "arms": results,
            "note": "Top-1 teacher-forced parity only. This is not a candidate KLD pass. Greedy text is not used for parity because the reference repeats drift across boots.",
        }
        (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        receipt.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        print("TEACHER-FORCED", json.dumps({"phase": args.phase, "pass": pass_, "floor": floor,
              "allowance": allowance, "comparisons": {k: v["count"] for k, v in comparisons.items()},
              "receipt": str(receipt)}), flush=True)
        return 0 if pass_ else 2
    except Exception as exc:
        failure = {"phase": args.phase, "pass": False, "out": str(out), "error": str(exc)}
        (out / "ABORTED.json").write_text(json.dumps(failure, indent=2, sort_keys=True) + "\n")
        print(f"ABORTED: {exc}", flush=True)
        return 2
    finally:
        fcntl.flock(lock_file, fcntl.LOCK_UN)
        lock_file.close()


if __name__ == "__main__":
    raise SystemExit(main())
