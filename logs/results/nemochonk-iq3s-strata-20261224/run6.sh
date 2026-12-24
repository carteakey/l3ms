#!/usr/bin/env bash
# Round 6: checks before IQ3_S on ncx can go daily: link reading from idle, server (tools, sampling speed, two agents, recall), KLD against MXFP4.
# maintenance/gpu-slot.sh run --who nemochonk-iq3s-round6 --why "Pre-daily checks" --router-down -- bash THIS_FILE
set -uo pipefail
cd "$(dirname "$0")/../../.."
out=logs/results/nemochonk-iq3s-strata-20261224; K=/mnt/dev/kld-tmp/nemo-iq3s; N=vendor/strata-ncx-patched/build-ada/ncx
iq=/mnt/dev/models/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf
base=.local/nemochonk-recovery/context-128k-20261221/kld-4096/ref-nemo-f16.kld
maintenance/cpu-power-state.sh check || exit 1
echo "== link reading, 8 starts from idle"
for i in 1 2 3 4 5 6 7 8; do
  sleep 12; g=$(nvidia-smi --query-gpu=pcie.link.gen.current --format=csv,noheader)
  timeout 60 $N bench --model "$iq" --ctx 131072 --kv q8_0 --prompts "$out/ids-bench.json" --ids 4096 --gen 1 > "$out/r6-link$i.log" 2>&1 & p=$!
  for _ in {1..100}; do grep -q 'host link' "$out/r6-link$i.log" 2>/dev/null && break; kill -0 $p 2>/dev/null || break; sleep .3; done
  echo "  start $i: Gen$g before, $(grep -oE 'host link [0-9.]+ GB/s' "$out/r6-link$i.log")"; pkill -TERM -P $p 2>/dev/null; kill $p 2>/dev/null; wait $p 2>/dev/null
done
echo "== server"
PY=vendor/strata-q4-next/components/control/0.1.90/python/bin/python3.12
setsid $PY vendor/strata-ncx-patched/terminal/serve/server.py --engine strata --config "$out/serve-iq3s.json" --host 127.0.0.1 --port 18089 > "$out/r6-serve.out" 2>&1 & pid=$!
ok=0; for _ in {1..150}; do curl -fs -m 2 127.0.0.1:18089/v1/models >/dev/null && { ok=1; break; }; kill -0 $pid 2>/dev/null || break; sleep 1; done
if [ $ok = 1 ]; then timeout 600 python3 -I "$out/probe.py" "$out"; awk '/MemAvailable/{print "  RAM still free: "int($2/1024)" MiB"}' /proc/meminfo; nvidia-smi --query-gpu=memory.used --format=csv,noheader
else echo "  server did not start"; tail -n 15 "$out/r6-serve.out" | cut -c1-250; fi
kill -TERM -- -$pid 2>/dev/null; wait $pid 2>/dev/null; sleep 4
grep -hE 'host link|DMTP-5 loaded|conversation cache' "$out/r6-serve.out" "$out/r6-server.log" 2>/dev/null | sort -u | cut -c1-200
echo "== quality against MXFP4"
NCX_SPEC_CPU=0 timeout 240 $N golden --model "$iq" --ctx 8192 --kv q8_0 --prompts $K/prompts.json --teacher-dir $K --max-prompts 2 --out $K/ncx > "$out/r6-golden.log" 2>&1; echo "  ncx rc=$?"
.venv-comfy/bin/python "$out/kld.py" score $base $K $K/ncx
NCX_SPEC_CPU=0 timeout 240 $N golden --tmax 1 --model "$iq" --ctx 8192 --kv q8_0 --prompts $K/prompts.json --teacher-dir $K --max-prompts 1 --out $K/ncx-onetoken > "$out/r6-golden1.log" 2>&1; echo "  ncx one token at a time rc=$?"
.venv-comfy/bin/python "$out/kld.py" score $base $K $K/ncx-onetoken
L=vendor/llama.cpp-chonk-iq/build/bin
LD_LIBRARY_PATH=$L timeout 400 $L/llama-perplexity -m "$iq" -ngl 99 --fit off -fa on -ctk q8_0 -ctv q8_0 --cpu-moe -ot 'token_embd\.weight=CPU' --moe-cache-mib 3500 --moe-cache-cpu-share 0.00 \
  -c 4096 -b 4096 -ub 512 -t 10 -tb 16 --kl-divergence --kl-divergence-base $base --chunks 8 > "$out/r6-perplexity.log" 2>&1; echo "  llama.cpp on the same IQ3_S file rc=$?"
grep -E 'Mean +KLD|Median +KLD|Same top|Mean PPL' "$out/r6-perplexity.log"
