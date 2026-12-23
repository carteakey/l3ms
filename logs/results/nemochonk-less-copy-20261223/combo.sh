#!/usr/bin/env bash
# combo.sh TAG ARM...: combo.py with a render watcher. Waits up to 30 min for renders and builds to stop.
cd /home/kchauhan/repos/l3ms; export PYTHONDONTWRITEBYTECODE=1 PIN=24
D=logs/results/nemochonk-less-copy-20261223
eval "$(grep '^busy' logs/results/nemochonk-user-marker-20261223/baseline.sh)"
for _ in $(seq 180); do busy || break; sleep 10; done
busy && { echo "still busy, not started $(date +%T)"; exit 3; }
( while sleep 3; do busy && { echo "render seen $(date +%T)"; sleep 30; }; echo "$(date +%T) load $(cut -d' ' -f1 /proc/loadavg)" >> $D/load-$1.log; done ) & w=$!
echo "start $(date +%T)"; python3 $D/combo.py "$@"; rc=$?; echo "end $(date +%T) rc=$rc"; kill $w; exit $rc
