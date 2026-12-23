#!/usr/bin/env python3
"""Exact-hash teacher-forced quality gates for the Wave 10 prefill bracket.

The default mode is a dry run. Only ``--execute`` launches a scorer, and the
supervisor must provide the approved GPU window and outer benchmark lock.

Bracket drivers must call ``validate_bracket_receipts()`` before their first
arm. It raises ``QualityGateError`` for missing, malformed, failed, stale, or
wrong-hash default/mechanism receipts; it never treats a dry run as a pass.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from typing import Any, Mapping

SCHEMA_VERSION = 1
PERF = Path(__file__).resolve().parents[2]
REPO = Path("<L3MS_ROOT>")
RECEIPT_DIR = PERF / "receipts/nemo-prefill-quality"
DEFAULT_RECEIPT = RECEIPT_DIR / "default.json"
MECHANISM_RECEIPT = RECEIPT_DIR / "mechanism.json"
LOCK = RECEIPT_DIR / ".quality.lock"

REFERENCE_BINARY = REPO / "vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk"
CANDIDATE_BINARY = Path(
    "<L3MS_ROOT>-wt/nemochonk-prefill-port/build-prefill-direct/strata-nemochonk"
)
REFERENCE_SHA256 = "035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4"
CANDIDATE_SHA256 = "36abc9cf61a9de1c6da205e2a97f54f35af43ac75c1aecb2bfe9a836b56d0f5a"
MASTER_PROFILE = PERF / "frozen-nemochonk-calibrated.eprof"
TOKEN_DIR = Path("<DEV_ROOT>/kld-tmp/nemochonk/tok")
MODEL = "<MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf"

EXPECTED_TOKEN_IDS = 2048
EXPECTED_SCORED_POSITIONS = 1023
RAM_FLOOR_MIB = 8192
ARENA_GIB = 8
ARENA_LOAD_MIN_MIB = 16384
ARM_TIMEOUT_S = 900
RAM_SAMPLE_S = 0.5
CLEANUP_GRACE_S = 10
ALLOWANCE_FORMULA = "floor + 2*ceil(sqrt(floor+1)) + 2"

ARM_NAMES = {
    "default": ("ref_a", "cand_off", "ref_b"),
    "mechanism": ("matched_pre", "direct", "matched_post"),
}
COMMON_ENV = {
    "NC_RAW_MMAP_EXPERTS": "1",
    "NC_GPU_RAW_CONVERT": "1",
    "NC_VRAM_TRIM": "1",
    "NC_DEVICE_ROUTE": "1",
    "NC_EVICT_DENSE_CACHE": "1",
    "NC_DECODE_PCIE_FRAC": "0",
}
MECHANISM_ENV = {
    **COMMON_ENV,
    "NC_PIN_EXPERTS_GB": "8",
    "NC_PIN_MODE": "alloc",
    "NC_PIN_RAM_FLOOR_GB": "8",
    "STRATA_PCIE_COLD_PREFILL": "1",
    "NC_HTTP_MISS_STATS": "1",
}
MANAGED_ENV = tuple(
    sorted(
        set(COMMON_ENV)
        | set(MECHANISM_ENV)
        | {
            "NC_PREFILL_DIRECT_PIN",
            "NC_EPROF_SAVE",
            "NC_DECODE_GPU_MISS_OVERLAP",
            "NC_DECODE_GPU_MISS_MAX",
        }
    )
)
MISS_FIELDS = ("lookups", "vram_hits", "peer_hits", "cpu_misses", "gpu_fetches", "promotions")
DIRECT_FIELDS = ("direct_experts", "direct_bytes", "fallback_experts", "fallback_bytes")


class QualityGateError(RuntimeError):
    """A quality receipt or arm is missing, invalid, or bound to the wrong identity."""


class ArmInvalid(QualityGateError):
    def __init__(self, receipt: dict[str, Any]):
        self.receipt = receipt
        super().__init__(f"{receipt.get('name')}: {'; '.join(receipt.get('errors', []))}")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def is_sha256(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def write_json(path: Path, payload: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, path)


def read_json(path: Path) -> Any:
    try:
        return json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise QualityGateError(f"Missing or malformed JSON receipt: {path}: {exc}") from exc


def ensure_within(path: Path, root: Path) -> Path:
    resolved = Path(path).resolve()
    try:
        resolved.relative_to(Path(root).resolve())
    except ValueError as exc:
        raise QualityGateError(f"Path escapes authorized root {root}: {resolved}") from exc
    return resolved


def available_mib() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    raise QualityGateError("MemAvailable is missing from /proc/meminfo")


def expected_env(phase: str, name: str) -> dict[str, str]:
    if phase not in ARM_NAMES or name not in ARM_NAMES[phase]:
        raise QualityGateError(f"Unknown phase/arm: {phase}/{name}")
    env = dict(COMMON_ENV if phase == "default" else MECHANISM_ENV)
    if name == "direct":
        env["NC_PREFILL_DIRECT_PIN"] = "1"
    return env


def expected_binary(phase: str, name: str) -> tuple[Path, str]:
    if phase not in ARM_NAMES or name not in ARM_NAMES[phase]:
        raise QualityGateError(f"Unknown phase/arm: {phase}/{name}")
    if phase == "default" and name in ("ref_a", "ref_b"):
        return REFERENCE_BINARY, REFERENCE_SHA256
    return CANDIDATE_BINARY, CANDIDATE_SHA256


def build_command(binary: Path, profile: Path, tokens: Path, score_out: Path) -> list[str]:
    return [
        str(binary),
        "--model", MODEL,
        "--ctx", "2176",
        "--chunk", "128",
        "--cuda-graph", "0",
        "--vram-reserve-gb", "0.375",
        "--cpu-threads", "10",
        "--promote", "3",
        "--expert-profile", str(profile),
        "--score-tokens", str(tokens),
        "--score-out", str(score_out),
    ]


def arm_specs(phase: str, out: Path, tokens: Path) -> list[dict[str, Any]]:
    specs = []
    for name in ARM_NAMES[phase]:
        binary, expected_hash = expected_binary(phase, name)
        arm_dir = Path(out) / name
        profile = arm_dir / "profile.eprof"
        score_out = arm_dir / "top1.hashes"
        specs.append(
            {
                "phase": phase,
                "name": name,
                "arm_dir": str(arm_dir),
                "binary": str(binary),
                "expected_binary_sha256": expected_hash,
                "env": expected_env(phase, name),
                "profile": str(profile),
                "score_out": str(score_out),
                "cmd": build_command(binary, profile, Path(tokens), score_out),
                "arena_gb": ARENA_GIB if phase == "mechanism" else None,
                "direct": name == "direct",
            }
        )
    return specs


def sanitized_env(arm_env: Mapping[str, str], base_env: Mapping[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ if base_env is None else base_env)
    for key in MANAGED_ENV:
        env.pop(key, None)
    env.update(arm_env)
    if "NC_EPROF_SAVE" in env:
        raise QualityGateError("NC_EPROF_SAVE must be unset")
    return env


def option_value(cmd: list[str], flag: str) -> str | None:
    try:
        index = cmd.index(flag)
        return cmd[index + 1]
    except (ValueError, IndexError):
        return None


def command_errors(cmd: Any) -> list[str]:
    if not isinstance(cmd, list) or not cmd or not all(isinstance(part, str) for part in cmd):
        return ["cmd is not a nonempty string array"]
    errors = []
    expected_options = {
        "--model": MODEL,
        "--ctx": "2176",
        "--chunk": "128",
        "--cuda-graph": "0",
        "--vram-reserve-gb": "0.375",
        "--cpu-threads": "10",
        "--promote": "3",
    }
    for flag, expected in expected_options.items():
        if option_value(cmd, flag) != expected:
            errors.append(f"{flag} must be {expected}")
    for flag in ("--expert-profile", "--score-tokens", "--score-out"):
        if not option_value(cmd, flag):
            errors.append(f"missing {flag}")
    for part in cmd:
        if part == "--mtp" or part.startswith("--mtp-") or part.startswith("--mtp="):
            errors.append("MTP flags are forbidden")
        if part == "--lookup" or part.startswith("--lookup-") or part.startswith("--lookup="):
            errors.append("lookup flags are forbidden")
    return sorted(set(errors))


def combine_tokens(token_dir: Path, out: Path) -> dict[str, Any]:
    ids: list[int] = []
    chunks = []
    for name in ("chunk0.tok", "chunk1.tok"):
        path = Path(token_dir) / name
        raw = path.read_bytes()
        text = raw.decode().strip()
        parts = [part for part in re.split(r"[,\s]+", text) if part]
        try:
            chunk_ids = [int(part, 10) for part in parts]
        except ValueError as exc:
            raise QualityGateError(f"Non-integer teacher-forced token in {path}") from exc
        if any(token < 0 for token in chunk_ids):
            raise QualityGateError(f"Negative teacher-forced token in {path}")
        ids.extend(chunk_ids)
        chunks.append({"path": str(path), "count": len(chunk_ids), "sha256": hashlib.sha256(raw).hexdigest()})
    if len(ids) != EXPECTED_TOKEN_IDS:
        raise QualityGateError(f"Expected {EXPECTED_TOKEN_IDS} teacher-forced IDs, got {len(ids)}")
    combined = Path(out) / "combined.tok"
    combined.write_text(",".join(map(str, ids)) + "\n")
    return {
        "path": str(combined),
        "count": len(ids),
        "sha256": sha256(combined),
        "token_ids_sha256": canonical_sha256(ids),
        "chunks": chunks,
    }


def parse_top1(path: Path, expected_positions: int = EXPECTED_SCORED_POSITIONS) -> dict[int, int]:
    rows: dict[int, int] = {}
    for line_number, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) < 5:
            raise QualityGateError(f"{path}:{line_number}: malformed top-1 row")
        try:
            position = int(parts[1])
            token_hash = int(parts[4])
        except ValueError as exc:
            raise QualityGateError(f"{path}:{line_number}: non-integer top-1 row") from exc
        if position in rows:
            raise QualityGateError(f"{path}:{line_number}: duplicate scored position {position}")
        rows[position] = token_hash
    if len(rows) != expected_positions:
        raise QualityGateError(f"{path}: expected {expected_positions} scored positions, got {len(rows)}")
    return rows


def position_set_sha256(rows: Mapping[int, int]) -> str:
    return canonical_sha256(sorted(rows))


def validate_position_sets(
    maps: Mapping[str, Mapping[int, int]], expected_positions: int = EXPECTED_SCORED_POSITIONS
) -> str:
    if not maps:
        raise QualityGateError("No scored arms were supplied")
    for name, rows in maps.items():
        if len(rows) != expected_positions:
            raise QualityGateError(f"{name}: expected {expected_positions} positions, got {len(rows)}")
    names = list(maps)
    reference_name = names[0]
    reference = set(maps[reference_name])
    for name in names[1:]:
        positions = set(maps[name])
        if positions != reference:
            missing = sorted(reference - positions)
            extra = sorted(positions - reference)
            raise QualityGateError(
                f"Position-set mismatch: {reference_name} vs {name}; "
                f"missing={missing[:100]} extra={extra[:100]}"
            )
    return position_set_sha256(maps[reference_name])


def discordance(
    left: Mapping[int, int],
    right: Mapping[int, int],
    expected_positions: int = EXPECTED_SCORED_POSITIONS,
) -> dict[str, Any]:
    validate_position_sets({"left": left, "right": right}, expected_positions)
    positions = sorted(position for position in left if left[position] != right[position])
    return {
        "count": len(positions),
        "total": len(left),
        "positions_first_100": positions[:100],
        "positions_sha256": canonical_sha256(positions),
    }


def noise_allowance(floor: int) -> int:
    if isinstance(floor, bool) or not isinstance(floor, int) or floor < 0:
        raise QualityGateError(f"Invalid noise floor: {floor!r}")
    return floor + 2 * math.ceil(math.sqrt(floor + 1)) + 2


def allowance_policy(phase: str) -> dict[str, Any]:
    if phase == "default":
        floor_pair = ["ref_a", "ref_b"]
        candidate_pairs = [["ref_a", "cand_off"], ["ref_b", "cand_off"]]
    elif phase == "mechanism":
        floor_pair = ["matched_pre", "matched_post"]
        candidate_pairs = [["matched_pre", "direct"], ["matched_post", "direct"]]
    else:
        raise QualityGateError(f"Unknown phase: {phase}")
    return {
        "version": "existing-teacher-forced-v1",
        "formula": ALLOWANCE_FORMULA,
        "units": "discordant teacher-forced top-1 positions out of 1023",
        "floor_pair": floor_pair,
        "candidate_pairs": candidate_pairs,
        "pass_rule": "every candidate-pair discordance must be <= the derived allowance",
        "pre_registered_before_results": True,
        "rationale": (
            "The existing binomial-style repeat-noise allowance is fixed before execution. "
            "The repeat/control floor selects only the formula input; candidate results never tune it."
        ),
    }


def comparison_key(pair: list[str] | tuple[str, str]) -> str:
    return f"{pair[0]}__{pair[1]}"


def evaluate_phase(phase: str, maps: Mapping[str, Mapping[int, int]]) -> dict[str, Any]:
    expected_names = set(ARM_NAMES[phase])
    if set(maps) != expected_names:
        raise QualityGateError(f"{phase}: expected arms {sorted(expected_names)}, got {sorted(maps)}")
    position_hash = validate_position_sets(maps)
    policy = allowance_policy(phase)
    pairs = [policy["floor_pair"], *policy["candidate_pairs"]]
    comparisons = {
        comparison_key(pair): discordance(maps[pair[0]], maps[pair[1]])
        for pair in pairs
    }
    floor_key = comparison_key(policy["floor_pair"])
    floor = comparisons[floor_key]["count"]
    allowance = noise_allowance(floor)
    candidate_assessments = {}
    for pair in policy["candidate_pairs"]:
        key = comparison_key(pair)
        count = comparisons[key]["count"]
        candidate_assessments[key] = {
            "count": count,
            "allowance": allowance,
            "pass": count <= allowance,
        }
    passed = all(item["pass"] for item in candidate_assessments.values())
    result = {
        "pass": passed,
        "status": "pass" if passed else "fail",
        "scored_positions": EXPECTED_SCORED_POSITIONS,
        "position_set_sha256": position_hash,
        "floor_pair": policy["floor_pair"],
        "floor_discordances": floor,
        "noise_allowance_discordances": allowance,
        "allowance_formula": ALLOWANCE_FORMULA,
        "allowance_policy": policy,
        "comparisons": comparisons,
        "candidate_assessments": candidate_assessments,
        "quality_metric": "teacher-forced top-1 hash parity",
        "kld_status": "unmeasured",
        "note": "Top-1 parity only; this is not a candidate KLD result.",
    }
    if phase == "default":
        result["reference_repeat_floor_discordances"] = floor
    else:
        result["matched_control_floor_discordances"] = floor
    return result


def counter_rows(log: str, prefix: str, fields: tuple[str, ...]) -> tuple[list[dict[str, int]], int]:
    rows = []
    malformed = 0
    for line in log.splitlines():
        if not line.startswith(prefix):
            continue
        values: dict[str, int] = {}
        for token in line[len(prefix):].split():
            key, separator, value = token.partition("=")
            if separator and key in fields and re.fullmatch(r"\d+", value):
                values[key] = int(value)
        if all(field in values for field in fields):
            rows.append(values)
        else:
            malformed += 1
    return rows, malformed


def validate_engine_log(spec: Mapping[str, Any], log: str) -> dict[str, Any]:
    errors: list[str] = []
    direct_failed = "direct converter launch FAILED" in log
    clamped = "alloc mode clamped" in log
    cuda_markers = [
        marker
        for marker in ("cudaHostRegister failed", "cudaHostAlloc failed", "CUDA error", "FAIL-CLOSED")
        if marker in log
    ]
    if direct_failed:
        errors.append("direct converter launch FAILED receipt invalidates the arm")
    if clamped:
        errors.append("alloc-mode clamp receipt invalidates the arm")
    if cuda_markers:
        errors.append(f"CUDA/fail-closed receipts invalidate the arm: {cuda_markers}")

    pin_lines = [line for line in log.splitlines() if line.startswith("[nc] pin_experts: mode=")]
    parsed_pins = []
    for line in pin_lines:
        match = re.search(r"mode=(\S+) budget=([0-9.]+) GiB pinned=([0-9.]+) GiB", line)
        if match:
            parsed_pins.append(
                {"mode": match.group(1), "budget_gib": float(match.group(2)), "pinned_gib": float(match.group(3))}
            )
    if spec.get("arena_gb") == ARENA_GIB:
        full_arena = [
            pin for pin in parsed_pins
            if pin["mode"] == "alloc"
            and abs(pin["budget_gib"] - ARENA_GIB) < 0.005
            and abs(pin["pinned_gib"] - ARENA_GIB) < 0.005
        ]
        if not full_arena:
            errors.append("missing alloc-mode receipt for the requested unclamped 8.00 GiB arena")

    miss_rows, malformed_miss = counter_rows(log, "[nc-miss-stats]", MISS_FIELDS)
    direct_rows, malformed_direct = counter_rows(log, "[nc-prefill-direct-stats]", DIRECT_FIELDS)
    armed_lines = [line for line in log.splitlines() if "[nc] prefill_direct_pin: ARMED" in line]
    # --score-tokens does not traverse the HTTP request-end counter path. Parse
    # counter lines when present, but do not invent a receipt requirement here.
    if malformed_miss:
        errors.append(f"malformed miss-stats receipts: {malformed_miss}")
    if malformed_direct:
        errors.append(f"malformed direct-stats receipts: {malformed_direct}")

    if spec.get("direct"):
        if not armed_lines:
            errors.append("direct arm has no prefill_direct_pin ARMED receipt")
        else:
            required = (
                "arena=8.00 GiB",
                "UVA=identity-ok",
                "ram_floor=8.0 GiB",
                "NC_DECODE_PCIE_FRAC=0 (parsed 0.000)",
                "STRATA_PCIE_COLD_PREFILL=1 (mode 1;",
            )
            missing = [text for text in required if text not in armed_lines[-1]]
            if missing:
                errors.append(f"direct ARMED receipt mismatch: {missing}")
        positive_direct = [
            row for row in direct_rows if row["direct_experts"] > 0 and row["direct_bytes"] > 0
        ]
        nonzero_miss = [row for row in miss_rows if row["lookups"] > 0]
        if positive_direct and nonzero_miss:
            direct = positive_direct[-1]
            miss = nonzero_miss[-1]
            if direct["direct_experts"] + direct["fallback_experts"] > miss["cpu_misses"]:
                errors.append("direct+fallback entries exceed cpu_expert_misses lookups")
    else:
        if armed_lines:
            errors.append("control/reference arm emitted a direct ARMED receipt")
        if direct_rows or "[nc-prefill-direct-stats]" in log:
            errors.append("control/reference arm emitted direct-stats receipts")

    return {
        "valid": not errors,
        "errors": errors,
        "direct_launch_failed": direct_failed,
        "alloc_clamped": clamped,
        "cuda_markers": cuda_markers,
        "pin_receipts": pin_lines,
        "armed_receipts": armed_lines,
        "miss_stats": miss_rows,
        "direct_stats": direct_rows,
    }


def signal_process_group(process: subprocess.Popen, sig: signal.Signals) -> bool:
    if process.poll() is not None:
        return False
    try:
        os.killpg(process.pid, sig)
        return True
    except ProcessLookupError:
        return False


def terminate_and_drain(process: subprocess.Popen, reason: str) -> dict[str, Any]:
    receipt: dict[str, Any] = {"reason": reason, "sigterm": False, "sigkill": False}
    receipt["sigterm"] = signal_process_group(process, signal.SIGTERM)
    try:
        process.wait(timeout=CLEANUP_GRACE_S)
    except subprocess.TimeoutExpired:
        receipt["sigkill"] = signal_process_group(process, signal.SIGKILL)
        process.wait(timeout=5)
    receipt["returncode"] = process.returncode
    return receipt


def run_scorer(
    spec: Mapping[str, Any],
    env: Mapping[str, str],
    before_mib: int,
    mem_reader: Any = available_mib,
) -> dict[str, Any]:
    arm_dir = Path(spec["arm_dir"])
    stdout_path = arm_dir / "stdout.log"
    stderr_path = arm_dir / "stderr.log"
    started = time.monotonic()
    minimum = before_mib
    samples = 1
    ram_violation = None
    timed_out = False
    cleanup = None
    with stdout_path.open("w") as stdout, stderr_path.open("w") as stderr:
        process = subprocess.Popen(
            list(spec["cmd"]),
            cwd=REPO,
            env=dict(env),
            stdout=stdout,
            stderr=stderr,
            start_new_session=True,
        )
        deadline = started + ARM_TIMEOUT_S
        try:
            while True:
                try:
                    returncode = process.wait(timeout=RAM_SAMPLE_S)
                    break
                except subprocess.TimeoutExpired:
                    now = time.monotonic()
                    current = mem_reader()
                    minimum = min(minimum, current)
                    samples += 1
                    if current < RAM_FLOOR_MIB:
                        ram_violation = current
                        cleanup = terminate_and_drain(process, "ram-watchdog")
                        returncode = process.returncode
                        break
                    if now >= deadline:
                        timed_out = True
                        cleanup = terminate_and_drain(process, "timeout")
                        returncode = process.returncode
                        break
        except BaseException:
            if process.poll() is None:
                cleanup = terminate_and_drain(process, "exception")
            raise
    return {
        "returncode": returncode,
        "elapsed_s": round(time.monotonic() - started, 3),
        "ram_min_mib": minimum,
        "ram_samples": samples,
        "ram_violation_mib": ram_violation,
        "timed_out": timed_out,
        "cleanup": cleanup,
        "stdout_path": str(stdout_path),
        "stderr_path": str(stderr_path),
    }


def add_error(receipt: dict[str, Any], message: str) -> None:
    if message not in receipt["errors"]:
        receipt["errors"].append(message)


def execute_arm(
    spec: Mapping[str, Any],
    tokens: Mapping[str, Any],
    master_profile: Path,
    master_hash: str,
    binary_hash: str,
    mem_reader: Any = available_mib,
) -> dict[str, Any]:
    arm_dir = Path(spec["arm_dir"])
    arm_dir.mkdir(parents=True, exist_ok=False)
    profile = Path(spec["profile"])
    score_out = Path(spec["score_out"])
    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "phase": spec["phase"],
        "name": spec["name"],
        "binary": spec["binary"],
        "binary_sha256": binary_hash,
        "expected_binary_sha256": spec["expected_binary_sha256"],
        "env": dict(spec["env"]),
        "cmd": list(spec["cmd"]),
        "arena_gb": spec["arena_gb"],
        "direct": spec["direct"],
        "nc_eprof_save_unset": True,
        "profile_path": str(profile),
        "master_profile_path": str(master_profile),
        "master_profile_sha256_before": master_hash,
        "tokens_sha256": tokens["sha256"],
        "token_ids_sha256": tokens["token_ids_sha256"],
        "score_out": str(score_out),
        "errors": [],
        "valid": False,
    }
    try:
        shutil.copyfile(master_profile, profile)
        initial_profile_hash = sha256(profile)
        result["profile_initial_sha256"] = initial_profile_hash
        if initial_profile_hash != master_hash:
            raise QualityGateError("private profile copy differs from the frozen master")
        before = mem_reader()
        required_before = ARENA_LOAD_MIN_MIB if spec.get("arena_gb") == ARENA_GIB else RAM_FLOOR_MIB
        result["ram_before_mib"] = before
        result["ram_required_before_mib"] = required_before
        if before < required_before:
            raise QualityGateError(f"MemAvailable {before} MiB is below load requirement {required_before} MiB")
        env = sanitized_env(spec["env"])
        process_receipt = run_scorer(spec, env, before, mem_reader)
        result.update(process_receipt)
        if result.get("timed_out"):
            add_error(result, "scorer timed out")
        if result.get("ram_violation_mib") is not None:
            add_error(result, f"RAM watchdog fired at {result['ram_violation_mib']} MiB")
        if result.get("returncode") != 0:
            add_error(result, f"scorer exited {result.get('returncode')}")
        log = ""
        for key in ("stdout_path", "stderr_path"):
            path = Path(result[key])
            text = path.read_text(errors="replace")
            result[f"{key.removesuffix('_path')}_sha256"] = sha256(path)
            log += text + "\n"
        log_checks = validate_engine_log(spec, log)
        result["log_checks"] = log_checks
        for error in log_checks["errors"]:
            add_error(result, error)
        if not score_out.is_file() or score_out.stat().st_size == 0:
            add_error(result, "missing or empty top-1 hash output")
        else:
            result["hashes_sha256"] = sha256(score_out)
            rows = parse_top1(score_out)
            result["scored_positions"] = len(rows)
            result["position_set_sha256"] = position_set_sha256(rows)
    except Exception as exc:
        add_error(result, str(exc))
    finally:
        try:
            after = mem_reader()
            result["ram_after_mib"] = after
            if after < RAM_FLOOR_MIB:
                add_error(result, f"MemAvailable after arm is {after} MiB")
        except Exception as exc:
            add_error(result, f"failed to sample final MemAvailable: {exc}")
        if result.get("ram_min_mib", RAM_FLOOR_MIB) < RAM_FLOOR_MIB:
            add_error(result, f"minimum MemAvailable is {result.get('ram_min_mib')} MiB")
        try:
            result["binary_sha256_after"] = sha256(Path(spec["binary"]))
            if result["binary_sha256_after"] != spec["expected_binary_sha256"]:
                add_error(result, "binary hash changed or differs from the exact expected SHA")
        except Exception as exc:
            add_error(result, f"failed to hash binary after arm: {exc}")
        try:
            result["master_profile_sha256_after"] = sha256(master_profile)
            if result["master_profile_sha256_after"] != master_hash:
                add_error(result, "master profile hash changed")
        except Exception as exc:
            add_error(result, f"failed to hash master profile after arm: {exc}")
        if profile.is_file():
            result["profile_final_sha256"] = sha256(profile)
        if not is_sha256(result.get("profile_final_sha256")):
            add_error(result, "missing final private-profile hash")
        result["valid"] = not result["errors"]
        write_json(arm_dir / "result.json", result)
    if not result["valid"]:
        raise ArmInvalid(result)
    return result


def preflight(out: Path) -> dict[str, Any]:
    identities = (
        (REFERENCE_BINARY, REFERENCE_SHA256, "reference"),
        (CANDIDATE_BINARY, CANDIDATE_SHA256, "candidate"),
    )
    binaries = {}
    for path, expected, role in identities:
        if not path.is_file():
            raise QualityGateError(f"Missing {role} binary: {path}")
        actual = sha256(path)
        if actual != expected:
            raise QualityGateError(f"{role} binary hash mismatch: {path}: {actual} != {expected}")
        binaries[role] = {"path": str(path), "sha256": actual}
    for path in (Path(MODEL), MASTER_PROFILE, TOKEN_DIR / "chunk0.tok", TOKEN_DIR / "chunk1.tok"):
        if not path.is_file():
            raise QualityGateError(f"Required input is missing: {path}")
    memory = available_mib()
    if memory < RAM_FLOOR_MIB:
        raise QualityGateError(f"MemAvailable {memory} MiB is below {RAM_FLOOR_MIB} MiB")
    tokens = combine_tokens(TOKEN_DIR, out)
    return {
        "status": "pass",
        "checked_utc": utc_now(),
        "binaries": binaries,
        "reference_binary_sha256": binaries["reference"]["sha256"],
        "candidate_binary_sha256": binaries["candidate"]["sha256"],
        "model_path": MODEL,
        "master_profile_path": str(MASTER_PROFILE),
        "master_profile_sha256": sha256(MASTER_PROFILE),
        "mem_available_mib": memory,
        "tokens": tokens,
        "external_supervisor_preflight_required": (
            "approved GPU window, router inactive, GPU idle, performance governor, native tests, outer GPU lock"
        ),
    }


def build_plan(phase: str, out: Path, execute: bool) -> dict[str, Any]:
    tokens = Path(out) / "combined.tok"
    return {
        "schema_version": SCHEMA_VERSION,
        "phase": phase,
        "mode": "execute" if execute else "dry-run",
        "execute": execute,
        "created_utc": utc_now(),
        "pre_registered_before_results": True,
        "expected_reference_binary_sha256": REFERENCE_SHA256,
        "expected_candidate_binary_sha256": CANDIDATE_SHA256,
        "reference_binary": str(REFERENCE_BINARY),
        "candidate_binary": str(CANDIDATE_BINARY),
        "master_profile": str(MASTER_PROFILE),
        "token_dir": str(TOKEN_DIR),
        "expected_token_ids": EXPECTED_TOKEN_IDS,
        "expected_scored_positions": EXPECTED_SCORED_POSITIONS,
        "ram_floor_mib": RAM_FLOOR_MIB,
        "arena_load_min_mib": ARENA_LOAD_MIN_MIB,
        "arm_timeout_s": ARM_TIMEOUT_S,
        "allowance_policy": allowance_policy(phase),
        "arms": arm_specs(phase, out, tokens),
    }


def run_phase(phase: str, out: Path, execute: bool) -> int:
    out = ensure_within(out, RECEIPT_DIR)
    if out == RECEIPT_DIR.resolve():
        raise QualityGateError("--out must name a run subdirectory, not the receipt root")
    out.mkdir(parents=True, exist_ok=False)
    plan = build_plan(phase, out, execute)
    plan_path = out / "plan.json"
    write_json(plan_path, plan)
    plan_hash = sha256(plan_path)
    if not execute:
        for spec in plan["arms"]:
            print(f"{spec['name']} env: {shlex.join(f'{key}={value}' for key, value in spec['env'].items())}")
            print(f"{spec['name']} cmd: {shlex.join(spec['cmd'])}")
        print(json.dumps({"dry_run": True, "phase": phase, "out": str(out), "plan_sha256": plan_hash}, indent=2))
        return 0

    write_json(
        RECEIPT_DIR / f"{phase}.json",
        {
            "schema_version": SCHEMA_VERSION,
            "phase": phase,
            "mode": "execute",
            "status": "running",
            "pass": False,
            "created_utc": utc_now(),
            "out": str(out),
            "candidate_binary_sha256": None,
            "expected_candidate_binary_sha256": CANDIDATE_SHA256,
            "pre_registered_plan": str(plan_path),
            "pre_registered_plan_sha256": plan_hash,
            "kld_status": "unmeasured",
        },
    )
    results: list[dict[str, Any]] = []
    pre: dict[str, Any] | None = None
    try:
        pre = preflight(out)
        write_json(out / "preflight.json", pre)
        tokens = pre["tokens"]
        master_hash = pre["master_profile_sha256"]
        maps: dict[str, dict[int, int]] = {}
        for spec in plan["arms"]:
            role = "reference" if spec["name"] in ("ref_a", "ref_b") else "candidate"
            result = execute_arm(
                spec,
                tokens,
                MASTER_PROFILE,
                master_hash,
                pre["binaries"][role]["sha256"],
            )
            results.append(result)
            maps[spec["name"]] = parse_top1(Path(spec["score_out"]))
            write_json(out / "partial-summary.json", {"phase": phase, "arms": results, "complete": False})
        evaluation = evaluate_phase(phase, maps)
        final_master_hash = sha256(MASTER_PROFILE)
        final_token_hash = sha256(Path(tokens["path"]))
        if final_master_hash != master_hash:
            raise QualityGateError("master profile changed during the phase")
        if final_token_hash != tokens["sha256"]:
            raise QualityGateError("combined teacher-forced tokens changed during the phase")
        summary = {
            "schema_version": SCHEMA_VERSION,
            "phase": phase,
            "mode": "execute",
            "created_utc": utc_now(),
            "out": str(out),
            "candidate_binary_sha256": pre["candidate_binary_sha256"],
            "reference_binary_sha256": pre["reference_binary_sha256"],
            "master_profile_path": str(MASTER_PROFILE),
            "master_profile_sha256": master_hash,
            "master_profile_final_sha256": final_master_hash,
            "tokens": tokens,
            "tokens_sha256": tokens["sha256"],
            "token_ids_sha256": tokens["token_ids_sha256"],
            "pre_registered_plan": str(plan_path),
            "pre_registered_plan_sha256": plan_hash,
            "preflight": pre,
            "arms": results,
            **evaluation,
        }
        write_json(out / "summary.json", summary)
        write_json(RECEIPT_DIR / f"{phase}.json", summary)
        print(
            "TEACHER-FORCED",
            json.dumps(
                {
                    "phase": phase,
                    "pass": summary["pass"],
                    "floor": summary["floor_discordances"],
                    "allowance": summary["noise_allowance_discordances"],
                    "comparisons": {key: value["count"] for key, value in summary["comparisons"].items()},
                    "receipt": str(RECEIPT_DIR / f"{phase}.json"),
                }
            ),
            flush=True,
        )
        return 0 if summary["pass"] else 2
    except Exception as exc:
        if isinstance(exc, ArmInvalid) and (not results or results[-1] is not exc.receipt):
            results.append(exc.receipt)
        failure = {
            "schema_version": SCHEMA_VERSION,
            "phase": phase,
            "mode": "execute",
            "status": "aborted",
            "pass": False,
            "created_utc": utc_now(),
            "out": str(out),
            "error": str(exc),
            "candidate_binary_sha256": pre["candidate_binary_sha256"] if pre else None,
            "expected_candidate_binary_sha256": CANDIDATE_SHA256,
            "pre_registered_plan": str(plan_path),
            "pre_registered_plan_sha256": plan_hash,
            "arms": results,
            "kld_status": "unmeasured",
        }
        write_json(out / "ABORTED.json", failure)
        write_json(RECEIPT_DIR / f"{phase}.json", failure)
        print(f"ABORTED: {exc}", flush=True)
        return 2


def require(condition: bool, message: str) -> None:
    if not condition:
        raise QualityGateError(message)


def validate_phase_receipt(
    phase: str,
    receipt: Any,
    receipt_dir: Path,
    candidate_sha256: str,
    reference_sha256: str,
) -> dict[str, Any]:
    prefix = f"{phase} quality receipt"
    require(isinstance(receipt, dict), f"{prefix} is not an object")
    require(receipt.get("schema_version") == SCHEMA_VERSION, f"{prefix}: wrong schema version")
    require(receipt.get("phase") == phase, f"{prefix}: wrong phase")
    require(receipt.get("mode") == "execute", f"{prefix}: dry-run/aborted receipt is not a pass")
    require(receipt.get("status") == "pass" and receipt.get("pass") is True, f"{prefix}: gate did not pass")
    require(receipt.get("candidate_binary_sha256") == candidate_sha256, f"{prefix}: candidate hash mismatch")
    require(receipt.get("reference_binary_sha256") == reference_sha256, f"{prefix}: reference hash mismatch")
    require(receipt.get("kld_status") == "unmeasured", f"{prefix}: KLD must remain explicitly unmeasured")
    require(receipt.get("scored_positions") == EXPECTED_SCORED_POSITIONS, f"{prefix}: wrong scored count")
    require(is_sha256(receipt.get("position_set_sha256")), f"{prefix}: invalid position-set hash")
    require(is_sha256(receipt.get("tokens_sha256")), f"{prefix}: invalid combined-token hash")
    require(is_sha256(receipt.get("token_ids_sha256")), f"{prefix}: invalid token-ID hash")
    require(is_sha256(receipt.get("master_profile_sha256")), f"{prefix}: invalid master-profile hash")
    require(
        receipt.get("master_profile_sha256") == receipt.get("master_profile_final_sha256"),
        f"{prefix}: master profile changed",
    )

    arms = receipt.get("arms")
    require(isinstance(arms, list) and all(isinstance(arm, dict) for arm in arms), f"{prefix}: arms is not an object list")
    require([arm.get("name") for arm in arms] == list(ARM_NAMES[phase]), f"{prefix}: wrong arms or arm order")
    for arm in arms:
        name = arm["name"]
        _, expected_hash = expected_binary(phase, name)
        require(arm.get("valid") is True, f"{prefix}/{name}: arm is invalid")
        require(arm.get("binary_sha256") == expected_hash, f"{prefix}/{name}: binary hash mismatch")
        require(arm.get("binary_sha256_after") == expected_hash, f"{prefix}/{name}: final binary hash mismatch")
        require(arm.get("returncode") == 0, f"{prefix}/{name}: nonzero scorer exit")
        require(arm.get("scored_positions") == EXPECTED_SCORED_POSITIONS, f"{prefix}/{name}: wrong scored count")
        require(
            arm.get("position_set_sha256") == receipt["position_set_sha256"],
            f"{prefix}/{name}: position-set hash mismatch",
        )
        require(arm.get("env") == expected_env(phase, name), f"{prefix}/{name}: environment mismatch")
        require(arm.get("nc_eprof_save_unset") is True, f"{prefix}/{name}: NC_EPROF_SAVE was not unset")
        require(not command_errors(arm.get("cmd")), f"{prefix}/{name}: invalid command: {command_errors(arm.get('cmd'))}")
        require(arm.get("cmd", [None])[0] == arm.get("binary"), f"{prefix}/{name}: cmd/binary mismatch")
        profile_arg = option_value(arm["cmd"], "--expert-profile")
        require(
            profile_arg and profile_arg.endswith(f"/{name}/profile.eprof"),
            f"{prefix}/{name}: profile is not the private arm copy",
        )
        require(profile_arg != receipt.get("master_profile_path"), f"{prefix}/{name}: master profile was passed")
        require(arm.get("tokens_sha256") == receipt["tokens_sha256"], f"{prefix}/{name}: token file hash mismatch")
        require(arm.get("token_ids_sha256") == receipt["token_ids_sha256"], f"{prefix}/{name}: token ID hash mismatch")
        require(is_sha256(arm.get("profile_initial_sha256")), f"{prefix}/{name}: missing initial profile hash")
        require(is_sha256(arm.get("profile_final_sha256")), f"{prefix}/{name}: missing final profile hash")
        require(
            arm.get("master_profile_sha256_before") == receipt["master_profile_sha256"]
            and arm.get("master_profile_sha256_after") == receipt["master_profile_final_sha256"],
            f"{prefix}/{name}: master-profile hash mismatch",
        )
        for key in ("ram_before_mib", "ram_min_mib", "ram_after_mib"):
            value = arm.get(key)
            require(isinstance(value, int) and not isinstance(value, bool), f"{prefix}/{name}: missing {key}")
            require(value >= RAM_FLOOR_MIB, f"{prefix}/{name}: {key} below 8 GiB")
        if phase == "mechanism":
            require(arm["ram_before_mib"] >= ARENA_LOAD_MIN_MIB, f"{prefix}/{name}: 8 GiB arena loaded below 16 GiB")
            log_checks = arm.get("log_checks")
            require(isinstance(log_checks, dict), f"{prefix}/{name}: engine-log checks missing")
            require(log_checks.get("valid") is True, f"{prefix}/{name}: invalid engine-log checks")
            require(log_checks.get("direct_launch_failed") is False, f"{prefix}/{name}: direct launch FAILED")
            require(log_checks.get("alloc_clamped") is False, f"{prefix}/{name}: arena clamped")

    policy = allowance_policy(phase)
    receipt_policy = receipt.get("allowance_policy")
    require(isinstance(receipt_policy, dict), f"{prefix}: allowance policy missing")
    require(receipt.get("allowance_formula") == ALLOWANCE_FORMULA, f"{prefix}: allowance formula changed")
    require(receipt_policy.get("formula") == ALLOWANCE_FORMULA, f"{prefix}: policy formula changed")
    require(receipt_policy.get("floor_pair") == policy["floor_pair"], f"{prefix}: floor pair changed")
    require(
        receipt_policy.get("candidate_pairs") == policy["candidate_pairs"],
        f"{prefix}: candidate pairs changed",
    )
    comparisons = receipt.get("comparisons")
    require(isinstance(comparisons, dict), f"{prefix}: comparisons missing")
    floor_key = comparison_key(policy["floor_pair"])
    require(floor_key in comparisons and isinstance(comparisons[floor_key], dict), f"{prefix}: floor comparison missing")
    floor = comparisons[floor_key].get("count")
    require(isinstance(floor, int) and not isinstance(floor, bool) and floor >= 0, f"{prefix}: invalid floor")
    require(receipt.get("floor_discordances") == floor, f"{prefix}: floor receipt mismatch")
    allowance = noise_allowance(floor)
    require(receipt.get("noise_allowance_discordances") == allowance, f"{prefix}: allowance was tuned or miscomputed")
    for pair in [policy["floor_pair"], *policy["candidate_pairs"]]:
        key = comparison_key(pair)
        require(key in comparisons, f"{prefix}: missing comparison {key}")
        comparison = comparisons[key]
        require(isinstance(comparison, dict), f"{prefix}/{key}: comparison is not an object")
        require(comparison.get("total") == EXPECTED_SCORED_POSITIONS, f"{prefix}/{key}: wrong comparison total")
        count = comparison.get("count")
        require(isinstance(count, int) and not isinstance(count, bool) and 0 <= count <= EXPECTED_SCORED_POSITIONS,
                f"{prefix}/{key}: invalid discordance count")
    candidate_assessments = receipt.get("candidate_assessments")
    require(isinstance(candidate_assessments, dict), f"{prefix}: candidate assessments missing")
    for pair in policy["candidate_pairs"]:
        key = comparison_key(pair)
        require(comparisons[key]["count"] <= allowance, f"{prefix}/{key}: discordance exceeds allowance")
        assessment = candidate_assessments.get(key)
        require(isinstance(assessment, dict) and assessment.get("pass") is True,
                f"{prefix}/{key}: candidate assessment is not pass")

    plan_value = receipt.get("pre_registered_plan")
    require(isinstance(plan_value, str) and plan_value, f"{prefix}: pre-registered plan missing")
    plan_path = Path(plan_value)
    if not plan_path.is_absolute():
        plan_path = receipt_dir / plan_path
    plan_path = ensure_within(plan_path, receipt_dir)
    require(plan_path.is_file(), f"{prefix}: pre-registered plan file missing")
    require(sha256(plan_path) == receipt.get("pre_registered_plan_sha256"), f"{prefix}: plan hash mismatch")
    plan = read_json(plan_path)
    require(isinstance(plan, dict), f"{prefix}: plan is not an object")
    require(plan.get("schema_version") == SCHEMA_VERSION and plan.get("phase") == phase, f"{prefix}: wrong plan identity")
    require(plan.get("mode") == "execute" and plan.get("execute") is True, f"{prefix}: plan was not an execute plan")
    require(plan.get("pre_registered_before_results") is True, f"{prefix}: plan was not pre-registered")
    require(plan.get("expected_candidate_binary_sha256") == candidate_sha256, f"{prefix}: plan candidate hash mismatch")
    require(plan.get("expected_reference_binary_sha256") == reference_sha256, f"{prefix}: plan reference hash mismatch")
    plan_policy = plan.get("allowance_policy")
    require(isinstance(plan_policy, dict), f"{prefix}: plan allowance policy missing")
    require(plan_policy.get("formula") == ALLOWANCE_FORMULA, f"{prefix}: plan formula changed")
    require(plan_policy.get("candidate_pairs") == policy["candidate_pairs"],
            f"{prefix}: plan candidate pairs changed")
    plan_arms = plan.get("arms")
    require(isinstance(plan_arms, list) and all(isinstance(arm, dict) for arm in plan_arms),
            f"{prefix}: plan arms are not an object list")
    require([arm.get("name") for arm in plan_arms] == list(ARM_NAMES[phase]),
            f"{prefix}: plan arms changed")
    for arm in plan_arms:
        name = arm["name"]
        _, expected_hash = expected_binary(phase, name)
        require(arm.get("expected_binary_sha256") == expected_hash, f"{prefix}/plan/{name}: hash changed")
        require(arm.get("env") == expected_env(phase, name), f"{prefix}/plan/{name}: env changed")
        require(not command_errors(arm.get("cmd")), f"{prefix}/plan/{name}: command changed")
    return {
        "phase": phase,
        "receipt": str(receipt_dir / f"{phase}.json"),
        "candidate_binary_sha256": candidate_sha256,
        "floor_discordances": floor,
        "noise_allowance_discordances": allowance,
    }


def validate_bracket_receipts(
    receipt_dir: Path = RECEIPT_DIR,
    candidate_sha256: str = CANDIDATE_SHA256,
    reference_sha256: str = REFERENCE_SHA256,
) -> dict[str, Any]:
    """Fail closed before a bracket; return compact evidence only when both gates pass."""
    receipt_dir = Path(receipt_dir).resolve()
    validated = {}
    for phase in ("default", "mechanism"):
        path = receipt_dir / f"{phase}.json"
        if not path.is_file():
            raise QualityGateError(f"Required {phase} quality receipt is missing: {path}")
        receipt = read_json(path)
        validated[phase] = validate_phase_receipt(
            phase, receipt, receipt_dir, candidate_sha256, reference_sha256
        )
    return {"pass": True, "candidate_sha256": candidate_sha256, "phases": validated}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=tuple(ARM_NAMES), default="default")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="print the plan without reading inputs or launching scorers")
    mode.add_argument("--execute", action="store_true", help="run scorers; requires the supervisor's approved GPU window")
    mode.add_argument("--validate-receipts", action="store_true", help="validate both fixed pass receipts and exit")
    parser.add_argument("--out", type=Path, help="run directory under receipts/nemo-prefill-quality")
    parser.add_argument("--receipt-dir", type=Path, default=RECEIPT_DIR, help="receipt root for --validate-receipts")
    args = parser.parse_args(argv)

    if args.validate_receipts:
        try:
            result = validate_bracket_receipts(args.receipt_dir)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0
        except QualityGateError as exc:
            print(f"QUALITY GATE REFUSED: {exc}", file=sys.stderr)
            return 2

    execute = args.execute
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    default_root = RECEIPT_DIR / ("runs" if execute else "dry-runs")
    out = args.out or default_root / f"{args.phase}-{stamp}"
    try:
        if not execute:
            return run_phase(args.phase, out, False)
        RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
        with LOCK.open("w") as lock_file:
            try:
                fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise QualityGateError(f"Quality-gate lock is held: {LOCK}") from exc
            return run_phase(args.phase, out, True)
    except QualityGateError as exc:
        print(f"ABORTED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
