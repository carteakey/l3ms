"""Synthetic CPU-only tests. No engine, model, GPU, service, or lock is used."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import run_prefill_bracket as d

PIN = "[nc] pin_experts: mode=alloc budget=8.00 GiB pinned=8.00 GiB in 1 range(s); 5/28 MoE layer(s) eligible"
ARMED = (
    "[nc] prefill_direct_pin: ARMED allocator=cudaHostAlloc(Mapped|Portable) "
    "arena=8.00 GiB UVA=identity-ok ram_floor=8.0 GiB covered=5/28 layer(s) "
    "cold_slots=1 cold_min_t=32 NC_DECODE_PCIE_FRAC=0 (parsed 0.000) "
    "STRATA_PCIE_COLD_PREFILL=1 (mode 1; -1=auto 0=off 1=force); synthetic fixture"
)
RATES = (1, 9999, 101, 104, 103, 102, 105, 106, 107, 108)
FAST_RATES = (1, 9999, 111, 114, 113, 112, 115, 116, 117, 118)


def stdout_fixture(rates=RATES):
    return "\n".join(
        [
            "| Mode | GPUs | Prompt (tok) | Gen (tok) | pp (tok/s) | tg (tok/s) | VRAM Hit% | Promotes |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
            *[
                f"| Base | 1 | 2048 | 1 | {rate}.00 | 30.00 | 100.0% | 999 |"
                for rate in rates
            ],
        ]
    ) + "\n"


def stderr_fixture(
    name,
    *,
    direct_experts=2,
    direct_bytes=20,
    fallback_experts=7,
    fallback_bytes=70,
    misses=None,
):
    if name.startswith("ref_"):
        return "[nc] Loaded in 1.00s | synthetic fixture\n"
    lines = [ARMED, PIN] if name == "direct" else [PIN]
    misses = misses or [20 + index for index in range(10)]
    assert len(misses) == 10
    for index, cpu_misses in enumerate(misses):
        lines.extend(
            [
                f"[nc-bench-prefill] pp_n=2048 rep={index}",
                f"[nc-miss-stats] lookups=100 vram_hits={100 - cpu_misses} peer_hits=0 "
                f"cpu_misses={cpu_misses} gpu_fetches=0 promotions=0",
            ]
        )
        if name == "direct":
            lines.append(
                f"[nc-prefill-direct-stats] direct_experts={direct_experts} "
                f"direct_bytes={direct_bytes} fallback_experts={fallback_experts} "
                f"fallback_bytes={fallback_bytes}"
            )
    return "\n".join(lines) + "\n"


def parsed_fixture(direct_rates=RATES):
    arms = {}
    for name in d.ARM_NAMES:
        rates = direct_rates if name == "direct" else RATES
        arms[name] = d.parse_arm(name, stdout_fixture(rates), stderr_fixture(name))
    return arms


class DriverTests(unittest.TestCase):
    def setUp(self):
        self.actual_mem_before = d.quality.available_mib()
        if self.actual_mem_before < d.RAM_FLOOR_MIB:
            self.fail(f"Actual MemAvailable below 12 GiB before test: {self.actual_mem_before}")
        temporary = tempfile.TemporaryDirectory(prefix=".driver-test-", dir=d.HERE)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.addCleanup(self.check_actual_memory)

    def check_actual_memory(self):
        after = d.quality.available_mib()
        if after < d.RAM_FLOOR_MIB:
            raise AssertionError(f"Actual MemAvailable below 12 GiB after test: {after}")
        self.actual_mem_after = after

    def test_plan_order_commands_env_and_memory(self):
        out = self.root / "plan"
        plan = d.build_plan(out, False)
        self.assertFalse(out.exists())
        self.assertEqual([arm["name"] for arm in plan["arms"]], list(d.ARM_NAMES))
        self.assertEqual(plan["mode"], "dry-run")
        self.assertTrue(plan["inspection_only"])
        self.assertFalse(plan["inherit_env"])
        self.assertEqual(plan["preflight"]["master_profile"], str(d.MASTER_PROFILE))
        self.assertEqual(plan["guards"]["mem_available_floor_mib"], 12288)
        self.assertEqual(plan["guards"]["pinned_load_min_mib"], 16384)
        self.assertEqual(
            [arm["min_mem_available_before_load_mib"] for arm in plan["arms"]],
            [12288, 16384, 16384, 16384, 12288],
        )
        self.assertEqual(plan["thresholds"]["routing_max_cpu_miss_delta"], 0)
        self.assertEqual(plan["thresholds"]["matched_control_drift_pct"], 0.0)
        profiles = set()
        for arm in plan["arms"]:
            argv = arm["argv"]
            self.assertIn("--bench", argv)
            self.assertEqual(argv[argv.index("--pp") + 1], "2048")
            self.assertEqual(argv[argv.index("--tg") + 1], "1")
            self.assertEqual(argv[argv.index("--repeats") + 1], "10")
            self.assertEqual(argv[argv.index("--ctx") + 1], "2176")
            self.assertNotIn(str(d.MASTER_PROFILE), argv)
            self.assertNotIn(str(d.PROFILE_SOURCE), argv)
            self.assertFalse(any(part == "--mtp" or part.startswith("--mtp-") for part in argv))
            self.assertFalse(any(part == "--lookup" or part.startswith("--lookup-") for part in argv))
            self.assertIn("NC_EPROF_SAVE", arm["unset"])
            profiles.add(argv[-1])
        self.assertEqual(len(profiles), 5)
        ref_start, pre, direct, post, ref_end = plan["arms"]
        self.assertEqual(ref_start["env"], ref_end["env"])
        self.assertEqual(pre["env"], post["env"])
        self.assertEqual(
            {key for key in direct["env"] if direct["env"][key] != pre["env"].get(key)},
            {"NC_PREFILL_DIRECT_PIN"},
        )
        self.assertNotIn("NC_HTTP_MISS_STATS", ref_start["env"])
        self.assertNotIn("NC_GPU_RAW_CONVERT", ref_start["env"])

    def test_plan_rejects_existing_alias_and_escape(self):
        existing = self.root / "existing"
        existing.mkdir()
        with self.assertRaises(d.DriverError):
            d.build_plan(existing, False)
        alias = self.root / "alias"
        alias.symlink_to(self.root / "missing")
        with self.assertRaises(d.DriverError):
            d.resolve_out(str(alias), False)
        with self.assertRaises(d.DriverError):
            d.resolve_out(str(self.root / ".." / ".." / "outside"), False)
        with self.assertRaises(d.DriverError):
            d.resolve_out("/tmp/<WORK_DIR>", False)

    def test_sanitized_env_has_no_inherited_overrides(self):
        plan = d.build_plan(self.root / "env", False)
        base = {
            "PATH": "/usr/bin",
            "HOME": "<HOME>
            "UNRELATED": "must-not-leak",
            "NC_EPROF_SAVE": "/must/not/be/used",
            "NC_PREFILL_DIRECT_PIN": "1",
            "NC_HTTP_MISS_STATS": "1",
            "NC_PIN_MODE": "map",
            "NC_DECODE_GPU_MISS_OVERLAP": "1",
            "STRATA_PCIE_COLD_PREFILL": "0",
        }
        for arm in plan["arms"]:
            with self.subTest(arm=arm["name"]):
                env = d.sanitized_env(arm, base)
                self.assertNotIn("UNRELATED", env)
                self.assertNotIn("NC_EPROF_SAVE", env)
                self.assertNotIn("NC_DECODE_GPU_MISS_OVERLAP", env)
                self.assertEqual(env["PATH"], "/usr/bin")
                for key, value in arm["env"].items():
                    self.assertEqual(env[key], value)
                if arm["name"] != "direct":
                    self.assertNotIn("NC_PREFILL_DIRECT_PIN", env)
                if arm["name"].startswith("ref_"):
                    self.assertNotIn("NC_HTTP_MISS_STATS", env)
                    self.assertNotIn("NC_PIN_MODE", env)

    def test_parse_all_arms_positionally_and_discard_warmups(self):
        for name in d.ARM_NAMES:
            with self.subTest(arm=name):
                result = d.parse_arm(name, stdout_fixture(), stderr_fixture(name))
                self.assertTrue(result["valid"])
                self.assertEqual(result["name"], name)
                self.assertEqual(result["parser_arm"], d.PARSER_NAMES[name])
                self.assertEqual(
                    [result[key] for key in ("median", "min", "max", "spread")],
                    [104.5, 101, 108, 7],
                )
                self.assertEqual([row["rep"] for row in result["repeats"]], list(range(2, 10)))
                self.assertEqual(result["repeats"][1]["pp_tps"], 104)
                self.assertEqual("direct_experts" in result["repeats"][0], name == "direct")
                self.assertEqual("cpu_misses" in result["repeats"][0], name in d.PINNED_ARMS)

    def test_missing_duplicate_marker_row_and_stream_failures(self):
        good_out = stdout_fixture()
        good_err = stderr_fixture("direct")
        marker = "[nc-bench-prefill] pp_n=2048 rep=2\n"
        cases = {
            "missing-marker": (good_out, good_err.replace(marker, "", 1)),
            "duplicate-marker": (good_out, good_err.replace(marker, marker * 2, 1)),
            "nonadjacent-receipt": (good_out, good_err.replace(marker, marker + "noise\n", 1)),
            "missing-row": (good_out.rsplit("\n", 2)[0] + "\n", good_err),
            "duplicate-rows": (good_out + good_out, good_err),
            "marker-on-stdout": (good_out + marker, good_err),
            "row-on-stderr": (good_out, good_err + "| Base | 1 | 2048 | 1 | 101.00 |\n"),
        }
        for label, (out, err) in cases.items():
            with self.subTest(case=label), self.assertRaises(ValueError):
                d.parse_arm("direct", out, err)

    def test_direct_presence_conservation_and_attribution(self):
        direct_line = "[nc-prefill-direct-stats]"
        for name in set(d.ARM_NAMES) - {"direct"}:
            with self.subTest(control=name), self.assertRaises(ValueError):
                d.parse_arm(name, stdout_fixture(), stderr_fixture(name) + direct_line)
        for kwargs in (
            {"direct_experts": 0},
            {"direct_bytes": 0},
            {"direct_experts": 8, "fallback_experts": 7},
            {"misses": [8] * 10},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                d.parse_arm("direct", stdout_fixture(), stderr_fixture("direct", **kwargs))
        # Entries may equal, but need not equal, CPU lookups; equality is valid.
        equal = d.parse_arm(
            "direct", stdout_fixture(), stderr_fixture("direct", misses=[9] * 10)
        )
        self.assertTrue(equal["valid"])
        self.assertEqual(equal["repeats"][0]["direct_experts"] + equal["repeats"][0]["fallback_experts"], 9)

    def test_clamp_failure_and_load_receipt_guards(self):
        good = stderr_fixture("direct")
        cases = {
            "clamp": "alloc mode clamped\n" + good,
            "failed-launch": good + "direct converter launch FAILED for expert 2\n",
            "wrong-eligible-layers": good.replace("5/28 MoE", "4/28 MoE"),
            "missing-pin": good.replace(PIN + "\n", ""),
            "wrong-arena": good.replace("arena=8.00 GiB", "arena=7.00 GiB"),
            "wrong-uva": good.replace("UVA=identity-ok", "UVA=identity-failed"),
            "missing-covered": good.replace("covered=5/28 layer(s) ", ""),
            "missing-frac": good.replace("NC_DECODE_PCIE_FRAC=0 (parsed 0.000) ", ""),
            "wrong-cold": good.replace("STRATA_PCIE_COLD_PREFILL=1 (mode 1;", "STRATA_PCIE_COLD_PREFILL=0 (mode 0;"),
        }
        for label, err in cases.items():
            with self.subTest(case=label), self.assertRaises(ValueError):
                d.parse_arm("direct", stdout_fixture(), err)

    def test_routing_drift_and_acceptance(self):
        thresholds = d.threshold_policy(0, 0.0)
        arms = parsed_fixture(FAST_RATES)
        result = d.evaluate_bracket(arms, thresholds)
        self.assertEqual(result["status"], "pass")
        self.assertTrue(result["pass"])
        self.assertTrue(result["routing"]["pass"])
        self.assertEqual(result["matched_control_drift"]["percent"], 0)
        self.assertIn("reproduction", result["acceptance"])

        mismatched = parsed_fixture(FAST_RATES)
        mismatched["matched_pre"]["repeats"][0]["cpu_misses"] += 1
        result = d.evaluate_bracket(mismatched, thresholds)
        self.assertEqual(result["status"], "invalid")
        self.assertFalse(result["routing"]["pass"])

        drifted = parsed_fixture(FAST_RATES)
        drifted["matched_post"]["median"] = 110.0
        result = d.evaluate_bracket(drifted, thresholds)
        self.assertEqual(result["status"], "inconclusive")
        result = d.evaluate_bracket(drifted, d.threshold_policy(0, 10.0))
        self.assertEqual(result["status"], "pass")

        slower = parsed_fixture(RATES)
        self.assertEqual(d.evaluate_bracket(slower, thresholds)["status"], "fail")

    def test_memory_guard_boundaries(self):
        values = iter((16384, 12288, 12287))
        guard = d.MemoryGuard(lambda: next(values))
        self.assertEqual(guard.before_load(True), 16384)
        self.assertEqual(guard.sample("during"), 12288)
        with self.assertRaises(d.RamGuardError):
            guard.sample("below-floor")
        self.assertEqual(guard.minimum_mib, 12287)
        self.assertEqual(guard.samples[-1]["mem_available_mib"], 12287)
        self.assertFalse(guard.samples[-1]["pass"])
        with self.assertRaises(d.RamGuardError):
            d.MemoryGuard(lambda: 12287).before_load(False)
        with self.assertRaises(d.RamGuardError):
            d.MemoryGuard(lambda: 16383).before_load(True)
        self.assertEqual(d.MemoryGuard(lambda: 12288).before_load(False), 12288)
        self.assertEqual(d.MemoryGuard(lambda: 16384).before_load(True), 16384)

    def load_quality_helper(self):
        path = d.PERF / "harness/prefill_bench/quality_fixtures/test_teacher_forced_prefill.py"
        return d.load_module("_nc_driver_synthetic_quality_helper", path)

    def write_quality_pair(self, root):
        helper = self.load_quality_helper()
        helper.write_valid_pair(root)
        for phase in ("default", "mechanism"):
            path = root / f"{phase}.json"
            receipt = json.loads(path.read_text())
            for arm in receipt["arms"]:
                arm["ram_before_mib"] = 20000 if phase == "mechanism" else 13000
                arm["ram_min_mib"] = 13000
                arm["ram_after_mib"] = 13000
            path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")

    def test_quality_receipt_integration_hash_and_ram_gates(self):
        valid = self.root / "quality-valid"
        self.write_quality_pair(valid)
        evidence = d.validate_quality_receipts(valid)
        self.assertTrue(evidence["pass"])
        self.assertEqual(evidence["dispatch_ram_floor_mib"], 12288)
        self.assertEqual(evidence["dispatch_pinned_load_min_mib"], 16384)
        with self.assertRaises(d.quality.QualityGateError):
            d.validate_quality_receipts(valid, candidate_sha256="c" * 64)

        missing = self.root / "quality-missing"
        self.write_quality_pair(missing)
        (missing / "mechanism.json").unlink()
        with self.assertRaises(d.quality.QualityGateError):
            d.validate_quality_receipts(missing)

        low = self.root / "quality-low-ram"
        self.write_quality_pair(low)
        path = low / "default.json"
        receipt = json.loads(path.read_text())
        receipt["arms"][0]["ram_min_mib"] = 12287
        path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
        with self.assertRaisesRegex(d.DriverError, "12 GiB dispatch floor"):
            d.validate_quality_receipts(low)

    def test_supervisor_evidence_gate(self):
        valid = {
            "gpu_window_approved": True,
            "approval_reference": "synthetic-approval",
            "review_pass": True,
            "native_pass": d.CANDIDATE_SHA256,
            "bench_smoke_pass": d.CANDIDATE_SHA256,
            "probe_pass": True,
        }
        self.assertTrue(d.validate_supervisor_evidence(valid, d.CANDIDATE_SHA256)["probe_pass"])
        for key, value in (
            ("gpu_window_approved", False),
            ("approval_reference", ""),
            ("review_pass", False),
            ("native_pass", "d" * 64),
            ("bench_smoke_pass", "d" * 64),
            ("probe_pass", False),
        ):
            with self.subTest(key=key), self.assertRaises(d.DriverError):
                d.validate_supervisor_evidence({**valid, key: value}, d.CANDIDATE_SHA256)
        waived = d.validate_supervisor_evidence(
            {**valid, "probe_pass": False, "supervisor_waiver_reason": "synthetic reason"},
            d.CANDIDATE_SHA256,
        )
        self.assertFalse(waived["probe_pass"])

    def test_interrupted_arm_is_never_valid(self):
        out = self.root / "interrupt"
        plan = d.build_plan(out, True)

        class InterruptingGuard:
            def __init__(self):
                self.calls = 0
                self.samples = []
                self.minimum_mib = 20000

            def sample(self, label, required_mib=d.RAM_FLOOR_MIB):
                self.calls += 1
                if self.calls == 1:
                    raise KeyboardInterrupt
                self.samples.append(
                    {"label": label, "mem_available_mib": 20000, "required_mib": required_mib, "pass": True}
                )
                return 20000

        guard = InterruptingGuard()
        identities = {"master_sha256": "a" * 64, "candidate_sha256": d.CANDIDATE_SHA256}
        with (
            mock.patch.object(d, "MemoryGuard", return_value=guard),
            mock.patch.object(d.quality, "sha256", return_value="0" * 64),
        ):
            with self.assertRaises(KeyboardInterrupt):
                d.execute_arm(plan, plan["arms"][0], identities, {}, True)
        receipt = json.loads((out / "ref_start" / "result.json").read_text())
        self.assertFalse(receipt["valid"])
        self.assertTrue(any("KeyboardInterrupt" in error for error in receipt["errors"]))

    def test_dry_run_launches_nothing_and_creates_nothing(self):
        out = self.root / "dry-run"
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(d.subprocess, "Popen", side_effect=AssertionError("launch forbidden")),
            mock.patch.object(d, "live_state", side_effect=AssertionError("live preflight forbidden")),
            mock.patch.object(d, "validate_quality_receipts", side_effect=AssertionError("quality read forbidden")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            rc = d.main(["--dry-run", "--out", str(out)])
        self.assertEqual(rc, 0)
        self.assertFalse(out.exists())
        plan = json.loads(stdout.getvalue())
        self.assertEqual(plan["mode"], "dry-run")
        self.assertEqual([arm["name"] for arm in plan["arms"]], list(d.ARM_NAMES))
        self.assertIn("direct cmd:", stderr.getvalue())
        self.assertIn("--ctx 2176", stderr.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
