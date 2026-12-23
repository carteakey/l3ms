#!/usr/bin/env python3
"""Wave 10 five-arm prefill bracket driver.

Dry-run is the default and launches nothing. Execute requires a supervisor
 evidence file, exact binary/profile identities, both teacher-forced pass
receipts, an outer lock, and live router/GPU/governor checks. All outputs are
confined to this driver directory. The dispatch-specific RAM policy is 12 GiB
available at every sample and 16 GiB before each pinned-arena load.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import fcntl
import importlib.util
import io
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

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TAKEOVER = HERE.parent
PERF = TAKEOVER.parent
REPO = Path("<L3MS_ROOT>")
LOCK = Path("/tmp/<WORK_DIR>")
RAM_FLOOR_MIB = 12 * 1024
PINNED_LOAD_MIN_MIB = 16 * 1024
RAM_SAMPLE_S = 0.5
SCHEMA_VERSION = 1
DEFAULT_ROUTING_MAX_DELTA = 0
DEFAULT_MATCHED_DRIFT_PCT = 0.0
ENV_ALLOWLIST = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "LD_LIBRARY_PATH")


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


manifest = load_module("_nc_driver_manifest", TAKEOVER / "manifest/manifest.py")
bench_parser = load_module("_nc_driver_parser", TAKEOVER / "parser/bench_parser.py")
quality = load_module(
    "_nc_driver_quality", PERF / "harness/prefill_bench/teacher_forced_prefill.py"
)
PROFILE_SOURCE = Path(manifest.MASTER)
MASTER_PROFILE = Path(quality.MASTER_PROFILE)
REFERENCE_BINARY = Path(quality.REFERENCE_BINARY)
CANDIDATE_BINARY = Path(quality.CANDIDATE_BINARY)
REFERENCE_SHA256 = quality.REFERENCE_SHA256
CANDIDATE_SHA256 = quality.CANDIDATE_SHA256
ARM_NAMES = tuple(manifest.ORDER)
PARSER_NAMES = {
    "ref_start": "Ref-start",
    "matched_pre": "A2b-pre",
    "direct": "A3",
    "matched_post": "A2b-post",
    "ref_end": "Ref-end",
}
PINNED_ARMS = frozenset(("matched_pre", "direct", "matched_post"))
MANAGED_ENV = frozenset(
    set(manifest.COMMON)
    | set(manifest.MATCHED)
    | {
        "NC_PREFILL_DIRECT_PIN",
        "NC_EPROF_SAVE",
        "NC_DECODE_GPU_MISS_OVERLAP",
        "NC_DECODE_GPU_MISS_MAX",
    }
)


class DriverError(RuntimeError):
    pass


class RamGuardError(DriverError):
    pass


class ArmTimeout(DriverError):
    pass


class ArmInvalid(DriverError):
    def __init__(self, receipt: dict[str, Any]):
        self.receipt = receipt
        super().__init__(f"{receipt.get('name')}: {'; '.join(receipt.get('errors', []))}")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise DriverError(message)


def add_error(receipt: dict[str, Any], message: str) -> None:
    if message not in receipt["errors"]:
        receipt["errors"].append(message)


def read_json(path: Path) -> Any:
    try:
        return json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise DriverError(f"Missing or malformed JSON: {path}: {exc}") from exc


def resolve_out(value: str | None, execute: bool) -> Path:
    if value is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        raw = HERE / ("runs" if execute else "dry-runs") / stamp
    else:
        raw = Path(value).expanduser()
        if not raw.is_absolute():
            raw = Path.cwd() / raw
    if os.path.lexists(raw):
        raise DriverError(f"Output path already exists (including symlinks): {raw}")
    out = raw.resolve()
    try:
        out.relative_to(HERE.resolve())
    except ValueError as exc:
        raise DriverError(f"Output escapes authorized driver directory: {out}") from exc
    if out == HERE.resolve() or os.path.lexists(out):
        raise DriverError(f"Output must be a new descendant of {HERE}")
    return out


def threshold_policy(routing_max_delta: Any, matched_drift_pct: Any) -> dict[str, Any]:
    if isinstance(routing_max_delta, bool) or not isinstance(routing_max_delta, int) or routing_max_delta < 0:
        raise DriverError("routing max delta must be a nonnegative integer")
    if (
        isinstance(matched_drift_pct, bool)
        or not isinstance(matched_drift_pct, (int, float))
        or not math.isfinite(matched_drift_pct)
        or matched_drift_pct < 0
    ):
        raise DriverError("matched-control drift must be a finite nonnegative percentage")
    return {
        "pre_registered_before_results": True,
        "routing_max_cpu_miss_delta": routing_max_delta,
        "matched_control_drift_pct": float(matched_drift_pct),
        "drift_formula": "100*abs(post-pre)/((post+pre)/2) on median pp_tps",
        "rationale": (
            "The authoritative reviews supplied no numerical noise allowance. Exact match is "
            "the fail-closed default. Any supervisor override must be supplied while building "
            "the plan, before any arm starts; results never tune these values."
        ),
    }


def build_plan(
    out: Path,
    execute: bool,
    routing_max_delta: int = DEFAULT_ROUTING_MAX_DELTA,
    matched_drift_pct: float = DEFAULT_MATCHED_DRIFT_PCT,
) -> dict[str, Any]:
    old_here, old_master = manifest.HERE, manifest.MASTER
    manifest.HERE, manifest.MASTER = out.parent, MASTER_PROFILE
    try:
        plan = manifest.manifest(out.name)
    except ValueError as exc:
        raise DriverError(str(exc)) from exc
    finally:
        manifest.HERE, manifest.MASTER = old_here, old_master
    plan.update(
        {
            "schema_version": SCHEMA_VERSION,
            "mode": "execute" if execute else "dry-run",
            "execute": execute,
            "inspection_only": not execute,
            "out": str(out),
            "pre_registered_before_results": True,
            "thresholds": threshold_policy(routing_max_delta, matched_drift_pct),
            "quality_receipt_dir": str(quality.RECEIPT_DIR),
            "supervisor_evidence": str(HERE / "supervisor-evidence.json"),
        }
    )
    plan["preflight"]["status"] = "unverified"
    plan["preflight"]["master_profile"] = str(MASTER_PROFILE)
    plan["preflight"]["profile_source"] = str(PROFILE_SOURCE)
    plan["preflight"]["candidate_sha256"] = CANDIDATE_SHA256
    plan["guards"].update(
        {
            "mem_available_floor_gib": RAM_FLOOR_MIB // 1024,
            "mem_available_floor_mib": RAM_FLOOR_MIB,
            "pinned_load_min_mib": PINNED_LOAD_MIN_MIB,
            "dispatch_override": "12 GiB at every sample; 16 GiB before pinned load",
        }
    )
    for arm in plan["arms"]:
        required = PINNED_LOAD_MIN_MIB if arm["name"] in PINNED_ARMS else RAM_FLOOR_MIB
        arm["min_mem_available_before_load_gib"] = required // 1024
        arm["min_mem_available_before_load_mib"] = required
        arm["pinned_load"] = arm["name"] in PINNED_ARMS
    return plan


def sanitized_env(arm: Mapping[str, Any], base_env: Mapping[str, str] | None = None) -> dict[str, str]:
    base = os.environ if base_env is None else base_env
    env = {key: base[key] for key in ENV_ALLOWLIST if key in base}
    for key in MANAGED_ENV:
        env.pop(key, None)
    env.update(arm["env"])
    if "NC_EPROF_SAVE" in env:
        raise DriverError("NC_EPROF_SAVE must be unset")
    return env


def validate_load_receipts(name: str, stderr: str) -> None:
    lines = stderr.splitlines()
    if name in PINNED_ARMS:
        pins = [line for line in lines if line.startswith("[nc] pin_experts: mode=")]
        if len(pins) != 1 or "5/28 MoE layer(s) eligible" not in pins[0]:
            raise ValueError(f"{name}: expected exactly one 5/28 eligible-layer pin receipt")
    if name == "direct":
        armed = [line for line in lines if "[nc] prefill_direct_pin: ARMED" in line]
        if len(armed) != 1:
            raise ValueError("direct: expected exactly one ARMED receipt")
        required = (
            "arena=8.00 GiB",
            "UVA=identity-ok",
            "ram_floor=8.0 GiB",
            "covered=5/28 layer(s)",
            "NC_DECODE_PCIE_FRAC=0 (parsed 0.000)",
            "STRATA_PCIE_COLD_PREFILL=1 (mode 1;",
        )
        missing = [text for text in required if text not in armed[0]]
        if missing:
            raise ValueError(f"direct: ARMED receipt mismatch: {missing}")


def parse_arm(name: str, stdout: str, stderr: str) -> dict[str, Any]:
    if name not in PARSER_NAMES:
        raise ValueError(f"unknown driver arm {name}")
    parsed = bench_parser.parse_arm(PARSER_NAMES[name], stdout, stderr)
    validate_load_receipts(name, stderr)
    parsed.update({"name": name, "parser_arm": PARSER_NAMES[name], "valid": True})
    return parsed


def symmetric_drift_pct(before: float, after: float) -> float:
    midpoint = (before + after) / 2
    if midpoint <= 0:
        raise DriverError("drift inputs must be positive")
    return 100 * abs(after - before) / midpoint


def evaluate_bracket(arms: Mapping[str, Mapping[str, Any]], thresholds: Mapping[str, Any]) -> dict[str, Any]:
    require(tuple(arms) == ARM_NAMES, f"expected arms {ARM_NAMES}, got {tuple(arms)}")
    require(all(arms[name].get("valid") is True for name in ARM_NAMES), "one or more arms are invalid")
    pre, direct, post = (arms[name] for name in ("matched_pre", "direct", "matched_post"))
    routing_rows = []
    for index in range(8):
        counts = [arm["repeats"][index]["cpu_misses"] for arm in (pre, direct, post)]
        delta = max(counts) - min(counts)
        routing_rows.append(
            {
                "rep": index + 2,
                "cpu_misses": dict(zip(("matched_pre", "direct", "matched_post"), counts)),
                "range": delta,
                "within_threshold": delta <= thresholds["routing_max_cpu_miss_delta"],
            }
        )
    routing_error = None
    try:
        bench_parser.check_routing(
            pre, direct, post, max_delta=thresholds["routing_max_cpu_miss_delta"]
        )
    except ValueError as exc:
        routing_error = str(exc)
    routing_pass = routing_error is None
    matched_drift = symmetric_drift_pct(pre["median"], post["median"])
    drift_pass = matched_drift <= thresholds["matched_control_drift_pct"]
    reference_drift = symmetric_drift_pct(arms["ref_start"]["median"], arms["ref_end"]["median"])
    beats_pre = direct["median"] > pre["median"]
    beats_post = direct["median"] > post["median"]
    if not routing_pass:
        status = "invalid"
    elif not drift_pass:
        status = "inconclusive"
    elif beats_pre and beats_post:
        status = "pass"
    else:
        status = "fail"
    return {
        "status": status,
        "pass": status == "pass",
        "acceptance": "single-bracket pass only; a fresh full-bracket reproduction is still required",
        "medians_pp_tps": {name: arms[name]["median"] for name in ARM_NAMES},
        "routing": {
            "pass": routing_pass,
            "error": routing_error,
            "max_delta_allowed": thresholds["routing_max_cpu_miss_delta"],
            "repeats": routing_rows,
        },
        "matched_control_drift": {
            "percent": matched_drift,
            "allowed_percent": thresholds["matched_control_drift_pct"],
            "pass": drift_pass,
        },
        "reference_drift_context_percent": reference_drift,
        "direct_beats_matched_pre": beats_pre,
        "direct_beats_matched_post": beats_post,
        "thresholds": dict(thresholds),
    }


class MemoryGuard:
    def __init__(self, reader=quality.available_mib):
        self.reader = reader
        self.samples: list[dict[str, Any]] = []

    def sample(self, label: str, required_mib: int = RAM_FLOOR_MIB) -> int:
        value = self.reader()
        valid_type = not isinstance(value, bool) and isinstance(value, int)
        passed = valid_type and value >= required_mib
        self.samples.append(
            {
                "label": label,
                "mem_available_mib": value,
                "required_mib": required_mib,
                "pass": passed,
            }
        )
        if not passed:
            raise RamGuardError(
                f"{label}: MemAvailable {value!r} MiB is invalid or below required {required_mib} MiB"
            )
        return value

    def before_load(self, pinned: bool) -> int:
        return self.sample(
            "before-pinned-load" if pinned else "before-load",
            PINNED_LOAD_MIN_MIB if pinned else RAM_FLOOR_MIB,
        )

    @property
    def minimum_mib(self) -> int | None:
        values = [
            sample["mem_available_mib"]
            for sample in self.samples
            if not isinstance(sample["mem_available_mib"], bool)
            and isinstance(sample["mem_available_mib"], int)
        ]
        return min(values) if values else None


def validate_supervisor_evidence(value: Any, candidate_sha256: str) -> dict[str, Any]:
    require(isinstance(value, dict), "supervisor evidence must be an object")
    require(value.get("gpu_window_approved") is True, "approved GPU window is missing")
    require(
        isinstance(value.get("approval_reference"), str) and value["approval_reference"].strip(),
        "GPU approval reference is missing",
    )
    require(value.get("review_pass") is True, "independent review pass is missing")
    for key in ("native_pass", "bench_smoke_pass"):
        require(value.get(key) == candidate_sha256, f"{key} is not bound to the exact candidate SHA")
    probe = value.get("probe_pass") is True
    waiver = value.get("supervisor_waiver_reason")
    require(probe or (isinstance(waiver, str) and waiver.strip()), "probe pass or supervisor waiver is required")
    return {
        "gpu_window_approved": True,
        "approval_reference": value["approval_reference"],
        "review_pass": True,
        "native_pass": value["native_pass"],
        "bench_smoke_pass": value["bench_smoke_pass"],
        "probe_pass": probe,
        "supervisor_waiver_reason": waiver if not probe else None,
    }


def validate_quality_receipts(
    receipt_dir: Path, candidate_sha256: str = CANDIDATE_SHA256, reference_sha256: str = REFERENCE_SHA256
) -> dict[str, Any]:
    evidence = quality.validate_bracket_receipts(receipt_dir, candidate_sha256, reference_sha256)
    for phase in ("default", "mechanism"):
        receipt = read_json(Path(receipt_dir) / f"{phase}.json")
        for arm in receipt["arms"]:
            for key in ("ram_before_mib", "ram_min_mib", "ram_after_mib"):
                value = arm.get(key)
                if isinstance(value, bool) or not isinstance(value, int) or value < RAM_FLOOR_MIB:
                    raise DriverError(
                        f"{phase}/{arm.get('name')}: {key}={value!r} violates the 12 GiB dispatch floor"
                    )
            if phase == "mechanism" and arm["ram_before_mib"] < PINNED_LOAD_MIN_MIB:
                raise DriverError(f"mechanism/{arm['name']}: pinned load was below 16 GiB")
    evidence["dispatch_ram_floor_mib"] = RAM_FLOOR_MIB
    evidence["dispatch_pinned_load_min_mib"] = PINNED_LOAD_MIN_MIB
    return evidence


def run_capture(argv: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(argv, text=True, capture_output=True, timeout=20, check=False)


def gpu_memory_used_mib() -> int:
    result = run_capture(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"]
    )
    if result.returncode != 0:
        raise DriverError(f"nvidia-smi memory query failed: {result.stderr.strip()}")
    try:
        return int(result.stdout.strip().splitlines()[0])
    except (ValueError, IndexError) as exc:
        raise DriverError(f"Unexpected nvidia-smi memory output: {result.stdout!r}") from exc


def live_state() -> dict[str, Any]:
    router = run_capture(["systemctl", "--user", "is-active", "llama-swap.service"])
    router_state = router.stdout.strip()
    require(router_state == "inactive", f"llama-swap must be inactive, got {router_state!r}")
    used_mib = gpu_memory_used_mib()
    require(used_mib <= 1024, f"GPU is not idle: {used_mib} MiB used")
    apps = run_capture(
        [
            "nvidia-smi",
            "--query-compute-apps=pid,process_name,used_memory",
            "--format=csv,noheader,nounits",
        ]
    )
    require(apps.returncode == 0, f"nvidia-smi compute-app query failed: {apps.stderr.strip()}")
    clients = []
    for row in csv.reader(io.StringIO(apps.stdout)):
        if not row or not any(cell.strip() for cell in row):
            continue
        require(len(row) >= 3, f"Unexpected compute-app row: {row}")
        client = {"pid": row[0].strip(), "process_name": row[1].strip(), "used_mib": row[2].strip()}
        clients.append(client)
        require(client["process_name"] == "kwin_wayland", f"Unexpected GPU client: {client}")
    governors = sorted(
        {
            path.read_text().strip()
            for path in Path("/sys/devices/system/cpu/cpufreq").glob("policy*/scaling_governor")
        }
    )
    require(governors == ["performance"], f"CPU governor must be performance, got {governors}")
    return {
        "router": router_state,
        "router_inactive": True,
        "gpu_used_mib": used_mib,
        "gpu_clients": clients,
        "no_unexpected_gpu_clients": True,
        "governor": "performance",
        "governors": governors,
    }


def stage_profile(master: Path, profile: Path, expected_hash: str) -> str:
    with master.open("rb") as source, profile.open("xb") as destination:
        shutil.copyfileobj(source, destination, length=1024 * 1024)
    actual = quality.sha256(profile)
    require(actual == expected_hash, "private profile copy differs from the frozen master")
    return actual


def read_io(pid: int) -> dict[str, int] | None:
    try:
        rows = {}
        for line in Path(f"/proc/{pid}/io").read_text().splitlines():
            key, separator, value = line.partition(":")
            if separator and value.strip().isdigit():
                rows[key] = int(value)
        return rows or None
    except OSError:
        return None


def signal_group(process: subprocess.Popen, sig: signal.Signals) -> bool:
    if process.poll() is not None:
        return False
    try:
        os.killpg(process.pid, sig)
        return True
    except ProcessLookupError:
        return False


def cleanup_process(process: subprocess.Popen, reason: str) -> dict[str, Any]:
    receipt: dict[str, Any] = {
        "reason": reason,
        "sigterm": signal_group(process, signal.SIGTERM),
        "sigkill": False,
        "cleanup_incomplete": False,
    }
    try:
        process.wait(timeout=quality.CLEANUP_GRACE_S)
    except subprocess.TimeoutExpired:
        if reason == "ram-guard":
            receipt["sigkill"] = signal_group(process, signal.SIGKILL)
            process.wait(timeout=5)
        else:
            # The brief forbids force-kill mid-batch except for the RAM guard.
            receipt["cleanup_incomplete"] = True
    receipt["returncode"] = process.returncode
    return receipt


def launch_and_monitor(
    arm: Mapping[str, Any], env: Mapping[str, str], arm_dir: Path, guard: MemoryGuard, receipt: dict[str, Any]
) -> None:
    stdout_path, stderr_path = arm_dir / "stdout.log", arm_dir / "stderr.log"
    with stdout_path.open("w") as stdout, stderr_path.open("w") as stderr:
        process = subprocess.Popen(
            list(arm["argv"]), cwd=REPO, env=dict(env), stdout=stdout, stderr=stderr, start_new_session=True
        )
        receipt.update(
            {
                "pid": process.pid,
                "stdout_path": str(stdout_path),
                "stderr_path": str(stderr_path),
                "io_before_load": read_io(process.pid),
                "peak_gpu_used_mib": None,
                "gpu_sample_errors": [],
            }
        )
        deadline = time.monotonic() + quality.ARM_TIMEOUT_S
        try:
            while True:
                try:
                    returncode = process.wait(timeout=RAM_SAMPLE_S)
                    receipt["returncode"] = returncode
                    break
                except subprocess.TimeoutExpired:
                    guard.sample("during-arm")
                    if receipt.get("ram_after_load_mib") is None:
                        text = stderr_path.read_text(errors="replace")
                        if "[nc] Loaded in " in text:
                            receipt["ram_after_load_mib"] = guard.sample("after-load")
                            receipt["io_after_load"] = read_io(process.pid)
                    try:
                        used = gpu_memory_used_mib()
                        receipt["peak_gpu_used_mib"] = max(receipt["peak_gpu_used_mib"] or 0, used)
                    except Exception as exc:
                        if len(receipt["gpu_sample_errors"]) < 20:
                            receipt["gpu_sample_errors"].append(str(exc))
                    receipt["io_latest"] = read_io(process.pid)
                    if time.monotonic() >= deadline:
                        raise ArmTimeout(f"{arm['name']}: arm timed out")
        except BaseException as exc:
            if process.poll() is None:
                reason = (
                    "ram-guard"
                    if isinstance(exc, RamGuardError)
                    else "timeout"
                    if isinstance(exc, ArmTimeout)
                    else "exception"
                )
                try:
                    receipt["cleanup"] = cleanup_process(process, reason)
                except Exception as cleanup_error:
                    receipt["cleanup_error"] = str(cleanup_error)
            raise
        receipt["io_final"] = read_io(process.pid)


def execute_arm(
    plan: Mapping[str, Any],
    arm: Mapping[str, Any],
    identities: Mapping[str, Any],
    supervisor: Mapping[str, Any],
    lock_held: bool,
) -> dict[str, Any]:
    name = arm["name"]
    out = Path(plan["out"])
    arm_dir = out / name
    arm_dir.mkdir(parents=True, exist_ok=False)
    profile = Path(arm["argv"][-1])
    guard = MemoryGuard()
    process_receipt: dict[str, Any] = {}
    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "name": name,
        "argv": list(arm["argv"]),
        "managed_env": dict(arm["env"]),
        "unset": list(arm["unset"]),
        "pinned_load": name in PINNED_ARMS,
        "master_profile_path": str(MASTER_PROFILE),
        "master_profile_sha256_before": identities["master_sha256"],
        "errors": [],
        "valid": False,
    }
    try:
        guard.sample("before-profile")
        result["profile_initial_sha256"] = stage_profile(
            MASTER_PROFILE, profile, identities["master_sha256"]
        )
        required = PINNED_LOAD_MIN_MIB if name in PINNED_ARMS else RAM_FLOOR_MIB
        result["ram_required_before_mib"] = required
        binary = Path(arm["argv"][0])
        binary_hash = quality.sha256(binary)
        result["binary_sha256_before"] = binary_hash
        master_hash = quality.sha256(MASTER_PROFILE)
        require(master_hash == identities["master_sha256"], "master profile changed before arm")
        state = live_state()
        require(lock_held, "outer benchmark lock is not held")
        before = guard.before_load(name in PINNED_ARMS)
        result["ram_preflight_mib"] = before
        evidence = {
            **supervisor,
            "candidate_sha256": identities["candidate_sha256"],
            "master_sha256": master_hash,
            "binary_sha256": binary_hash,
            "private_initial_sha256": result["profile_initial_sha256"],
            "private_path": str(profile),
            "fresh_private_copy": True,
            "thresholds_registered": True,
            "router_inactive": state["router_inactive"],
            "no_unexpected_gpu_clients": state["no_unexpected_gpu_clients"],
            "held_lock": str(LOCK),
            "governor": state["governor"],
            "gpu_used_gib": state["gpu_used_mib"] / 1024,
            "mem_available_gib": before / 1024,
            "teacher_default_off_pass": identities["candidate_sha256"],
            "teacher_mechanism_pass": identities["candidate_sha256"],
        }
        try:
            manifest.check_preflight(plan, name, evidence)
        except ValueError as exc:
            raise DriverError(f"manifest preflight refused {name}: {exc}") from exc
        result["preflight_evidence"] = evidence
        quality.write_json(arm_dir / "preflight.json", evidence)
        env = sanitized_env(arm)
        result["nc_eprof_save_unset"] = "NC_EPROF_SAVE" not in env
        result["ram_before_mib"] = guard.before_load(name in PINNED_ARMS)
        launch_and_monitor(arm, env, arm_dir, guard, process_receipt)
        result.update(process_receipt)
        if result.get("returncode") != 0:
            add_error(result, f"engine exited {result.get('returncode')}")
        for stream in ("stdout", "stderr"):
            path = Path(result[f"{stream}_path"])
            text = path.read_text(errors="replace")
            result[f"{stream}_sha256"] = quality.sha256(path)
            result[f"{stream}_text"] = text
        result["parsed"] = parse_arm(name, result.pop("stdout_text"), result.pop("stderr_text"))
        if result.get("ram_after_load_mib") is None:
            add_error(result, "load-completion RAM sample was not observed")
    except Exception as exc:
        result.update(process_receipt)
        add_error(result, str(exc))
    except BaseException as exc:
        result.update(process_receipt)
        add_error(result, f"interrupted ({type(exc).__name__}): {exc}")
        raise
    finally:
        result.update(process_receipt)
        try:
            result["ram_after_mib"] = guard.sample("after-arm")
        except Exception as exc:
            add_error(result, str(exc))
        result["ram_samples"] = guard.samples
        result["ram_min_mib"] = guard.minimum_mib
        if result["ram_min_mib"] is None or result["ram_min_mib"] < RAM_FLOOR_MIB:
            add_error(result, "minimum MemAvailable violates the 12 GiB floor")
        try:
            result["binary_sha256_after"] = quality.sha256(Path(arm["argv"][0]))
            expected = REFERENCE_SHA256 if name.startswith("ref_") else CANDIDATE_SHA256
            if result["binary_sha256_after"] != expected:
                add_error(result, "binary hash mismatch after arm")
            if result.get("binary_sha256_before") != result["binary_sha256_after"]:
                add_error(result, "binary hash changed during arm")
        except Exception as exc:
            add_error(result, f"binary hash failure: {exc}")
        try:
            result["master_profile_sha256_after"] = quality.sha256(MASTER_PROFILE)
            if result["master_profile_sha256_after"] != identities["master_sha256"]:
                add_error(result, "master profile hash changed")
        except Exception as exc:
            add_error(result, f"master hash failure: {exc}")
        if profile.is_file():
            result["profile_final_sha256"] = quality.sha256(profile)
        else:
            add_error(result, "private profile is missing")
        for key in ("stdout_path", "stderr_path"):
            path_value = result.get(key)
            if path_value and Path(path_value).is_file() and f"{key.removesuffix('_path')}_sha256" not in result:
                result[f"{key.removesuffix('_path')}_sha256"] = quality.sha256(Path(path_value))
        result["valid"] = not result["errors"]
        quality.write_json(arm_dir / "result.json", result)
    if not result["valid"]:
        raise ArmInvalid(result)
    return result


def preflight_identities(plan: Mapping[str, Any]) -> dict[str, Any]:
    require(REFERENCE_BINARY.is_file(), f"Missing reference binary: {REFERENCE_BINARY}")
    require(CANDIDATE_BINARY.is_file(), f"Missing candidate binary: {CANDIDATE_BINARY}")
    reference_hash = quality.sha256(REFERENCE_BINARY)
    candidate_hash = quality.sha256(CANDIDATE_BINARY)
    require(reference_hash == REFERENCE_SHA256, "reference binary SHA-256 mismatch")
    require(candidate_hash == CANDIDATE_SHA256, "candidate binary SHA-256 mismatch")
    require(MASTER_PROFILE.is_file() and PROFILE_SOURCE.is_file(), "Frozen/source profile is missing")
    master_hash = quality.sha256(MASTER_PROFILE)
    source_hash = quality.sha256(PROFILE_SOURCE)
    require(master_hash == source_hash, "Frozen profile differs from its source")
    for arm in plan["arms"]:
        expected_path = REFERENCE_BINARY if arm["name"].startswith("ref_") else CANDIDATE_BINARY
        require(Path(arm["argv"][0]) == expected_path, f"{arm['name']}: binary path changed")
        require(Path(arm["argv"][-1]) != MASTER_PROFILE, f"{arm['name']}: master profile was passed")
    return {
        "reference_path": str(REFERENCE_BINARY),
        "reference_sha256": reference_hash,
        "candidate_path": str(CANDIDATE_BINARY),
        "candidate_sha256": candidate_hash,
        "master_profile_path": str(MASTER_PROFILE),
        "master_sha256": master_hash,
        "profile_source_path": str(PROFILE_SOURCE),
        "profile_source_sha256": source_hash,
    }


def print_dry_run(plan: Mapping[str, Any]) -> None:
    for arm in plan["arms"]:
        env = shlex.join(f"{key}={value}" for key, value in arm["env"].items())
        print(f"{arm['name']} env: {env}", file=sys.stderr)
        print(f"{arm['name']} cmd: {shlex.join(arm['argv'])}", file=sys.stderr)
    print(json.dumps(plan, indent=2, sort_keys=True, allow_nan=False))


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="print commands without reading inputs or launching")
    mode.add_argument("--execute", action="store_true", help="run the bracket after all supervisor gates pass")
    cli.add_argument("--out", help="new output directory beneath this driver directory")
    cli.add_argument("--routing-max-delta", type=int, default=DEFAULT_ROUTING_MAX_DELTA)
    cli.add_argument("--matched-control-drift-pct", type=float, default=DEFAULT_MATCHED_DRIFT_PCT)
    cli.add_argument("--quality-receipt-dir", type=Path, default=quality.RECEIPT_DIR)
    cli.add_argument("--supervisor-evidence", type=Path, default=HERE / "supervisor-evidence.json")
    args = cli.parse_args(argv)
    execute = args.execute
    out: Path | None = None
    out_created = False
    lock_file = None
    results: list[dict[str, Any]] = []
    plan_hash = None
    try:
        out = resolve_out(args.out, execute)
        plan = build_plan(out, execute, args.routing_max_delta, args.matched_control_drift_pct)
        plan["quality_receipt_dir"] = str(args.quality_receipt_dir.resolve())
        plan["supervisor_evidence"] = str(args.supervisor_evidence.resolve())
        if not execute:
            print_dry_run(plan)
            return 0
        out.parent.mkdir(parents=True, exist_ok=True)
        out.mkdir(exist_ok=False)
        out_created = True
        plan_path = out / "plan.json"
        quality.write_json(plan_path, plan)
        plan_hash = quality.sha256(plan_path)
        lock_file = LOCK.open("a+")
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise DriverError(f"Benchmark lock is held: {LOCK}") from exc
        supervisor_path = args.supervisor_evidence.resolve()
        try:
            supervisor_path.relative_to(HERE.resolve())
        except ValueError as exc:
            raise DriverError("Supervisor evidence must be inside the driver directory") from exc
        supervisor = validate_supervisor_evidence(read_json(supervisor_path), CANDIDATE_SHA256)
        bracket_guard = MemoryGuard()
        bracket_start_mib = bracket_guard.sample("bracket-start")
        identities = preflight_identities(plan)
        quality_evidence = validate_quality_receipts(
            args.quality_receipt_dir, identities["candidate_sha256"], identities["reference_sha256"]
        )
        preflight = {
            **identities,
            **live_state(),
            "quality": quality_evidence,
            "plan_sha256": plan_hash,
            "ram_bracket_start_mib": bracket_start_mib,
            "ram_bracket_start_samples": bracket_guard.samples,
        }
        quality.write_json(out / "preflight.json", preflight)
        for arm in plan["arms"]:
            try:
                result = execute_arm(plan, arm, identities, supervisor, True)
            except ArmInvalid as exc:
                results.append(exc.receipt)
                raise
            results.append(result)
            quality.write_json(out / "partial-summary.json", {"arms": results, "complete": False})
        parsed = {result["name"]: result["parsed"] for result in results}
        evaluation = evaluate_bracket(parsed, plan["thresholds"])
        final_identities = preflight_identities(plan)
        for key in ("reference_sha256", "candidate_sha256", "master_sha256", "profile_source_sha256"):
            require(final_identities[key] == identities[key], f"Identity drift during bracket: {key}")
        summary = {
            "schema_version": SCHEMA_VERSION,
            "mode": "execute",
            "out": str(out),
            "plan_path": str(plan_path),
            "plan_sha256": plan_hash,
            "preflight": preflight,
            "final_identities": final_identities,
            "arms": results,
            "evaluation": evaluation,
            "status": evaluation["status"],
            "pass": evaluation["pass"],
            "reproduction_required": True,
            "serving_promotion_authorized": False,
        }
        quality.write_json(out / "summary.json", summary)
        print(f"BRACKET {evaluation['status']}: {out / 'summary.json'}", flush=True)
        return 0 if evaluation["pass"] else 2
    except Exception as exc:
        if out_created and out is not None:
            failure = {
                "schema_version": SCHEMA_VERSION,
                "mode": "execute",
                "status": "aborted",
                "out": str(out),
                "plan_sha256": plan_hash,
                "error": str(exc),
                "arms": results,
                "serving_promotion_authorized": False,
            }
            try:
                quality.write_json(out / "ABORTED.json", failure)
            except Exception as receipt_error:
                print(f"Failed to write abort receipt: {receipt_error}", file=sys.stderr)
        print(f"ABORTED: {exc}", file=sys.stderr)
        return 2
    except BaseException as exc:
        if out_created and out is not None:
            failure = {
                "schema_version": SCHEMA_VERSION,
                "mode": "execute",
                "status": "aborted",
                "out": str(out),
                "plan_sha256": plan_hash,
                "error": f"interrupted ({type(exc).__name__}): {exc}",
                "arms": results,
                "serving_promotion_authorized": False,
            }
            try:
                quality.write_json(out / "ABORTED.json", failure)
            except Exception as receipt_error:
                print(f"Failed to write interrupt receipt: {receipt_error}", file=sys.stderr)
        print(f"INTERRUPTED: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
    finally:
        if lock_file is not None:
            try:
                fcntl.flock(lock_file, fcntl.LOCK_UN)
            finally:
                lock_file.close()


if __name__ == "__main__":
    raise SystemExit(main())
