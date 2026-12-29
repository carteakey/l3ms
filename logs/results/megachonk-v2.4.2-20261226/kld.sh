#!/usr/bin/env bash
# gpu-slot.sh run --router-down -- bash THIS_FILE : quality of chonk 2.4.2 (limit: KLD 0.013)
cd /home/kchauhan/repos/l3ms; O=logs/results/megachonk-v2.4.2-20261226
for s in 1k:1 4k:2048; do PIN=21 PYTHONDONTWRITEBYTECODE=1 timeout 900 python3 $O/check.py kld $s v242 2>&1 | tail -5 | cut -c1-600; echo "kld $s rc=${PIPESTATUS[0]} $(date +%T)"; grep -E 'Mean +KLD|Same top|Maximum KLD' $O/kld-v242-${s/:/-}.log; done
