#!/usr/bin/env python3
"""Offline unit tests for maintenance/worktree-sweep.py safety guardrails."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

MOD_PATH = Path(__file__).resolve().parent / "worktree-sweep.py"
SPEC = importlib.util.spec_from_file_location("worktree_sweep", MOD_PATH)
assert SPEC and SPEC.loader
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


def _git(cwd: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(cwd), *args], text=True).strip()


def _init_repo(tmp: Path) -> Path:
    repo = tmp / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    (repo / "README.md").write_text("hello\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "init")
    return repo


def _age_tree(path: Path, hours_ago: float) -> None:
    ts = time.time() - hours_ago * 3600.0
    for root, dirs, files in os.walk(path):
        for name in files:
            try:
                os.utime(Path(root) / name, (ts, ts))
            except OSError:
                pass
        try:
            os.utime(root, (ts, ts))
        except OSError:
            pass


class WorktreeSweepTest(unittest.TestCase):
    def test_removes_only_clean_merged_idle_worktree_and_protects_rest(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = _init_repo(tmp)

            # 1. Clean + merged + old -> MUST be removed
            wt_old_merged = tmp / "wt-old-merged"
            _git(repo, "worktree", "add", str(wt_old_merged), "-b", "feat/old-merged")
            _age_tree(wt_old_merged, 48.0)

            # 2. Clean + merged + RECENT (<24h) -> MUST be protected
            wt_recent = tmp / "wt-recent"
            _git(repo, "worktree", "add", str(wt_recent), "-b", "feat/recent")

            # 3. Clean + merged + old + ACTIVE CWD -> MUST be protected
            wt_active = tmp / "wt-active"
            _git(repo, "worktree", "add", str(wt_active), "-b", "feat/active")
            _age_tree(wt_active, 48.0)

            # 4. Dirty + merged + old (>72h) -> MUST be protected AND flagged straggler
            wt_dirty = tmp / "wt-dirty"
            _git(repo, "worktree", "add", str(wt_dirty), "-b", "feat/dirty")
            (wt_dirty / "scratch.txt").write_text("wip\n", encoding="utf-8")
            _age_tree(wt_dirty, 96.0)

            # 5. Clean + UNMERGED + old (>72h) -> MUST be protected AND flagged straggler
            wt_unmerged = tmp / "wt-unmerged"
            _git(repo, "worktree", "add", str(wt_unmerged), "-b", "feat/unmerged")
            (wt_unmerged / "new.txt").write_text("unmerged\n", encoding="utf-8")
            _git(wt_unmerged, "add", "new.txt")
            _git(wt_unmerged, "commit", "-m", "unmerged work")
            _age_tree(wt_unmerged, 96.0)

            # 6. Merged standalone branch + protected checkpoint branch
            _git(repo, "branch", "chore/merged-standalone", "main")
            _git(repo, "branch", "checkpoint/2026-12-23-live", "main")

            # Dry run changes nothing
            dry = MOD.sweep_repo(
                repo,
                ("main",),
                apply=False,
                min_age_hours=24.0,
                straggler_hours=72.0,
                cwds={wt_active.resolve()},
            )
            self.assertEqual([x["path"] for x in dry["removed_worktrees"]], [str(wt_old_merged)])
            self.assertTrue(wt_old_merged.exists())

            # Apply removes ONLY wt_old_merged + merged standalone branch
            res = MOD.sweep_repo(
                repo,
                ("main",),
                apply=True,
                min_age_hours=24.0,
                straggler_hours=72.0,
                cwds={wt_active.resolve()},
            )
            self.assertFalse(wt_old_merged.exists())
            self.assertTrue(wt_recent.exists())
            self.assertTrue(wt_active.exists())
            self.assertTrue(wt_dirty.exists())
            self.assertTrue(wt_unmerged.exists())
            self.assertIn("feat/old-merged", res["deleted_branches"])
            self.assertIn("chore/merged-standalone", res["deleted_branches"])
            self.assertNotIn("checkpoint/2026-12-23-live", res["deleted_branches"])
            straggler_paths = {x["path"] for x in res["stragglers"]}
            self.assertEqual(straggler_paths, {str(wt_dirty), str(wt_unmerged)})


if __name__ == "__main__":
    unittest.main()
