#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/kchauhan/repos/l3ms
OUT="$ROOT/logs/results/nemochonk-pin26-20261221"
cd "$ROOT"
completed=0
cleanup() {
  local rc=$?
  if [[ "$completed" -ne 1 ]]; then
    echo "Matched bracket incomplete (rc=$rc); restoring llama-swap.service" | tee -a "$OUT/matched-status.txt"
    systemctl --user start llama-swap.service || true
  fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM
source "$ROOT/bench-models/bench-env.sh"
export MIN_AVAIL_MIB=50000 HEAVY_SLOT_WAIT=0 HEAVY_RAM_WAIT=0
require_heavy_slot
export NEMO_BIN="$ROOT/vendor/llama.cpp-chonk/build/bin/llama-server"
export NEMO_OUT=matched
sha256sum "$OUT/run-matched.py" "$OUT/prewarm.py" > "$OUT/run-matched.sha256"
run_arm() {
  local name=$1 layers=$2 env_json
  mkdir -p "$OUT/matched/$name"
  bash "$ROOT/bench-models/bench-env.sh" --frontmatter > "$OUT/matched/$name/frontmatter.yaml"
  bash "$ROOT/bench-models/bench-env.sh" --json > "$OUT/matched/$name/sysinfo.json"
  maintenance/cpu-power-state.sh check > "$OUT/matched/$name/power-state.txt" 2>&1
  echo "=== prewarming $name at $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$OUT/matched-status.txt"
  python3 -Bu "$OUT/prewarm.py" --out "$OUT/matched/$name/prewarm.json"
  env_json=$(printf '{"LLAMA_MOE_PIN_LAYERS":"%s"}' "$layers")
  echo "=== starting $name with pin_layers=$layers at $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$OUT/matched-status.txt"
  NEMO_ARM="$name" NEMO_ENV_JSON="$env_json" python3 -Bu "$OUT/run-matched.py"
  echo "=== finished $name at $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$OUT/matched-status.txt"
}
: > "$OUT/matched-status.txt"
run_arm matched24-a 24
run_arm matched26 26
run_arm matched24-b 24
completed=1
echo "Matched bracket complete; router intentionally remains down for evaluation" | tee -a "$OUT/matched-status.txt"
