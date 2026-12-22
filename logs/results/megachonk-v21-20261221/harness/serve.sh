#!/usr/bin/env bash
# After the KLD queues: speed arms, two rounds, second in reverse order. Stops if the first arm fails.
cd "$(dirname "$0")"
while pgrep -f 'gpu/kld2?\.sh' >/dev/null; do sleep 5; done
export V21_PIN_LAYERS=26
exec 9>../.build.lock; flock 9
run() { python3 -u bench.py serve "$1" "$2" 9>&- 2>&1 | tail -3; }
out=$(run r1 old_nodraft); echo "$out"
grep -q '"ok": true' <<<"$out" || { echo "first arm failed; stopping"; exit 1; }
for a in nodraft mtp mtp_share mtp_share_q8d overlap relu wide_old minkv ncols1; do run r1 $a; done
for a in ncols1 minkv wide_old relu overlap mtp_share_q8d mtp_share mtp nodraft old_nodraft; do run r2 $a; done
echo SERVE_DONE
