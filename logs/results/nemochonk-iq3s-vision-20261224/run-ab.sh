#!/usr/bin/env bash
# Text-only profile against the vision profile, same text requests. Run through maintenance/gpu-slot.sh with --router-down.
set -uo pipefail; cd "$(dirname "$0")/../../.."; out=logs/results/nemochonk-iq3s-vision-20261224
PY=vendor/strata-q4-next/components/control/0.1.90/python/bin/python3.12
for a in text:strata-ncx-patched vision:strata-ncx-vision; do n=${a%%:*}
  setsid $PY vendor/${a##*:}/terminal/serve/server.py --engine strata --config "$out/ab-$n.json" --host 127.0.0.1 --port 18089 > "$out/ab-$n/serve.out" 2>&1 & pid=$!
  nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits -lms 250 > "$out/ab-$n/vram.txt" & smi=$!
  for _ in {1..150}; do curl -fs -m 2 127.0.0.1:18089/v1/models >/dev/null && break; kill -0 $pid 2>/dev/null || break; sleep 1; done
  echo "== $n"; timeout 400 python3 -I "$out/probe-ab.py" "$out/ab-$n"
  kill $smi; echo "lowest free VRAM: $(sort -n "$out/ab-$n/vram.txt" | head -1) MiB; free RAM: $(free -m | awk 'NR==2{print $7}') MiB"
  kill -TERM -- -$pid 2>/dev/null; wait $pid 2>/dev/null; sleep 4
done
