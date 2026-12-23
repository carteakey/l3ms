#!/usr/bin/env python3
"""Validate a completed NemoChonk direct-prefill probe receipt and recompute its statistics."""

import json
import statistics
import sys
from pathlib import Path

EXPECTED_BINARY = "9e81aa0317f6404b4a8a17bfe6785539d7687bca109ffbba2410fd7fa1b4fb87"
EXPECTED_FILES = {
    "nc_prefill_probe.cu": "1bafa11b6f55b89b1a6239a211ef0de7964aca249ac749c6245849fac1235667",
    "nc_probe_sha256.hpp": "58f23f4bb61ea81921a39b79da74eb4121421c2c8c078f0580cc400572143ade",
    "nc_kernels.cu": "08b4ed63930c8153a28ae703658a7db59f073459db44c65a5f7584f8db0f60fc",
}
EXPECTED_SIZES = [4194304, 6684672, 67108864, 268435456, 1073741824]
RAW_PAIR_BYTES = 3342336
FLOOR_BYTES = 8 * 1024**3


def close(actual, expected, tolerance=0.000002):
    return abs(actual - expected) <= tolerance


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: validate_prefill_probe.py RECEIPT EXIT_CODE_FILE OUTPUT_JSON")
    receipt_path, exit_path, output_path = map(Path, sys.argv[1:])
    data = json.loads(receipt_path.read_text())
    exit_code = int(exit_path.read_text().strip())
    checks = []

    def require(name, condition):
        checks.append({"check": name, "pass": bool(condition)})
        if not condition:
            raise ValueError(name)

    require("exit code is zero", exit_code == 0)
    require("top-level pass", data.get("pass") is True)
    require("not stopped early", data.get("stopped_early") is False)
    require("no errors", data.get("errors") == [])
    require("binary hash", data["hashes"]["binary_sha256"] == EXPECTED_BINARY)
    files = {Path(item["path"]).name: item["sha256"] for item in data["hashes"]["files"]}
    require("source hashes", files == EXPECTED_FILES)
    sizes = data.get("sizes", [])
    require("five sizes", len(sizes) == len(EXPECTED_SIZES))
    require("expected size order", [s["arena_bytes"] for s in sizes] == EXPECTED_SIZES)

    rows = []
    for index, size in enumerate(sizes):
        prefix = f"size {index}"
        require(f"{prefix} not skipped", not size.get("skipped", False))
        require(f"{prefix} measurement complete", size.get("measurement_complete") is True)
        require(f"{prefix} UVA", size.get("uva_identity") is True)
        require(f"{prefix} parity", size["parity"].get("pass") is True and size["parity"].get("mismatches") == 0)
        require(f"{prefix} parity coverage", size["parity"].get("experts_tested") == size["experts"])
        require(f"{prefix} device guards", size["guards"].get("device_guards_intact") is True)
        require(f"{prefix} host tail canary", size["guards"].get("host_tail_canary_intact") is True)
        require(f"{prefix} RAM floor", size["mem_available_after_bytes"] >= FLOOR_BYTES)
        summary = size.get("summary")
        require(f"{prefix} summary present", isinstance(summary, dict))
        pairs = size.get("pairs", [])
        require(f"{prefix} eight pairs", len(pairs) == 8)
        require(f"{prefix} requested pairs", summary["pairs_requested"] == 8)
        require(f"{prefix} completed pairs", summary["pairs_completed"] == 8)
        require(f"{prefix} alternating order", [p["order"] for p in pairs] == [
            "direct-first" if i % 2 == 0 else "bounce-first" for i in range(8)
        ])

        direct = [p["direct_ms"] for p in pairs]
        bounce = [p["bounce_ms"] for p in pairs]
        deltas = [p["delta_ms"] for p in pairs]
        for pair in pairs:
            require(f"{prefix} pair {pair['pair']} delta", close(
                pair["delta_ms"], pair["direct_ms"] - pair["bounce_ms"]
            ))
            require(f"{prefix} pair {pair['pair']} positive times",
                    pair["direct_ms"] > 0 and pair["bounce_ms"] > 0)

        expected = {
            "median_direct_ms": statistics.median(direct),
            "median_bounce_ms": statistics.median(bounce),
            "median_delta_ms": statistics.median(deltas),
            "mean_delta_ms": statistics.mean(deltas),
            "min_delta_ms": min(deltas),
            "max_delta_ms": max(deltas),
            "spread_direct_ms": max(direct) - min(direct),
            "spread_bounce_ms": max(bounce) - min(bounce),
        }
        for key, value in expected.items():
            require(f"{prefix} recomputed {key}", close(summary[key], value))

        used = size["experts"] * RAW_PAIR_BYTES
        direct_gbps = used / (expected["median_direct_ms"] / 1000.0) / 1e9
        bounce_gbps = used / (expected["median_bounce_ms"] / 1000.0) / 1e9
        speedup = expected["median_bounce_ms"] / expected["median_direct_ms"]
        require(f"{prefix} direct throughput units", close(summary["direct_raw_read_gbps"], direct_gbps, 0.00001))
        require(f"{prefix} bounce throughput units", close(summary["bounce_full_path_gbps"], bounce_gbps, 0.00001))
        require(f"{prefix} speedup units", close(summary["speedup_bounce_over_direct"], speedup, 0.00001))
        rows.append({
            "size_index": index,
            "arena_bytes": size["arena_bytes"],
            "experts": size["experts"],
            "median_direct_ms": expected["median_direct_ms"],
            "median_bounce_ms": expected["median_bounce_ms"],
            "median_delta_ms": expected["median_delta_ms"],
            "min_delta_ms": min(deltas),
            "max_delta_ms": max(deltas),
            "direct_gbps": direct_gbps,
            "bounce_gbps": bounce_gbps,
            "speedup": speedup,
            "all_pair_deltas_negative": all(delta < 0 for delta in deltas),
        })

    require("exact span-end case", sizes[1]["tail_bytes"] == 0 and sizes[1]["exact_span_end"] is True)
    report = {
        "receipt": str(receipt_path),
        "valid": True,
        "checks_passed": len(checks),
        "sizes": rows,
    }
    output_path.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        raise SystemExit(1)
