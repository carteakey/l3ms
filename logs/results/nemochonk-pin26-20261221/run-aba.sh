#!/usr/bin/env bash
set -euo pipefail

ROOT=/home/kchauhan/repos/l3ms
OUT="$ROOT/logs/results/nemochonk-pin26-20261221"
cd "$ROOT"
completed=0
cleanup() {
  local rc=$?
  if [[ "$completed" -ne 1 ]]; then
    echo "ABA incomplete (rc=$rc); restoring llama-swap.service" | tee -a "$OUT/aba-status.txt"
    systemctl --user start llama-swap.service || true
  fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM

source "$ROOT/bench-models/bench-env.sh"
export MIN_AVAIL_MIB=50000
export HEAVY_SLOT_WAIT=0
export HEAVY_RAM_WAIT=0
require_heavy_slot

export NEMO_BIN="$ROOT/vendor/llama.cpp-chonk/build/bin/llama-server"
export NEMO_OUT=aba
export NEMO_LOAD_MODE=auto
export NEMO_CTX=131072
export NEMO_BATCH=4096
export NEMO_UBATCH=512
export NEMO_MOE_MIB=4608
sha256sum "$OUT/run-aba.py" > "$OUT/run-aba.sha256"

run_arm() {
  local name=$1 layers=$2 env_json
  mkdir -p "$OUT/aba/$name"
  bash "$ROOT/bench-models/bench-env.sh" --frontmatter > "$OUT/aba/$name/frontmatter.yaml"
  bash "$ROOT/bench-models/bench-env.sh" --json > "$OUT/aba/$name/sysinfo.json"
  maintenance/cpu-power-state.sh check > "$OUT/aba/$name/power-state.txt" 2>&1
  env_json=$(printf '{"LLAMA_MOE_PIN_LAYERS":"%s","LLAMA_MOE_PIN_RESERVE_MIB":"6144","LLAMA_MOE_CACHE_DIRECT_IO":"0","LLAMA_MOE_CACHE_WARMUP":"1"}' "$layers")
  echo "=== starting $name with pin_layers=$layers at $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$OUT/aba-status.txt"
  NEMO_ARM="$name" NEMO_ENV_JSON="$env_json" python3 -Bu "$OUT/run-aba.py"
  echo "=== finished $name at $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$OUT/aba-status.txt"
}

: > "$OUT/aba-status.txt"
run_arm control24-a 24
run_arm candidate26 26
run_arm control24-b 24
completed=1
echo "ABA complete; router intentionally remains down for gate evaluation" | tee -a "$OUT/aba-status.txt"
