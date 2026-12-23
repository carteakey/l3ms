#!/usr/bin/env bash
# qwen4-engine-upgrade.sh - compare a new Strata engine and Control with the live Qwen4 profile.
#
#   bench-models/qwen4-engine-upgrade.sh ENGINE CONTROL [OUT_DIR]      e.g. 0.1.89 0.1.90
#
# First unpack the release into vendor/strata-q4-next/components/{shapes/q4_lite/engine,control}/.
# Arms, in order: cur1 (live), new (same settings), stock (new without the env switches),
# auto (stock without --pcie-frac, so the engine picks the CPU/GPU split), cur2 (live again).
# Each arm runs speed, sampled speed and long prompts, then the teacher-forced quality check. Nothing live changes.
# Takes the shared GPU slot and stops llama-swap for the run. Do nothing else heavy on the machine meanwhile.
# PARTS="speed" or PARTS="quality" runs one half into the same OUT_DIR. Only speed needs a quiet machine: other programs
# using over half a CPU core are logged every 10 s in speed/other-load.txt. Discard speeds if that file is not empty.
# ORDER="low cur1" picks the arms and their order; low (off by default) = stock with --pcie-frac 0.09.
# Judge it with: next-word accuracy within 0.73 points of cur, 5/5 facts, no repetition, and speed no worse than both cur arms.
set -euo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$REPO"
source bench-models/bench-env.sh
ENGINE="${1:?usage: qwen4-engine-upgrade.sh ENGINE CONTROL [OUT_DIR]}"; CONTROL="${2:?CONTROL version missing}"
OUT="$(realpath -m "${3:-logs/results/qwen4-strata${ENGINE//./}-$(date +%Y%m%d-%H%M)}")"
W="${W:-/mnt/dev/kld-tmp}"; REF="${REF:-/mnt/media/kld-tmp/ref-iq3xxs-llama-f16.kld}"
PY="$REPO/.venv-comfy/bin/python"; TOOL="$REPO/bench-models/qwen4-engine-upgrade.py"
PARTS="${PARTS:-speed quality}"; ORDER="${ORDER:-cur1 new stock auto cur2}"; export PARTS ORDER
[ ! -e "$OUT/run.done" ] || { echo "$OUT already holds a finished run" >&2; exit 1; }

if [ "${PREPARE_ONLY:-0}" != 1 ] && [ "${L3MS_HEAVY_SLOT_HELD:-0}" != 1 ]; then
  exec maintenance/gpu-slot.sh run --who "${L3MS_SLOT_WHO:-qwen4-upgrade}" --why "compare Strata $ENGINE/$CONTROL with live" \
    --router-down -- "$REPO/bench-models/qwen4-engine-upgrade.sh" "$ENGINE" "$CONTROL" "$OUT"
fi

eval "$(python3 maintenance/profile_resolver.py --root "$REPO" --profile qwen4-35b-a3b --format shell)"
mkdir -p "$OUT/speed" "$OUT/window-hashes"
python3 "$TOOL" prepare "$RESOLVED_CONFIG_PATH" "$ENGINE" "$CONTROL" "$OUT"
if [ "${PREPARE_ONLY:-0}" = 1 ]; then echo "configs written to $OUT"; exit 0; fi

if [[ " $PARTS " == *" speed "* ]]; then
# top's second sample is current use; ps would give a lifetime average.
( while sleep 10; do
    top -b -d 2 -n 2 -w 200 | awk -v t="$(date +%T)" '/^top -/ {n++} n == 2 && $1 ~ /^[0-9]+$/ && $9 > 50 && $12 !~ /^(strata|python|top)/ {print t, $9 "%", $12}'
  done > "$OUT/speed/other-load.txt" ) & watcher=$!
trap 'kill "$watcher" 2>/dev/null' EXIT
ARMS=""
for arm in $ORDER; do
  server="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["cwd"])' "$OUT/cfg-$arm.json")/serve/server.py"
  ARMS+="$arm=strata:$OUT/cfg-$arm.json:$server "
done
ARMS="$ARMS" SUITE="$REPO/bench-models/qwen4-long-suite.py" OUT="$OUT/speed" SAMPLE=1 bash bench-models/bench-qwen4-speed-ab.sh
kill "$watcher" 2>/dev/null || true
fi

if [[ " $PARTS " == *" quality "* ]]; then
rm -f "$OUT/kld.jsonl"
for arm in $ORDER; do
  cfg="$OUT/cfg-$arm.json"; dumps=()
  mapfile -t args < <(python3 "$TOOL" args "$cfg")
  mapfile -t envs < <(python3 -c 'import json,sys; [print(f"{k}={v}") for k, v in json.load(open(sys.argv[1]))["env"].items()]' "$cfg")
  { read -r exe; read -r lib; read -r cwd; } < <(python3 -c 'import json,sys; c=json.load(open(sys.argv[1])); print(c["exe"], c["lib_dirs"][0], c["cwd"], sep="\n")' "$cfg")
  for c in 0 1 2 3 4 5 6 7; do
    require_heavy_slot || exit 1
    dump="$OUT/window-hashes/$arm-c$c.hashes"
    (cd "$cwd" && env LD_LIBRARY_PATH="$lib:/opt/cuda/lib64" "${envs[@]}" taskset -c 0-11 "$exe" "${args[@]}" \
      --tokens-file "$W/chunk$c.prompt" --spec-follow "$W/chunk$c.follow" --max-new 511 --window-hashes "$dump") \
      > "$OUT/quality-$arm-c$c.log" 2>&1 || { echo "quality $arm chunk $c failed"; tail -8 "$OUT/quality-$arm-c$c.log"; exit 1; }
    dumps+=("$dump")
  done
  "$PY" bench-models/qwen4-strata-kld.py compare "$REF" "${dumps[@]}" --hashes --label "$arm" --env "${envs[*]}" \
    --reference "llama.cpp f16, GSQ-RCO-IQ3_XXS" --floor 1.0 --out "$OUT/kld.jsonl" > "$OUT/quality-$arm.txt"
  "$PY" "$TOOL" accuracy "$REF" "$OUT/$arm.accuracy.json" "${dumps[@]}"
done
fi
python3 "$TOOL" summary "$OUT" | tee "$OUT/summary.txt"
if [ -s "$OUT/kld.jsonl" ] && [ -s "$OUT/speed/cur2.sample.json" ]; then touch "$OUT/run.done"; fi
