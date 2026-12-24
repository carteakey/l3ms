#!/usr/bin/env bash
# maintenance/gpu-slot.sh run --who nemochonk-iq3s-vision --why "Test images on the 3-bit NemoChonk" --router-down -- bash THIS_FILE
set -uo pipefail; cd "$(dirname "$0")/../../.."
out=logs/results/nemochonk-iq3s-vision-20261224; K=/mnt/dev/kld-tmp/nemo-iq3s; V=vendor/strata-ncx-vision
PY=vendor/strata-q4-next/components/control/0.1.90/python/bin/python3.12
iq=/mnt/dev/models/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf
arm() { # config mode
  setsid $PY $V/terminal/serve/server.py --engine strata --config "$out/$1.json" --host 127.0.0.1 --port 18089 > "$out/$1.out" 2>&1 & pid=$!
  nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits -lms 250 > "$out/$1-vram.txt" & smi=$!
  ok=0; for _ in {1..150}; do curl -fs -m 2 127.0.0.1:18089/v1/models >/dev/null && { ok=1; break; }; kill -0 $pid 2>/dev/null || break; sleep 1; done
  echo "== $1"; if [ $ok = 1 ]; then timeout 400 python3 -I "$out/probe.py" "$out" "$2"; else echo "did not start"; tail -n 12 "$out/$1.out" | cut -c1-250; fi
  kill $smi; echo "lowest free VRAM: $(sort -n "$out/$1-vram.txt" | head -1) MiB; free RAM: $(free -m | awk 'NR==2{print $7}') MiB"
  kill -TERM -- -$pid 2>/dev/null; wait $pid 2>/dev/null; sleep 4; }
$V/build-ada/ncx_topk_test 2>&1 | tail -1
arm serve full; arm serve-cpu short
grep -hE 'vision|out of memory|rror' "$out/server.log" "$out/server-cpu.log" | sort | uniq -c | cut -c1-190 | head -30
NCX_SPEC_CPU=0 timeout 240 $V/build-ada/ncx golden --model "$iq" --ctx 8192 --kv q8_0 --prompts $K/prompts.json --teacher-dir $K --max-prompts 2 --out $K/ncx-vision > "$out/golden.log" 2>&1; echo "golden rc=$?"
.venv-comfy/bin/python logs/results/nemochonk-iq3s-strata-20261224/kld.py score .local/nemochonk-recovery/context-128k-20261221/kld-4096/ref-nemo-f16.kld $K $K/ncx-vision
