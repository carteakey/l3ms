# Archived files

Files land here when they retire from the repo root but should stay reachable
from git history and blame. Nothing here is built, imported, or run by CI.

## `sortling.py` (archived 2026-12-10, issue #26)

A stray copy of Sortling, which is its own project at `~/repos/sortling`.
The copy that lived here was `__version__ = "0.2.0"` (2,245 lines); the
upstream repo holds `0.3.0` (3,402 lines) and is strictly newer. Nothing in
this repo called the local copy: no imports, no scripts, no CI steps, and no
systemd units referenced it (the only mention outside the file itself was a
planning note in `docs/stack-audit-and-redesign-2026-11-26.md`).

The five locally-defined CLI flags (`--vision-min-text-chars`,
`--progress-width`, `--max-consecutive-timeouts`, `--retry-timeouts`,
`--retry-backoff-sec`) still exist upstream as `RunOptions` fields with the
same defaults; upstream dropped the parser flags, not the behavior.

Use the upstream repo for Sortling. Full audit: `docs/migration/legacy-python-exit.md`.
