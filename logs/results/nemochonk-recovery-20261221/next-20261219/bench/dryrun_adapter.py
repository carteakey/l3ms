#!/usr/bin/env python3
"""Dry-run adapter for the declarative NemoChonk experiment.

Reads experiment.json, validates all refusal cases, and emits the arm plan
without executing any inference, builds, or GPU work.

Usage:
  python3 dryrun_adapter.py <experiment.json> [--output-dir <dir>]

Refuses:
  - Mismatched workload hash
  - Mismatched actual prompt length (e.g. 4325 actual under 4096 label)
  - Output directory that already contains a run
  - Attempt to overwrite an existing result
  - Auto/pinned identity collision under the same profile
"""
import hashlib
import json
import sys
from pathlib import Path

SCHEMA_VERSION = 1


class RefusalError(Exception):
    """Raised when the adapter must refuse to proceed."""
    pass


def sha256_file(path: Path) -> str | None:
    """Return SHA-256 of a file, or None if it does not exist."""
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_json(obj: any) -> str:
    """Return SHA-256 of a canonical JSON encoding."""
    canonical = json.dumps(obj, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def compute_workload_hash(workload: dict) -> str:
    """Compute a deterministic workload hash from the workload definition."""
    return sha256_json({
        "corpus": workload.get("corpus"),
        "template": workload.get("template"),
        "prefill_labels": workload.get("prefill_labels"),
        "prefill_target_chars": workload.get("prefill_target_chars"),
        "decode_tokens": workload.get("decode_tokens"),
        "warmups": workload.get("warmups"),
        "measured_decodes": workload.get("measured_decodes"),
        "temperature": workload.get("temperature"),
        "seed": workload.get("seed"),
    })


def compute_runtime_identity(arm: dict) -> str:
    """Compute a runtime identity string for an arm.

    Auto and pinned runs MUST have distinct identities even under the same
    profile fingerprint. The load_mode is part of the identity.
    null env values mean 'unset' and are rendered as 'default'.
    """
    load_mode = arm.get("load_mode", "unknown")
    env = arm.get("env", {})

    def env_str(key: str, default: str) -> str:
        val = env.get(key)
        if val is None:
            return default
        return str(val)

    prefetch = env_str("LLAMA_NEMOCHONK_MOE_PREFETCH", "unknown")
    graph = env_str("LLAMA_MOE_CACHE_IN_GRAPH", "default")
    gdp3 = env_str("LLAMA_NEMOCHONK_GDP3", "unknown")
    mode_tag = "pinned" if load_mode == "none" else "auto"
    return f"{mode_tag}:gdp3-{gdp3}:prefetch-{prefetch}:graph-{graph}"


def validate_experiment(exp: dict, output_dir: Path | None = None) -> list[str]:
    """Validate the experiment definition. Returns list of refusal reasons."""
    refusals = []

    # Check schema version
    if exp.get("schema_version") != SCHEMA_VERSION:
        refusals.append(f"Unsupported schema_version: {exp.get('schema_version')!r} (expected {SCHEMA_VERSION})")

    # Check workload hash consistency
    workload = exp.get("workload", {})
    expected_wh = workload.get("_computed_hash")
    actual_wh = compute_workload_hash(workload)
    if expected_wh is not None and expected_wh != actual_wh:
        refusals.append(f"Workload hash mismatch: expected {expected_wh}, computed {actual_wh}")

    # Check prompt length requirements
    require = workload.get("require_actual_prompt_tokens", {})
    tolerance = workload.get("prompt_length_tolerance", 0)
    for label, expected_tokens in require.items():
        # The label must match the expected token count exactly (within tolerance)
        label_num = int(label.replace("pp", ""))
        if abs(label_num - expected_tokens) > tolerance:
            refusals.append(
                f"Prompt length mismatch: label {label} implies {label_num} tokens "
                f"but require_actual_prompt_tokens says {expected_tokens}"
            )

    # Check for auto/pinned identity collision
    arms = exp.get("arms", [])
    identities = {}
    for arm in arms:
        rid = arm.get("runtime_identity") or compute_runtime_identity(arm)
        computed = compute_runtime_identity(arm)
        if rid != computed:
            refusals.append(
                f"Arm {arm.get('id')}: runtime_identity {rid!r} does not match "
                f"computed {computed!r}"
            )
        # Check for collision: same profile but auto and pinned must differ
        profile_key = json.dumps(arm.get("env", {}), sort_keys=True)
        load_mode = arm.get("load_mode", "unknown")
        key = (profile_key, load_mode)
        if rid in identities:
            prev = identities[rid]
            # Same runtime identity used by two arms with different load modes = collision
            if prev.get("load_mode") != load_mode:
                refusals.append(
                    f"Auto/pinned identity collision: arms {prev.get('id')} and {arm.get('id')} "
                    f"share runtime_identity {rid!r} but have different load modes "
                    f"({prev.get('load_mode')} vs {load_mode})"
                )
        identities[rid] = arm

    # Check output directory does not already contain a run
    if output_dir is not None and output_dir.exists():
        existing = list(output_dir.glob("*.json")) + list(output_dir.glob("summary.json"))
        existing = [p for p in existing if p.name != "experiment.json"]
        if existing:
            refusals.append(
                f"Output directory {output_dir} already contains run artifacts: "
                f"{[p.name for p in existing]}"
            )

    return refusals


def emit_arm_plan(exp: dict) -> dict:
    """Emit the dry-run arm plan without executing anything."""
    workload = exp.get("workload", {})
    workload_hash = compute_workload_hash(workload)
    constraints = exp.get("constraints", {})

    arms_plan = []
    for arm in exp.get("arms", []):
        rid = arm.get("runtime_identity") or compute_runtime_identity(arm)
        arms_plan.append({
            "id": arm.get("id"),
            "label": arm.get("label"),
            "description": arm.get("description"),
            "load_mode": arm.get("load_mode"),
            "cache_mode": arm.get("cache_mode"),
            "runtime_identity": rid,
            "env": arm.get("env", {}),
            "args": arm.get("args", []),
            "executable_path": "unknown",
            "executable_sha256": "unknown",
            "model_shard_hashes": "unknown",
            "workload_hash": workload_hash,
            "profile_fingerprint": "unknown",
            "actual_templated_prompt_tokens": {
                label: "unknown" for label in workload.get("require_actual_prompt_tokens", {})
            },
            "comparison": arm.get("comparison"),
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "experiment_name": exp.get("name"),
        "mode": "dry-run",
        "executed": False,
        "workload_hash": workload_hash,
        "constraints": constraints,
        "warmups": workload.get("warmups"),
        "measured_decodes": workload.get("measured_decodes"),
        "decode_tokens": workload.get("decode_tokens"),
        "arms": arms_plan,
        "adjacent_comparisons": exp.get("adjacent_comparisons", []),
        "skip_rules": exp.get("skip_rules", []),
        "note": "Dry-run only. No inference, builds, or GPU work was performed. "
                "Fields marked 'unknown' must be captured at runtime by the launcher.",
    }


def main():
    if len(sys.argv) < 2:
        print("Usage: dryrun_adapter.py <experiment.json> [--output-dir <dir>]", file=sys.stderr)
        sys.exit(2)

    exp_path = Path(sys.argv[1])
    output_dir = None
    if "--output-dir" in sys.argv:
        idx = sys.argv.index("--output-dir")
        if idx + 1 < len(sys.argv):
            output_dir = Path(sys.argv[idx + 1])

    if not exp_path.is_file():
        print(f"REFUSED: experiment file not found: {exp_path}", file=sys.stderr)
        sys.exit(1)

    exp = json.loads(exp_path.read_text())

    refusals = validate_experiment(exp, output_dir)
    if refusals:
        print("REFUSED:", file=sys.stderr)
        for r in refusals:
            print(f"  - {r}", file=sys.stderr)
        sys.exit(1)

    plan = emit_arm_plan(exp)
    print(json.dumps(plan, indent=2))
    sys.exit(0)


if __name__ == "__main__":
    main()
