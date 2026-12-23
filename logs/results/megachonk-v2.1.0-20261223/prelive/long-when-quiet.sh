#!/usr/bin/env bash
# Wait (up to 3 hours) until no render or build runs and RAM is enough for a minute, then run the long chat on v2.1.0.
cd /home/kchauhan/repos/l3ms
export PYTHONDONTWRITEBYTECODE=1
P=logs/results/megachonk-v2.1.0-20261223/prelive/prelive.py
eval "$(grep '^busy' logs/results/nemochonk-user-marker-20261223/baseline.sh)"
q=0
for _ in $(seq 720); do
  if ! busy && maintenance/inference-mode.py status --need 49500 >/dev/null; then q=$((q+1)); else q=0; fi
  [ $q -ge 4 ] && break; sleep 15
done
[ $q -ge 4 ] || { echo "never quiet with enough RAM, not run"; exit 3; }
echo "start $(date +%T)"
exec maintenance/gpu-slot.sh run --who nemochonk-v2.1.0 --why "NemoChonk long-chat test, about 7 min" --router-down --wait 7200 -- .venv-comfy/bin/python $P long v210
