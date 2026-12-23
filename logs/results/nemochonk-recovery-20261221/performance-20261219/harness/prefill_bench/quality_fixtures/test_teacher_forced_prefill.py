#!/usr/bin/env python3
"""CPU-only synthetic tests; no engine, model, probe, or GPU binary is launched."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import teacher_forced_prefill as tf  # noqa: E402

PERF = HERE.parents[2]
RECEIPT_ROOT = PERF / "receipts/nemo-prefill-quality"
CASES = json.loads((HERE / "cases.json").read_text())
POSITIONS = list(range(1024, 1024 + tf.EXPECTED_SCORED_POSITIONS))


def synthetic_maps(phase: str, floor: int, first_candidate: int, second_candidate: int) -> dict[str, dict[int, int]]:
    """Construct three maps with exact pairwise discordance counts."""
    if phase == "default":
        first, second, candidate = "ref_a", "ref_b", "cand_off"
    else:
        first, second, candidate = "matched_pre", "matched_post", "direct"
    names = (first, second, candidate)
    targets = (floor, first_candidate, second_candidate)
    solution = None
    for all_distinct in range(20):
        x_num = first_candidate + second_candidate - floor - all_distinct
        y_num = floor + second_candidate - first_candidate - all_distinct
        z_num = floor + first_candidate - second_candidate - all_distinct
        if min(x_num, y_num, z_num) < 0 or any(value % 2 for value in (x_num, y_num, z_num)):
            continue
        x, y, z = x_num // 2, y_num // 2, z_num // 2
        if x + y + z + all_distinct <= len(POSITIONS):
            solution = (x, y, z, all_distinct)
            break
    if solution is None:
        raise AssertionError(f"No synthetic map solution for {phase} distances {targets}")
    x, y, z, all_distinct = solution
    maps = {name: {} for name in names}
    cursor = 0

    def assign(count: int, pattern: str) -> None:
        nonlocal cursor
        for position in POSITIONS[cursor:cursor + count]:
            base = position * 100 + 7
            values = {
                "x": (base, base, base + 1),       # first == second != candidate
                "y": (base, base + 1, base),       # first == candidate != second
                "z": (base + 1, base, base),       # second == candidate != first
                "w": (base, base + 1, base + 2),   # all pairwise different
                "same": (base, base, base),
            }[pattern]
            for name, value in zip(names, values):
                maps[name][position] = value
        cursor += count

    assign(x, "x")
    assign(y, "y")
    assign(z, "z")
    assign(all_distinct, "w")
    assign(len(POSITIONS) - cursor, "same")
    ordered = {name: maps[name] for name in tf.ARM_NAMES[phase]}
    assert tf.discordance(maps[first], maps[second])["count"] == floor
    assert tf.discordance(maps[first], maps[candidate])["count"] == first_candidate
    assert tf.discordance(maps[second], maps[candidate])["count"] == second_candidate
    return ordered


def write_top1(path: Path, rows: dict[int, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(
        f"{index} {position} 1 0 {rows[position]}\n"
        for index, position in enumerate(sorted(rows))
    ))


def write_synthetic_phase(root: Path, phase: str, maps: dict[str, dict[int, int]]) -> dict:
    run_dir = root / f"{phase}-run"
    plan = tf.build_plan(phase, run_dir, True)
    plan["synthetic_fixture"] = True
    plan_path = run_dir / "plan.json"
    tf.write_json(plan_path, plan)
    evaluation = tf.evaluate_phase(phase, maps)
    if not evaluation["pass"]:
        raise AssertionError("Receipt-builder fixture must be a passing comparison")
    token_hash = tf.canonical_sha256(f"synthetic-combined-{phase}")
    token_ids_hash = tf.canonical_sha256(f"synthetic-id-list-{phase}")
    master_hash = tf.canonical_sha256("synthetic-frozen-master")
    arms = []
    for spec in plan["arms"]:
        name = spec["name"]
        arms.append({
            "schema_version": tf.SCHEMA_VERSION,
            "phase": phase,
            "name": name,
            "valid": True,
            "binary": spec["binary"],
            "binary_sha256": spec["expected_binary_sha256"],
            "binary_sha256_after": spec["expected_binary_sha256"],
            "returncode": 0,
            "env": spec["env"],
            "cmd": spec["cmd"],
            "nc_eprof_save_unset": True,
            "scored_positions": tf.EXPECTED_SCORED_POSITIONS,
            "position_set_sha256": evaluation["position_set_sha256"],
            "tokens_sha256": token_hash,
            "token_ids_sha256": token_ids_hash,
            "profile_initial_sha256": master_hash,
            "profile_final_sha256": tf.canonical_sha256(f"synthetic-private-final-{phase}-{name}"),
            "master_profile_sha256_before": master_hash,
            "master_profile_sha256_after": master_hash,
            "ram_before_mib": 20000 if phase == "mechanism" else 12000,
            "ram_min_mib": 9000,
            "ram_after_mib": 11000,
            "log_checks": {
                "valid": True,
                "direct_launch_failed": False,
                "alloc_clamped": False,
            },
            "synthetic_fixture": True,
        })
    summary = {
        "schema_version": tf.SCHEMA_VERSION,
        "phase": phase,
        "mode": "execute",
        "status": "pass",
        "pass": True,
        "created_utc": "2026-12-20T00:00:00+00:00",
        "out": str(run_dir),
        "candidate_binary_sha256": tf.CANDIDATE_SHA256,
        "reference_binary_sha256": tf.REFERENCE_SHA256,
        "master_profile_path": str(tf.MASTER_PROFILE),
        "master_profile_sha256": master_hash,
        "master_profile_final_sha256": master_hash,
        "tokens": {
            "path": str(run_dir / "combined.tok"),
            "count": tf.EXPECTED_TOKEN_IDS,
            "sha256": token_hash,
            "token_ids_sha256": token_ids_hash,
        },
        "tokens_sha256": token_hash,
        "token_ids_sha256": token_ids_hash,
        "pre_registered_plan": str(plan_path),
        "pre_registered_plan_sha256": tf.sha256(plan_path),
        "preflight": {"synthetic_fixture": True},
        "arms": arms,
        "synthetic_fixture": True,
        **evaluation,
    }
    tf.write_json(run_dir / "summary.json", summary)
    tf.write_json(root / f"{phase}.json", summary)
    return summary


def write_valid_pair(root: Path) -> None:
    default = CASES["default_comparison_pass"]
    mechanism = CASES["mechanism_comparison_pass"]
    write_synthetic_phase(root, "default", synthetic_maps("default", default["floor"], *default["candidate_counts"]))
    write_synthetic_phase(
        root,
        "mechanism",
        synthetic_maps("mechanism", mechanism["floor"], *mechanism["candidate_counts"]),
    )


class QualityFixtureTests(unittest.TestCase):
    def setUp(self) -> None:
        RECEIPT_ROOT.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix=".quality-test-", dir=RECEIPT_ROOT)
        self.root = Path(self.temporary.name)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_token_combination_exact_count_and_hashes(self) -> None:
        token_dir = self.root / "tokens"
        token_dir.mkdir()
        ids = list(range(tf.EXPECTED_TOKEN_IDS))
        (token_dir / "chunk0.tok").write_text(",".join(map(str, ids[:1024])) + "\n")
        (token_dir / "chunk1.tok").write_text(",".join(map(str, ids[1024:])) + "\n")
        out = self.root / "combined"
        out.mkdir()
        receipt = tf.combine_tokens(token_dir, out)
        self.assertEqual(receipt["count"], 2048)
        self.assertEqual(receipt["token_ids_sha256"], tf.canonical_sha256(ids))
        self.assertEqual(receipt["sha256"], tf.sha256(out / "combined.tok"))
        self.assertEqual([chunk["count"] for chunk in receipt["chunks"]], [1024, 1024])
        (token_dir / "chunk1.tok").write_text(",".join(map(str, ids[1024:-1])) + "\n")
        with self.assertRaisesRegex(tf.QualityGateError, "Expected 2048"):
            tf.combine_tokens(token_dir, out)

    def test_position_set_mismatch_and_short_count_are_rejected(self) -> None:
        case = CASES["position_set_mismatch"]
        left = {position: position * 3 for position in POSITIONS}
        right = dict(left)
        removed = right.pop(case["start"])
        right[case["replacement_position"]] = removed
        self.assertEqual(len(right), tf.EXPECTED_SCORED_POSITIONS)
        with self.assertRaisesRegex(tf.QualityGateError, "Position-set mismatch"):
            tf.validate_position_sets({"left": left, "right": right})
        with self.assertRaisesRegex(tf.QualityGateError, "expected 1023 positions"):
            tf.validate_position_sets({"short": dict(list(left.items())[:-1])})
        path = self.root / "top1.hashes"
        write_top1(path, left)
        self.assertEqual(tf.parse_top1(path), left)
        write_top1(path, dict(list(left.items())[:-1]))
        with self.assertRaisesRegex(tf.QualityGateError, "expected 1023 scored positions"):
            tf.parse_top1(path)

    def test_noise_floor_allowance_math(self) -> None:
        for case in CASES["noise_allowance"]:
            with self.subTest(floor=case["floor"]):
                self.assertEqual(tf.noise_allowance(case["floor"]), case["expected"])
        with self.assertRaises(tf.QualityGateError):
            tf.noise_allowance(-1)

    def test_default_and_mechanism_comparison_math(self) -> None:
        for phase, case_name in (
            ("default", "default_comparison_pass"),
            ("mechanism", "mechanism_comparison_pass"),
            ("mechanism", "mechanism_comparison_fail"),
        ):
            case = CASES[case_name]
            with self.subTest(case=case_name):
                maps = synthetic_maps(phase, case["floor"], *case["candidate_counts"])
                result = tf.evaluate_phase(phase, maps)
                self.assertEqual(result["floor_discordances"], case["floor"])
                self.assertEqual(result["noise_allowance_discordances"], case["expected_allowance"])
                self.assertEqual(result["pass"], case["expected_pass"])
                self.assertEqual(result["scored_positions"], 1023)
                self.assertEqual(len(result["comparisons"]), 3)
                self.assertEqual(len(result["candidate_assessments"]), 2)
                if phase == "mechanism":
                    self.assertEqual(result["floor_pair"], ["matched_pre", "matched_post"])
                    self.assertEqual(
                        set(result["candidate_assessments"]),
                        {"matched_pre__direct", "matched_post__direct"},
                    )

    def test_plan_env_command_and_inherited_env_sanitization(self) -> None:
        for phase in ("default", "mechanism"):
            with self.subTest(phase=phase):
                plan = tf.build_plan(phase, self.root / phase, False)
                self.assertEqual(plan["mode"], "dry-run")
                self.assertFalse(plan["execute"])
                self.assertTrue(plan["pre_registered_before_results"])
                for spec in plan["arms"]:
                    self.assertEqual(tf.command_errors(spec["cmd"]), [])
                    inherited = {
                        "NC_EPROF_SAVE": "/must/not/be/used",
                        "NC_PREFILL_DIRECT_PIN": "1",
                        "NC_PIN_MODE": "map",
                        "NC_DECODE_GPU_MISS_OVERLAP": "1",
                        "PRESERVE_UNRELATED": "yes",
                    }
                    env = tf.sanitized_env(spec["env"], inherited)
                    self.assertNotIn("NC_EPROF_SAVE", env)
                    self.assertEqual(env["PRESERVE_UNRELATED"], "yes")
                    for key, value in spec["env"].items():
                        self.assertEqual(env[key], value)
                    if spec["name"] != "direct":
                        self.assertNotIn("NC_PREFILL_DIRECT_PIN", env)
                        if phase == "default":
                            self.assertNotIn("NC_PIN_MODE", env)
                if phase == "mechanism":
                    matched = plan["arms"][0]["env"]
                    direct = plan["arms"][1]["env"]
                    self.assertEqual(
                        {key for key in direct if direct[key] != matched.get(key)},
                        {"NC_PREFILL_DIRECT_PIN"},
                    )
        spec = tf.arm_specs("default", self.root / "bad", self.root / "tokens")[0]
        self.assertIn("MTP flags are forbidden", tf.command_errors([*spec["cmd"], "--mtp"]))

    def test_engine_log_guards_match_scorer_receipt_path(self) -> None:
        specs = {
            spec["name"]: spec
            for spec in tf.arm_specs("mechanism", self.root / "logs", self.root / "combined.tok")
        }
        pin = "[nc] pin_experts: mode=alloc budget=8.00 GiB pinned=8.00 GiB in 1 range(s); 5/28 MoE layer(s) eligible"
        armed = (
            "[nc] prefill_direct_pin: ARMED allocator=alloc arena=8.00 GiB UVA=identity-ok "
            "ram_floor=8.0 GiB covered=5/28 layer(s) cold_slots=1 cold_min_t=32 "
            "NC_DECODE_PCIE_FRAC=0 (parsed 0.000) STRATA_PCIE_COLD_PREFILL=1 (mode 1; -1=auto 0=off 1=force)"
        )
        direct = tf.validate_engine_log(specs["direct"], pin + "\n" + armed + "\n")
        self.assertTrue(direct["valid"], direct["errors"])
        self.assertEqual(direct["miss_stats"], [])
        control = tf.validate_engine_log(specs["matched_pre"], pin + "\n")
        self.assertTrue(control["valid"], control["errors"])
        failed = tf.validate_engine_log(
            specs["direct"],
            pin + "\n" + armed + "\n[nc] prefill_direct_pin: direct converter launch FAILED for expert 2\n",
        )
        self.assertFalse(failed["valid"])
        self.assertTrue(failed["direct_launch_failed"])
        clamped = tf.validate_engine_log(
            specs["direct"],
            pin + "\n[nc] pin_experts: alloc mode clamped to 4.00 GiB\n" + armed + "\n",
        )
        self.assertFalse(clamped["valid"])
        self.assertTrue(clamped["alloc_clamped"])
        unexpected = tf.validate_engine_log(
            specs["matched_pre"],
            pin + "\n[nc-prefill-direct-stats] direct_experts=1 direct_bytes=2 fallback_experts=3 fallback_bytes=4\n",
        )
        self.assertFalse(unexpected["valid"])

    def test_bracket_validator_accepts_complete_synthetic_pass(self) -> None:
        write_valid_pair(self.root)
        result = tf.validate_bracket_receipts(self.root)
        self.assertTrue(result["pass"])
        self.assertEqual(result["candidate_sha256"], tf.CANDIDATE_SHA256)
        self.assertEqual(result["phases"]["default"]["noise_allowance_discordances"], 90)
        self.assertEqual(result["phases"]["mechanism"]["noise_allowance_discordances"], 32)

    def test_bracket_validator_refuses_missing_receipt(self) -> None:
        write_valid_pair(self.root)
        (self.root / "mechanism.json").unlink()
        with self.assertRaisesRegex(tf.QualityGateError, "mechanism quality receipt is missing"):
            tf.validate_bracket_receipts(self.root)

    def test_bracket_validator_refuses_wrong_candidate_hash(self) -> None:
        mutations = (
            ("default-top", "default", lambda receipt: receipt.__setitem__("candidate_binary_sha256", CASES["wrong_candidate_sha256"])),
            ("default-arm", "default", lambda receipt: receipt["arms"][1].__setitem__("binary_sha256", CASES["wrong_candidate_sha256"])),
            ("mechanism-top", "mechanism", lambda receipt: receipt.__setitem__("candidate_binary_sha256", CASES["wrong_candidate_sha256"])),
            ("mechanism-direct", "mechanism", lambda receipt: receipt["arms"][1].__setitem__("binary_sha256", CASES["wrong_candidate_sha256"])),
        )
        for label, phase, mutate in mutations:
            with self.subTest(mutation=label):
                root = self.root / label
                write_valid_pair(root)
                path = root / f"{phase}.json"
                receipt = json.loads(path.read_text())
                mutate(receipt)
                tf.write_json(path, receipt)
                with self.assertRaisesRegex(tf.QualityGateError, "hash mismatch"):
                    tf.validate_bracket_receipts(root)

    def test_bracket_validator_refuses_tuned_allowance_and_plan_drift(self) -> None:
        tuned_root = self.root / "tuned"
        write_valid_pair(tuned_root)
        path = tuned_root / "mechanism.json"
        receipt = json.loads(path.read_text())
        receipt["noise_allowance_discordances"] += 1
        tf.write_json(path, receipt)
        with self.assertRaisesRegex(tf.QualityGateError, "allowance was tuned"):
            tf.validate_bracket_receipts(tuned_root)

        drift_root = self.root / "drift"
        write_valid_pair(drift_root)
        receipt = json.loads((drift_root / "default.json").read_text())
        plan_path = Path(receipt["pre_registered_plan"])
        plan = json.loads(plan_path.read_text())
        plan["expected_candidate_binary_sha256"] = CASES["wrong_candidate_sha256"]
        tf.write_json(plan_path, plan)
        with self.assertRaisesRegex(tf.QualityGateError, "plan hash mismatch"):
            tf.validate_bracket_receipts(drift_root)

    def test_bracket_validator_refuses_dry_run_as_pass(self) -> None:
        write_valid_pair(self.root)
        path = self.root / "default.json"
        receipt = json.loads(path.read_text())
        receipt["mode"] = "dry-run"
        tf.write_json(path, receipt)
        with self.assertRaisesRegex(tf.QualityGateError, "dry-run/aborted receipt is not a pass"):
            tf.validate_bracket_receipts(self.root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
