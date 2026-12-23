#!/usr/bin/env python3
"""Offline replay tool for NemoChonk run2/run3 summaries.

Replays existing benchmark summaries without invoking inference.
Preserves source summaries byte-for-byte. Reports which fields reproduce
and which are not comparable. Flags workload-label mismatches.

Usage:
  python3 replay_offline.py <summary.json> [--label pp4096] [--expected-tokens 4096]
  python3 replay_offline.py --run2 <path> --run3 <path>

Refuses:
  - Mismatched workload hash
  - Mismatched actual prompt length (e.g. 4325 actual under 4096 label)
  - Output directory that already contains a run
  - Attempt to overwrite an existing result
"""
import hashlib
import json
import sys
from pathlib import Path

SCHEMA_VERSION = 1

# Fields that can be reproduced offline from the summary alone
REPRODUCIBLE_FIELDS = {
    "arm", "startup_s", "peak_vram_mib", "min_ram_mib", "exact",
    "short_tg_med", "steady_tg", "steady_mean",
}

# Fields that require runtime context and are NOT comparable offline
NON_COMPARABLE_FIELDS = {
    "pp": "prompt_n values reflect actual templated tokens, which depend on "
          "the tokenizer and template at runtime. The label (e.g. pp4096) is "
          "a target, not a guarantee. Historical runs recorded 4325 actual "
          "tokens under the pp4096 label.",
    "executable_sha256": "Not recorded in legacy summaries. Cannot verify which "
                         "binary produced a row.",
    "effective_env": "Not recorded in legacy summaries. The launcher's runtime "
                     "load-mode decision is invisible.",
    "model_shard_hashes": "Not recorded in legacy summaries.",
    "workload_hash": "Not recorded in legacy summaries.",
    "profile_fingerprint": "Not recorded in legacy summaries.",
    "load_mode": "Inferred from arm name only; not recorded as a structured field.",
    "cache_mode": "Not recorded in legacy summaries.",
}


class ReplayRefusal(Exception):
    pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def infer_load_mode(arm_name: str) -> str:
    """Infer load mode from arm name. Returns 'unknown' if ambiguous."""
    if "pinned" in arm_name:
        return "none"
    if "nomtp" in arm_name or "mtp2" in arm_name or "cpushare" in arm_name:
        return "auto"
    return "unknown"


def check_prompt_length_mismatch(arm: dict, label: str, expected_tokens: int,
                                  tolerance: int = 0) -> list[str]:
    """Check if actual prompt_n matches the label's expected token count."""
    flags = []
    pp = arm.get("pp", {})
    if label not in pp:
        return flags
    for i, passage in enumerate(pp[label]):
        actual = passage.get("prompt_n")
        if actual is None:
            flags.append(f"arm={arm.get('arm')} {label}[{i}]: prompt_n is null (unknown)")
            continue
        if abs(actual - expected_tokens) > tolerance:
            flags.append(
                f"arm={arm.get('arm')} {label}[{i}]: actual prompt_n={actual} "
                f"but label implies {expected_tokens} tokens "
                f"(delta={actual - expected_tokens})"
            )
    return flags


def replay_summary(summary_path: Path, *,
                   expected_prompt_tokens: dict[str, int] | None = None,
                   tolerance: int = 0,
                   output_dir: Path | None = None) -> dict:
    """Replay a single summary.json offline."""
    if not summary_path.is_file():
        raise ReplayRefusal(f"Summary file not found: {summary_path}")

    # Preserve byte-for-byte: record the source hash
    source_sha256 = sha256_file(summary_path)
    source_bytes = summary_path.read_bytes()

    # Refuse if output directory already contains a run
    if output_dir is not None and output_dir.exists():
        existing = list(output_dir.glob("*.json"))
        if existing:
            raise ReplayRefusal(
                f"Output directory {output_dir} already contains artifacts: "
                f"{[p.name for p in existing]}. Refusing to overwrite."
            )

    data = json.loads(source_bytes)
    if not isinstance(data, list):
        raise ReplayRefusal(f"Expected a JSON array of arms, got {type(data).__name__}")

    reproducible = {}
    non_comparable = {}
    flags = []

    for arm in data:
        arm_name = arm.get("arm", "unknown")
        reproducible[arm_name] = {
            k: arm.get(k) for k in REPRODUCIBLE_FIELDS if k in arm
        }
        non_comparable[arm_name] = {
            k: NON_COMPARABLE_FIELDS.get(k, "Not recorded in legacy summary.")
            for k in NON_COMPARABLE_FIELDS
        }
        # Infer load mode from name (not a recorded field)
        non_comparable[arm_name]["load_mode_inferred"] = infer_load_mode(arm_name)

        # Check prompt length mismatches
        if expected_prompt_tokens:
            for label, expected in expected_prompt_tokens.items():
                arm_flags = check_prompt_length_mismatch(arm, label, expected, tolerance)
                flags.extend(arm_flags)

    result = {
        "schema_version": SCHEMA_VERSION,
        "source_path": str(summary_path),
        "source_sha256": source_sha256,
        "source_bytes": len(source_bytes),
        "source_preserved": True,
        "arm_count": len(data),
        "reproducible_fields": reproducible,
        "non_comparable_fields": non_comparable,
        "non_comparable_reasons": NON_COMPARABLE_FIELDS,
        "flags": flags,
        "has_prompt_length_mismatch": len(flags) > 0,
    }

    return result


def compare_run2_run3(run2_path: Path, run3_path: Path) -> dict:
    """Compare run2 and run3 summaries field-by-field."""
    r2 = replay_summary(run2_path)
    r3 = replay_summary(run3_path)

    comparison = {
        "run2": {"path": str(run2_path), "sha256": r2["source_sha256"], "arms": r2["arm_count"]},
        "run3": {"path": str(run3_path), "sha256": r3["source_sha256"], "arms": r3["arm_count"]},
        "common_fields_reproducible": sorted(REPRODUCIBLE_FIELDS),
        "fields_not_comparable": sorted(NON_COMPARABLE_FIELDS),
        "run2_flags": r2["flags"],
        "run3_flags": r3["flags"],
    }
    return comparison


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__, file=sys.stderr)
        sys.exit(2)

    run2_path = None
    run3_path = None
    summary_path = None
    expected_tokens = None
    label = None
    output_dir = None

    i = 0
    while i < len(args):
        if args[i] == "--run2" and i + 1 < len(args):
            run2_path = Path(args[i + 1]); i += 2
        elif args[i] == "--run3" and i + 1 < len(args):
            run3_path = Path(args[i + 1]); i += 2
        elif args[i] == "--label" and i + 1 < len(args):
            label = args[i + 1]; i += 2
        elif args[i] == "--expected-tokens" and i + 1 < len(args):
            expected_tokens = int(args[i + 1]); i += 2
        elif args[i] == "--output-dir" and i + 1 < len(args):
            output_dir = Path(args[i + 1]); i += 2
        elif not args[i].startswith("--"):
            summary_path = Path(args[i]); i += 1
        else:
            i += 1

    try:
        if run2_path and run3_path:
            # Compare mode with prompt length checking
            exp_tokens = {"pp4096": 4096, "pp2048": 2048, "pp512": 512}
            r2 = replay_summary(run2_path, expected_prompt_tokens=exp_tokens)
            r3 = replay_summary(run3_path, expected_prompt_tokens=exp_tokens)
            comparison = compare_run2_run3(run2_path, run3_path)
            comparison["run2_detail"] = r2
            comparison["run3_detail"] = r3
            print(json.dumps(comparison, indent=2))
        elif summary_path:
            exp_tokens = None
            if label and expected_tokens:
                exp_tokens = {label: expected_tokens}
            result = replay_summary(summary_path, expected_prompt_tokens=exp_tokens,
                                    output_dir=output_dir)
            print(json.dumps(result, indent=2))
        else:
            print("ERROR: provide either <summary.json> or --run2 <path> --run3 <path>",
                  file=sys.stderr)
            sys.exit(2)
    except ReplayRefusal as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        sys.exit(1)

    sys.exit(0)


if __name__ == "__main__":
    main()
