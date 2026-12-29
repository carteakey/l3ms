#!/usr/bin/env bash
# Live GSQ-RCO-IQ3_XXS vs Unsloth UD-IQ3_XXS (Dynamic v3.5): same engine, drafter, engram and settings.
#   maintenance/gpu-slot.sh run --who NAME --why REASON --router-down -- logs/results/qwen4-ud35-iq3xxs-20261228/run.sh
# Quality reference: llama.cpp f16 KV on UD-Q4_K_XL, a higher-precision quant than both arms. It is an Unsloth quant,
# so top-word agreement may favour ud; next-word accuracy has no such lean.
set -euo pipefail
O="$(cd -- "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; REPO="$(cd "$O/../../.." && pwd)"; cd "$REPO"
source bench-models/bench-env.sh
W=/mnt/dev/kld-tmp; REF="$W/ref-llama-f16.kld"; TOOL="$REPO/bench-models/qwen4-engine-upgrade.py"
PARTS="${PARTS:-quality speed}"; mkdir -p "$O/speed" "$O/window-hashes"
if [[ " $PARTS " == *" quality "* ]]; then
  rm -f "$O/kld.jsonl"
  for arm in ud cur1; do
    cfg="$O/cfg-$arm.json"; dumps=()
    mapfile -t args < <(python3 "$TOOL" args "$cfg" | grep -vx -- --vision)
    { read -r exe; read -r lib; read -r cwd; } < <(python3 -c 'import json,sys; c=json.load(open(sys.argv[1])); print(c["exe"], c["lib_dirs"][0], c["cwd"], sep="\n")' "$cfg")
    for c in 0 1 2 3 4 5 6 7; do
      require_heavy_slot || exit 1
      dump="$O/window-hashes/$arm-c$c.hashes"; log="$O/quality-$arm-c$c.log"
      (cd "$cwd" && env LD_LIBRARY_PATH="$lib:/opt/cuda/lib64" taskset -c 0-11 "$exe" "${args[@]}" \
        --tokens-file "$W/chunk$c.prompt" --spec-follow "$W/chunk$c.follow" --max-new 511 --window-hashes "$dump") \
        > "$log" 2>&1 || { echo "quality $arm chunk $c failed"; tail -15 "$log"; exit 1; }
      dumps+=("$dump")
    done
    .venv-comfy/bin/python bench-models/qwen4-strata-kld.py compare "$REF" "${dumps[@]}" --hashes --label "$arm" --env "" \
      --reference "llama.cpp f16, UD-Q4_K_XL" --floor 0.997 --out "$O/kld.jsonl" | tee "$O/quality-$arm.txt"
    .venv-comfy/bin/python "$TOOL" accuracy "$REF" "$O/$arm.accuracy.json" "${dumps[@]}"; cat "$O/$arm.accuracy.json"; echo
  done
fi
if [[ " $PARTS " == *" speed "* ]]; then
  maintenance/cpu-power-state.sh check || true
  ( while sleep 10; do
      top -b -d 2 -n 2 -w 200 | awk -v t="$(date +%T)" '/^top -/ {n++} n == 2 && $1 ~ /^[0-9]+$/ && $9 > 50 && $12 !~ /^(strata|python|top)/ {print t, $9 "%", $12}'
    done > "$O/speed/other-load.txt" ) & watcher=$!
  trap 'kill "$watcher" 2>/dev/null' EXIT
  ARMS=""
  for arm in cur1 ud cur2; do
    ARMS+="$arm=strata:$O/cfg-$arm.json:$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["cwd"])' "$O/cfg-$arm.json")/serve/server.py "
  done
  ARMS="$ARMS" SUITE="$REPO/bench-models/qwen4-long-suite.py" OUT="$O/speed" SAMPLE=1 bash bench-models/bench-qwen4-speed-ab.sh
fi
