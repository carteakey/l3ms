#!/usr/bin/env bash
# gpu-slot.sh run --router-down -- bash THIS_FILE : chonk 2.1.0 (live) against 2.4.2 on the real MXFP4 model.
set -uo pipefail; cd /home/kchauhan/repos/l3ms; O=logs/results/megachonk-v2.4.2-20261226; P=logs/results/nemochonk-iq3s-vision-20261224
export L3MS_ROOT=$PWD NEMOCHONK_PIN_MIN_MIB=99999  # always the same loading mode
MM="--mmproj /home/kchauhan/models/AtomicChat/mmproj-NemoChonk-Nano-95B-A7B-Preview-BF16.gguf"
arm() { # tag engine "extra flags" probe...
  local t=$1 e=$2 x=$3; shift 3; mkdir -p $O/$t; local S=maintenance/nemochonk-chonk-serve.sh; [ $e = new ] && { S=$O/serve.sh; export NEMOCHONK_ENGINE=vendor/llama.cpp-chonk-v242; } || export NEMOCHONK_ENGINE=vendor/llama.cpp-chonk-v21
  setsid $S -m /mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf $x --alias x -ngl 99 --fit off -fa on -ctk q8_0 -ctv q8_0 -c 131072 -np 1 -b 4096 -ub 2048 \
    --cache-ram 0 --cpu-moe -ot 'token_embd\.weight=CPU' --moe-cache-fit -fitt 512 --moe-cache-cpu-share 0.00 --reasoning-effort high --no-warmup -lv 4 -t 10 -tb 16 --jinja \
    --chat-template-file $PWD/vendor/llama.cpp-chonk-v21/models/templates/mistralai-NemoChonk.jinja --host 127.0.0.1 --port 18089 > $O/$t/server.log 2>&1 & pid=$!
  nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits -lms 500 > $O/$t/vram.txt & smi=$!
  ok=0; for _ in {1..200}; do curl -fs -m 2 127.0.0.1:18089/health >/dev/null && { ok=1; break; }; kill -0 $pid 2>/dev/null || break; sleep 1; done
  echo "== $t $(date +%T) load $(cut -d' ' -f1 /proc/loadavg) $(grep -ohE 'cpu-split=.*|selected [0-9]+/[0-9]+|pinned [0-9]+/[0-9]+[^,]*' $O/$t/server.log | sort -u | tr '\n' ' ')"
  if [ $ok = 1 ]; then timeout 900 "$@"; else echo "did not start"; tail -6 $O/$t/server.log | cut -c1-260; fi
  kill $smi; echo "lowest free VRAM $(sort -n $O/$t/vram.txt | head -1) MiB, free RAM $(free -m | awk 'NR==2{print $7}') MiB, errors $(grep -ciE 'out of memory|failed to|abort' $O/$t/server.log)"
  kill -TERM -- -$pid 2>/dev/null; wait $pid 2>/dev/null; sleep 6; }
RECALL=1 arm live1 live "" python3 -I $O/probe-ab.py $O/live1
RECALL=1 arm new1 new "" python3 -I $O/probe-ab.py $O/new1
arm live2 live "" python3 -I $O/probe-ab.py $O/live2
arm new2 new "" python3 -I $O/probe-ab.py $O/new2
CHONK_GPU_SPARSE_DOWN=1 arm new-sparse new "" python3 -I $O/probe-ab.py $O/new-sparse
arm new-pictures new "$MM --no-mmproj-offload" python3 -I $P/probe.py $O tools
arm new-pictures-gpu new "$MM --mmproj-on-demand" python3 -I $P/probe.py $O full
for s in 1k:1 4k:2048; do PIN=21 PYTHONDONTWRITEBYTECODE=1 timeout 900 python3 $O/check.py kld $s v242; echo "kld $s rc=$?"; tail -9 $O/kld-v242-${s/:/-}.log | cut -c1-200; done
