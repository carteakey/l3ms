"""Synthetic checks only. No stage, model, engine or hardware access."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import manifest


class ManifestTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=manifest.HERE)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        here = patch.object(manifest, "HERE", self.base)
        here.start()
        self.addCleanup(here.stop)
        self.plan = json.loads(json.dumps(manifest.manifest()))
        self.arms = self.plan["arms"]

    def test_order_and_argv(self):
        self.assertEqual([a["name"] for a in self.arms],
                         ["ref_start", "matched_pre", "direct", "matched_post", "ref_end"])
        flags = ("--bench --pp 2048 --tg 1 --repeats 10 --ctx 2176 --chunk 128 "
                 "--cuda-graph 0 --vram-reserve-gb 0.375 --cpu-threads 10 "
                 "--promote 3 --expert-profile").split()
        for i, arm in enumerate(self.arms):
            binary = str(manifest.REF) if i in (0, 4) else manifest.CAND
            profile = self.base / "preview" / arm["name"] / "profile.eprof"
            self.assertEqual(arm["argv"], [binary, "--model", manifest.MODEL, *flags, str(profile)])
            self.assertNotIn(self.plan["preflight"]["master_profile"], arm["argv"])
        self.assertEqual(len({a["argv"][-1] for a in self.arms}), 5)
        self.assertEqual(list(self.base.iterdir()), [])

    def test_reject_aliases_and_reuse(self):
        (self.base / "old").mkdir()
        (self.base / "alias").symlink_to(self.base / "missing")
        for value in ("", ".", "..", "../escape", "/tmp", "a/b", "old", "alias"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                manifest.manifest(value)

    def test_clean_environments(self):
        with patch.dict(os.environ, NC_EPROF_SAVE="master", NC_PREFILL_DIRECT_PIN="1",
                        NC_HTTP_MISS_STATS="1", NC_DECODE_GPU_MISS_OVERLAP="1",
                        STRATA_PCIE_COLD_PREFILL="1"):
            self.assertEqual(manifest.manifest(), self.plan)
        self.assertFalse(self.plan["inherit_env"])
        ref, pre, direct, post, end = [a["env"] for a in self.arms]
        self.assertEqual(ref, end)
        self.assertEqual(ref, dict(NC_RAW_MMAP_EXPERTS="1", NC_VRAM_TRIM="1",
                                   NC_DEVICE_ROUTE="1", NC_EVICT_DENSE_CACHE="1",
                                   NC_DECODE_PCIE_FRAC="0"))
        self.assertEqual(pre, post)
        self.assertEqual(pre, dict(ref, NC_PIN_EXPERTS_GB="8", NC_PIN_MODE="alloc",
                                   NC_PIN_RAM_FLOOR_GB="8", STRATA_PCIE_COLD_PREFILL="1",
                                   NC_GPU_RAW_CONVERT="1", NC_HTTP_MISS_STATS="1"))
        self.assertEqual(direct, dict(pre, NC_PREFILL_DIRECT_PIN="1"))
        for arm in self.arms:
            self.assertIn("NC_EPROF_SAVE", arm["unset"])
            self.assertFalse(set(arm["unset"]) & arm["env"].keys())

    def test_preflight_contract(self):
        self.assertTrue(self.plan["inspection_only"])
        gates = self.plan["preflight"]
        self.assertEqual(gates["status"], "unverified")
        self.assertTrue(gates["router_inactive"])
        self.assertEqual(gates["governor"], "performance")
        self.assertEqual(gates["max_gpu_used_before_each_arm_gib"], 1)
        self.assertEqual([a["min_mem_available_before_load_gib"] for a in self.arms],
                         [8, 16, 16, 16, 8])
        guards = self.plan["guards"]
        self.assertTrue(guards["reject_clamp"])
        self.assertEqual(guards["mem_available_floor_gib"], 8)
        self.assertEqual(guards["sample_interval_seconds"], 0.5)
        self.assertEqual(guards["measure_reps"], list(range(2, 10)))

    def test_synthetic_preflight(self):
        gates = self.plan["preflight"]
        evidence = dict(candidate_sha256="a"*64, master_sha256="b"*64, private_initial_sha256="b"*64,
                        review_pass=True, thresholds_registered=True, router_inactive=True,
                        no_unexpected_gpu_clients=True, fresh_private_copy=True, probe_pass=True,
                        held_lock="/tmp/inference-hillclimb.lock", governor="performance",
                        gpu_used_gib=1, mem_available_gib=16)
        for key in ("native_pass", "bench_smoke_pass", "teacher_default_off_pass", "teacher_mechanism_pass"):
            evidence[key] = "a"*64
        for i, arm in enumerate(self.arms):
            ref = i in (0, 4)
            row = dict(evidence, private_path=arm["argv"][-1], mem_available_gib=8 if ref else 16,
                       binary_sha256=gates["reference_sha256"] if ref else "a"*64)
            manifest.check_preflight(self.plan, arm["name"], row)
            for key in row:
                with self.subTest(arm=arm["name"], missing=key), self.assertRaises(ValueError):
                    manifest.check_preflight(self.plan, arm["name"], {k: v for k, v in row.items() if k != key})
            for key, bad in (("mem_available_gib", row["mem_available_gib"]-0.01),
                             ("gpu_used_gib", 1.01), ("gpu_used_gib", float("nan")),
                             ("router_inactive", False), ("private_path", gates["master_profile"]),
                             ("teacher_mechanism_pass", "c"*64), ("binary_sha256", "d"*64),
                             ("private_initial_sha256", "e"*64), ("governor", "powersave")):
                with self.subTest(arm=arm["name"], bad=key), self.assertRaises(ValueError):
                    manifest.check_preflight(self.plan, arm["name"], {**row, key: bad})
            manifest.check_preflight(self.plan, arm["name"],
                                     dict(row, probe_pass=False, supervisor_waiver_reason="fixture"))


if __name__ == "__main__":
    unittest.main()
