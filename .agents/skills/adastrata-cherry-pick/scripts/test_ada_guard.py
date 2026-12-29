import json
import tempfile
import unittest
from pathlib import Path

from ada_guard import check_build, check_pair
from pin_ada import stage


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.exe = self.root / "build/strata-poly"
        self.exe.parent.mkdir()
        self.exe.write_bytes(b"qualified")
        self.exe.chmod(0o755)
        self.store = self.root / "vendor/adastrata-releases"
        self.pin = stage(self.exe, self.store)

    def test_rebuild_preserves_release(self):
        self.assertEqual(stage(self.exe, self.store), self.pin)
        self.assertFalse(self.exe.samefile(self.pin))
        self.exe.write_bytes(b"candidate")
        self.assertEqual(self.pin.read_bytes(), b"qualified")
        self.assertNotEqual(stage(self.exe, self.store), self.pin)
        check_pair({"exe": self.pin}, {"exe": self.exe}, None)

    def test_same_content_or_symlink_rejected(self):
        alias = self.root / "alias"
        alias.symlink_to(self.pin)
        for path in [alias, self.exe, self.pin]:
            with self.assertRaisesRegex(ValueError, "identical binaries"):
                check_pair({"exe": self.pin}, {"exe": path}, None)

    def test_switch_only(self):
        control = {"exe": self.pin, "env": {"NCX_TMAX": "512"}}
        trial = {"exe": self.exe, "env": {"NCX_TMAX": "256"}}
        check_pair(control, trial, "memory")
        with self.assertRaisesRegex(ValueError, "no effective"):
            check_pair(control, control, "memory")
        self.exe.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "identical"):
            check_pair(control, trial, "memory")

    def test_protected_builds(self):
        cfg = self.root / "vendor/polystrata-lean/polystrata-inkling.json"
        cfg.parent.mkdir()
        cfg.write_text(json.dumps({"exe": str(self.exe)}))
        with self.assertRaisesRegex(ValueError, "protected"):
            check_build(self.root, self.root, "all")
        check_build(self.root, self.root, "ncx")
        cfg.write_text(json.dumps({"exe": str(self.pin)}))
        check_build(self.root, self.root, "all")
        self.exe.unlink()
        self.exe.symlink_to(self.pin)
        with self.assertRaisesRegex(ValueError, "protected"):
            check_build(self.root, self.root, "strata-poly")
