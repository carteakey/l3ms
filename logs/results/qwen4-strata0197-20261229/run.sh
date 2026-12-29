#!/usr/bin/env bash
# Strata 0.1.97 on Qwen4, then UD-IQ3_XXS vs the live GSQ quant on it. Nothing live changes.
#   maintenance/gpu-slot.sh run --who NAME --why REASON --router-down -- logs/results/qwen4-strata0197-20261229/run.sh
# soak: does 0.1.89 crash, does the workaround stop it, does 0.1.97 | engine: 0.1.89 vs 0.1.97, speed + quality
# quant: gsq97, ud97, gsq97b speed, then quality against UD-Q4_K_XL f16 | think: earlier thinking kept vs stripped
set -uo pipefail
O="$(cd -- "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; REPO="$(cd "$O/../../.." && pwd)"; cd "$REPO"; source bench-models/bench-env.sh
STAGES="${STAGES:-soak engine quant think}"; W=/mnt/dev/kld-tmp; REF="$W/ref-llama-f16.kld"; TOOL="$REPO/bench-models/qwen4-engine-upgrade.py"
python3 "$O/prepare.py" || exit 1
arms() { local a; for a in "$@"; do printf '%s=strata:%s:%s/serve/server.py ' "$a" "$O/cfg-$a.json" "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["cwd"])' "$O/cfg-$a.json")"; done; }
suite() { local dir="$1" mode="$2"; shift 2; mkdir -p "$O/$dir"; MODE="$mode" ARMS="$(arms "$@")" SUITE="$O/chat-suite.py" OUT="$O/$dir" bash bench-models/bench-qwen4-speed-ab.sh; }
quality() {
  local arm="$1" cfg="$O/cfg-$1.json" exe lib cwd c dump dumps=() args; mkdir -p "$O/quant/hashes"
  mapfile -t args < <(python3 "$TOOL" args "$cfg" | grep -vx -- --vision)
  { read -r exe; read -r lib; read -r cwd; } < <(python3 -c 'import json,sys; c=json.load(open(sys.argv[1])); print(c["exe"], c["lib_dirs"][0], c["cwd"], sep="\n")' "$cfg")
  for c in 0 1 2 3 4 5 6 7; do
    require_heavy_slot || return 1
    dump="$O/quant/hashes/$arm-c$c.hashes"
    (cd "$cwd" && env LD_LIBRARY_PATH="$lib:/opt/cuda/lib64" taskset -c 0-11 "$exe" "${args[@]}" --tokens-file "$W/chunk$c.prompt" \
      --spec-follow "$W/chunk$c.follow" --max-new 511 --window-hashes "$dump") > "$O/quant/quality-$arm-c$c.log" 2>&1 || { echo "quality $arm chunk $c failed"; tail -8 "$O/quant/quality-$arm-c$c.log"; return 1; }
    dumps+=("$dump")
  done
  .venv-comfy/bin/python bench-models/qwen4-strata-kld.py compare "$REF" "${dumps[@]}" --hashes --label "$arm" --env "" --reference "llama.cpp f16, UD-Q4_K_XL" --floor 0.997 --out "$O/quant/kld.jsonl" > "$O/quant/quality-$arm.txt"
  .venv-comfy/bin/python "$TOOL" accuracy "$REF" "$O/quant/$arm.accuracy.json" "${dumps[@]}"; cat "$O/quant/$arm.accuracy.json"; echo
}
maintenance/cpu-power-state.sh check || true
for s in $STAGES; do
  echo "##### $s $(date +%T)"
  case "$s" in
    soak) suite soak soak old89 fix89 gsq97 ud97; grep -c 'native ERR' "$O"/soak/*.engine.log ;;
    engine) ORDER="cur1 stock cur2" bash bench-models/qwen4-engine-upgrade.sh 0.1.97 0.1.97 "$O/engine" ;;
    quant) mkdir -p "$O/quant"; rm -f "$O/quant/kld.jsonl"
      ARMS="$(arms gsq97 ud97 gsq97b)" SUITE="$REPO/bench-models/qwen4-long-suite.py" OUT="$O/quant" SAMPLE=1 bash bench-models/bench-qwen4-speed-ab.sh
      quality gsq97; quality ud97 ;;
    think) suite think think gsq97 ud97 ;;
  esac || echo "stage $s returned an error"
done
echo "##### done $(date +%T)"
