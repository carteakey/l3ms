#!/usr/bin/env bash
# maintenance/gpu-slot.sh run --who strata-0244 --why "Strata 0.2.44 against the live NemoChonk engine" --router-down -- bash THIS_FILE
set -uo pipefail; cd /home/kchauhan/repos/l3ms; O=logs/results/nemochonk-iq3s-strata-0244-20261225; P=logs/results/nemochonk-iq3s-vision-20261224; K=/mnt/dev/kld-tmp/nemo-iq3s
PY=vendor/strata-q4-next/components/control/0.1.90/python/bin/python3.12
iq=/mnt/dev/models/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf
declare -A V=([old]=vendor/strata-ncx-vision [new]=vendor/strata-ncx-0244)
arm() { # tag engine probe-command...
  local tag=$1 e=$2; shift 2; mkdir -p "$O/$tag"
  taskset -c 0-11 setsid $PY ${V[$e]}/terminal/serve/server.py --engine strata --config "$O/$e.json" --host 127.0.0.1 --port 18089 > "$O/$tag/serve.out" 2>&1 & pid=$!
  nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits -lms 250 > "$O/$tag/vram.txt" & smi=$!
  ok=0; for _ in {1..150}; do curl -fs -m 2 127.0.0.1:18089/v1/models >/dev/null && { ok=1; break; }; kill -0 $pid 2>/dev/null || break; sleep 1; done
  echo "== $tag $(date +%T)"; if [ $ok = 1 ]; then timeout 500 "$@"; else echo "did not start"; tail -n 12 "$O/$tag/serve.out" | cut -c1-250; fi
  kill $smi; echo "lowest free VRAM: $(sort -n "$O/$tag/vram.txt" | head -1) MiB; free RAM: $(free -m | awk 'NR==2{print $7}') MiB"
  kill -TERM -- -$pid 2>/dev/null; wait $pid 2>/dev/null; sleep 4; }
${V[new]}/build-ada/ncx_vision_test 2>&1 | tail -2
for t in old1:old new1:new old2:old new2:new; do arm ${t%%:*} ${t##*:} python3 -I $P/probe-ab.py "$O/${t%%:*}"; done
cp -n $P/dashboard.png $O/; arm pictures new python3 -I $P/probe.py "$O" full
arm tools new python3 -I $P/probe.py "$O" tools
grep -hE 'vision|out of memory|rror' "$O/server-new.log" | sort | uniq -c | cut -c1-190 | head -20
for e in old new; do NCX_SPEC_CPU=0 timeout 240 ${V[$e]}/build-ada/ncx golden --model "$iq" --ctx 8192 --kv q8_0 --prompts $K/prompts.json --teacher-dir $K --max-prompts 2 --out $K/ncx-0244-$e > "$O/golden-$e.log" 2>&1; echo "golden $e rc=$?"
.venv-comfy/bin/python logs/results/nemochonk-iq3s-strata-20261224/kld.py score .local/nemochonk-recovery/context-128k-20261221/kld-4096/ref-nemo-f16.kld $K $K/ncx-0244-$e; done
