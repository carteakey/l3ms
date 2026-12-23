#!/usr/bin/env python3
"""Automated tests for the NemoChonk declarative benchmark harness.

Runs 8 test groups with synthetic fixtures. Lightweight Python only.
No model-sized fixtures. No inference. No GPU.

Usage: python3 run_tests.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

BENCH_DIR = Path(__file__).parent
FIXTURES = BENCH_DIR / "fixtures"

PASS = "PASS"
FAIL = "FAIL"

results = []


def record(group: str, name: str, status: str, detail: str = ""):
    results.append({"group": group, "name": name, "status": status, "detail": detail})
    tag = "✓" if status == PASS else "✗"
    print(f"  [{tag}] {group}/{name}: {status}" + (f" — {detail}" if detail else ""))


def run_adapter(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(BENCH_DIR / "dryrun_adapter.py")] + args,
        capture_output=True, text=True, timeout=30,
    )


def run_replay(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(BENCH_DIR / "replay_offline.py")] + args,
        capture_output=True, text=True, timeout=30,
    )


def test_group_1_valid_run2_replay():
    """Test 1: Valid run2 replay reproduces reproducible fields."""
    group = "1-valid-run2-replay"
    r = run_replay([str(FIXTURES / "run2_valid.json")])
    if r.returncode != 0:
        record(group, "exit-code", FAIL, f"rc={r.returncode}: {r.stderr}")
        return
    data = json.loads(r.stdout)
    ok = (
        data["source_preserved"] is True
        and data["arm_count"] == 4
        and "chonk_nomtp_ub512" in data["reproducible_fields"]
        and data["reproducible_fields"]["chonk_nomtp_ub512"]["steady_mean"] is not None
    )
    record(group, "reproduces-fields", PASS if ok else FAIL,
           f"arms={data['arm_count']}, preserved={data['source_preserved']}")
    ok2 = data["has_prompt_length_mismatch"] is False
    record(group, "no-false-mismatch-flag", PASS if ok2 else FAIL,
           f"flags={data['flags']}")


def test_group_2_valid_run3_replay():
    """Test 2: Valid run3 replay reproduces reproducible fields."""
    group = "2-valid-run3-replay"
    r = run_replay([str(FIXTURES / "run3_valid.json")])
    if r.returncode != 0:
        record(group, "exit-code", FAIL, f"rc={r.returncode}: {r.stderr}")
        return
    data = json.loads(r.stdout)
    ok = (
        data["source_preserved"] is True
        and data["arm_count"] == 3
        and "chonk_pinned_ub4096" in data["reproducible_fields"]
    )
    record(group, "reproduces-fields", PASS if ok else FAIL,
           f"arms={data['arm_count']}")
    # Pinned arm should have load_mode inferred as 'none'
    pinned = data["non_comparable_fields"].get("chonk_pinned_ub4096", {})
    ok2 = pinned.get("load_mode_inferred") == "none"
    record(group, "pinned-load-mode-inferred", PASS if ok2 else FAIL,
           f"load_mode_inferred={pinned.get('load_mode_inferred')}")


def test_group_3_auto_pinned_distinct_identities():
    """Test 3: Auto and pinned arms with one profile have distinct runtime identities."""
    group = "3-auto-pinned-distinct"
    r = run_adapter([str(FIXTURES / "exp_valid_dryrun.json")])
    if r.returncode != 0:
        record(group, "exit-code", FAIL, f"rc={r.returncode}: {r.stderr}")
        return
    plan = json.loads(r.stdout)
    identities = {a["id"]: a["runtime_identity"] for a in plan["arms"]}
    auto_id = identities.get("A", "")
    pinned_id = identities.get("B", "")
    ok = auto_id.startswith("auto:") and pinned_id.startswith("pinned:") and auto_id != pinned_id
    record(group, "distinct-identities", PASS if ok else FAIL,
           f"A={auto_id!r} B={pinned_id!r}")


def test_group_4_missing_fields_remain_unknown():
    """Test 4: Missing fields remain unknown (null), never converted to zero."""
    group = "4-missing-fields-unknown"
    r = run_replay([str(FIXTURES / "run_missing_fields.json")])
    if r.returncode != 0:
        record(group, "exit-code", FAIL, f"rc={r.returncode}: {r.stderr}")
        return
    data = json.loads(r.stdout)
    arm = data["reproducible_fields"].get("chonk_sparse", {})
    ok = (
        arm.get("startup_s") is None
        and arm.get("peak_vram_mib") is None
        and arm.get("steady_mean") is None
        and arm.get("steady_tg") == []
    )
    record(group, "nulls-preserved", PASS if ok else FAIL,
           f"startup_s={arm.get('startup_s')}, steady_mean={arm.get('steady_mean')}")
    # Verify none were converted to 0
    ok2 = all(v != 0 for v in arm.values() if v is not None and isinstance(v, (int, float)))
    record(group, "no-zero-conversion", PASS if ok2 else FAIL)


def test_group_5_4325_vs_4096_flagged():
    """Test 5: The 4,325-vs-4,096 mismatch is flagged."""
    group = "5-4325-vs-4096-flagged"
    r = run_replay([str(FIXTURES / "run_4325_mismatch.json"),
                    "--label", "pp4096", "--expected-tokens", "4096"])
    if r.returncode != 0:
        record(group, "exit-code", FAIL, f"rc={r.returncode}: {r.stderr}")
        return
    data = json.loads(r.stdout)
    ok = data["has_prompt_length_mismatch"] is True
    record(group, "mismatch-detected", PASS if ok else FAIL,
           f"flags={len(data['flags'])}")
    ok2 = any("4325" in f and "4096" in f for f in data["flags"])
    record(group, "mismatch-detail", PASS if ok2 else FAIL,
           f"flags={data['flags'][:1]}")


def test_group_6_mismatched_workload_refused():
    """Test 6: A mismatched workload hash is refused by the adapter."""
    group = "6-mismatched-workload-refused"
    r = run_adapter([str(FIXTURES / "exp_bad_workload_hash.json")])
    ok = r.returncode == 1 and "REFUSED" in r.stderr and "hash" in r.stderr.lower()
    record(group, "workload-hash-refused", PASS if ok else FAIL,
           f"rc={r.returncode}, stderr={r.stderr.strip()[:80]}")


def test_group_7_existing_output_not_overwritten():
    """Test 7: An existing output directory is not overwritten."""
    group = "7-existing-output-refused"
    with tempfile.TemporaryDirectory(dir=BENCH_DIR / "tmp") as td:
        td_path = Path(td)
        # Create a fake existing run artifact
        (td_path / "summary.json").write_text('{"existing": true}\n')
        r = run_replay([str(FIXTURES / "run2_valid.json"), "--output-dir", str(td_path)])
        ok = r.returncode == 1 and "REFUSED" in r.stderr
        record(group, "overwrite-refused", PASS if ok else FAIL,
               f"rc={r.returncode}, stderr={r.stderr.strip()[:80]}")
        # Verify the existing file was not modified
        ok2 = (td_path / "summary.json").read_text() == '{"existing": true}\n'
        record(group, "existing-preserved", PASS if ok2 else FAIL)


def test_group_8_dryrun_emits_plan_without_executing():
    """Test 8: Dry-run adapter emits the expected arm plan without executing."""
    group = "8-dryrun-emits-plan"
    r = run_adapter([str(FIXTURES / "exp_valid_dryrun.json")])
    if r.returncode != 0:
        record(group, "exit-code", FAIL, f"rc={r.returncode}: {r.stderr}")
        return
    plan = json.loads(r.stdout)
    ok = (
        plan["mode"] == "dry-run"
        and plan["executed"] is False
        and len(plan["arms"]) == 3
        and plan["warmups"] == 6
        and plan["measured_decodes"] == 6
        and plan["decode_tokens"] == 384
    )
    record(group, "plan-shape", PASS if ok else FAIL,
           f"arms={len(plan['arms'])}, executed={plan['executed']}")
    # Verify runtime-only fields are 'unknown', not fabricated
    arm0 = plan["arms"][0]
    ok2 = (
        arm0["executable_path"] == "unknown"
        and arm0["executable_sha256"] == "unknown"
        and arm0["profile_fingerprint"] == "unknown"
    )
    record(group, "runtime-fields-unknown", PASS if ok2 else FAIL)
    # Verify workload hash is present and deterministic
    ok3 = len(plan["workload_hash"]) == 64
    record(group, "workload-hash-present", PASS if ok3 else FAIL,
           f"hash={plan['workload_hash'][:16]}...")


def test_group_9_identity_collision_refused():
    """Bonus: Auto/pinned identity collision is refused."""
    group = "9-identity-collision-refused"
    r = run_adapter([str(FIXTURES / "exp_identity_collision.json")])
    ok = r.returncode == 1 and "collision" in r.stderr.lower()
    record(group, "collision-refused", PASS if ok else FAIL,
           f"rc={r.returncode}, stderr={r.stderr.strip()[:80]}")


def test_group_10_bad_prompt_length_refused():
    """Bonus: Prompt length mismatch in experiment definition is refused."""
    group = "10-bad-prompt-length-refused"
    r = run_adapter([str(FIXTURES / "exp_bad_prompt_length.json")])
    ok = r.returncode == 1 and "mismatch" in r.stderr.lower()
    record(group, "prompt-mismatch-refused", PASS if ok else FAIL,
           f"rc={r.returncode}, stderr={r.stderr.strip()[:80]}")


def main():
    print("NemoChonk bench harness tests")
    print(f"Fixtures: {FIXTURES}")
    print()

    # Generate fixtures first
    r = subprocess.run([sys.executable, str(BENCH_DIR / "make_fixtures.py")],
                       capture_output=True, text=True, timeout=15)
    if r.returncode != 0:
        print(f"FATAL: fixture generation failed: {r.stderr}", file=sys.stderr)
        sys.exit(2)
    print(r.stdout)
    print()

    test_group_1_valid_run2_replay()
    test_group_2_valid_run3_replay()
    test_group_3_auto_pinned_distinct_identities()
    test_group_4_missing_fields_remain_unknown()
    test_group_5_4325_vs_4096_flagged()
    test_group_6_mismatched_workload_refused()
    test_group_7_existing_output_not_overwritten()
    test_group_8_dryrun_emits_plan_without_executing()
    test_group_9_identity_collision_refused()
    test_group_10_bad_prompt_length_refused()

    print()
    passed = sum(1 for r in results if r["status"] == PASS)
    failed = sum(1 for r in results if r["status"] == FAIL)
    total = len(results)
    print(f"Results: {passed}/{total} passed, {failed} failed")

    # Group summary
    groups = {}
    for r in results:
        g = r["group"]
        if g not in groups:
            groups[g] = {"pass": 0, "fail": 0}
        groups[g]["pass" if r["status"] == PASS else "fail"] += 1
    print()
    print("Per-group:")
    for g, counts in sorted(groups.items()):
        status = "PASS" if counts["fail"] == 0 else "FAIL"
        print(f"  {g}: {counts['pass']} passed, {counts['fail']} failed [{status}]")

    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
