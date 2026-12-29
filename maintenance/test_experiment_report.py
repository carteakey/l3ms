#!/usr/bin/env python3
"""Unit tests for maintenance/experiment-report.py."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "maintenance/experiment-report.py"

spec = importlib.util.spec_from_file_location("experiment_report", SCRIPT)
assert spec and spec.loader
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)


class ExperimentReportTests(unittest.TestCase):
    def test_init_parses_compare_ada_run_and_flags_todos(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "scratch-run"
            out = Path(tmp) / "logs/results/demo-20261229"
            (src / "arms/nemochonk-before").mkdir(parents=True)
            (src / "arms/nemochonk-candidate").mkdir(parents=True)

            rows = [
                {"tag": "nemochonk-before", "label": "probe0", "tps": 79.0, "ok": True, "digest": "aaa"},
                {"tag": "nemochonk-before", "label": "notes", "ttft": 9.25, "pt": 18054, "ok": True, "digest": "bbb"},
                {"tag": "nemochonk-candidate", "label": "probe0", "tps": 78.5, "ok": True, "digest": "aaa"},
                {"tag": "nemochonk-candidate", "label": "notes", "ttft": 12.1, "pt": 18054, "ok": True, "digest": "bbb"},
            ]
            (src / "arms.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
            (src / "arms/nemochonk-before/engine.log").write_text(
                "[ncx] experts: POOL 2850 exact-size hot slots + 128 scratch\n", encoding="utf-8"
            )
            (src / "arms/nemochonk-candidate/engine.log").write_text(
                "[ncx] experts: POOL 2815 exact-size hot slots + 128 scratch\n", encoding="utf-8"
            )
            (src / "arms/nemochonk-before/vram").write_text("400\n167\n200\n", encoding="utf-8")
            (src / "arms/nemochonk-candidate/vram").write_text("500\n313\n350\n", encoding="utf-8")
            (src / "arms/nemochonk-before/link.json").write_text('{"pinned": 24.95, "engine": 25.0}\n', encoding="utf-8")
            (src / "arms/nemochonk-candidate/link.json").write_text('{"pinned": 24.95, "engine": 24.6}\n', encoding="utf-8")
            (src / "arms/nemochonk-before/bench.env").write_text("GPU_NAME=RTX 4070\nCPU_GOVERNOR=performance\n", encoding="utf-8")

            rc = er.main([
                "init",
                str(out),
                "--title",
                "Demo KV Stream A/B",
                "--model",
                "nemochonk",
                "--source-dir",
                str(src),
                "--tag",
                "cand/2026-12-29/demo",
                "--adastrata",
            ])
            self.assertEqual(rc, 0)
            readme = (out / "README.md").read_text(encoding="utf-8")
            self.assertIn("2,850", readme)
            self.assertIn("2,815", readme)
            self.assertIn("**79.00**", readme)
            self.assertIn("12.100", readme)
            self.assertIn("2/2", readme)
            self.assertTrue((out / "arms.jsonl").is_file())
            self.assertTrue((out / "summary.jsonl").is_file())
            self.assertTrue((out / "before.env").is_file())

            # Must fail check while TODO placeholders remain
            errs = er.check_report(out)
            self.assertTrue(any("TODO" in e for e in errs), errs)

    def test_init_generic_run_log_and_check_passes_when_complete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_root = Path(tmp) / "repo"
            (fake_root / "docs").mkdir(parents=True)
            (fake_root / "vendor/adastrata-integration/docs").mkdir(parents=True)
            src = Path(tmp) / "raw"
            src.mkdir()
            (src / "run.log").write_text("plain bench output\n", encoding="utf-8")

            out = fake_root / "logs/results/generic-exp-20261229"
            rc = er.main([
                "init",
                str(out),
                "--title",
                "Generic Experiment",
                "--model",
                "qwen38",
                "--source-dir",
                str(src),
                "--adastrata",
            ])
            self.assertEqual(rc, 0)
            self.assertTrue((out / "run.log").is_file())

            # Replace TODOs with concrete content
            readme = out / "README.md"
            readme.write_text(
                readme.read_text(encoding="utf-8").replace("TODO:", "Verified:"),
                encoding="utf-8",
            )
            # Without cross-links, check should flag model page and ADA_FIXES.md
            (fake_root / "docs/qwen38-flash-next-internal.md").write_text("# Qwen3.8\n", encoding="utf-8")
            (fake_root / "vendor/adastrata-integration/docs/ADA_FIXES.md").write_text("# Fixes\n", encoding="utf-8")
            errs = er.check_report(out, repo_root=fake_root, model="qwen38", adastrata=True)
            self.assertEqual(len(errs), 2, errs)

            # Add cross-links -> PASS
            (fake_root / "docs/qwen38-flash-next-internal.md").write_text(
                "# Qwen3.8\n- logs/results/generic-exp-20261229/README.md\n", encoding="utf-8"
            )
            (fake_root / "vendor/adastrata-integration/docs/ADA_FIXES.md").write_text(
                "# Fixes\n| tag | generic-exp-20261229 |\n", encoding="utf-8"
            )
            errs2 = er.check_report(out, repo_root=fake_root, model="qwen38", adastrata=True)
            self.assertEqual(errs2, [])

    def test_real_ncx_kv_stream_report_passes_check(self) -> None:
        real_dir = ROOT / "logs/results/ncx-kv-stream-20261229"
        if not real_dir.is_dir():
            self.skipTest("ncx-kv-stream-20261229 not present")
        errs = er.check_report(
            real_dir,
            repo_root=ROOT,
            model="nemochonk",
            adastrata=(ROOT / "vendor/adastrata-integration/docs/ADA_FIXES.md").is_file(),
            tag="cand/2026-12-29/ncx-kv-stream",
        )
        self.assertEqual(errs, [])


if __name__ == "__main__":
    unittest.main()
