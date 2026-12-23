#!/usr/bin/env bash
# Speed (live, v210, live, v210 at the same pins; needs quiet), then recall (does not).
cd /home/kchauhan/repos/l3ms; export PYTHONDONTWRITEBYTECODE=1 PIN=24
C=logs/results/megachonk-v2.1.0-20261223/check.py
eval "$(grep '^busy' logs/results/nemochonk-user-marker-20261223/baseline.sh)"
( while sleep 3; do busy && { echo "render seen $(date +%T)"; sleep 30; }; echo "$(date +%T) load $(cut -d' ' -f1 /proc/loadavg)" >> logs/results/megachonk-v2.1.0-20261223/load.log; done ) & w=$!
echo "speed start $(date +%T)"; python3 $C speed s1 live v210 live v210; echo "speed end $(date +%T)"; kill $w
python3 $C recall s1 v210; echo "recall end $(date +%T)"
