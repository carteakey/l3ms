#!/usr/bin/env bash
# One GPU slot: the clean baseline repeat (needs a quiet PC) and the v2.1.0 quality checks (do not).
cd /home/kchauhan/repos/l3ms; export PYTHONDONTWRITEBYTECODE=1
C=logs/results/megachonk-v2.1.0-20261223/check.py
busy() { ps -eo comm= | grep -qE '^(ffmpeg|chrome-headless|ninja)'; }
baseline() { echo "baseline start $(date +%T) load $(cut -d' ' -f1 /proc/loadavg)"
  ONLY=cost PIN=24 python3 logs/results/nemochonk-user-marker-20261223/reuse_test.py c2 base
  busy && echo "WARNING: render running at the end"; echo "baseline end $(date +%T)"; }
sleep 5; first=0; busy || { first=1; baseline; }
PIN=21 python3 $C kld 1k:1 v210
PIN=21 python3 $C kld 4k:2048 v210
[ $first = 1 ] || { for i in $(seq 30); do busy || break; sleep 10; done; baseline; }
