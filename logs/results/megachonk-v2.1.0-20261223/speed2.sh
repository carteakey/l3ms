#!/usr/bin/env bash
# Speed only, tag s2: live, v210, live, v210 at the same pins, with the render watcher. Waits up to 30 min for renders to stop.
cd /home/kchauhan/repos/l3ms; export PYTHONDONTWRITEBYTECODE=1 PIN=24
R=logs/results/megachonk-v2.1.0-20261223
eval "$(grep '^busy' logs/results/nemochonk-user-marker-20261223/baseline.sh)"
for _ in $(seq 180); do busy || break; sleep 10; done
busy && { echo "still busy, not started $(date +%T)"; exit 3; }
( while sleep 3; do busy && { echo "render seen $(date +%T)"; sleep 30; }; echo "$(date +%T) load $(cut -d' ' -f1 /proc/loadavg)" >> $R/load-s2.log; done ) & w=$!
echo "speed start $(date +%T)"; python3 $R/check.py speed s2 live v210 live v210; rc=$?; echo "speed end $(date +%T) rc=$rc"; kill $w; exit $rc
