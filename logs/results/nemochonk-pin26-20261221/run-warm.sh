#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/kchauhan/repos/l3ms
OUT="$ROOT/logs/results/nemochonk-pin26-20261221"
cd "$ROOT"
completed=0
cleanup() {
  local rc=$?
  if [[ "$completed" -ne 1 ]]; then
    echo "Warm bracket incomplete (rc=$rc); restoring llama-swap.service" | tee -a "$OUT/warm-status.txt"
    systemctl --user start llama-swap.service || true
  fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM
source "$ROOT/bench-models/bench-env.sh"
export MIN_AVAIL_MIB=50000 HEAVY_SLOT_WAIT=0 HEAVY_RAM_WAIT=0
require_heavy_slot
export NEMO_BIN="$ROOT/vendor/llama.cpp-chonk/build/bin/llama-server"
export NEMO_OUT=warm
sha256sum "$OUT/run-warm.py" > "$OUT/run-warm.sha256"
run_arm() {
  local name=$1 layers=$2 env_json
  mkdir -p "$OUT/warm/$name"
  bash "$ROOT/bench-models/bench-env.sh" --frontmatter > "$OUT/warm/$name/frontmatter.yaml"
  bash "$ROOT/bench-models/bench-env.sh" --json > "$OUT/warm/$name/sysinfo.json"
  maintenance/cpu-power-state.sh check > "$OUT/warm/$name/power-state.txt" 2>&1
  env_json=$(printf '{"LLAMA_MOE_PIN_LAYERS":"%s"}' "$layers")
  echo "=== starting $name with pin_layers=$layers at $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$OUT/warm-status.txt"
  NEMO_ARM="$name" NEMO_ENV_JSON="$env_json" python3 -Bu "$OUT/run-warm.py"
  echo "=== finished $name at $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$OUT/warm-status.txt"
}
: > "$OUT/warm-status.txt"
run_arm warm24-a 24
run_arm warm26 26
run_arm warm24-b 24
completed=1
echo "Warm bracket complete; router intentionally remains down for gate evaluation" | tee -a "$OUT/warm-status.txt"
