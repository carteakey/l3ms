#!/usr/bin/env bash
# Round 5: MXFP4 on the live MegaChonk with the same token ids as ncx, then why DMTP-5 loses on 12 GB (64 of 512 draft experts, depth, CPU misses).
# maintenance/gpu-slot.sh run --who nemochonk-iq3s-round5 --why "Same-prompt MXFP4 control, DMTP-5 with all experts" --router-down -- bash THIS_FILE
set -uo pipefail
cd "$(dirname "$0")/../../.."
export L3MS_ROOT=$PWD
out=logs/results/nemochonk-iq3s-strata-20261224; port=18089
iq=/mnt/dev/models/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf
mx=/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf
mtp=/mnt/dev/models/strata-engine/NemoChonk-Nano-95B-A7B-Preview-Strata/NemoChonk-Nano-95B-A7B-DMTP5.strata
maintenance/cpu-power-state.sh check || exit 1
python3 -I - "$out" <<'P'
import json,sys
o=sys.argv[1]; r=json.load(open(o+'/ids-spec.json')); L=json.load(open(o+'/ids-bench.json'))[0]['ids']
r.append(dict(id='deep49k',ids=L[:49152]))
for x in r: json.dump(dict(prompt=x['ids'],n_predict=384 if x['id']!='deep49k' else 256,temperature=0,ignore_eos=True,cache_prompt=False),open(f"{o}/ids-req-{x['id']}.json",'w'))
P
setsid maintenance/nemochonk-chonk-serve.sh -m "$mx" --alias t -ngl 99 --fit off -fa on -ctk q8_0 -ctv q8_0 -c 131072 -np 1 \
  -b 4096 -ub 2048 --cache-ram 0 --cpu-moe -ot 'token_embd\.weight=CPU' --moe-cache-fit -fitt 512 --moe-cache-cpu-share 0.00 \
  --no-warmup -lv 4 -t 10 -tb 16 --host 127.0.0.1 --port $port > "$out/r5-mega-mxfp4.log" 2>&1 & pid=$!
for _ in {1..180}; do curl -fs -m 2 127.0.0.1:$port/health >/dev/null && break; kill -0 $pid 2>/dev/null || break; sleep 1; done
for n in code math prose long4k deep49k; do
  curl -s -m 200 127.0.0.1:$port/completion -d @"$out/ids-req-$n.json" | python3 -I -c '
import json,sys; t=json.load(sys.stdin)["timings"]
print("  mxfp4 '"$n"' read %d tok %.1f t/s, write %d tok %.1f t/s"%(t["prompt_n"],t["prompt_per_second"],t["predicted_n"],t["predicted_per_second"]))' || echo "  mxfp4 $n FAILED"
done
kill -TERM -- -$pid 2>/dev/null; wait $pid 2>/dev/null; sleep 3
ncx() { # name envs cmd flags...
  local n=$1 e=$2 c=$3 log="$out/r5-$1.log" a; shift 3
  a=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
  [ "$a" -ge 45000 ] || { echo "== $n skipped: only $a MiB RAM"; return; }
  # shellcheck disable=SC2086
  env $e timeout 300 vendor/strata-ncx-patched/build-ada/ncx "$c" --model "$iq" --ctx 131072 --kv q8_0 --prompts "$out/ids-spec.json" \
    --max-prompts 4 --gen 384 "$@" > "$log" 2>&1; echo "== $n rc=$?"
  grep -hE '^SPEC|host link|DMTP-5 loaded|hot slots \+|deadlock|rror' "$log" | sed -E 's/ \| pred used [^|]*//' | cut -c1-330
}
D=(--dmtp5 "$mtp")
ncx plain-twice "A=1" spec2 --no-mtp --no-look --no-pred
ncx adaptive-512 "NCX_MTP_HOT_EXPERTS=512" spec2 "${D[@]}"
ncx adaptive-64 "A=1" spec2 "${D[@]}"
ncx fixed-512 "NCX_MTP_HOT_EXPERTS=512" spec "${D[@]}"
ncx adaptive-512-depth2 "NCX_MTP_HOT_EXPERTS=512 NCX_MTP_DEPTH=2" spec2 "${D[@]}"
ncx adaptive-512-gpuonly "NCX_MTP_HOT_EXPERTS=512 NCX_SPEC_CPU=0" spec2 "${D[@]}"
