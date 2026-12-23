#!/usr/bin/env bash
set -e
cd /home/kchauhan/repos/l3ms/logs/results/nemochonk-dflash2-20261222/harness; export PIN=21
export DRAFT=/mnt/media/models/NemoChonk-Nano-DFlash2-tlwu-Q4_0.gguf MIB=3100
python3 dflash_bench.py r3 cd50 new cd35 cd68 d1+cd50 d2+cd50 d3p60+cd50
python3 dflash_bench.py r3b cd50 new
