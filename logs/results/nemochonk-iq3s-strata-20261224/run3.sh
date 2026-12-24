#!/usr/bin/env bash
# Round 3: IQ3_S on MegaChonk with the split off, with the mixed-type fast split, and with MTP.
# maintenance/gpu-slot.sh run --who nemochonk-iq3s-round3 --why "IQ3_S fast split and MTP" --router-down -- bash THIS_FILE
set -uo pipefail
cd "$(dirname "$0")/../../.."
export L3MS_ROOT=$PWD
out=logs/results/nemochonk-iq3s-strata-20261224; port=18089
iq=/mnt/dev/models/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf
mtp=/home/kchauhan/models/V3sr/mtp-NemoChonk-Nano-Q3Kout-Q2Kexp.gguf
export NEMOCHONK_ENGINE=vendor/llama.cpp-chonk-iq
maintenance/cpu-power-state.sh check || exit 1
python3 -I - "$out" <<'P'
import json,sys
q=dict(code="Write a Python module with an LRU cache class, a TTL variant, and unit tests for both.",
       math="Prove that the square root of 2 is irrational, then find all integer solutions of 7x + 5y = 1, step by step.",
       prose="Write a short story about a lighthouse keeper who finds a letter addressed to someone not yet born.")
for k,v in q.items():
    json.dump(dict(prompt="[INST]"+v+"[/INST]",n_predict=384,temperature=0,ignore_eos=True,cache_prompt=False),open(f'{sys.argv[1]}/req-{k}.json','w'))
P
mega() { # name envs flags...
  local n=$1 e=$2 log="$out/r3-$1.log" pid ok=0; shift 2
  # shellcheck disable=SC2086
  setsid env $e maintenance/nemochonk-chonk-serve.sh -m "$iq" --alias t -ngl 99 --fit off -fa on -ctk q8_0 -ctv q8_0 -c 131072 -np 1 \
    -b 4096 -ub 2048 --cache-ram 0 --cpu-moe -ot 'token_embd\.weight=CPU' --moe-cache-fit -fitt 512 --moe-cache-cpu-share 0.00 \
    --no-warmup -lv 4 -t 10 -tb 16 --host 127.0.0.1 --port $port "$@" > "$log" 2>&1 & pid=$!
  for _ in {1..180}; do curl -fs -m 2 127.0.0.1:$port/health >/dev/null && { ok=1; break; }; kill -0 $pid 2>/dev/null || break; sleep 1; done
  if [ $ok = 1 ]; then
    for r in 4k 14k code code math prose; do
      curl -s -m 240 127.0.0.1:$port/completion -d @"$out/req-$r.json" -o "$out/r3-$n-$r.json"
      python3 -I - "$n $r" "$out/r3-$n-$r.json" <<'P' || echo "  $n $r FAILED"
import hashlib,json,sys
j=json.load(open(sys.argv[2])); t=j["timings"]
d=f' accepted {t["draft_n_accepted"]}/{t["draft_n"]}' if t.get("draft_n") else ''
print(f'  {sys.argv[1]:<18} read {t["prompt_n"]:>5} {t["prompt_per_second"]:7.1f} t/s  write {t["predicted_per_second"]:5.1f} t/s{d}  text {hashlib.sha256(j["content"].encode()).hexdigest()[:8]}')
P
    done
  else echo "  $n did not start"; tail -5 "$log"; fi
  kill -TERM -- -$pid 2>/dev/null; wait $pid 2>/dev/null; sleep 3
  grep -hE 'doorbell|falling back to host|slots \(|ubatch <= 8' "$log" | sed -E 's/^[0-9. ]+//' | cut -c1-190
}
F="LLAMA_CHONK_IQ_DIRECT=1"
# best recipe of logs/results/megachonk-v20-mtp-20261221: draft embedding and experts on the CPU, strict confidence gate
S="$F LLAMA_CHONK_ROLLBACK_STRIDE=8 LLAMA_SPEC_MTP_MIN_DEPTH=0"
M=(--model-draft "$mtp" -ngld 99 -otd 'token_embd\.weight=CPU,ffn_.*_exps=CPU' --spec-type draft-mtp)
mega split-off "NEMOCHONK_CPU_SPLIT=0"
mega fast "$F"
mega fast-mtp1 "$S LLAMA_SPEC_MTP_KEEP_P=0.80" "${M[@]}" --spec-draft-n-max 1
mega fast-mtp2 "$S LLAMA_SPEC_MTP_KEEP_P=0.85" "${M[@]}" --spec-draft-n-max 2
mega fast-again "$F"
