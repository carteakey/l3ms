#!/usr/bin/env bash
# live build against v2.1, both with the CPU/PCIe split: speed (same pins), then quality one token at a time and in large batches
set -e
cd /home/kchauhan/repos/l3ms/logs/results/nemochonk-dflash2-20261222/harness; export PYTHONDONTWRITEBYTECODE=1
PIN=24 python3 dflash_bench.py steady v21 lcd50 ucd50 ucd50s lcd50 ucd50
PIN=24 python3 dflash_bench.py idle ucd50
PIN=21 KTAG=-v21 python3 dflash_bench.py kld ucd50
PIN=21 KTAG=-v21-4k KSPEC=4k:2048 python3 dflash_bench.py kld ucd50
