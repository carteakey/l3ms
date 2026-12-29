#!/usr/bin/env python3
"""Safety-gated worktree & merged-branch sweeper for L3MS and adastrata.

By default runs in read-only audit/dry-run mode. With `--apply`, auto-removes ONLY
secondary worktrees that satisfy EVERY safety check:
  1. Not a primary repository checkout.
  2. No live process has `/proc/<pid>/cwd` inside the worktree.
  3. No file inside the worktree was modified within `--min-age-hours` (default: 24).
  4. Working tree is completely clean (`git status --porcelain` is empty).
  5. HEAD is merged into the repo's integration branch (`main` for l3ms, `develop`
     or `polystrata-lean` for adastrata) or matches an `archive/*` / `cand/*` tag.

Also prunes ghost worktree metadata, deletes merged local branches with no active
worktree (never touching protected branches such as `main`, `develop`,
`polystrata-lean`, or `checkpoint/*`), and writes a concise summary to
`~/.local/state/l3ms/worktree-sweep-last.md`.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STATE_FILE = Path.home() / ".local/state/l3ms/worktree-sweep-last.md"

PROTECTED_BRANCH_PREFIXES = ("main", "master", "develop", "polystrata-lean", "checkpoint/")


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        text=True,
        capture_output=True,
        check=check,
    )


def active_process_cwds() -> set[Path]:
    cwds: set[Path] = set()
    proc = Path("/proc")
    if not proc.is_dir():
        return cwds
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cwds.add((entry / "cwd").resolve(strict=True))
        except OSError:
            continue
    return cwds


def has_active_cwd(wt_path: Path, cwds: set[Path]) -> bool:
    wt_resolved = wt_path.resolve()
    for cwd in cwds:
        if cwd == wt_resolved or wt_resolved in cwd.parents:
            return True
    return False


def latest_mtime_seconds(wt_path: Path, max_entries: int = 4000) -> float:
    """Return the newest mtime in wt_path (skipping .git/target/build dirs)."""
    try:
        newest = wt_path.stat().st_mtime
    except OSError:
        return 0.0
    seen = 0
    for root, dirs, files in os.walk(wt_path):
        dirs[:] = [d for d in dirs if d not in (".git", "target", "build", "build-ncx", "node_modules", ".venv")]
        for name in files:
            p = Path(root) / name
            try:
                mt = p.stat().st_mtime
                if mt > newest:
                    newest = mt
            except OSError:
                pass
            seen += 1
            if seen >= max_entries:
                return newest
    return newest


def parse_worktrees(repo: Path) -> list[dict[str, str]]:
    res = _git(repo, "worktree", "list", "--porcelain")
    items: list[dict[str, str]] = []
    cur: dict[str, str] = {}
    for line in res.stdout.splitlines():
        if not line.strip():
            if cur:
                items.append(cur)
                cur = {}
            continue
        if line.startswith("worktree "):
            cur["path"] = line[len("worktree ") :].strip()
        elif line.startswith("HEAD "):
            cur["head"] = line[len("HEAD ") :].strip()
        elif line.startswith("branch "):
            cur["branch"] = line[len("branch ") :].removeprefix("refs/heads/").strip()
        elif line == "detached":
            cur["branch"] = ""
        elif line.startswith("prunable"):
            cur["prunable"] = "1"
    if cur:
        items.append(cur)
    return items


def is_merged_or_tagged(repo: Path, sha: str, base_refs: tuple[str, ...]) -> tuple[bool, str]:
    for ref in base_refs:
        if _git(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{ref}", check=False).returncode == 0:
            if _git(repo, "merge-base", "--is-ancestor", sha, ref, check=False).returncode == 0:
                return True, f"merged into {ref}"
    tags = _git(repo, "tag", "--points-at", sha, check=False).stdout.splitlines()
    for tag in tags:
        if tag.startswith(("archive/", "cand/")):
            return True, f"tagged {tag}"
    return False, "unmerged"


def is_protected_branch(branch: str) -> bool:
    for pref in PROTECTED_BRANCH_PREFIXES:
        if pref.endswith("/") and branch.startswith(pref):
            return True
        if branch == pref:
            return True
    return False


def sweep_repo(
    repo: Path,
    base_refs: tuple[str, ...],
    *,
    apply: bool,
    min_age_hours: float,
    straggler_hours: float,
    now: float | None = None,
    cwds: set[Path] | None = None,
) -> dict[str, object]:
    now_ts = time.time() if now is None else now
    live_cwds = active_process_cwds() if cwds is None else cwds
    primary = repo.resolve()
    worktrees = parse_worktrees(repo)

    removed_wt: list[dict[str, str]] = []
    protected_wt: list[dict[str, str]] = []
    stragglers: list[dict[str, str]] = []
    pruned_ghosts = 0
    deleted_branches: list[str] = []

    active_wt_branches: set[str] = set()
    for idx, wt in enumerate(worktrees):
        wt_path = Path(wt["path"])
        branch = wt.get("branch", "")
        if wt.get("prunable") or not wt_path.exists():
            pruned_ghosts += 1
            continue
        if idx == 0 or wt_path.resolve() == primary:
            if branch:
                active_wt_branches.add(branch)
            continue

        head = wt.get("head", "")
        age_h = max(0.0, (now_ts - latest_mtime_seconds(wt_path)) / 3600.0)
        dirty_lines = [
            ln for ln in _git(wt_path, "status", "--porcelain", check=False).stdout.splitlines() if ln.strip()
        ]
        merged, merge_reason = is_merged_or_tagged(repo, head, base_refs)
        cwd_busy = has_active_cwd(wt_path, live_cwds)

        reasons: list[str] = []
        if cwd_busy:
            reasons.append("active process CWD")
        if age_h < min_age_hours:
            reasons.append(f"recent ({age_h:.1f}h < {min_age_hours:.0f}h)")
        if dirty_lines:
            reasons.append(f"dirty ({len(dirty_lines)} entries)")
        if not merged:
            reasons.append("unmerged")

        entry = {
            "path": str(wt_path),
            "branch": branch or "(detached)",
            "head": head[:9],
            "age_h": f"{age_h:.1f}",
            "reason": ", ".join(reasons) if reasons else merge_reason,
        }

        if not reasons:
            if apply:
                _git(repo, "worktree", "remove", str(wt_path))
                if branch and not is_protected_branch(branch):
                    if _git(repo, "branch", "-D", branch, check=False).returncode == 0:
                        deleted_branches.append(branch)
            removed_wt.append(entry)
        else:
            if branch:
                active_wt_branches.add(branch)
            protected_wt.append(entry)
            if not cwd_busy and age_h >= straggler_hours:
                stragglers.append(entry)

    if apply and pruned_ghosts:
        _git(repo, "worktree", "prune")

    # Clean up merged local branches with no active worktree
    branches = _git(repo, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads/").stdout.splitlines()
    for line in branches:
        if not line.strip():
            continue
        b, sha = line.split(None, 1)
        if b in active_wt_branches or is_protected_branch(b):
            continue
        merged, _ = is_merged_or_tagged(repo, sha, base_refs)
        if merged:
            if apply:
                if _git(repo, "branch", "-D", b, check=False).returncode == 0:
                    deleted_branches.append(b)
            else:
                deleted_branches.append(b)

    return {
        "repo": str(repo),
        "apply": apply,
        "pruned_ghosts": pruned_ghosts,
        "removed_worktrees": removed_wt,
        "deleted_branches": sorted(set(deleted_branches)),
        "protected_worktrees": protected_wt,
        "stragglers": stragglers,
    }


def format_markdown(reports: list[dict[str, object]], apply: bool) -> str:
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M %Z").strip()
    mode = "APPLY" if apply else "DRY-RUN"
    lines = [f"# L3MS Worktree Sweep ({mode}, {ts})", ""]
    for rep in reports:
        lines.append(f"## `{rep['repo']}`")
        removed = rep["removed_worktrees"]
        branches = rep["deleted_branches"]
        protected = rep["protected_worktrees"]
        stragglers = rep["stragglers"]
        lines.append(
            f"- Ghost metadata pruned: {rep['pruned_ghosts']} | "
            f"Worktrees {'removed' if apply else 'eligible'}: {len(removed)} | "
            f"Merged branches {'deleted' if apply else 'eligible'}: {len(branches)} | "
            f"Protected: {len(protected)} | Stragglers (>72h): {len(stragglers)}"
        )
        for item in removed:
            lines.append(f"  - {'REMOVED' if apply else 'WOULD REMOVE'} `{item['path']}` (`{item['branch']}` @ `{item['head']}`, {item['reason']})")
        for b in branches:
            lines.append(f"  - {'DELETED BRANCH' if apply else 'WOULD DELETE BRANCH'} `{b}`")
        for item in stragglers:
            lines.append(f"  - STRAGGLER `{item['path']}` (`{item['branch']}`, {item['age_h']}h): {item['reason']}")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Safety-gated worktree and merged-branch sweep.")
    ap.add_argument("--apply", action="store_true", help="Actually remove eligible worktrees and branches (default: dry-run)")
    ap.add_argument("--min-age-hours", type=float, default=24.0, help="Protect worktrees modified within this many hours (default: 24)")
    ap.add_argument("--straggler-hours", type=float, default=72.0, help="Flag dirty/unmerged worktrees older than this many hours (default: 72)")
    ap.add_argument("--repo", action="append", help="Specific repo path(s) to sweep (default: l3ms + vendor/adastrata-integration)")
    ap.add_argument("--state-file", type=Path, default=DEFAULT_STATE_FILE, help="Where to write the latest Markdown report")
    ap.add_argument("--json", action="store_true", help="Print JSON output to stdout")
    args = ap.parse_args(argv)

    targets: list[tuple[Path, tuple[str, ...]]] = []
    if args.repo:
        for r in args.repo:
            p = Path(r).resolve()
            targets.append((p, ("main", "master", "develop", "polystrata-lean")))
    else:
        targets.append((ROOT, ("main",)))
        ada = ROOT / "vendor/adastrata-integration"
        if (ada / ".git").exists():
            targets.append((ada, ("develop", "polystrata-lean")))

    reports = [
        sweep_repo(
            repo,
            bases,
            apply=args.apply,
            min_age_hours=args.min_age_hours,
            straggler_hours=args.straggler_hours,
        )
        for repo, bases in targets
    ]
    md = format_markdown(reports, apply=args.apply)
    if args.state_file:
        args.state_file.parent.mkdir(parents=True, exist_ok=True)
        args.state_file.write_text(md + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(reports, indent=2))
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
