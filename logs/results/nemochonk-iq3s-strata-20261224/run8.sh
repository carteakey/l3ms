#!/usr/bin/env bash
# Round 8: PR 11136 + smaller buffers together, as a server (tools, two agents, 116K recall, VRAM low point), then KLD.
# maintenance/gpu-slot.sh run --who nemochonk-iq3s-round8 --why "Check the two tuning wins together" --router-down -- bash THIS_FILE
set -uo pipefail
cd "$(dirname "$0")/../../.."
out=logs/results/nemochonk-iq3s-strata-20261224; K=/mnt/dev/kld-tmp/nemo-iq3s; N=vendor/strata-ncx-topk/build-ada/ncx
iq=/mnt/dev/models/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf
PY=vendor/strata-q4-next/components/control/0.1.90/python/bin/python3.12
setsid $PY vendor/strata-ncx-patched/terminal/serve/server.py --engine strata --config "$out/serve-iq3s-r8.json" --host 127.0.0.1 --port 18089 > "$out/r8-serve.out" 2>&1 & pid=$!
nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits -lms 500 > "$out/r8-vramfree.txt" & smi=$!
ok=0; for _ in {1..120}; do curl -fs -m 2 127.0.0.1:18089/v1/models >/dev/null && { ok=1; break; }; kill -0 $pid 2>/dev/null || break; sleep 1; done
if [ $ok = 1 ]; then timeout 420 python3 -I "$out/probe8.py" "$out"; else echo "server did not start"; tail -n 12 "$out/r8-serve.out" | cut -c1-250; fi
kill $smi; echo "lowest free VRAM: $(sort -n "$out/r8-vramfree.txt" | head -1) MiB"
kill -TERM -- -$pid 2>/dev/null; wait $pid 2>/dev/null; sleep 4
grep -hE 'POOL|out of memory|rror|MTP_STATS' "$out/r8-server.log" | tail -4 | cut -c1-200
NCX_SPEC_CPU=0 NCX_SCRATCH_MAX=64 NCX_RESERVE_GIB=0.25 timeout 240 $N golden --tmax 512 --model "$iq" --ctx 8192 --kv q8_0 --prompts $K/prompts.json --teacher-dir $K --max-prompts 2 --out $K/ncx-r8 > "$out/r8-golden.log" 2>&1; echo "golden rc=$?"
.venv-comfy/bin/python "$out/kld.py" score .local/nemochonk-recovery/context-128k-20261221/kld-4096/ref-nemo-f16.kld $K $K/ncx-r8
