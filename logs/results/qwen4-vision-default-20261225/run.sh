#!/usr/bin/env bash
# maintenance/gpu-slot.sh run --who qwen4-vision --why "Daily Qwen4 with and without the picture reader" --router-down -- bash THIS_FILE
set -uo pipefail; cd /home/kchauhan/repos/l3ms; O=logs/results/qwen4-vision-default-20261225; P=logs/results/nemochonk-iq3s-vision-20261224
C=vendor/strata-q4-next/components/control/0.1.90
for t in text1:text vision1:vision text2:text vision2:vision; do n=${t%%:*}; c=${t##*:}; mkdir -p "$O/$n"
  setsid taskset -c 0-11 $C/python/bin/python3.12 $C/serve/server.py --engine strata --config "$O/$c.json" --fit-max-tokens --host 127.0.0.1 --port 18089 > "$O/$n/serve.out" 2>&1 & pid=$!
  nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits -lms 250 > "$O/$n/vram.txt" & smi=$!
  ok=0; for _ in {1..150}; do curl -fs -m 2 127.0.0.1:18089/v1/models >/dev/null && { ok=1; break; }; kill -0 $pid 2>/dev/null || break; sleep 1; done
  echo "== $n $(date +%T)"
  if [ $ok = 1 ]; then echo "free RAM loaded: $(free -m | awk 'NR==2{print $7}') MiB"; timeout 300 python3 -I "$O/ha.py"; timeout 500 python3 -I $P/probe-ab.py "$O/$n"
    [ $n = vision1 ] && timeout 400 python3 -I $P/probe.py "$O" full
  else echo "did not start"; tail -n 12 "$O/$n/serve.out" | cut -c1-250; fi
  kill $smi; echo "lowest free VRAM: $(sort -n "$O/$n/vram.txt" | head -1) MiB; free RAM: $(free -m | awk 'NR==2{print $7}') MiB"
  kill -TERM -- -$pid 2>/dev/null; wait $pid 2>/dev/null; sleep 4
done
