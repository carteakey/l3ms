#!/usr/bin/env bash
# Round 2: same prompt text on every engine. MegaChonk with MXFP4 (control) and IQ3_S, then Strata IQ3_S tuning arms.
# maintenance/gpu-slot.sh run --who nemochonk-iq3s-round2 --why "IQ3_S engine and chunk sweep" --router-down -- bash THIS_FILE
set -uo pipefail
cd "$(dirname "$0")/../../.."
export L3MS_ROOT=$PWD
out=logs/results/nemochonk-iq3s-strata-20261224; port=18089
iq=/mnt/dev/models/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf
mx=/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf
bin=vendor/strata-nemochonk-iq3-fast/build-ada/strata-nemochonk
maintenance/cpu-power-state.sh check || exit 1
mem() { awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo; }
python3 -I - "$out" <<'P'
import json,sys
t=open(sys.argv[1]+'/prompt.txt').read()
for n,c in(('4k',14700),('14k',51400)):
    json.dump(dict(prompt=t[:c],n_predict=256,temperature=0,ignore_eos=True,cache_prompt=False),open(f'{sys.argv[1]}/req-{n}.json','w'))
P
mega() { # name model
  local log="$out/r2-mega-$1.log" pid ok=0
  setsid maintenance/nemochonk-chonk-serve.sh -m "$2" --alias t -ngl 99 --fit off -fa on -ctk q8_0 -ctv q8_0 -c 131072 -np 1 \
    -b 4096 -ub 2048 --cache-ram 0 --cpu-moe -ot 'token_embd\.weight=CPU' --moe-cache-fit -fitt 512 --moe-cache-cpu-share 0.00 \
    --no-warmup -lv 4 -t 10 -tb 16 --host 127.0.0.1 --port $port > "$log" 2>&1 & pid=$!
  for _ in {1..180}; do curl -fs -m 2 127.0.0.1:$port/health >/dev/null && { ok=1; break; }; kill -0 $pid 2>/dev/null || break; sleep 1; done
  if [ $ok = 1 ]; then
    for n in 4k 4k 14k 14k; do
      curl -s -m 240 127.0.0.1:$port/completion -d @"$out/req-$n.json" | python3 -I -c '
import json,sys; t=json.load(sys.stdin)["timings"]
print("  mega '"$1 $n"' read %d tok %.1f t/s, write %d tok %.1f t/s"%(t["prompt_n"],t["prompt_per_second"],t["predicted_n"],t["predicted_per_second"]))' || echo "  mega $1 $n FAILED"
    done | tee "$out/r2-mega-$1.txt"
  else echo "  mega $1 did not start"; tail -5 "$log"; fi
  kill -TERM -- -$pid 2>/dev/null; wait $pid 2>/dev/null; sleep 3
}
strata() { # name envs flags...
  local n=$1 e=$2 log="$out/r2-strata-$1.log"; shift 2
  [ "$(mem)" -ge 41000 ] || { echo "strata $n: only $(mem) MiB RAM"; return; }
  # shellcheck disable=SC2086
  env NC_BENCH_PROMPT_FILE="$out/prompt.txt" $e timeout 300 "$bin" --model "$iq" --bench --ctx 131072 --kv q8_0 --pp 4096,14336 \
    --tg 256 --repeats 2 --promote 3 --cuda-graph 1 "$@" > "$log" 2>&1; echo "== strata $n rc=$?"
  grep -E '^\| Base|PCIe H2D|slots/MoE' "$log" | cut -c1-200
}
mega mxfp4 "$mx"
mega iq3s "$iq"
strata c2048 "A=1" --cpu-threads 10 --chunk 2048
strata c4096 "A=1" --cpu-threads 10 --chunk 4096
strata c4096mix "STRATA_NC_MIX_CHUNK=1024" --cpu-threads 10 --chunk 4096
strata c2048t6 "STRATA_NC_CPU_ZEROCOPY=1" --cpu-threads 6 --chunk 2048
