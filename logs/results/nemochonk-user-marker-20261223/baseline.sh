#!/usr/bin/env bash
# Baseline and new version back to back (tag c3): needs 20 quiet seconds and enough free RAM first.
# A render seen during the run is reported, and the pair is repeated up to twice.
cd /home/kchauhan/repos/l3ms; export PYTHONDONTWRITEBYTECODE=1 ONLY=cost PIN=24
D=logs/results/nemochonk-user-marker-20261223; S=/tmp/claude-1000/s/525412257205/scratchpad
busy() { ps -eo comm= | grep -qE '^(ffmpeg|chrome-headless|ninja)' || ps -eo args= | grep -qE '^bash [^ ]*/scratchpad/render[0-9]*\.sh'; }
free_mib() { awk '/^MemAvailable/ {print int($2/1024)}' /proc/meminfo; }
for try in 1 2 3; do
  q=0; for i in $(seq 120); do if ! busy && [ "$(free_mib)" -ge 47100 ]; then q=$((q+1)); else q=0; fi; [ $q -ge 4 ] && break; sleep 5; done
  echo "try $try $(date +%T) load $(cut -d' ' -f1 /proc/loadavg) free $(free_mib) MiB"
  rm -f "$S/seen"; ( while sleep 2; do busy && { date +%T > "$S/seen"; break; }; done ) & w=$!
  python3 $D/reuse_test.py c3.$try base split2 > $S/c3.out 2>&1; rc=$?
  kill $w 2>/dev/null; tail -9 $S/c3.out
  [ -e "$S/seen" ] && echo "render seen at $(cat "$S/seen")"
  [ $rc = 0 ] && [ ! -e "$S/seen" ] && { echo CLEAN; break; }; sleep 5
done
echo "end $(date +%T)"
