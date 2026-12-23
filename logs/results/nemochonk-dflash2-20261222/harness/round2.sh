#!/usr/bin/env bash
set -e
cd /home/kchauhan/repos/l3ms/logs/results/nemochonk-dflash2-20261222/harness; export PIN=21
python3 dflash_bench.py r2 new c4 c10 cd50
DRAFT=/mnt/media/models/NemoChonk-Nano-DFlash2-tlwu-Q4_0.gguf MIB=2960 python3 dflash_bench.py r2q4 d1 d2 d3
