#!/usr/bin/env python3
"""Supervised NemoChonk default-off and decode-miss mechanism bracket.

This file lives outside the live tree. It runs one GPU job at a time, keeps the
router stopped, uses a frozen profile copy per arm, and writes all receipts under
performance-20261219/runs/. No serving or source files are changed.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import statistics
import subprocess
import sys
import time

PERF = Path(__file__).resolve().parent.parent
REPO = Path("<L3MS_ROOT>")
HARNESS = PERF / "harness"
RUNS = PERF / "runs"
LOCK = Path("/tmp/<WORK_DIR>")
REF = REPO / "vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk"
CAND = Path("<L3MS_ROOT>-wt/nemochonk-decode-port/build-decode-fix2/strata-nemochonk")
UNIT_LOG = PERF / "receipts/unit-tests-fix2.log"
TEACHER_FORCED_RECEIPT = PERF / "receipts/teacher-forced-default-off.json"
PROFILE_SOURCE = REPO / "logs/results/nemochonk-20261218/nemochonk-calibrated.eprof"
FROZEN_PROFILE = PERF / "frozen-nemochonk-calibrated.eprof"
EXPECTED = {
    str(REF): "035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4",
    str(CAND): "8f045fbe933cfe4659f6d90cfaf7d3b8154777573563af1056e47406d4c34c94",
}
BASE_ENV = {
    "NC_RAW_MMAP_EXPERTS": "1",
    "NC_GPU_RAW_CONVERT": "1",
    "NC_VRAM_TRIM": "1",
    "NC_EVICT_DENSE_CACHE": "1",
}
NEW_ENV = [
    "NC_PIN_EXPERTS_GB", "NC_PIN_MODE", "NC_PIN_RAM_FLOOR_GB",
    "NC_DECODE_GPU_MISS_OVERLAP", "NC_DECODE_GPU_MISS_MAX", "NC_HTTP_MISS_STATS",
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def available_mib() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    raise RuntimeError("MemAvailable is missing")


def run_capture(cmd: list[str], timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, text=True, capture_output=True, timeout=timeout)


def preflight(require_governor: bool, require_unit: bool = True, require_teacher_forced: bool = True) -> dict:
    router = run_capture(["systemctl", "--user", "is-active", "llama-swap.service"])
    router_state = router.stdout.strip()
    if router_state != "inactive":
        raise RuntimeError(f"llama-swap must be inactive, got {router_state!r}")
    gpu = run_capture(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory",
                       "--format=csv,noheader"])
    gpu_lines = [x for x in gpu.stdout.splitlines() if x.strip()]
    bad = [x for x in gpu_lines if any(y in x.lower() for y in ("strata", "llama", "nemochonk", "nc_unit"))]
    if bad:
        raise RuntimeError("GPU compute client already running: " + "; ".join(bad))
    mem = run_capture(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"])
    gpu_mib = int(mem.stdout.strip().splitlines()[0])
    if gpu_mib > 1024:
        raise RuntimeError(f"GPU is not idle: {gpu_mib} MiB used")
    ram = available_mib()
    if ram < 28672:
        raise RuntimeError(f"Need at least 28 GiB MemAvailable before the bracket, got {ram} MiB")
    governors = sorted({p.read_text().strip() for p in Path("/sys/devices/system/cpu/cpufreq").glob("policy*/scaling_governor")})
    if require_governor and governors != ["performance"]:
        raise RuntimeError(f"CPU governor must be performance for this bracket, got {governors}")
    for path, expected in EXPECTED.items():
        actual = sha256(Path(path))
        if actual != expected:
            raise RuntimeError(f"Binary hash changed: {path}: {actual} != {expected}")
    if require_unit and (not UNIT_LOG.is_file() or "ALL UNIT TESTS: PASS" not in UNIT_LOG.read_text(errors="replace")):
        raise RuntimeError(f"Native unit-test receipt is missing or not passing: {UNIT_LOG}")
    if require_unit and require_teacher_forced:
        try:
            teacher_forced = json.loads(TEACHER_FORCED_RECEIPT.read_text())
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Teacher-forced default-off receipt is missing: {TEACHER_FORCED_RECEIPT}") from exc
        if not teacher_forced.get("pass"):
            raise RuntimeError(f"Teacher-forced default-off gate did not pass: {TEACHER_FORCED_RECEIPT}")
        candidate_receipts = [r for r in teacher_forced.get("arms", []) if r.get("name") == "cand_off"]
        if not candidate_receipts or candidate_receipts[-1].get("binary_sha256") != EXPECTED[str(CAND)]:
            raise RuntimeError("Teacher-forced default-off receipt was produced by a different candidate binary")
    if not PROFILE_SOURCE.is_file():
        raise RuntimeError(f"Profile source missing: {PROFILE_SOURCE}")
    if not FROZEN_PROFILE.exists():
        shutil.copyfile(PROFILE_SOURCE, FROZEN_PROFILE)
    profile_hash = sha256(FROZEN_PROFILE)
    if profile_hash != sha256(PROFILE_SOURCE):
        raise RuntimeError("Frozen profile differs from its source")
    return {
        "router": router_state, "gpu_compute_apps": gpu_lines, "gpu_used_mib": gpu_mib,
        "mem_available_mib": ram, "governors": governors,
        "reference_sha256": EXPECTED[str(REF)], "candidate_sha256": EXPECTED[str(CAND)],
        "profile_sha256": profile_hash,
    }


def make_arm(name: str, binary: Path, mechanism: bool, pin_gb: float | None = None,
             overlap: bool = False, miss_max: int = 1) -> dict:
    env = dict(BASE_ENV)
    env["NC_DEVICE_ROUTE"] = "0" if mechanism else "1"
    if mechanism:
        env["NC_DECODE_GPU_MISS_OVERLAP"] = "1" if overlap else "0"
        if pin_gb is not None:
            env["NC_PIN_EXPERTS_GB"] = str(pin_gb)
        if overlap:
            env["NC_DECODE_GPU_MISS_MAX"] = str(miss_max)
    graph = "0" if mechanism else "1"
    return {
        "name": name, "binary": str(binary), "mechanism": mechanism,
        "pin_gb": pin_gb, "overlap": overlap, "miss_max": miss_max,
        "env": env, "graph": graph,
    }


def arm_specs() -> list[dict]:
    return [
        make_arm("ref_champ_a", REF, False),
        make_arm("cand_off", CAND, False),
        make_arm("ref_champ_b", REF, False),
        make_arm("mech_a1", CAND, True),
        make_arm("mech_c1", CAND, True, pin_gb=2),
        make_arm("mech_b1", CAND, True, pin_gb=2, overlap=True, miss_max=1),
        make_arm("mech_c2", CAND, True, pin_gb=2),
        make_arm("mech_a2", CAND, True),
    ]


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def parse_miss_stats(log: str) -> dict:
    # Strict R4 parser rule for this harness only: endpoints are /health and chat completions,
    # and any HTTP error aborts the arm. Zero-lookup lines are startup health polls; only
    # nonzero-lookup chat lines are mechanism evidence. Other endpoints need request IDs first.
    rows = []
    fields = ("lookups", "vram_hits", "peer_hits", "cpu_misses", "gpu_fetches", "promotions")
    for line in log.splitlines():
        if not line.startswith("[nc-miss-stats]"):
            continue
        values = {}
        for token in line.split()[1:]:
            key, sep, value = token.partition("=")
            if sep and key in fields:
                values[key] = int(value)
        if len(values) == len(fields):
            rows.append(values)
    chat_rows = [row for row in rows if row["lookups"] > 0]
    totals = {key: sum(row[key] for row in chat_rows) for key in fields}
    invariant_violations = sum(
        row["lookups"] != row["vram_hits"] + row["peer_hits"] + row["cpu_misses"] + row["gpu_fetches"]
        for row in chat_rows
    )
    return {
        "lines": len(rows), "chat_lines": len(chat_rows), "zero_lookup_lines": len(rows) - len(chat_rows),
        "totals": totals, "tail": chat_rows[-1] if chat_rows else None,
        "invariant_violations": invariant_violations,
        "parser_rule": "health+chat only; HTTP errors abort; nonzero-lookup chat lines only",
    }


def output_map(rows: list[dict], steady: bool = False) -> dict:
    if steady:
        return {str(r["index"]): r.get("output_sha256") or r.get("answer_sha256") for r in rows}
    return {str(r["index"]): r.get("answer_sha256") for r in rows}


def compare_outputs(names: list[str], out: Path) -> dict:
    correctness = {}
    steady = {}
    for name in names:
        correctness[name] = output_map(read_jsonl(out / name / "ledger.jsonl"))
        steady[name] = output_map(read_jsonl(out / name / "steady.jsonl"), True)
    reference = names[0]
    correctness_differences = []
    greedy_text_differences = []
    for name in names[1:]:
        if correctness[name] != correctness[reference]:
            correctness_differences.append(f"correctness:{reference}!={name}")
        if steady[name] != steady[reference]:
            greedy_text_differences.append(f"steady:{reference}!={name}")
    # Greedy text is a diagnostic only: the reference repeat demonstrated cross-boot drift.
    # Final-answer correctness is mandatory; teacher-forced top-1 parity is a separate gate.
    return {
        "reference": reference,
        "differences": correctness_differences,
        "correctness_differences": correctness_differences,
        "greedy_text_differences": greedy_text_differences,
        "pass": not correctness_differences,
    }


def validate_arm(spec: dict, out: Path) -> dict:
    name = spec["name"]
    arm_dir = out / name
    stats_path = arm_dir / f"{name}.json"
    log_path = arm_dir / f"{name}.log"
    if not stats_path.is_file() or not log_path.is_file():
        raise RuntimeError(f"{name}: missing stats or engine log")
    stats = json.loads(stats_path.read_text())
    log = log_path.read_text(errors="replace")
    for key in ("available_before_mib", "available_after_load_mib", "available_after_first_decode_mib", "min_available_mib"):
        if key not in stats:
            raise RuntimeError(f"{name}: missing RAM receipt {key}")
        if stats[key] < 8192:
            raise RuntimeError(f"{name}: RAM guard failed for {key}: {stats[key]} MiB")
    if "cudaHostRegister failed" in log or "cudaHostAlloc failed" in log or "CUDA error" in log:
        raise RuntimeError(f"{name}: CUDA registration/error receipt in log")
    miss_stats = parse_miss_stats(log)
    if spec["env"].get("NC_HTTP_MISS_STATS") and (miss_stats["lines"] == 0 or miss_stats["totals"]["lookups"] <= 0):
        raise RuntimeError(f"{name}: NC_HTTP_MISS_STATS was enabled but no nonzero counter receipt was found")
    if miss_stats["invariant_violations"]:
        raise RuntimeError(f"{name}: counter invariant violations: {miss_stats['invariant_violations']}")
    pin_receipt = re.findall(r"\[nc\] pin_experts:.*?(\d+)/(\d+) MoE layer\(s\) eligible", log)
    overlap_receipt = re.findall(r"\[nc\] decode_miss_overlap:.*?(\d+) layer\(s\) eligible", log)
    if spec["pin_gb"] is not None:
        if not pin_receipt:
            raise RuntimeError(f"{name}: missing [nc] pin_experts receipt")
        mode = re.search(r"\[nc\] pin_experts: mode=([a-z]+)", log)
        expected_mode = spec["env"].get("NC_PIN_MODE", "map")
        if not mode or mode.group(1) != expected_mode:
            raise RuntimeError(f"{name}: expected pin mode {expected_mode}, got {mode.group(1) if mode else None}")
        eligible, total = map(int, pin_receipt[-1])
        if spec["pin_gb"] == 2 and eligible != 1:
            raise RuntimeError(f"{name}: expected 1 eligible layer at 2 GiB, got {eligible}/{total}")
    if spec["overlap"]:
        if not overlap_receipt:
            raise RuntimeError(f"{name}: missing [nc] decode_miss_overlap receipt")
        if int(overlap_receipt[-1]) < 1:
            raise RuntimeError(f"{name}: overlap enabled with zero eligible layers")
    rows = read_jsonl(arm_dir / "steady.jsonl")
    probes = [r for r in rows if r.get("phase") == "probe"]
    if len(probes) < 6:
        raise RuntimeError(f"{name}: only {len(probes)} decode probes")
    for row in probes:
        if row.get("finish") != "length" or row.get("predicted_n") != 383:
            raise RuntimeError(f"{name}: invalid rated decode count/finish: {row.get('predicted_n')} {row.get('finish')}; expected 383/length")
        completion = row.get("timings", {}).get("completion_tokens")
        if completion != 384:
            raise RuntimeError(f"{name}: completion_tokens={completion}, expected 384")
    rates = [float(r["timings"]["predicted_per_second"]) for r in probes]
    correctness = read_jsonl(arm_dir / "ledger.jsonl")
    result = {
        "name": name, "binary": spec["binary"], "binary_sha256": sha256(Path(spec["binary"])),
        "env": spec["env"], "graph": spec["graph"], "pin_gb": spec["pin_gb"],
        "overlap": spec["overlap"], "miss_max": spec["miss_max"],
        "startup_s": stats.get("startup_s"),
        "tg_warmup": stats.get("steady", {}).get("tg_warmup"),
        "tg_probes": stats.get("steady", {}).get("tg_probes"),
        "tg_tokens": stats.get("steady", {}).get("tg_tokens"),
        "ram": {k: stats[k] for k in (
            "available_before_mib", "available_after_load_mib", "available_after_first_decode_mib", "min_available_mib")},
        "peak_card_mib": stats.get("peak_card_mib"), "load_read_bytes": stats.get("load_read_bytes"),
        "decode_rates_tps": rates, "decode_mean_tps": statistics.mean(rates),
        "decode_median_tps": statistics.median(rates), "decode_min_tps": min(rates),
        "decode_max_tps": max(rates), "decode_spread_tps": max(rates) - min(rates),
        "correctness_exact": sum(bool(r.get("exact")) for r in correctness),
        "correctness_total": len(correctness), "pin_receipt": pin_receipt,
        "overlap_receipt": overlap_receipt,
        "counter_receipt_present": miss_stats["lines"] > 0,
        "miss_stats": miss_stats,
        "log_sha256": sha256(log_path), "stats_sha256": sha256(stats_path),
    }
    (arm_dir / "validated.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


def execute_arm(spec: dict, out: Path, frozen_profile: Path) -> dict:
    name = spec["name"]
    arm_dir = out / name
    arm_dir.mkdir(parents=True, exist_ok=False)
    profile = arm_dir / "profile.eprof"
    shutil.copyfile(frozen_profile, profile)
    flags = (f"--vram-reserve-gb 0.375 --cpu-threads 10 --cuda-graph {spec['graph']} "
             f"--promote 3 --expert-profile {profile}")
    env = os.environ.copy()
    for key in NEW_ENV:
        env.pop(key, None)
    env.update(spec["env"])
    env.update({
        "NC_SWEEP_BIN": spec["binary"], "NC_SWEEP_BASE_ENV": "",
        "NEMO_MODEL": "<MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf",
        "TG_WARMUP": env.get("TG_WARMUP", "6"), "TG_PROBES": env.get("TG_PROBES", "6"), "TG_TOKENS": "384",
        "PYTHONUNBUFFERED": "1",
    })
    env_string = " ".join(f"{k}={v}" for k, v in spec["env"].items())
    cmd = [sys.executable, str(HARNESS / "sweep/sweep_runner.py"), name, str(arm_dir), flags, env_string]
    metadata = {
        "name": name, "cmd": cmd, "env": spec["env"], "binary": spec["binary"],
        "binary_sha256": sha256(Path(spec["binary"])), "profile_sha256": sha256(profile),
        "started_unix": time.time(), "mem_available_before_mib": available_mib(),
    }
    (arm_dir / "arm.json").write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n")
    print(f"START {name} binary={spec['binary']} env={env_string}", flush=True)
    with (arm_dir / "driver.log").open("w") as log:
        proc = subprocess.Popen(cmd, cwd=REPO, env=env, stdout=log, stderr=subprocess.STDOUT,
                                start_new_session=True)
        try:
            rc = proc.wait(timeout=1200)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=30)
            raise RuntimeError(f"{name}: arm timed out")
    metadata["finished_unix"] = time.time()
    metadata["returncode"] = rc
    metadata["mem_available_after_mib"] = available_mib()
    (arm_dir / "arm.json").write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n")
    if rc != 0:
        raise RuntimeError(f"{name}: runner exited {rc}; see {arm_dir / 'driver.log'}")
    if available_mib() < 8192:
        raise RuntimeError(f"{name}: MemAvailable below 8 GiB after arm")
    result = validate_arm(spec, out)
    print(f"OK {name} mean={result['decode_mean_tps']:.3f} median={result['decode_median_tps']:.3f} "
          f"rates={result['decode_rates_tps']} ram_min={result['ram']['min_available_mib']}", flush=True)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--allow-powersave", action="store_true")
    parser.add_argument("--arms", help="Comma-separated subset of the standard arm names")
    parser.add_argument("--pin-mode", choices=("map", "alloc"), help="Override pin mode on arms that pin experts")
    parser.add_argument("--miss-stats", action="store_true", help="Enable NC_HTTP_MISS_STATS=1 on mechanism arms")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = args.out or RUNS / stamp
    out.mkdir(parents=True, exist_ok=False)
    lock_file = LOCK.open("w")
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise RuntimeError(f"Benchmark lock is held: {LOCK}")
    pre = preflight(require_governor=not args.allow_powersave, require_unit=not args.dry_run)
    (out / "preflight.json").write_text(json.dumps(pre, indent=2, sort_keys=True) + "\n")
    specs = arm_specs()
    if args.arms:
        wanted = args.arms.split(",")
        unknown = sorted(set(wanted) - {s["name"] for s in specs})
        if unknown:
            raise RuntimeError(f"Unknown arms: {unknown}")
        specs = [s for s in specs if s["name"] in wanted]
    if args.pin_mode:
        for spec in specs:
            if spec["pin_gb"] is not None:
                spec["env"]["NC_PIN_MODE"] = args.pin_mode
                spec["env"]["NC_PIN_RAM_FLOOR_GB"] = "8"
    if args.miss_stats:
        for spec in specs:
            if spec["mechanism"]:
                spec["env"]["NC_HTTP_MISS_STATS"] = "1"
    if args.dry_run:
        (out / "plan.json").write_text(json.dumps(specs, indent=2, sort_keys=True) + "\n")
        print(json.dumps({"dry_run": True, "out": str(out), "arms": [s["name"] for s in specs]}, indent=2))
        return 0
    results = []
    try:
        for spec in specs:
            results.append(execute_arm(spec, out, FROZEN_PROFILE))
            (out / "partial-summary.json").write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
        completed = {r["name"] for r in results}
        champion_names = [n for n in ("ref_champ_a", "cand_off", "ref_champ_b") if n in completed]
        mechanism_names = [n for n in ("mech_a1", "mech_c1", "mech_b1", "mech_c2", "mech_a2") if n in completed]
        parity = compare_outputs(champion_names, out) if len(champion_names) > 1 else {"pass": True, "skipped": True}
        mechanism_parity = compare_outputs(mechanism_names, out) if len(mechanism_names) > 1 else {"pass": True, "skipped": True}
        if not parity["pass"] or not mechanism_parity["pass"]:
            raise RuntimeError(f"Correctness output parity failed: champion={parity}, mechanism={mechanism_parity}")
        summary = {
            "out": str(out), "preflight": pre, "arms": results,
            "default_off_parity": parity, "mechanism_output_parity": mechanism_parity,
            "counter_receipt_present": any(r["counter_receipt_present"] for r in results),
            "status": "measured_correctness_parity_pass_default_off_teacher_forced_pass_mechanism_quality_and_counters_unverified",
        }
        (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        with (PERF / "ledger.jsonl").open("a") as ledger:
            for result in results:
                ledger.write(json.dumps({"run": str(out), **result}, sort_keys=True) + "\n")
        print("BRACKET COMPLETE", json.dumps({"out": str(out), "status": summary["status"]}), flush=True)
        return 0
    except Exception as exc:
        failure = {"out": str(out), "status": "aborted", "error": str(exc), "completed": results}
        (out / "ABORTED.json").write_text(json.dumps(failure, indent=2, sort_keys=True) + "\n")
        with (PERF / "ledger.jsonl").open("a") as ledger:
            ledger.write(json.dumps(failure, sort_keys=True) + "\n")
        print(f"ABORTED: {exc}", flush=True)
        return 2
    finally:
        fcntl.flock(lock_file, fcntl.LOCK_UN)
        lock_file.close()


if __name__ == "__main__":
    raise SystemExit(main())
