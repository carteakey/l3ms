"""Print the Wave 10 inspection plan. Never launch commands or stage profiles."""

import argparse
import json
import os
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
REPO = Path("<L3MS_ROOT>")
MASTER = REPO / "logs/results/nemochonk-20261218/nemochonk-calibrated.eprof"
REF = REPO / "vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk"
CAND = "<L3MS_ROOT>-wt/nemochonk-prefill-port/build-prefill-direct/strata-nemochonk"
MODEL = "<MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf"
ORDER = ("ref_start", "matched_pre", "direct", "matched_post", "ref_end")
COMMON = dict(NC_RAW_MMAP_EXPERTS="1", NC_VRAM_TRIM="1", NC_DEVICE_ROUTE="1",
              NC_EVICT_DENSE_CACHE="1", NC_DECODE_PCIE_FRAC="0")
MATCHED = dict(NC_PIN_EXPERTS_GB="8", NC_PIN_MODE="alloc", NC_PIN_RAM_FLOOR_GB="8",
               STRATA_PCIE_COLD_PREFILL="1", NC_GPU_RAW_CONVERT="1", NC_HTTP_MISS_STATS="1")
SHA_GATES = ("native_pass", "bench_smoke_pass", "teacher_default_off_pass", "teacher_mechanism_pass")


def manifest(run_id="preview"):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", run_id):
        raise ValueError("expected a single run name using letters, digits, _ or -")
    root = HERE / run_id
    # Reject even dangling symlinks. No existing arm tree can alias the master.
    if os.path.lexists(root):
        raise ValueError("run directory must be new")

    arms = []
    for name in ORDER:
        reference = name.startswith("ref_")
        env = COMMON.copy()
        if not reference:
            env.update(MATCHED)
        if name == "direct":
            env["NC_PREFILL_DIRECT_PIN"] = "1"
        profile = root / name / "profile.eprof"
        arms.append({
            "name": name,
            "binary_role": "reference" if reference else "candidate",
            "argv": [str(REF) if reference else CAND, "--model", MODEL, "--bench",
                     "--pp", "2048", "--tg", "1", "--repeats", "10", "--ctx", "2176",
                     "--chunk", "128", "--cuda-graph", "0", "--vram-reserve-gb", "0.375",
                     "--cpu-threads", "10", "--promote", "3", "--expert-profile", str(profile)],
            "env": env,
            "unset": sorted((set(MATCHED) | {"NC_EPROF_SAVE", "NC_PREFILL_DIRECT_PIN"}) - env.keys()),
            "min_mem_available_before_load_gib": 8 if reference else 16,
        })

    return {
        "inspection_only": True,
        "inherit_env": False,
        "preflight": {
            "status": "unverified",
            "candidate_sha256_required_for": list(SHA_GATES),
            "required_before_bracket": [
                "Independent bench receipt review and counter fix approved",
                "Hash candidate at preflight and bind all candidate gates to that exact SHA-256",
                "Native suite including direct/bounce/host parity passes",
                "Real --bench smoke passes with receipts on and off",
                "Teacher-forced default-off vs reference and matched vs direct both pass",
                "Bounded bandwidth/parity probe passes or supervisor documents waiver and reason",
                "Pre-register routing noise and matched-control drift limits",
            ],
            "exclusive_lock_entire_bracket": "/tmp/<WORK_DIR>",
            "router_inactive": True,
            "governor": "performance",
            "max_gpu_used_before_each_arm_gib": 1,
            "unexpected_gpu_clients_allowed": False,
            "reference_sha256": "035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4",
            "master_profile": str(MASTER),
            "required_each_arm": [
                "Fresh process, record binary SHA-256 and abort on drift",
                "Exclusively create private copy from master, verify initial SHA-256 against frozen master",
                "Record final private SHA-256 after flush, allow changes",
                "Abort on any master SHA-256 change, recheck after bracket",
            ],
        },
        "guards": {
            "mem_available_floor_gib": 8,
            "sample_interval_seconds": 0.5,
            "record": ["MemAvailable before/after load, minimum and exit", "/proc/<pid>/io read_bytes before/after load",
                       "separate stdout and stderr"],
            "candidate_arena_gib": 8,
            "reject_clamp": True,
            "require_direct_armed": "UVA identity, 5/28 layers, frac=0, cold mode=1",
            "discard_reps": [0, 1],
            "measure_reps": list(range(2, 10)),
        },
        "arms": arms,
    }


def check_preflight(plan, arm_name, evidence):
    """Reject incomplete offline evidence for one arm. Never attest live state."""
    gates = plan["preflight"]
    arm = plan["arms"][ORDER.index(arm_name)]
    candidate = evidence.get("candidate_sha256")
    master = evidence.get("master_sha256")
    for digest in (candidate, master):
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("missing or invalid SHA-256")
    expected = gates["reference_sha256"] if arm["binary_role"] == "reference" else candidate
    if (any(evidence.get(key) != candidate for key in SHA_GATES)
            or evidence.get("binary_sha256") != expected
            or evidence.get("private_initial_sha256") != master
            or evidence.get("private_path") != arm["argv"][-1]):
        raise ValueError("gate, binary or private profile mismatch")
    if not all(evidence.get(key) is True for key in (
            "review_pass", "thresholds_registered", "router_inactive",
            "no_unexpected_gpu_clients", "fresh_private_copy")):
        raise ValueError("missing mandatory check")
    waiver = evidence.get("supervisor_waiver_reason")
    if evidence.get("probe_pass") is not True and not (isinstance(waiver, str) and waiver.strip()):
        raise ValueError("probe or documented supervisor waiver required")
    if (evidence.get("held_lock") != gates["exclusive_lock_entire_bracket"]
            or evidence.get("governor") != gates["governor"]):
        raise ValueError("lock or governor mismatch")
    ram, gpu = evidence.get("mem_available_gib"), evidence.get("gpu_used_gib")
    if type(ram) not in (int, float) or not arm["min_mem_available_before_load_gib"] <= ram < float("inf"):
        raise ValueError("insufficient or unknown available RAM")
    if type(gpu) not in (int, float) or not 0 <= gpu <= gates["max_gpu_used_before_each_arm_gib"]:
        raise ValueError("GPU not idle or unknown")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default="preview")
    try:
        plan = manifest(parser.parse_args().run_id)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(plan, indent=2))
