#!/usr/bin/env bash
# 4 s of silence before every prompt: live (always spinning) against the idle fix with pinned and unpinned workers
set -e
cd /home/kchauhan/repos/l3ms/logs/results/nemochonk-dflash2-20261222/harness; export PYTHONDONTWRITEBYTECODE=1 PIN=24 PAUSE=4
python3 dflash_bench.py pause fixfree lcd50 fix; python3 dflash_bench.py pause2 fixfree lcd50 fix
