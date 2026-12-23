#!/usr/bin/env bash
# live build against live + idle fix, 4 threads, then the quality check of the fixed build
set -e
cd /home/kchauhan/repos/l3ms/logs/results/nemochonk-dflash2-20261222/harness; export PYTHONDONTWRITEBYTECODE=1
PIN=24 python3 dflash_bench.py fix lcd50 fix; PIN=24 python3 dflash_bench.py fix2 lcd50 fix
PIN=21 KTAG=-t4 python3 dflash_bench.py kld fix
